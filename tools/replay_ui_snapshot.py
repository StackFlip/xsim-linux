#!/usr/bin/env python3
"""Turnkey original UI replay whose only variable is one frozen kernel snapshot.

Given a frozen provider directory (snapshot.json, read-only payloads), with
--execute this tool, inside the bootstrap owner's container only:

1. verifies the snapshot and reuses the owned prefix when providers match;
2. when providers changed, installs their production files into xsim-bootstrap
   using the proven stop, copy, start and read-only mount sequence;
3. creates a new overlay and prefix only for changed providers, verifies
   every installed hash in the container and runs the unchanged Apple truncate
   smoke;
4. stages the fixed six-job original UI configuration with
   tools/prepare_simulator_bootstrap.py and checks it is the v24b job set;
5. runs tools/run_simulator_bootstrap.py --execute for a bounded observation
   with tools/capture_ui_spawn_requests.py beside it;
6. parses launchd_sim's flat log for every spawn result, summarizes the
   original xpcproxy children (states and Linux maps), and writes
   verification.json.

Without --execute it only validates inputs and prints the plan. Nothing here
claims a Simulator boot, a SpringBoard frame, a rendered app or a GUI.
"""

import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.prepare_bootstrap_provider import host_launchd_payload  # noqa: E402
from tools.capture_ui_spawn_requests import capture_quality, paired_return  # noqa: E402
from tools.prepare_native_overlay import prepare as prepare_overlay  # noqa: E402
from tools.prepare_simulator_bootstrap import prepare as prepare_stage  # noqa: E402
from tools.run_simulator_bootstrap import INSTALLED, PROCESS_SCRIPT, Recorder, sha256, verify_snapshot  # noqa: E402

CACHE = Path("/mnt/DATA/xsim-linux-cache")
CONTAINER = "xsim-bootstrap"
RUNTIME_SUFFIX = "root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"
RUNTIME_ROOT = CACHE / "runtime26-mount" / RUNTIME_SUFFIX
CONTAINER_RUNTIME_ROOT = Path("/ios-mount-root") / RUNTIME_SUFFIX
APFS_FUSE = str(CACHE / "apfs-fuse/build/apfs-fuse")
HOST_SNAPSHOT = CACHE / "bootstrap-managed-context-v31-v1"
DISPLAY_PROVENANCE = CACHE / "display-provenance-host-v4"
APPLE_PLATFORM = "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library"
FRAMEBUFFER = APPLE_PLATFORM + "/PrivateFrameworks/SimFramebuffer.framework/SimFramebuffer"
HID_MANAGER = APPLE_PLATFORM + "/Frameworks/SimulatorHID.framework"
DEVICE_PROFILE = CACHE / "apple-system26/Library/Developer/CoreSimulator/Profiles/DeviceTypes/iPhone 17e.simdevicetype/Contents/Resources/profile.plist"
DEVICE_NAME = "iPhone 17e"
DEVICE_UDID = "6d9e9396-3ecf-4ed2-8ff6-dbd0cc34934b"
TRACE_LIBRARY = ROOT / ".cache/native-bootstrap/XsimBootstrapSpawn.dylib"
DARWIN_TRACE_LIBRARY = "/Volumes/SystemRoot/workspace/.cache/native-bootstrap/XsimBootstrapSpawn.dylib"
JOBS = ("com.apple.runningboardd", "com.apple.backboardd", "com.apple.SpringBoard", "com.apple.notifyd",
        "com.apple.cfprefsd.xpc.daemon", "com.apple.cfprefsd.xpc.daemon.system")
PROGRAMS = {"com.apple.runningboardd": "usr/libexec/runningboardd", "com.apple.backboardd": "usr/libexec/backboardd",
            "com.apple.SpringBoard": "System/Library/CoreServices/SpringBoard.app/SpringBoard",
            "com.apple.notifyd": "usr/sbin/notifyd", "com.apple.cfprefsd.xpc.daemon": "usr/sbin/cfprefsd",
            "com.apple.cfprefsd.xpc.daemon.system": "usr/sbin/cfprefsd"}
