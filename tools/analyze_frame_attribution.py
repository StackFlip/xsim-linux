#!/usr/bin/env python3
"""Parse Step 6g XSIM_FRAME_TRACE logs and generate frame-attribution.{json,md}."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics
import sys


def _parse_kv_fields(tokens: list[str]) -> dict[str, int]:
    """Parse key=value integer fields from a FRAME_TRACE line."""
    fields: dict[str, int] = {}
    for tok in tokens:
        if "=" not in tok:
            continue
        k, v = tok.split("=", 1)
        try:
            fields[k] = int(v)
        except ValueError:
            continue
    return fields


def parse_frame_trace_lines(text: str, kind: str) -> list[dict[str, int | str]]:
    """Extract `FRAME_TRACE <kind> ...` records from a log file."""
    prefix = f"FRAME_TRACE {kind} "
    records: list[dict[str, int | str]] = []
    for raw in text.splitlines():
        idx = raw.find(prefix)
        if idx < 0:
            continue
        rest = raw[idx + len("FRAME_TRACE ") :].strip().split()
        if not rest or rest[0] != kind:
            continue
        rec: dict[str, int | str] = {"kind": kind}
        for k, v in _parse_kv_fields(rest[1:]).items():
            rec[k] = v
        # Keep string dir=in|out for vulkan_sync_buffer if present.
        for tok in rest[1:]:
            if tok.startswith("dir="):
                rec["dir"] = tok.split("=", 1)[1]
        if "ts_wall_us" in rec:
            records.append(rec)
    return records


def load_jsonl(path: Path) -> list[dict]:
    """Load newline-delimited JSON records if path exists."""
    if not path.is_file():
        return []
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def detect_interactive_window(
    evidence_dir: Path,
    override_start_unix: float | None = None,
    override_end_unix: float | None = None,
) -> tuple[float | None, float | None, list[dict]]:
    """Determine interactive window `(start_unix, end_unix)` and per-app windows."""
    app_windows: list[dict] = []
    audit_path = evidence_dir / "app-audit.json"
    settings_path = evidence_dir / "interactive-settings.json"
    if audit_path.is_file():
        data = json.loads(audit_path.read_text(encoding="utf-8"))
        for app in data.get("apps") or ():
            tap = app.get("tap_unix")
            ret = app.get("home_return_unix")
            if tap is not None and ret is not None:
                app_windows.append(
                    {
                        "slug": str(app.get("slug") or app.get("name") or "app"),
                        "start_unix": float(tap) - 0.25,
                        "end_unix": float(ret) + 0.5,
                    }
                )
    elif settings_path.is_file():
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        t0 = data.get("tap_unix") or data.get("started_unix")
        t1 = data.get("finished_unix") or data.get("general_unix")
        if t0 is not None and t1 is not None:
            app_windows.append(
                {
                    "slug": "settings",
                    "start_unix": float(t0) - 0.25,
                    "end_unix": float(t1) + 0.5,
                }
            )

    start = override_start_unix
    end = override_end_unix
    if start is None and app_windows:
        start = min(w["start_unix"] for w in app_windows)
    if end is None and app_windows:
        end = max(w["end_unix"] for w in app_windows)
    return start, end, app_windows


def percentile(values: list[float], q: float) -> float:
    """Compute linear-interpolated percentile q in [0, 100]."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    pos = (q / 100.0) * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(ordered[lo])
    frac = pos - lo
    return float(ordered[lo] * (1.0 - frac) + ordered[hi] * frac)


def summarize_us(values_us: list[int | float], frame_count: int = 0) -> dict[str, float | int]:
    """Summarize a list of microsecond durations into count/sum/mean/median/p90/max ms."""
    if not values_us:
        return {
            "count": 0,
            "sum_ms": 0.0,
            "mean_ms": 0.0,
            "median_ms": 0.0,
            "p90_ms": 0.0,
            "max_ms": 0.0,
            "ms_per_frame": 0.0,
        }
    ms_vals = [float(v) / 1000.0 for v in values_us]
    sum_ms = sum(ms_vals)
    return {
        "count": len(ms_vals),
        "sum_ms": round(sum_ms, 3),
        "mean_ms": round(statistics.fmean(ms_vals), 3),
        "median_ms": round(statistics.median(ms_vals), 3),
        "p90_ms": round(percentile(ms_vals, 90.0), 3),
        "max_ms": round(max(ms_vals), 3),
        "ms_per_frame": round(sum_ms / frame_count, 3) if frame_count > 0 else 0.0,
    }


