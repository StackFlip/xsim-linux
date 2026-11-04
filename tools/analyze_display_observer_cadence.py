#!/usr/bin/env python3
"""Offline SFB cadence comparison; never attaches to or queries a process.

Usage: python3 -B tools/analyze_display_observer_cadence.py LISTENER_LOG
       [--experiment EXPERIMENT.json] [--output REPORT.json]

The native/display/sfb_listener.c trace has raw request, surface, frame
provenance and exported-status lines. Existing verification tools parse fields
inline inside live verification; none exposes a standalone listener parser.
Keep these records intact rather than importing a controller with live state.

Optional experiment contract (schema xsim-display-observer-cadence-v1):
  listener_sha256: hash of this complete listener log
  clock: evidence reference resolving to {name: "sfb_timestamp",
          ticks_per_second: positive integer, basis: nonempty description}
  windows: three {label, observer: "ON"/"OFF"/"ON", start, end, workload}
Each start/end/workload is an evidence reference {path, sha256, pointer}.
Paths are relative to the experiment file; pointer is an RFC 6901 JSON pointer
(empty means the whole JSON). Receipts, not copied boolean CLI flags, supply:
  boundary: {timestamp: integer native tick, uncertainty_ticks: 0,
    in_flight_presentations: 0,
    debuggers: {springboard: "attached"|"detached", backboardd: same},
    profile_interrupts: bool, observer_configuration_sha256: SHA256,
    lifecycle: {boot_id, pid_namespace, provider_sha256, processes: {
      listener, backboardd, springboard, workload_client}}}
  process: {pid: Linux PID, birth: Linux start ticks string, darwin_pid,
            image_sha256, label}; backboardd also needs audit_generation.
  workload: {active_throughout: true, observer_state_constant_throughout: true,
    capture_gaps: [], capture_start_timestamp, capture_end_timestamp,
    workload_id, phase,
    display_mode_sha256, configuration_sha256, damage_basis,
    continuity_basis, comparability_basis}
The seven comparison fields from workload_id through comparability_basis are
nonempty strings and must agree between windows; coverage timestamps are integer
native ticks. Exact normalized rectangle/geometry/flags histograms must also agree;
changing payload hashes and advancing per-surface seeds are required activity
facts, not a claim that the unseen client was continuously busy.

Windows are [start,end); adjacent boundaries must meet exactly. No guessed
clock conversion, wall/native clock alignment, inferred OFF window, statistical
effect threshold, Qt paint, Apple update-call or timer-branch claim is made.
Receipt hashes establish retained-input integrity, not independent authentication
of their producer's observations. A future qualified capture must supply those
observations, keep originals alive across full detach of both debuggers and
restore steady-state roles on reattach (allocation-only rearm is insufficient).
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import statistics


PREFIXES = {
    "SFB presentation raw: ": "raw",
    "SFB descriptor raw: ": "descriptor",
    "SFB presentation surface: ": "surface",
    "SFB frame provenance: ": "frame",
}
ROLES = ("listener", "backboardd", "springboard", "workload_client")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def retained_bytes(path):
    path = Path(path).resolve()
    if any(path == root or root in path.parents for root in (Path("/proc"), Path("/sys"))):
        raise ValueError("process/kernel pseudo-files are not retained evidence")
    return path.read_bytes()


def is_hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def integer(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("expected integer")
    return int(value, 16 if value.startswith("0x") else 10) if isinstance(value, str) else value


def fields(text):
    """Same key=value grammar as the retained inline provenance readers."""
    pairs = [token.split("=", 1) for token in text.split()]
    if any(len(pair) != 2 for pair in pairs) or len({p[0] for p in pairs}) != len(pairs):
        raise ValueError("malformed or duplicate listener field")
    return dict(pairs)


def parse_listener(data):
    """Join sequential listener lines without sorting away resets or missing data."""
    records, issues = [], []
    current = None
    for number, line in enumerate(data.decode("utf-8", errors="strict").splitlines(), 1):
        kind = next((value for prefix, value in PREFIXES.items() if line.startswith(prefix)), None)
        try:
            if kind:
                prefix = next(p for p, value in PREFIXES.items() if value == kind)
                row = fields(line[len(prefix):])
                if kind == "raw":
                    current = {"line": number, "timestamp": integer(row["timestamp"]),
                               "sequence": integer(row["sequence"]), "raw": row,
                               "descriptors": [], "successful_presentation": False}
                    records.append(current)
                if current is None:
                    raise ValueError("orphan " + kind)
                if row["host_pid"] != current["raw"]["host_pid"]:
                    raise ValueError("listener PID differs within presentation")
                sequence = row.get("sfb_sequence", row.get("sequence"))
                if integer(sequence) != current["sequence"]:
                    raise ValueError("sequence differs within presentation")
                if kind == "descriptor":
                    current["descriptors"].append({"line": number, "fields": row})
                elif kind != "raw":
                    if kind in current:
                        raise ValueError("duplicate " + kind)
                    current[kind] = row
                    current[kind + "_line"] = number
            elif line.startswith("Apple SimFramebuffer presentation exported: "):
                if current is None or "export_result" in current:
                    raise ValueError("orphan or duplicate export status")
                current["export_result"] = integer(line.rsplit(" ", 1)[1])
                current["export_line"] = number
        except (ValueError, KeyError) as error:
            issues.append(f"line {number}: {error}")
    if data and not data.endswith(b"\n"):
        issues.append("unterminated listener line: possible truncated capture")
    previous = None
    transport, seeds = None, {}
    for row in records:
        try:
            if previous is not None:
                if row["sequence"] != previous["sequence"] + 1:
                    raise ValueError("SFB sequence gap, duplicate or reset")
                if row["timestamp"] <= previous["timestamp"]:
                    raise ValueError("native timestamps are repeated or reverse")
                if row["raw"]["host_pid"] != previous["raw"]["host_pid"]:
                    raise ValueError("listener PID changed")
            raw, frame, surface = row["raw"], row["frame"], row["surface"]
            descriptors = [d["fields"] for d in row["descriptors"]]
            if (len(descriptors) != integer(raw["descriptors"]) or
                    {integer(d["index"]) for d in descriptors} != set(range(len(descriptors))) or
                    any(re.fullmatch(r"[0-9a-f]{24}", d["bytes"]) is None for d in descriptors)):
                raise ValueError("missing, duplicate or malformed descriptor records")
            for key in ("timestamp", "presentation_flags"):
                if integer(frame[key]) != integer(raw[key]):
                    raise ValueError(key + " raw/frame mismatch")
            for key in ("surface_id", "width", "height", "stride", "format"):
                if integer(frame[key]) != integer(surface[key]):
                    raise ValueError(key + " surface/frame mismatch")
            rects = [tuple(integer(v) for v in raw[key].split(",")) for key in ("rect0_u32", "rect1_u32")]
            if any(len(rect) != 4 or any(v < 0 or v > 0xffffffff for v in rect) for rect in rects):
                raise ValueError("invalid raw rectangle words")
            row["rectangles_u32"] = rects
            if not is_hash(frame["payload_sha256"]):
                raise ValueError("missing payload SHA-256")
            if frame.get("audit_available") == "1":
                audit = [integer(v) for v in frame["audit"].split(",")]
                if len(audit) != 8 or audit[5] != integer(frame["audit_pid"]) or audit[7] != integer(frame["audit_generation"]):
                    raise ValueError("audit trailer identity mismatch")
            for key in ("seed", "surface_id", "payload_bytes", "width", "height", "stride"):
                if integer(frame[key]) < 0:
                    raise ValueError("negative " + key)
            if "export_result" not in row:
                raise ValueError("missing export status")
            row["successful_presentation"] = integer(frame["transfer_result"]) == 0 and row["export_result"] == 0
            if row["successful_presentation"]:
                seq = integer(frame["transport_sequence"])
                if transport is not None and seq != transport + 1:
                    raise ValueError("transport sequence gap, duplicate or reset")
                transport = seq
                sid, seed = integer(frame["surface_id"]), integer(frame["seed"])
                if sid in seeds and seed < seeds[sid]:
                    raise ValueError("surface seed decreased/reset or wrapped ambiguously")
                seeds[sid] = seed
        except (KeyError, ValueError) as error:
            issues.append(f"presentation line {row['line']}: {error}")
            row["successful_presentation"] = False
        previous = row
    return records, issues


def interval_summary(timestamps, ticks_per_second=None):
    intervals = [b - a for a, b in zip(timestamps, timestamps[1:])]
    result = {"count": len(intervals), "ticks": None, "seconds": None}
    if intervals:
        result["ticks"] = {"min": min(intervals), "median": statistics.median(intervals),
                           "mean": statistics.mean(intervals), "max": max(intervals)}
        if ticks_per_second:
            result["seconds"] = {key: value / ticks_per_second for key, value in result["ticks"].items()}
    return result


def summarize(records, start, end, ticks_per_second=None, *, include_end=False):
    selected = [r for r in records if start <= r["timestamp"] and
                (r["timestamp"] <= end if include_end else r["timestamp"] < end)]
    success = [r for r in selected if r["successful_presentation"]]
    elapsed = end - start
    damage, surfaces = Counter(), {}
    previous = {}
    payload_changes = seed_advances = empty_rectangles = 0
    for row in success:
        frame = row["frame"]
        signature = [row["rectangles_u32"], [frame[k] for k in
                     ("width", "height", "stride", "format", "presentation_flags", "flags", "identity_canvas", "payload_bytes")]]
        damage[json.dumps(signature, separators=(",", ":"))] += 1
        empty_rectangles += all(not any(rect) for rect in row["rectangles_u32"])
        sid, seed, payload = frame["surface_id"], integer(frame["seed"]), frame["payload_sha256"]
        item = surfaces.setdefault(sid, {"count": 0, "first_seed": seed, "last_seed": seed})
        item["count"] += 1
        item["last_seed"] = seed
        if sid in previous:
            old_seed, old_payload = previous[sid]
            seed_advances += seed > old_seed
            payload_changes += payload != old_payload
        previous[sid] = seed, payload
    return {"request_count": len(selected), "successful_presentation_count": len(success),
            "failed_or_unjoined_request_count": len(selected) - len(success),
            "start_timestamp": start, ("end_timestamp_inclusive" if include_end else "end_timestamp_exclusive"): end,
            "elapsed_ticks": elapsed,
            "elapsed_seconds": elapsed / ticks_per_second if ticks_per_second else None,
            "successful_presentations_per_second": len(success) * ticks_per_second / elapsed if ticks_per_second and elapsed > 0 else None,
            "intervals": interval_summary([r["timestamp"] for r in success], ticks_per_second),
            "surfaces": surfaces, "damage_histogram": dict(damage),
            "payload_changes_within_surface": payload_changes, "seed_advances_within_surface": seed_advances,
            "all_zero_rectangle_presentations": empty_rectangles,
            "unique_payload_hashes": len({r["frame"]["payload_sha256"] for r in success})}


def reference(ref, base, receipts):
    """Read only explicit, hash-pinned retained evidence; never a process path."""
    path = (base / ref["path"]).resolve()
    raw = retained_bytes(path)
    if not is_hash(ref["sha256"]) or digest(raw) != ref["sha256"]:
        raise ValueError("evidence hash mismatch: " + str(path))
    value = json.loads(raw)
    pointer = ref.get("pointer", "")
    if pointer and not pointer.startswith("/"):
        raise ValueError("invalid JSON pointer")
    if pointer:
        for key in pointer[1:].split("/"):
            key = key.replace("~1", "/").replace("~0", "~")
            value = value[int(key)] if isinstance(value, list) else value[key]
    receipts.append({"path": str(path), "sha256": digest(raw), "pointer": pointer})
    return value


def validate_boundary(boundary, state):
    timestamp = boundary["timestamp"]
    if type(timestamp) is not int or timestamp < 0 or type(boundary["uncertainty_ticks"]) is not int or boundary["uncertainty_ticks"] != 0:
        raise ValueError("ambiguous native-time boundary")
    if type(boundary["in_flight_presentations"]) is not int or boundary["in_flight_presentations"] != 0:
        raise ValueError("boundary splits an in-flight/unknown presentation")
    expected = "attached" if state == "ON" else "detached"
    if boundary["debuggers"] != dict(springboard=expected, backboardd=expected):
        raise ValueError("both debugger states must match the window")
    if type(boundary["profile_interrupts"]) is not bool or (state == "OFF" and boundary["profile_interrupts"]):
        raise ValueError("OFF retains profile interrupts or their state is unknown")
    if not is_hash(boundary["observer_configuration_sha256"]):
        raise ValueError("observer configuration identity absent")
    life = boundary["lifecycle"]
    if not life["boot_id"] or not life["pid_namespace"] or not is_hash(life["provider_sha256"]):
        raise ValueError("lifecycle/provider identity incomplete")
    for role in ROLES:
        proc = life["processes"][role]
        if (integer(proc["pid"]) <= 0 or integer(proc["birth"]) <= 0 or
                integer(proc["darwin_pid"]) <= 0 or not is_hash(proc["image_sha256"]) or not proc["label"]):
            raise ValueError("unauthenticated lifecycle role: " + role)
    if integer(life["processes"]["backboardd"]["audit_generation"]) <= 0:
        raise ValueError("backboardd audit generation missing")
    return timestamp


def analyze(data, experiment=None, base=Path(".")):
    records, issues = parse_listener(data)
    result = {"schema": "xsim-display-observer-cadence-result-v1", "listener_sha256": digest(data),
              "scope": "successful listener transfers grouped by producer-native SFB timestamp; no Qt paint, update-entry or Apple timer inference",
              "assessment": "inconclusive", "reasons": list(issues), "receipts": [], "windows": [],
              "timer_behavior": "not assessed", "springboard_frame": "not established", "records": records}
    if records:
        times = [r["timestamp"] for r in records]
        result["retained"] = summarize(records, min(times), max(times), include_end=True)
        result["retained"]["window_kind"] = "uncontrolled first-to-last producer timestamp span"
        result["retained"]["audit_sources"] = sorted({(r.get("frame", {}).get("audit_pid", "unknown"),
            r.get("frame", {}).get("audit_generation", "unknown")) for r in records})
    if experiment is None:
        result["reasons"].append("no explicit ON/OFF/ON boundaries, authenticated clock, lifecycle or workload receipts")
        return result
    try:
        if experiment["schema"] != "xsim-display-observer-cadence-v1" or experiment["listener_sha256"] != digest(data):
            raise ValueError("experiment schema or listener hash mismatch")
        clock = reference(experiment["clock"], base, result["receipts"])
        scale = clock["ticks_per_second"]
        if clock["name"] != "sfb_timestamp" or type(scale) is not int or scale <= 0 or not clock["basis"]:
            raise ValueError("native clock identity/scale unproved")
        result["clock"] = clock
        windows = experiment["windows"]
        if len(windows) != 3 or [w["observer"] for w in windows] != ["ON", "OFF", "ON"]:
            raise ValueError("exactly three explicit ON/OFF/ON windows required")
        lifetimes, configurations, workloads, signatures, surface_sets, on_profiles = [], [], [], [], [], []
        previous_end = None
        for window in windows:
            start, end = [reference(window[k], base, result["receipts"]) for k in ("start", "end")]
            a, b = start["timestamp"], end["timestamp"]
            summary = summarize(records, a, b, scale)
            summary.update(label=window["label"], observer=window["observer"],
                           start_boundary=start, end_boundary=end)
            result["windows"].append(summary)
            for boundary in (start, end):
                try:
                    validate_boundary(boundary, window["observer"])
                except (KeyError, ValueError, TypeError) as error:
                    result["reasons"].append(window["label"] + ": invalid boundary: " + str(error))
            if b <= a or (previous_end is not None and a != previous_end):
                result["reasons"].append("window gap, overlap or nonpositive duration")
            previous_end = b
            for boundary in (start, end):
                lifetimes.append(boundary["lifecycle"])
                configurations.append(boundary["observer_configuration_sha256"])
                if window["observer"] == "ON":
                    on_profiles.append(boundary["profile_interrupts"])
            workload = reference(window["workload"], base, result["receipts"])
            coverage_start, coverage_end = workload["capture_start_timestamp"], workload["capture_end_timestamp"]
            if type(coverage_start) is not int or type(coverage_end) is not int or not coverage_start <= a < b <= coverage_end:
                result["reasons"].append(window["label"] + ": listener coverage does not span the full window")
            if workload["active_throughout"] is not True or workload["capture_gaps"] != []:
                result["reasons"].append(window["label"] + ": idle/unknown workload or capture gaps")
            if workload["observer_state_constant_throughout"] is not True:
                result["reasons"].append(window["label"] + ": debugger/profile state not constant throughout window")
            keys = ("workload_id", "phase", "display_mode_sha256", "configuration_sha256",
                    "damage_basis", "continuity_basis", "comparability_basis")
            if any(not isinstance(workload[k], str) or not workload[k].strip() for k in keys):
                raise ValueError("incomplete workload comparability evidence")
            if not all(is_hash(workload[k]) for k in ("display_mode_sha256", "configuration_sha256")):
                raise ValueError("workload/display configuration identity absent")
            workloads.append({k: workload[k] for k in keys})
            summary["workload"] = workload
            for row in (r for r in records if a <= r["timestamp"] < b):
                f = row.get("frame", {})
                procs = start["lifecycle"]["processes"]
                if (row["raw"]["host_pid"] != str(procs["listener"]["darwin_pid"]) or
                        f.get("audit_available") != "1" or f.get("audit_pid") != str(procs["backboardd"]["darwin_pid"]) or
                        f.get("audit_generation") != str(procs["backboardd"].get("audit_generation"))):
                    result["reasons"].append(window["label"] + ": unauthenticated listener/source audit identity")
            n = summary["successful_presentation_count"]
            if summary["failed_or_unjoined_request_count"]:
                result["reasons"].append(window["label"] + ": failed/unjoined presentations")
            if not summary["payload_changes_within_surface"] or not summary["seed_advances_within_surface"]:
                result["reasons"].append(window["label"] + ": idle or insufficient same-surface payload/seed activity")
            if not summary["intervals"]["count"]:
                result["reasons"].append(window["label"] + ": no within-window presentation interval")
            if summary["all_zero_rectangle_presentations"]:
                result["reasons"].append(window["label"] + ": empty/ambiguous damage rectangle words")
            signatures.append({k: str(Fraction(v, n)) for k, v in summary["damage_histogram"].items()} if n else {})
            surface_sets.append(set(summary["surfaces"]))
        facts = {"same_lifecycle_and_provider": all(x == lifetimes[0] for x in lifetimes),
                 "same_observer_configuration": len(set(configurations)) == 1,
                 "same_on_profile_interrupts": len(set(on_profiles)) == 1,
                 "same_workload_and_phase": all(w == workloads[0] for w in workloads),
                 "same_surface_set": all(s == surface_sets[0] for s in surface_sets),
                 "same_damage_distribution": all(s == signatures[0] for s in signatures)}
        result["comparability"] = facts
        result["reasons"].extend(key + " is false" for key, value in facts.items() if not value)
        rates = [w["successful_presentations_per_second"] for w in result["windows"]]
        result["measured_rate_ratios"] = {"off_over_on_before": rates[1] / rates[0] if rates[0] else None,
                                           "off_over_on_after": rates[1] / rates[2] if rates[2] else None,
                                           "on_after_over_on_before": rates[2] / rates[0] if rates[0] else None}
        if not result["reasons"]:
            result["assessment"] = "assessable"
            result["off_rate_exceeds_both_on_windows"] = rates[1] > rates[0] and rates[1] > rates[2]
            result["interpretation"] = "descriptive same-workload comparison only; ratios have no statistical proof threshold"
    except (KeyError, ValueError, TypeError, IndexError, OSError) as error:
        result["reasons"].append("experiment evidence incomplete/invalid: " + str(error))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("listener", type=Path)
    parser.add_argument("--experiment", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    experiment = json.loads(retained_bytes(args.experiment)) if args.experiment else None
    result = analyze(retained_bytes(args.listener), experiment, args.experiment.parent if args.experiment else Path("."))
    result["listener_path"] = str(args.listener.resolve())
    rendered = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered)
        result = {key: value for key, value in result.items() if key != "records"}
        result["records_in"] = str(args.output.resolve())
        print(json.dumps(result, indent=2))
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