OBSERVE_SECONDS = 180
BASELINE_CONFIGURATION = CACHE / "device26-bootstrap-ui-v24b/ui/configuration"
OWNED_STATE = CACHE / "bootstrap-ui-replay-owned-state.json"
BASELINE_SNAPSHOT = CACHE / "native-memory-entry-errors-provider-v24b-provisional"
HOST_LAUNCHD_TARGET = "/usr/libexec/darling/sbin/launchd"
SIM_PAYLOADS = ("libxsim_kernel_sim.dylib", "libsystem_sim_kernel.dylib")
HASH_SCRIPT = ("import hashlib,json,pathlib,sys;print(json.dumps({p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()"
               " for p in json.loads(sys.argv[1])}))")


def version_token(name):
    match = re.search(r"(?:^|-)(v\d+[a-z]?)(?:-|$)", name)
    if not match:
        raise ValueError("snapshot directory name carries no version token (vNN[a]): " + name)
    return match.group(1)


def derive_names(snapshot_name, exists=Path.exists, cache=CACHE):
    """Next unused bootstrap-ui-replay-<version>[-rN] prefix, overlay, device and evidence names."""
    token = version_token(snapshot_name)
    for run in range(1, 100):
        base = "bootstrap-ui-replay-" + token + ("" if run == 1 else "-r%d" % run)
        names = dict(token=token, run=run, base=base, prefix=str(cache / (base + "-prefix")),
                     overlay=str(cache / (base + "-overlay")), device=str(cache / ("device26-" + base)),
                     smoke=str(cache / (base + "-truncate")), evidence_name=base)
        if not any(exists(Path(names[key])) for key in ("prefix", "overlay", "device", "smoke")):
            return names
    raise ValueError("no free replay name for " + token)


def provider_hashes(manifest):
    return {name: manifest["files"].get(name) for name in (*INSTALLED, *SIM_PAYLOADS, "host-launchd")}


def reusable_names(manifest, state_path=OWNED_STATE):
    """Only reuse the current owner set, never a prefix preserved from older installs."""
    if state_path.exists():
        state = json.loads(state_path.read_text())
    elif BASELINE_SNAPSHOT.exists():
        state = {"providers": provider_hashes(verify_snapshot(BASELINE_SNAPSHOT)), "names": {
            "token": "v24b", "run": 1, "base": "bootstrap-ui-replay-v24b",
            "prefix": str(CACHE / "bootstrap-watchports-v24b-prefix"),
            "overlay": str(CACHE / "bootstrap-watchports-v24b-overlay"),
            "device": str(CACHE / "device26-bootstrap-ui-v24b"),
            "smoke": str(CACHE / "bootstrap-watchports-v24b-truncate"),
            "evidence_name": "bootstrap-ui-replay-v24b"}}
    else:
        return None
    names = state["names"]
    for key in ("prefix", "overlay", "device", "smoke"):
        path = Path(names[key])
        if path.parent != CACHE or not path.name.startswith(("bootstrap-", "device26-bootstrap-")):
            raise ValueError("owned replay state escapes the bootstrap domain")
    if state["providers"] != provider_hashes(manifest):
        return None
    if not all(Path(names[key]).exists() for key in ("prefix", "overlay", "device")):
        raise ValueError("current provider set is missing its owned prefix, overlay or device")
    return names


def required_payloads(manifest):
    missing = [name for name in (*INSTALLED, *SIM_PAYLOADS) if name not in manifest["files"]]
    if missing:
        raise ValueError("snapshot lacks production payloads: " + ", ".join(missing))


def expected_installed_hashes(manifest, overlay, has_host_launchd):
    expected = {target: manifest["files"][name] for name, target in INSTALLED.items()}
    if has_host_launchd:
        expected[HOST_LAUNCHD_TARGET] = manifest["files"]["host-launchd"]
    expected[str(overlay) + "/usr/lib/system/libxsim_kernel.dylib"] = manifest["files"]["libxsim_kernel_sim.dylib"]
    expected[str(overlay) + "/usr/lib/system/libsystem_sim_kernel.dylib"] = manifest["files"]["libsystem_sim_kernel.dylib"]
    return expected