def compute_intervals_ms(
    records: list[dict],
    ts_key: str = "ts_wall_us",
    burst_gap_ms: float = 1000.0,
) -> dict[str, float | int]:
    """Compute inter-frame intervals (all positive gaps and active-burst gaps < burst_gap_ms)."""
    ordered = sorted((int(r[ts_key]) for r in records if ts_key in r))
    if len(ordered) < 2:
        return {
            "frame_count": len(ordered),
            "interval_count": 0,
            "span_s": 0.0,
            "avg_fps": 0.0,
            "median_dt_ms": 0.0,
            "p90_dt_ms": 0.0,
            "max_dt_ms": 0.0,
            "implied_median_fps": 0.0,
            "active_interval_count": 0,
            "active_median_dt_ms": 0.0,
            "active_p90_dt_ms": 0.0,
            "active_max_dt_ms": 0.0,
            "active_implied_fps": 0.0,
        }
    deltas = [(ordered[i] - ordered[i - 1]) / 1000.0 for i in range(1, len(ordered)) if ordered[i] > ordered[i - 1]]
    active = [d for d in deltas if d < burst_gap_ms]
    span_s = (ordered[-1] - ordered[0]) / 1_000_000.0
    med = statistics.median(deltas) if deltas else 0.0
    act_med = statistics.median(active) if active else 0.0
    return {
        "frame_count": len(ordered),
        "interval_count": len(deltas),
        "span_s": round(span_s, 3),
        "avg_fps": round(len(deltas) / span_s, 2) if span_s > 0 else 0.0,
        "median_dt_ms": round(med, 3),
        "p90_dt_ms": round(percentile(deltas, 90.0), 3) if deltas else 0.0,
        "max_dt_ms": round(max(deltas), 3) if deltas else 0.0,
        "implied_median_fps": round(1000.0 / med, 2) if med > 0 else 0.0,
        "active_interval_count": len(active),
        "active_median_dt_ms": round(act_med, 3),
        "active_p90_dt_ms": round(percentile(active, 90.0), 3) if active else 0.0,
        "active_max_dt_ms": round(max(active), 3) if active else 0.0,
        "active_implied_fps": round(1000.0 / act_med, 2) if act_med > 0 else 0.0,
    }


def _in_window(records: list[dict], start_us: int | None, end_us: int | None) -> list[dict]:
    out: list[dict] = []
    for r in records:
        ts = int(r.get("ts_wall_us") or 0)
        if start_us is not None and ts < start_us:
            continue
        if end_us is not None and ts > end_us:
            continue
        out.append(r)
    return out