def install_commands(snapshot, has_host_launchd):
    """The proven v24b installation sequence (bootstrap-watchports-v24b-install)."""
    snapshot = Path(snapshot)
    commands = [("stop-container", ["docker", "stop", "--timeout", "10", CONTAINER])]
    targets = dict(INSTALLED)
    if has_host_launchd:
        targets["host-launchd"] = HOST_LAUNCHD_TARGET
    for name, target in targets.items():
        commands.append(("install-" + name, ["docker", "cp", str(snapshot / name), CONTAINER + ":" + target]))
    commands += [("start-container", ["docker", "start", CONTAINER]),
                 ("executable-modes", ["docker", "exec", "--user", "root", CONTAINER, "chmod", "555", "/usr/bin/darlingserver",
                                       INSTALLED["mldr"], HOST_LAUNCHD_TARGET]),
                 ("mount-readonly-runtime", ["docker", "exec", "--user", "root", "-d", CONTAINER, APFS_FUSE, "-o", "ro,allow_other",
                                             "/runtime-image.dmg", "/ios-mount-root"])]
    return commands


def container(*arguments, prefix=None):
    command = ["docker", "exec", "--user", "root"]
    if prefix:
        command += ["--env", "DPREFIX=" + str(prefix)]
    return command + [CONTAINER, *arguments]


LOG_LINE = re.compile(r"^(?P<time>\S+ \S+) (?:\((?P<scope>[^)]*)\) )?<(?P<level>\w+)>: (?P<message>.*)$")
EVENTS = [
    ("xpcproxy_spawned", re.compile(r"xpcproxy_sim spawned with pid (?P<pid>\d+)")),
    ("trampoline_spawn_failed", re.compile(r"trampoline spawn failed: (?P<errno>\d+): (?P<text>.*)")),
    ("could_not_spawn", re.compile(r"Could not spawn process (?P<path>.*?): (?P<errno>\d+): (?P<text>.*)")),
    ("deferred_spawn_failed", re.compile(r"Deferred spawn of service failed: (?P<errno>\d+): (?P<text>.*)")),
    ("setexec_failed", re.compile(r"Service could not initialize: posix_spawn\((?P<path>.*)\), error 0x(?P<errno_hex>[0-9a-fA-F]+) - (?P<text>.*)")),
    ("xpcproxy_exited", re.compile(r"xpcproxy exited due to exit\((?P<status>\d+)\)")),
    ("exited", re.compile(r"^exited due to (?P<cause>exit\((?P<status>\d+)\)|signal: (?P<signal>.*?)|.*?), ran for")),
    ("successfully_spawned", re.compile(r"Successfully spawned (?P<name>\S+)\[(?P<pid>\d+)\]")),
    ("running", re.compile(r"^service state: running$")),
    ("bootstrap_path_failed", re.compile(r"Failed to bootstrap path: path = (?P<path>.*?), error = (?P<errno>\d+): (?P<text>.*)")),
    ("unknown_key", re.compile(r"Unknown key for plist importer \(key: (?P<key>\w+)")),
    ("lint", re.compile(r"\(lint\): (?P<text>.*)")),
]
LABEL = re.compile(r"(com\.apple\.[A-Za-z0-9_.]+?)(?:\.plist)?(?: \[(\d+)\])?$")


def parse_launchd_log(text):
    """Per-label spawn results of the latest launchd_sim instance in a flat log."""
    hello = [index for index, line in enumerate(text.splitlines()) if "hello, launchd UUID:" in line]
    lines = text.splitlines()[hello[-1]:] if hello else text.splitlines()
    result = {"instances_in_log": len(hello), "lines": len(lines), "labels": {}, "unattributed": []}
    for line in lines:
        match = LOG_LINE.match(line)
        if not match:
            continue
        scope, message = match.group("scope") or "", match.group("message")
        kind, fields = None, None
        for name, pattern in EVENTS:
            found = pattern.search(message)
            if found:
                kind, fields = name, {k: v for k, v in found.groupdict().items() if v is not None}
                break
        if kind is None:
            continue
        label = LABEL.search(scope)
        if kind == "bootstrap_path_failed":
            label = LABEL.search(Path(fields["path"]).name)
        if "errno_hex" in fields:
            fields["errno"] = int(fields.pop("errno_hex"), 16)
        elif "errno" in fields:
            fields["errno"] = int(fields["errno"])
        if "status" in fields:
            fields["status"] = int(fields["status"])
        event = {"time": match.group("time"), "level": match.group("level"), "kind": kind, **fields}
        if not label:
            result["unattributed"].append({**event, "scope": scope})
            continue
        entry = result["labels"].setdefault(label.group(1), {"counts": {}, "events": []})
        if label.group(2):
            event["namespace_pid"] = int(label.group(2))
        entry["counts"][kind] = entry["counts"].get(kind, 0) + 1
        entry["events"].append(event)
    for entry in result["labels"].values():
        entry["trampoline_errnos"] = sorted({e["errno"] for e in entry["events"] if e["kind"] == "trampoline_spawn_failed"})
        entry["setexec_errnos"] = sorted({e["errno"] for e in entry["events"] if e["kind"] == "setexec_failed"})
        entry["exit_statuses"] = sorted({e["status"] for e in entry["events"] if e["kind"] == "exited" and "status" in e})
        entry["xpcproxy_namespace_pids"] = [e["pid"] for e in entry["events"] if e["kind"] == "xpcproxy_spawned"]
    return result


def children_summary(samples, programs):
    """Distinct original xpcproxy children with states and the images they mapped."""
    samples = list(samples)
    labels = {}
    for _, rows in samples:
        for row in rows:
            parts = row["command"].split()
            if len(parts) >= 2 and parts[0] == "xpcproxy_sim":
                labels[(row["pid"], row["starttime"])] = parts[1]
    children = {}
    target_processes = {}
    for index, rows in samples:
        for row in rows:
            identity = (row["pid"], row["starttime"])
            label = labels.get(identity)
            mapped = sorted({line.split(maxsplit=5)[5].rstrip() for line in row["maps"].splitlines()
                             if len(line.split(maxsplit=5)) == 6 and "RuntimeRoot/" in line})
            targets = sorted({path for path in mapped if any(path.endswith("/RuntimeRoot/" + program) for program in programs.values())})
            if targets:
                target = target_processes.setdefault(identity, {"pid": row["pid"], "starttime": row["starttime"],
                    "first_sample": index, "observed_xpcproxy_label": label, "mapped_target_images": []})
                target["last_sample"] = index
                target["command"] = row["command"]
                target["mapped_target_images"] = sorted(set(target["mapped_target_images"]) | set(targets))
            if label is None:
                continue
            key = (label, *identity)
            state = next((line.split("\t", 1)[1] for line in row["status"].splitlines() if line.startswith("State:")), None)
            program = programs.get(label)
            entry = children.setdefault(key, {"label": label, "pid": row["pid"], "starttime": row["starttime"],
                                              "first_sample": index, "states": [], "target_executable_mapped": False,
                                              "mapped_runtime_images": []})
            entry["last_sample"] = index
            entry["last_state"] = state
            if not entry["states"] or entry["states"][-1] != state:
                entry["states"].append(state)
            entry["mapped_runtime_images"] = sorted(set(entry["mapped_runtime_images"]) | set(mapped))
            if program and any(path.endswith("/" + program) for path in mapped):
                entry["target_executable_mapped"] = True
    ordered = sorted(children.values(), key=lambda entry: (entry["first_sample"], entry["pid"]))
    per_label = {}
    for entry in ordered:
        item = per_label.setdefault(entry["label"], {"children": 0, "target_executable_mapped": 0})
        item["children"] += 1
        item["target_executable_mapped"] += int(entry["target_executable_mapped"])
    return {"children": ordered, "per_label": per_label,
            "target_processes": sorted(target_processes.values(), key=lambda entry: (entry["first_sample"], entry["pid"]))}


def read_samples(evidence):
    files = sorted(Path(evidence).glob("processes-observed-*.json"), key=lambda file: int(file.stem.rsplit("-", 1)[1]))
    return [(int(file.stem.rsplit("-", 1)[1]), json.loads(file.read_text())) for file in files]


def substitute(value, substitutions):
    if isinstance(value, str):
        for old, new in substitutions:
            value = value.replace(old, new)
        return value
    if isinstance(value, dict):
        return {key: substitute(item, substitutions) for key, item in value.items()}
    if isinstance(value, list):
        return [substitute(item, substitutions) for item in value]
    return value


def differences(left, right, path=""):
    if isinstance(left, dict) and isinstance(right, dict):
        found = []
        for key in sorted(set(left) | set(right)):
            if key not in left or key not in right:
                found.append(path + "/" + str(key) + (" missing on one side"))
            else:
                found += differences(left[key], right[key], path + "/" + str(key))
        return found
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        return [item for index in range(len(left)) for item in differences(left[index], right[index], path + "[%d]" % index)]
    return [] if left == right else [path + ": differs"]