def analyze_window(
    name: str,
    metal_sim: list[dict],
    vulkan_host: list[dict],
    vulkan_get_bytes: list[dict],
    vulkan_replace_region: list[dict],
    vulkan_sync_buffer: list[dict],
    sfb_listener: list[dict],
    relay_trace: list[dict],
    manifest_rows: list[dict],
) -> dict:
    """Compute disjoint frame-time attribution metrics for a single time window."""
    sfb_cadence = compute_intervals_ms(sfb_listener, "ts_wall_us")
    relay_key = "ts_mono_us" if relay_trace and "ts_mono_us" in relay_trace[0] else "ts_wall_us"
    relay_cadence = compute_intervals_ms(relay_trace, relay_key)

    frame_count = sfb_cadence["frame_count"] or relay_cadence["frame_count"]
    reference_dt_ms = (
        sfb_cadence["median_dt_ms"]
        if sfb_cadence["median_dt_ms"] > 0
        else relay_cadence["median_dt_ms"]
    )
    active_reference_dt_ms = (
        sfb_cadence["active_median_dt_ms"]
        if sfb_cadence["active_median_dt_ms"] > 0
        else relay_cadence["active_median_dt_ms"]
    )

    # Disjoint Metal server + Vulkan submit stages.
    buf_hash_vals = [int(r.get("buf_hash_us", 0)) for r in metal_sim]
    buf_rpc_in_vals = [max(0, int(r.get("buf_in_us", 0)) - int(r.get("buf_hash_us", 0))) for r in metal_sim]
    tex_in_vals = [int(r.get("tex_in_us", 0)) for r in metal_sim]
    pack_vals = [int(r.get("pack_us", 0)) for r in metal_sim]
    ms_rpc_vals = [int(r.get("rpc_us", 0)) for r in metal_sim]
    ms_readback_vals = [int(r.get("readback_us", 0)) for r in metal_sim]
    iosurface_copy_vals = [int(r.get("iosurface_copy_us", 0)) for r in metal_sim]
    buf_out_vals = [int(r.get("buf_out_us", 0)) for r in metal_sim]
    status_vals = [int(r.get("status_us", 0)) for r in metal_sim]
    ms_total_vals = [int(r.get("total_us", 0)) for r in metal_sim]

    vh_lock_vals = [int(r.get("lock_wait_us", 0)) for r in vulkan_host]
    vh_sync_in_vals = [int(r.get("sync_in_us", 0)) for r in vulkan_host]
    vh_encode_vals = [int(r.get("encode_us", 0)) for r in vulkan_host]
    vh_wait_vals = [int(r.get("wait_us", 0)) for r in vulkan_host]
    vh_sync_out_vals = [int(r.get("sync_out_us", 0)) for r in vulkan_host]
    vh_total_vals = [int(r.get("total_us", 0)) for r in vulkan_host]

    gb_vals = [int(r.get("total_us", r.get("get_bytes_us", 0))) for r in vulkan_get_bytes]
    rr_vals = [int(r.get("total_us", r.get("replace_us", 0))) for r in vulkan_replace_region]
    sb_in_vals = [int(r.get("total_us", r.get("sync_us", 0))) for r in vulkan_sync_buffer if r.get("dir") == "in"]
    sb_out_vals = [int(r.get("total_us", r.get("sync_us", 0))) for r in vulkan_sync_buffer if r.get("dir") == "out"]

    sfb_lookup_vals = [int(r.get("lookup_us", 0)) for r in sfb_listener]
    sfb_export_vals = [int(r.get("export_us", 0)) for r in sfb_listener]
    has_sfb_export_split = any("export_send_us" in r for r in sfb_listener)
    sfb_export_copy_vals = [int(r.get("export_copy_us", 0)) for r in sfb_listener]
    sfb_export_send_vals = [int(r.get("export_send_us", 0)) for r in sfb_listener]
    sfb_export_sha_vals = [int(r.get("export_sha256_us", 0)) for r in sfb_listener]
    sfb_export_other_vals = [
        max(
            0,
            int(r.get("export_us", 0))
            - (int(r.get("export_copy_us", 0)) + int(r.get("export_send_us", 0)) + int(r.get("export_sha256_us", 0))),
        )
        for r in sfb_listener
    ]
    sfb_reply_vals = [int(r.get("reply_destroy_us", 0)) for r in sfb_listener]
    sfb_cb_vals = [int(r.get("cb_us", 0)) for r in sfb_listener]
    sfb_total_vals = [int(r.get("total_us", 0)) for r in sfb_listener]

    relay_feed_vals = [int(r.get("feed_us", 0)) for r in relay_trace]
    relay_fwd_vals = [int(r.get("prev_forward_us", 0)) for r in relay_trace]

    cap_decode_vals: list[int] = []
    cap_png_vals: list[int] = []
    cap_total_vals: list[int] = []
    for m in manifest_rows:
        ft = m.get("frame_trace")
        if isinstance(ft, dict):
            cap_decode_vals.append(int(ft.get("decode_us", 0)))
            cap_png_vals.append(int(ft.get("write_png_us", 0)))
            cap_total_vals.append(int(ft.get("total_us", 0)))

    # RPC socket IPC deltas (disjoint portion outside vulkan_host processing).
    submit_rpc_ipc_sum_us = max(0, sum(ms_rpc_vals) - sum(vh_total_vals))
    readback_ipc_sum_us = max(0, sum(ms_readback_vals) - sum(gb_vals))
    # Unaccounted metal_sim time outside measured sub-sections.
    ms_sub_sum_us = (
        sum(buf_hash_vals)
        + sum(buf_rpc_in_vals)
        + sum(tex_in_vals)
        + sum(pack_vals)
        + sum(ms_rpc_vals)
        + sum(ms_readback_vals)
        + sum(iosurface_copy_vals)
        + sum(buf_out_vals)
        + sum(status_vals)
    )
    ms_other_sum_us = max(0, sum(ms_total_vals) - ms_sub_sum_us)

    def _row(stage: str, component: str, summary: dict, on_critical_path: bool = True) -> dict:
        mpf = float(summary["ms_per_frame"])
        return {
            "stage": stage,
            "component": component,
            "on_critical_path": on_critical_path,
            **summary,
            "pct_of_median_dt": round((mpf / reference_dt_ms) * 100.0, 2) if (reference_dt_ms > 0 and on_critical_path) else 0.0,
            "pct_of_active_dt": round((mpf / active_reference_dt_ms) * 100.0, 2) if (active_reference_dt_ms > 0 and on_critical_path) else 0.0,
        }

    def _agg_row(stage: str, component: str, sum_us: int, cnt: int) -> dict:
        sum_ms = sum_us / 1000.0
        mpf = (sum_ms / frame_count) if frame_count > 0 else 0.0
        return {
            "stage": stage,
            "component": component,
            "on_critical_path": True,
            "count": cnt,
            "sum_ms": round(sum_ms, 3),
            "mean_ms": round(sum_ms / cnt, 3) if cnt > 0 else 0.0,
            "median_ms": 0.0,
            "p90_ms": 0.0,
            "max_ms": 0.0,
            "ms_per_frame": round(mpf, 3),
            "pct_of_median_dt": round((mpf / reference_dt_ms) * 100.0, 2) if reference_dt_ms > 0 else 0.0,
            "pct_of_active_dt": round((mpf / active_reference_dt_ms) * 100.0, 2) if active_reference_dt_ms > 0 else 0.0,
        }

    breakdown = [
        _row("metal_sim", "buffer_dirty_hashing_128", summarize_us(buf_hash_vals, frame_count)),
        _row("metal_sim", "buffer_sync_in_rpc", summarize_us(buf_rpc_in_vals, frame_count)),
        _row("metal_sim", "iosurface_texture_sync_in", summarize_us(tex_in_vals, frame_count)),
        _row("metal_sim", "segment_pack", summarize_us(pack_vals, frame_count)),
        _row("vulkan_host", "mutex_lock_wait", summarize_us(vh_lock_vals, frame_count)),
        _row("vulkan_host", "sync_from_guest_shmem", summarize_us(vh_sync_in_vals, frame_count)),
        _row("vulkan_host", "encode_and_commit", summarize_us(vh_encode_vals, frame_count)),
        _row("vulkan_host", "wait_until_completed", summarize_us(vh_wait_vals, frame_count)),
        _row("vulkan_host", "sync_to_guest_shmem", summarize_us(vh_sync_out_vals, frame_count)),
        _agg_row("metal_ipc", "submit_rpc_roundtrip_overhead", submit_rpc_ipc_sum_us, len(ms_rpc_vals)),
        _row("vulkan_host", "get_bytes_gpu_readback", summarize_us(gb_vals, frame_count)),
        _agg_row("metal_ipc", "get_bytes_rpc_roundtrip_overhead", readback_ipc_sum_us, len(ms_readback_vals)),
        _row("metal_sim", "iosurface_lock_memcpy_writeback", summarize_us(iosurface_copy_vals, frame_count)),
        _row("metal_sim", "buffer_sync_out_and_memcpy", summarize_us(buf_out_vals, frame_count)),
        _row("metal_sim", "xpc_status_100_101_reply", summarize_us(status_vals, frame_count)),
        _agg_row("metal_sim", "other_submit_bookkeeping", ms_other_sum_us, len(ms_total_vals)),
        _row("sfb_listener", "iosurface_lookup_from_port", summarize_us(sfb_lookup_vals, frame_count)),
        *(
            [
                _row("sfb_listener", "export_rect_copy", summarize_us(sfb_export_copy_vals, frame_count)),
                _row("sfb_listener", "export_unix_sock_write", summarize_us(sfb_export_send_vals, frame_count)),
                _row("sfb_listener", "export_sha256_and_log", summarize_us(sfb_export_sha_vals, frame_count)),
                _row("sfb_listener", "export_other", summarize_us(sfb_export_other_vals, frame_count)),
            ]
            if has_sfb_export_split
            else [
                _row("sfb_listener", "export_lock_sha256_sock_write", summarize_us(sfb_export_vals, frame_count)),
            ]
        ),
        _row("sfb_listener", "mach_reply_and_fence_destroy", summarize_us(sfb_reply_vals, frame_count)),
        _row("sfb_listener", "sfb_present_callback_send", summarize_us(sfb_cb_vals, frame_count)),
        _row("capture_relay", "stream_relay_feed", summarize_us(relay_feed_vals, frame_count)),
        _row("capture_relay", "stream_relay_forward_to_qt", summarize_us(relay_fwd_vals, frame_count)),
        _row("capture_async", "png_decode_and_encode_worker", summarize_us(cap_total_vals, frame_count), on_critical_path=False),
    ]

    host_critical_ms_per_frame = round(
        sum(row["ms_per_frame"] for row in breakdown if row["on_critical_path"]), 3
    )
    unattributed_active_ms = round(max(0.0, active_reference_dt_ms - host_critical_ms_per_frame), 3) if active_reference_dt_ms > 0 else 0.0
    unattributed_median_ms = round(max(0.0, reference_dt_ms - host_critical_ms_per_frame), 3) if reference_dt_ms > 0 else 0.0

    # Per-PID Metal summary (note guest client PID).
    by_pid_raw: dict[int, list[dict]] = defaultdict(list)
    for r in metal_sim:
        by_pid_raw[int(r.get("client_pid", -1))].append(r)
    by_pid = []
    for pid, rows in sorted(by_pid_raw.items(), key=lambda kv: -len(kv[1])):
        tot = summarize_us([int(x.get("total_us", 0)) for x in rows], frame_count)
        hsh = summarize_us([int(x.get("buf_hash_us", 0)) for x in rows], frame_count)
        rpc = summarize_us([int(x.get("rpc_us", 0)) for x in rows], frame_count)
        rb = summarize_us([int(x.get("readback_us", 0)) for x in rows], frame_count)
        by_pid.append(
            {
                "client_pid": pid,
                "submits": len(rows),
                "total_sum_ms": tot["sum_ms"],
                "hash_sum_ms": hsh["sum_ms"],
                "rpc_sum_ms": rpc["sum_ms"],
                "readback_sum_ms": rb["sum_ms"],
                "bytes_in_mib": round(sum(int(x.get("bytes_in", 0)) for x in rows) / (1024 * 1024), 2),
                "bytes_out_mib": round(sum(int(x.get("bytes_out", 0)) for x in rows) / (1024 * 1024), 2),
            }
        )

    totals = {
        "metal_sim_submit": summarize_us(ms_total_vals, frame_count),
        "vulkan_host_submit": summarize_us(vh_total_vals, frame_count),
        "vulkan_get_bytes": summarize_us(gb_vals, frame_count),
        "vulkan_replace_region": summarize_us(rr_vals, frame_count),
        "vulkan_sync_buffer_in": summarize_us(sb_in_vals, frame_count),
        "vulkan_sync_buffer_out": summarize_us(sb_out_vals, frame_count),
        "sfb_listener": summarize_us(sfb_total_vals, frame_count),
        "capture_decode": summarize_us(cap_decode_vals, frame_count),
        "capture_write_png": summarize_us(cap_png_vals, frame_count),
    }

    return {
        "window": name,
        "frame_count": frame_count,
        "submits_count": len(metal_sim),
        "submits_per_frame": round(len(metal_sim) / frame_count, 2) if frame_count > 0 else 0.0,
        "draws_total": sum(int(r.get("draws", 0)) for r in vulkan_host),
        "blits_total": sum(int(r.get("blits", 0)) for r in vulkan_host),
        "dispatches_total": sum(int(r.get("dispatches", 0)) for r in vulkan_host),
        "sfb_cadence": sfb_cadence,
        "relay_cadence": relay_cadence,
        "host_critical_ms_per_frame": host_critical_ms_per_frame,
        "unattributed_active_ms_per_frame": unattributed_active_ms,
        "unattributed_median_ms_per_frame": unattributed_median_ms,
        "totals": totals,
        "disjoint_breakdown": breakdown,
        "metal_by_client_pid": by_pid,
    }