def jobs_equivalent(configuration, baseline, substitutions):
    """Staged jobs equal the baseline jobs after replacing overlay, data and prefix paths."""
    found = []
    left = {path.name: plistlib.loads(path.read_bytes()) for path in sorted((Path(baseline) / "jobs").glob("*.plist"))}
    right = {path.name: plistlib.loads(path.read_bytes()) for path in sorted((Path(configuration) / "jobs").glob("*.plist"))}
    if set(left) != set(right):
        found.append("job set differs: " + str(sorted(set(left) ^ set(right))))
    for name in sorted(set(left) & set(right)):
        found += [name + item for item in differences(substitute(left[name], substitutions), right[name])]
    return not found, found


def bounded_run(recorder, configuration, snapshot, evidence_run, capture_output, overlay, prefix,
                observe_seconds=OBSERVE_SECONDS, host=HOST_SNAPSHOT, provenance=DISPLAY_PROVENANCE, show_window=False):
    """Original bounded UI run with the request observer beside it."""
    runner = [sys.executable, str(ROOT / "tools/run_simulator_bootstrap.py"), "--configuration", str(configuration),
              "--provider-snapshot", str(snapshot), "--host-snapshot", str(host), "--display-provenance-snapshot", str(provenance),
              "--evidence", str(evidence_run), "--observe-seconds", str(observe_seconds), "--large-evidence", "--execute"]
    if not show_window:
        runner.append("--headless")
    capture = [sys.executable, str(ROOT / "tools/capture_ui_spawn_requests.py"), "--runner-evidence", str(evidence_run),
               "--output", str(capture_output), "--provider-snapshot", str(snapshot), "--overlay", str(overlay),
               "--runtime-root", str(RUNTIME_ROOT), "--prefix", str(prefix), "--deadline-seconds", str(observe_seconds + 60)]
    started = time.monotonic()
    streams = [(recorder.evidence / name).open("w") for name in ("runner.stdout", "runner.stderr", "capture.stdout", "capture.stderr")]
    runner_process = subprocess.Popen(runner, stdout=streams[0], stderr=streams[1])
    capture_process = subprocess.Popen(capture, stdout=streams[2], stderr=streams[3])
    try:
        runner_code = runner_process.wait(timeout=observe_seconds + 480)
    except subprocess.TimeoutExpired:
        runner_process.kill()
        runner_code = runner_process.wait()
    try:
        capture_code = capture_process.wait(timeout=180)
    except subprocess.TimeoutExpired:
        capture_process.kill()
        capture_code = capture_process.wait()
    for stream in streams:
        stream.close()
    record = {"runner_command": runner, "runner_exit_code": runner_code, "capture_command": capture,
              "capture_exit_code": capture_code, "elapsed_seconds": time.monotonic() - started}
    recorder.records.append({"phase": "bounded-original-ui-run", "command": runner, "exit_code": runner_code,
                             "stdout": "see runner.stdout", "stderr": "see runner.stderr", "elapsed_seconds": record["elapsed_seconds"]})
    (recorder.evidence / "commands.json").write_text(json.dumps(recorder.records, indent=2) + "\n")
    return record