def _render_markdown(report: dict) -> str:
    inter = report["interactive"]
    full = report["full_run"]
    sfb = inter["sfb_cadence"]
    rel = inter["relay_cadence"]
    lines = [
        f"# Step 6g Frame-Time Attribution ({Path(report['evidence_dir']).name})",
        "",
        "Measure-only `XSIM_FRAME_TRACE=1` attribution across `metal-sim-server`, `metal-vulkan-host`, `sfb-listener`, and `capture_display_frames.py` (Qt display socket relay).",
        "",
        "## Interactive Window Summary",
        "",
        f"- **Interactive span:** `{report['interactive_window_seconds']}` s (`t={report['interactive_start_unix']}` .. `{report['interactive_end_unix']}`)",
        f"- **Presented frames (`sfb-listener`):** `{inter['frame_count']}` (`avg={sfb['avg_fps']} fps`, `median dt={sfb['median_dt_ms']} ms` / `{sfb['implied_median_fps']} fps`, `p90 dt={sfb['p90_dt_ms']} ms`, `max dt={sfb['max_dt_ms']} ms`)",
        f"- **Active-burst intervals (`< 1000 ms` gaps, `n={sfb['active_interval_count']}`):** `median dt={sfb['active_median_dt_ms']} ms` (`{sfb['active_implied_fps']} fps`), `p90={sfb['active_p90_dt_ms']} ms`",
        f"- **Capture socket relay (`relay-trace.jsonl`):** `{rel['frame_count']}` frames (`median dt={rel['median_dt_ms']} ms`, `active median={rel['active_median_dt_ms']} ms`)",
        f"- **Metal submits:** `{inter['submits_count']}` (`{inter['submits_per_frame']} submits/frame`, `draws={inter['draws_total']}`, `blits={inter['blits_total']}`, `dispatches={inter['dispatches_total']}`)",
        f"- **Measured host critical-path work:** `{inter['host_critical_ms_per_frame']} ms/frame` (leaves `{inter['unattributed_active_ms_per_frame']} ms/frame` vs active median `dt`, `{inter['unattributed_median_ms_per_frame']} ms/frame` vs full median `dt` in guest UIKit/QuartzCore + darlingserver Mach/XPC + cadence waits)",
        "",
        "## Disjoint Per-Stage Breakdown (Interactive Window)",
        "",
        "| Stage | Component | Count | Sum (ms) | Mean (ms) | Median (ms) | p90 (ms) | ms / Frame | % Median dt | % Active dt |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    ranked = sorted(inter["disjoint_breakdown"], key=lambda r: -r["ms_per_frame"])
    for row in ranked:
        tag = row["stage"] if row["on_critical_path"] else f"{row['stage']} (async)"
        lines.append(
            f"| `{tag}` | `{row['component']}` | {row['count']} | {row['sum_ms']:.3f} | "
            f"{row['mean_ms']:.3f} | {row['median_ms']:.3f} | {row['p90_ms']:.3f} | "
            f"{row['ms_per_frame']:.3f} | {row['pct_of_median_dt']:.1f}% | {row['pct_of_active_dt']:.1f}% |"
        )
    lines.append(
        f"| `guest_and_ipc` | `unattributed_guest_xpc_vsync_wait` | - | - | - | - | - | "
        f"{inter['unattributed_active_ms_per_frame']:.3f} | "
        f"{(inter['unattributed_median_ms_per_frame'] / sfb['median_dt_ms'] * 100.0) if sfb['median_dt_ms'] > 0 else 0.0:.1f}% | "
        f"{(inter['unattributed_active_ms_per_frame'] / sfb['active_median_dt_ms'] * 100.0) if sfb['active_median_dt_ms'] > 0 else 0.0:.1f}% |"
    )

    lines.extend(["", "## End-to-End Stage Totals (Interactive vs Full Run)", ""])
    lines.extend(
        [
            "| Aggregate Timer | Inter. Count | Inter. Sum (ms) | Inter. Median (ms) | Inter. p90 (ms) | Inter. ms/Frame | Full Count | Full Sum (ms) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for key in (
        "metal_sim_submit",
        "vulkan_host_submit",
        "vulkan_get_bytes",
        "vulkan_replace_region",
        "vulkan_sync_buffer_in",
        "vulkan_sync_buffer_out",
        "sfb_listener",
        "capture_decode",
        "capture_write_png",
    ):
        iv = inter["totals"][key]
        fv = full["totals"][key]
        lines.append(
            f"| `{key}` | {iv['count']} | {iv['sum_ms']:.3f} | {iv['median_ms']:.3f} | "
            f"{iv['p90_ms']:.3f} | {iv['ms_per_frame']:.3f} | {fv['count']} | {fv['sum_ms']:.3f} |"
        )

    if inter["metal_by_client_pid"]:
        lines.extend(["", "## Metal Submits by Client PID (Interactive)", ""])
        lines.extend(
            [
                "| Client PID | Submits | Total (ms) | Dirty Hash (ms) | Vulkan RPC (ms) | Readback RPC (ms) | In (MiB) | Out (MiB) |",
                "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for p in inter["metal_by_client_pid"]:
            lines.append(
                f"| `{p['client_pid']}` | {p['submits']} | {p['total_sum_ms']:.3f} | "
                f"{p['hash_sum_ms']:.3f} | {p['rpc_sum_ms']:.3f} | {p['readback_sum_ms']:.3f} | "
                f"{p['bytes_in_mib']:.2f} | {p['bytes_out_mib']:.2f} |"
            )

    if report.get("per_app"):
        lines.extend(["", "## Per-App Interactive Windows", ""])
        lines.extend(
            [
                "| App | Frames | Submits | Median dt (ms) | Active dt (ms) | Host Critical (ms/frame) | Top Host Bottleneck |",
                "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for aw in report["per_app"]:
            crit_rows = [r for r in aw["disjoint_breakdown"] if r.get("on_critical_path", True)]
            top = max(crit_rows, key=lambda r: r["ms_per_frame"]) if crit_rows else None
            top_str = f"`{top['component']}` ({top['ms_per_frame']:.2f} ms/f)" if top else "-"
            lines.append(
                f"| `{aw['window']}` | {aw['frame_count']} | {aw['submits_count']} | "
                f"{aw['sfb_cadence']['median_dt_ms']:.2f} | {aw['sfb_cadence']['active_median_dt_ms']:.2f} | "
                f"{aw['host_critical_ms_per_frame']:.2f} | {top_str} |"
            )

    return "\n".join(lines) + "\n"


def analyze_evidence_dir(
    evidence_dir: Path,
    interactive_start: float | None = None,
    interactive_end: float | None = None,
) -> dict:
    """Analyze a Step 6g evidence directory and write frame-attribution.{json,md}."""
    evidence_dir = Path(evidence_dir)
    ms_text = (evidence_dir / "metal-sim-server.log").read_text(encoding="utf-8", errors="replace") if (evidence_dir / "metal-sim-server.log").is_file() else ""
    vh_text = (evidence_dir / "metal-vulkan-host.log").read_text(encoding="utf-8", errors="replace") if (evidence_dir / "metal-vulkan-host.log").is_file() else ""
    sfb_text = (evidence_dir / "sfb-listener.log").read_text(encoding="utf-8", errors="replace") if (evidence_dir / "sfb-listener.log").is_file() else ""

    metal_sim = parse_frame_trace_lines(ms_text, "metal_sim")
    vulkan_host = parse_frame_trace_lines(vh_text, "vulkan_host")
    vulkan_get_bytes = parse_frame_trace_lines(vh_text, "vulkan_get_bytes")
    vulkan_replace_region = parse_frame_trace_lines(vh_text, "vulkan_replace_region")
    vulkan_sync_buffer = parse_frame_trace_lines(vh_text, "vulkan_sync_buffer")
    sfb_listener = parse_frame_trace_lines(sfb_text, "sfb_listener")

    relay_trace = load_jsonl(evidence_dir / "frames/relay-trace.jsonl")
    manifest_rows = load_jsonl(evidence_dir / "frames/manifest.jsonl")
    for row in manifest_rows:
        if "ts_wall_us" not in row and row.get("received_unix") is not None:
            row["ts_wall_us"] = int(float(row["received_unix"]) * 1_000_000)

    start_unix, end_unix, app_windows = detect_interactive_window(
        evidence_dir, interactive_start, interactive_end
    )
    if start_unix is None and sfb_listener:
        all_ts = [int(r["ts_wall_us"]) for r in sfb_listener]
        start_unix = min(all_ts) / 1_000_000.0
        end_unix = max(all_ts) / 1_000_000.0

    start_us = int(start_unix * 1_000_000) if start_unix is not None else None
    end_us = int(end_unix * 1_000_000) if end_unix is not None else None

    full_summary = analyze_window(
        "full_run",
        metal_sim,
        vulkan_host,
        vulkan_get_bytes,
        vulkan_replace_region,
        vulkan_sync_buffer,
        sfb_listener,
        relay_trace,
        manifest_rows,
    )
    interactive_summary = analyze_window(
        "interactive",
        _in_window(metal_sim, start_us, end_us),
        _in_window(vulkan_host, start_us, end_us),
        _in_window(vulkan_get_bytes, start_us, end_us),
        _in_window(vulkan_replace_region, start_us, end_us),
        _in_window(vulkan_sync_buffer, start_us, end_us),
        _in_window(sfb_listener, start_us, end_us),
        _in_window(relay_trace, start_us, end_us),
        _in_window(manifest_rows, start_us, end_us),
    )
    boot_summary = (
        analyze_window(
            "boot",
            _in_window(metal_sim, None, start_us),
            _in_window(vulkan_host, None, start_us),
            _in_window(vulkan_get_bytes, None, start_us),
            _in_window(vulkan_replace_region, None, start_us),
            _in_window(vulkan_sync_buffer, None, start_us),
            _in_window(sfb_listener, None, start_us),
            _in_window(relay_trace, None, start_us),
            _in_window(manifest_rows, None, start_us),
        )
        if start_us is not None
        else None
    )

    per_app = []
    for aw in app_windows:
        a0 = int(aw["start_unix"] * 1_000_000)
        a1 = int(aw["end_unix"] * 1_000_000)
        per_app.append(
            analyze_window(
                aw["slug"],
                _in_window(metal_sim, a0, a1),
                _in_window(vulkan_host, a0, a1),
                _in_window(vulkan_get_bytes, a0, a1),
                _in_window(vulkan_replace_region, a0, a1),
                _in_window(vulkan_sync_buffer, a0, a1),
                _in_window(sfb_listener, a0, a1),
                _in_window(relay_trace, a0, a1),
                _in_window(manifest_rows, a0, a1),
            )
        )

    report = {
        "evidence_dir": str(evidence_dir),
        "interactive_start_unix": round(start_unix, 3) if start_unix is not None else None,
        "interactive_end_unix": round(end_unix, 3) if end_unix is not None else None,
        "interactive_window_seconds": round(end_unix - start_unix, 3)
        if (start_unix is not None and end_unix is not None)
        else 0.0,
        "interactive": interactive_summary,
        "boot": boot_summary,
        "full_run": full_summary,
        "per_app": per_app,
    }
    (evidence_dir / "frame-attribution.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (evidence_dir / "frame-attribution.md").write_text(
        _render_markdown(report), encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path, help="Evidence directory containing logs and frames/")
    parser.add_argument("--interactive-start", type=float, default=None)
    parser.add_argument("--interactive-end", type=float, default=None)
    args = parser.parse_args()
    report = analyze_evidence_dir(
        args.evidence_dir,
        interactive_start=args.interactive_start,
        interactive_end=args.interactive_end,
    )
    print(
        json.dumps(
            {
                "interactive_frames": report["interactive"]["frame_count"],
                "interactive_submits": report["interactive"]["submits_count"],
                "sfb_median_dt_ms": report["interactive"]["sfb_cadence"]["median_dt_ms"],
                "sfb_active_median_dt_ms": report["interactive"]["sfb_cadence"]["active_median_dt_ms"],
                "host_critical_ms_per_frame": report["interactive"]["host_critical_ms_per_frame"],
                "md": str(args.evidence_dir / "frame-attribution.md"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