def collect(evidence_run, capture_output):
    """Spawn results, children and capture summary from a finished bounded run."""
    verification = json.loads((Path(evidence_run) / "verification.json").read_text())
    logs = verification.get("logs") or {}
    launchd_log = next((value for key, value in logs.items() if key.endswith("/launchd.log")), "")
    stderr_log = next((value for key, value in logs.items() if key.endswith("launchd_sim.stderr.log")), "")
    summary_path = Path(capture_output) / "capture-summary.json"
    capture = json.loads(summary_path.read_text()) if summary_path.exists() else None
    quality = capture_quality(capture or {}, (capture or {}).get("xpcproxy_expected_labels", ["com.apple.backboardd", "com.apple.SpringBoard"]))
    return {"runner": {key: verification.get(key) for key in (
                "exit_code", "elapsed_seconds", "error", "preflight_passed", "installed_provider_matches_snapshot",
                "original_apple_images_sha256", "provider_snapshot_sha256", "host_snapshot_sha256",
                "display_provenance_snapshot_sha256", "original_bootstrap_unload_completed", "original_processes_remaining",
                "managed_hosts_remaining", "same_server_survives", "original_on_demand_cleanup_completed",
                "original_server_after_cleanup", "acceptance_checks_verified", "simulator_booted")},
            "spawn_results": parse_launchd_log(launchd_log),
            "launchd_sim_stderr": stderr_log,
            "children": children_summary(read_samples(evidence_run), PROGRAMS),
            "capture": None if capture is None else {key: capture.get(key) for key in (
                "stop_reason", "launchd_observed", "xpcproxy_observed_labels", "xpcproxy_unobserved_labels", "elapsed_seconds")},
            "capture_quality": quality,
            "capture_launchd_requests": None if capture is None or not capture.get("launchd") else [
                {"sequence": r.get("sequence"), "argv": r.get("argv"), "apptype": (r.get("attributes") or {}).get("apptype"),
                 "flags": (r.get("attributes") or {}).get("flags"), "darwin_role": (r.get("attributes") or {}).get("darwin_role"),
                 "result": (paired_return(capture["launchd"].get("returns", []), "adapter-return", r) or {}).get("result")}
                for r in capture["launchd"].get("requests", [])],
            "capture_xpcproxy_returns": None if capture is None else {
                label: next(((paired_return(item.get("records", []), "public-return", r) or {})["result"]
                             for r in item.get("records", []) if r.get("kind") == "public-call"
                             and paired_return(item.get("records", []), "public-return", r)), None)
                for label, item in (capture.get("xpcproxy") or {}).items()}}


def plan(snapshot, evidence=None, exists=Path.exists):
    snapshot = Path(snapshot).resolve()
    manifest = verify_snapshot(snapshot)
    required_payloads(manifest)
    has_host_launchd = host_launchd_payload(snapshot, manifest)
    reused = reusable_names(manifest)
    names = reused or derive_names(snapshot.name, exists)
    if evidence is None:
        for number in range(1, 100):
            candidate = ROOT / ".cache/evidence" / (names["evidence_name"] + ("" if number == 1 else "-r%d" % number))
            if not exists(candidate) and not exists(candidate.with_name(candidate.name + "-run")):
                evidence = candidate
                break
        if evidence is None:
            raise ValueError("no free evidence name")
    evidence = Path(evidence).absolute()
    if evidence.parent != ROOT / ".cache/evidence" or exists(evidence) or exists(evidence.with_name(evidence.name + "-run")):
        raise ValueError("evidence must be a new directory directly under .cache/evidence: " + str(evidence))
    for required in (RUNTIME_ROOT / "sbin/launchd_sim", HOST_SNAPSHOT / "snapshot.json", DISPLAY_PROVENANCE / "snapshot.json",
                     DEVICE_PROFILE, TRACE_LIBRARY):
        if not exists(required):
            raise ValueError("fixed input missing: " + str(required))
    return {"snapshot": str(snapshot), "snapshot_sha256": sha256(snapshot / "snapshot.json"),
            "has_host_launchd": has_host_launchd, "names": names, "evidence": str(evidence),
            "evidence_run": str(evidence.with_name(evidence.name + "-run")), "capture": str(evidence / "capture"),
            "reuse_owned_prefix": reused is not None,
            "install": [] if reused else [command for _, command in install_commands(snapshot, has_host_launchd)],
            "expected_installed_hashes": expected_installed_hashes(manifest, names["overlay"], has_host_launchd),
            "jobs": list(JOBS), "observe_seconds": OBSERVE_SECONDS,
            "trace_library_sha256": sha256(TRACE_LIBRARY) if TRACE_LIBRARY.is_file() else None}


def execute(args):
    started = time.monotonic()
    plan_record = plan(args.snapshot, args.evidence)
    snapshot = Path(plan_record["snapshot"])
    manifest = json.loads((snapshot / "snapshot.json").read_text())
    names = plan_record["names"]
    evidence = Path(plan_record["evidence"])
    storage = CACHE / (evidence.name + "-orchestrator-evidence")
    storage.mkdir(parents=True)
    evidence.symlink_to(storage, target_is_directory=True)
    recorder = Recorder(evidence)
    report = {"command": [sys.executable, *sys.argv], "plan": plan_record, "simulator_booted": False, "acceptance_checks_verified": [False] * 4,
              "original_ui_main_verified": False, "exit_code": 1}
    prefix, overlay, device = Path(names["prefix"]), Path(names["overlay"]), Path(names["device"])
    try:
        state = recorder.run("container-state", ["docker", "inspect", "--format", "{{.State.Running}}", CONTAINER])
        if state["exit_code"] != 0:
            raise RuntimeError("cannot inspect owned container")
        if state["stdout"].strip() == "false":
            if recorder.run("start-owned-container", ["docker", "start", CONTAINER])["exit_code"] != 0:
                raise RuntimeError("cannot start owned container")
        before = json.loads(recorder.run("processes-before-install", container("python3", "-c", PROCESS_SCRIPT))["stdout"])
        if any("RuntimeRoot/" in p["maps"] or Path(p["command"].split()[0]).name in (
                "iosurface-remote-server", "sfb-listener", "indigo-input-bridge") for p in before):
            raise RuntimeError("an original runtime process or managed host is live; preserve that run")
        report["servers_before_install"] = [{"pid": p["pid"], "starttime": p["starttime"], "command": p["command"].strip()}
                                            for p in before if p["command"].startswith("darlingserver ")]
        if plan_record["reuse_owned_prefix"]:
            expected = plan_record["expected_installed_hashes"]
            actual = json.loads(recorder.run("verify-reused-installed-hashes", container("python3", "-c", HASH_SCRIPT, json.dumps(expected)))["stdout"])
            if actual != expected:
                raise RuntimeError("reused installed provider differs from frozen snapshot; refusing reinstall or new prefix")
        for phase, command in ([] if plan_record["reuse_owned_prefix"] else install_commands(snapshot, plan_record["has_host_launchd"])):
            if recorder.run(phase, command, timeout=60)["exit_code"] != 0:
                raise RuntimeError(phase + " failed; see commands.json")
        probe = container("test", "-r", str(CONTAINER_RUNTIME_ROOT / "usr/bin/truncate"))
        if plan_record["reuse_owned_prefix"] and recorder.run("readonly-runtime-mounted", probe)["exit_code"] != 0:
            phase, command = install_commands(snapshot, plan_record["has_host_launchd"])[-1]
            if recorder.run(phase, command)["exit_code"] != 0:
                raise RuntimeError("cannot mount read-only runtime")
        for _ in range(60):
            if recorder.run("readonly-runtime-ready", probe)["exit_code"] == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("read-only APFS runtime did not become readable")
        record = recorder.run("original-truncate-sha256", container("sha256sum", str(CONTAINER_RUNTIME_ROOT / "usr/bin/truncate")))
        report["original_apple_truncate_sha256"] = record["stdout"].split()[0] if record["exit_code"] == 0 else None
        if not plan_record["reuse_owned_prefix"]:
            prepare_overlay(RUNTIME_ROOT, overlay, CONTAINER_RUNTIME_ROOT, snapshot / "libxsim_kernel_sim.dylib",
                            snapshot / "libsystem_sim_kernel.dylib")
            report["overlay_created"] = str(overlay)
        if recorder.run("reuse-prefix" if plan_record["reuse_owned_prefix"] else "create-prefix", container("sh", "-c", "exec timeout --kill-after=5 90 darling shell /usr/bin/id", prefix=prefix),
                        timeout=110)["exit_code"] != 0:
            raise RuntimeError("prefix creation failed")
        expected = plan_record["expected_installed_hashes"]
        actual = json.loads(recorder.run("installed-hashes", container("python3", "-c", HASH_SCRIPT, json.dumps(expected)))["stdout"])
        report["installed_hashes"] = actual
        if actual != expected:
            raise RuntimeError("installed provider differs from the snapshot: " +
                               str([path for path in expected if actual.get(path) != expected[path]]))
        OWNED_STATE.write_text(json.dumps({"providers": provider_hashes(manifest), "names": names}, indent=2) + "\n")
        smoke = Path(names["smoke"])
        smoke.write_bytes(b"original smoke data")
        root = "/Volumes/SystemRoot" + str(overlay)
        record = recorder.run("original-truncate-smoke", container(
            "timeout", "--kill-after=5", "100", "darling", "shell", "env", "DYLD_ROOT_PATH=" + root, "IPHONE_SIMULATOR_ROOT=" + root,
            "SIMULATOR_ROOT=" + root, root + "/usr/bin/truncate", "-s", "4097", "/Volumes/SystemRoot" + str(smoke), prefix=prefix), timeout=120)
        report["original_truncate_smoke"] = {"exit_code": record["exit_code"], "size": smoke.stat().st_size,
                                             "elapsed_seconds": record["elapsed_seconds"]}
        if record["exit_code"] != 0 or smoke.stat().st_size != 4097:
            raise RuntimeError("unchanged Apple truncate smoke failed in the owned prefix")
        servers = [p for p in json.loads(recorder.run("processes-after-prefix", container("python3", "-c", PROCESS_SCRIPT))["stdout"])
                   if p["command"].startswith("darlingserver ")]
        report["servers_after_prefix"] = [{"pid": p["pid"], "starttime": p["starttime"], "command": p["command"].strip()} for p in servers]
        if len(servers) != 1 or servers[0]["command"].split()[1] != str(prefix):
            raise RuntimeError("expected exactly one live server for the new prefix")
        if plan_record["reuse_owned_prefix"] and (device / "ui/configuration/manifest.json").exists():
            staged = json.loads((device / "ui/configuration/manifest.json").read_text())
        else:
            staged = prepare_stage(RUNTIME_ROOT, device, "/Volumes/SystemRoot" + str(overlay), str(prefix), CONTAINER, DEVICE_UDID, "ui",
                                   "/home/sal", DARWIN_TRACE_LIBRARY, FRAMEBUFFER, HID_MANAGER, DEVICE_PROFILE, DEVICE_NAME, list(JOBS), "root")
        configuration = Path(staged["configuration"])
        report["job_inventory"] = {path.stem: {"original_sha256": sha256(RUNTIME_ROOT / "System/Library/LaunchDaemons" / path.name),
            "staged_sha256": sha256(path), "target_sha256": sha256(RUNTIME_ROOT / PROGRAMS[path.stem]),
            "job": plistlib.loads(path.read_bytes())} for path in sorted((configuration / "jobs").glob("*.plist"))}
        report["configuration"] = str(configuration)
        report["configuration_manifest_sha256"] = sha256(configuration / "manifest.json")
        if BASELINE_CONFIGURATION.exists():
            baseline = json.loads((BASELINE_CONFIGURATION / "manifest.json").read_text())
            equivalent, found = jobs_equivalent(configuration, BASELINE_CONFIGURATION, [
                (baseline["darwin_runtime_root"], staged["darwin_runtime_root"]),
                (baseline["darwin_data_root"], staged["darwin_data_root"]), (baseline["prefix"], staged["prefix"])])
            report["staged_jobs_equivalent_to_v24b"] = equivalent
            report["staged_job_differences"] = found
            if not equivalent:
                raise RuntimeError("staged UI jobs differ from the v24b six-job set: " + "; ".join(found))
        run = bounded_run(recorder, configuration, snapshot, Path(plan_record["evidence_run"]), Path(plan_record["capture"]),
                          overlay, prefix, show_window=args.show_window)
        report["bounded_run"] = run
        report.update(collect(plan_record["evidence_run"], plan_record["capture"]))
        runner = report["runner"]
        report["exit_code"] = 0 if (run["runner_exit_code"] == 0 and run["capture_exit_code"] == 0
                                    and report["capture_quality"]["passed"]
                                    and runner.get("original_on_demand_cleanup_completed") is True
                                    and not runner.get("error")) else 1
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError, json.JSONDecodeError) as error:
        report["error"] = str(error)
    finally:
        report["elapsed_seconds"] = time.monotonic() - started
        (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report.get(key) for key in ("exit_code", "error", "elapsed_seconds", "configuration",
                                                        "staged_jobs_equivalent_to_v24b")}, indent=2))
    return report["exit_code"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Frozen kernel provider snapshot directory")
    parser.add_argument("--evidence", type=Path, help="New directory under .cache/evidence; default bootstrap-ui-replay-<version>")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--show-window", action="store_true", help="Opt in to one diagnostic Qt viewer; default is headless")
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps(plan(args.snapshot, args.evidence), indent=2))
        return 0
    return execute(args)


if __name__ == "__main__":
    sys.exit(main())
