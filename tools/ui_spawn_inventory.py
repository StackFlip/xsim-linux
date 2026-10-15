#!/usr/bin/env python3
"""Spawn-request inventory of the staged six-job original UI configuration.

For every staged job this records the static expectation derived from its
original plist (apptype from POSIXSpawnType, Darwin role from the RunningBoard
UnderlyingAssertion, flags, QoS clamp, jetsam, port and file actions, with XNU
citations from the local read-only clone) and, when a capture summary from
tools/capture_ui_spawn_requests.py is supplied, the measured launchd_sim
trampoline requests and xpcproxy SETEXEC requests with their return codes.
The result is the admission set a kernel provider must honor. It proves no
daemon main, frame or GUI.
"""

import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

XNU = "/home/sal/repo/apple-oss-distributions/xnu (xnu-12377.1.9)"
# bsd/sys/spawn_internal.h:362-369
APPTYPE = {"App": (0x100, "POSIX_SPAWN_PROC_TYPE_APP_DEFAULT", "bsd/sys/spawn_internal.h:362"),
           "Standard": (0x300, "POSIX_SPAWN_PROC_TYPE_DAEMON_STANDARD", "bsd/sys/spawn_internal.h:366"),
           "Interactive": (0x400, "POSIX_SPAWN_PROC_TYPE_DAEMON_INTERACTIVE", "bsd/sys/spawn_internal.h:367"),
           "Background": (0x500, "POSIX_SPAWN_PROC_TYPE_DAEMON_BACKGROUND", "bsd/sys/spawn_internal.h:368"),
           "Adaptive": (0x600, "POSIX_SPAWN_PROC_TYPE_DAEMON_ADAPTIVE", "bsd/sys/spawn_internal.h:369")}
# bsd/sys/resource_private.h:146-153 and osfmk/kern/task_policy.c:1976
ROLE = {None: (0, "PRIO_DARWIN_ROLE_DEFAULT", "TASK_UNSPECIFIED", "bsd/sys/resource_private.h:146"),
        "UnderlyingDarwinRoleUI": (2, "PRIO_DARWIN_ROLE_UI", "TASK_DEFAULT_APPLICATION", "bsd/sys/resource_private.h:148")}
# bsd/sys/spawn.h
FLAGS = {0x0004: ("POSIX_SPAWN_SETSIGDEF", "bsd/sys/spawn.h:47"), 0x0008: ("POSIX_SPAWN_SETSIGMASK", "bsd/sys/spawn.h:48"),
         0x0040: ("POSIX_SPAWN_SETEXEC", "bsd/sys/spawn.h:59"), 0x0080: ("POSIX_SPAWN_START_SUSPENDED", "bsd/sys/spawn.h:60"),
         0x0100: ("_POSIX_SPAWN_DISABLE_ASLR", "bsd/sys/spawn.h:62"), 0x0200: ("_POSIX_SPAWN_NANO_ALLOCATOR", "bsd/sys/spawn.h:63"),
         0x0400: ("POSIX_SPAWN_SETSID", "bsd/sys/spawn.h:65"), 0x0800: ("_POSIX_SPAWN_RESLIDE", "bsd/sys/spawn.h:78"),
         0x2000: ("_POSIX_SPAWN_ALLOW_DATA_EXEC", "bsd/sys/spawn.h:71"), 0x4000: ("POSIX_SPAWN_CLOEXEC_DEFAULT", "bsd/sys/spawn.h:73"),
         0x8000: ("_POSIX_SPAWN_HIGH_BITS_ASLR", "bsd/sys/spawn.h:75")}
MEASURED_SPRINGBOARD_SETEXEC_FLAGS = 0x4240
NON_SPAWN_KEYS = ("HighPriorityIO", "_Conclave", "EnablePressuredExit", "EnableTransactions", "LimitLoadFromHardware",
                  "EmbeddedHomeScreen", "_LimitLoadFromClarityMode", "PublishesEvents", "HardResourceLimits",
                  "SoftResourceLimits", "_ForceHardMemoryLimit", "CFBundleIdentifier", "RootedSimulatorPath",
                  "MachServices", "EnvironmentVariables")
# What the kernel's frozen v27 handoff refuses, from docs/native-kernel-progress.md
# "Blocker" and :28-29,:150 and docs/coordination-2026-10-15.md.
V27_KNOWN_REFUSALS = {
    "_POSIX_SPAWN_NANO_ALLOCATOR": "ENOTSUP 45 before Task 4 mutation or exec (native-kernel-progress.md:28-29)",
    "darwin_role != PRIO_DARWIN_ROLE_DEFAULT": "ENOTSUP 45 before Task 4 mutation or exec (native-kernel-progress.md:28-29)",
    "apptype 0x600 DAEMON_ADAPTIVE": "ENOTSUP 45 at the launchd_sim trampoline spawn; admission control since v22 (native-kernel-progress.md:150)",
    "apptype 0x400 DAEMON_INTERACTIVE": "accepted with stored state (coordination-2026-10-15.md Diagnosis)",
    "Task 4 SPECIAL with receive-immovable, send-movable port": "accepted by the v27 narrow setter; v24b returns KERN_INVALID_RIGHT 17 mapped to EINVAL 22",
}


def decode_flags(value):
    names = [FLAGS[bit][0] for bit in sorted(FLAGS) if value & bit]
    unknown = value & ~sum(FLAGS)
    if unknown:
        names.append("unknown:" + hex(unknown))
    return names


def static_expectation(job):
    label = job["Label"]
    program = job.get("Program") or job["ProgramArguments"][0]
    spawn_type = job.get("POSIXSpawnType")
    assertion = job.get("_AdditionalProperties", {}).get("RunningBoard", {}).get("UnderlyingAssertion")
    apptype = APPTYPE.get(spawn_type)
    role = ROLE.get(assertion)
    limits = {key: job[key] for key in ("HardResourceLimits", "SoftResourceLimits") if key in job}
    expectation = {
        "label": label, "program": program, "arguments": job.get("ProgramArguments", [program])[1:],
        "run_at_load": bool(job.get("RunAtLoad")), "keep_alive": bool(job.get("KeepAlive")),
        "throttle_interval": job.get("ThrottleInterval"), "user_name": job.get("UserName"),
        "limit_load_to_session_type": job.get("LimitLoadToSessionType"),
        "posix_spawn_type": spawn_type,
        "expected_apptype": None if apptype is None else {"value": hex(apptype[0]), "name": apptype[1], "citation": apptype[2],
                                                          "basis": "inferred launchd POSIXSpawnType mapping; measured value governs"},
        "running_board_underlying_assertion": assertion,
        "expected_darwin_role": {"value": role[0], "name": role[1], "task_role": role[2], "citation": role[3],
                                 "mapping": "osfmk/kern/task_policy.c:1976 proc_darwin_role_to_task_role; stored by bsd/kern/kern_exec.c:2643-2650"},
        "expected_qos_clamp": {"value": 0, "name": "POSIX_SPAWN_PROC_CLAMP_NONE", "citation": "bsd/sys/spawn_internal.h:373",
                               "basis": "no ProcessType key in the original plist"},
        "expected_jetsam": {"jetsam_flags": 0, "priority": -1, "memlimit_active": -1, "memlimit_inactive": -1,
                            "basis": "no JetsamProperties; _ForceHardMemoryLimit is feature-flag conditional" if "_ForceHardMemoryLimit" in job else "no JetsamProperties"},
        "expected_xpcproxy_setexec_flags": {"value": hex(MEASURED_SPRINGBOARD_SETEXEC_FLAGS),
                                            "names": decode_flags(MEASURED_SPRINGBOARD_SETEXEC_FLAGS),
                                            "basis": "measured for com.apple.SpringBoard in bootstrap-ui-v24b-spawn-request-capture-v1; expected identical for every xpcproxy_sim SETEXEC"},
        "expected_port_actions": [{"type": "SPECIAL", "which": 4, "name": "TASK_BOOTSTRAP_PORT",
                                   "port": "receive-immovable, send-movable guarded port (bootstrap-ui-v24b-port-flags-capture-v1)"}],
        "expected_file_actions": [{"type": "OPEN", "path": "/dev/null", "fd": fd} for fd in (0, 1, 2)],
        "file_actions_basis": "no StandardInPath/StandardOutPath/StandardErrorPath in the original plist",
        "expected_posix_cred_info": 0,
        "account_note": ("UserName=%s cannot switch identity: launchd_sim imports no setuid/getpwnam (ui-bringup-plan.md section 0)" % job["UserName"])
        if job.get("UserName") else None,
        "resource_limits": limits or None,
        "mach_services": sorted(job.get("MachServices", {})),
        "non_spawn_keys_present": [key for key in NON_SPAWN_KEYS if key in job],
        "kernel_must_honor": [],
    }
    if apptype and apptype[0] != 0:
        expectation["kernel_must_honor"].append("apptype " + hex(apptype[0]) + " " + apptype[1] + " at the launchd_sim trampoline spawn")
    expectation["kernel_must_honor"].append("flags " + hex(MEASURED_SPRINGBOARD_SETEXEC_FLAGS) + " including _POSIX_SPAWN_NANO_ALLOCATOR at the xpcproxy_sim SETEXEC")
    if role[0]:
        expectation["kernel_must_honor"].append("darwin_role %d %s at the xpcproxy_sim SETEXEC" % (role[0], role[1]))
    expectation["kernel_must_honor"].append("one SPECIAL/Task 4 action whose port is receive-immovable and send-movable")
    expectation["kernel_must_honor"].append("three /dev/null OPEN file actions")
    return expectation


def staged_jobs(configuration):
    jobs = {}
    for path in sorted((Path(configuration) / "jobs").glob("*.plist")):
        jobs[path.name] = plistlib.loads(path.read_bytes())
    return jobs


def summarize_attributes(attributes):
    if not attributes:
        return None
    keys = ("flags", "apptype", "darwin_role", "qos_clamp", "jetsam_flags", "priority", "memlimit_active", "memlimit_inactive",
            "binprefs", "reserved", "posix_cred_info", "options", "dataless_iopolicy", "size")
    summary = {key: attributes.get(key) for key in keys if key in attributes}
    if "flags" in attributes:
        summary["flags_hex"] = hex(attributes["flags"])
        summary["flags_names"] = decode_flags(attributes["flags"])
    if "apptype" in attributes:
        summary["apptype_hex"] = hex(attributes["apptype"])
    return summary


def measured_from_capture(summary, label):
    """Trampoline requests of launchd_sim and the xpcproxy SETEXEC request for one label."""
    measured = {"launchd_trampoline": [], "xpcproxy_setexec": None}
    launchd = summary.get("launchd") or {}
    returns = {r.get("sequence"): r for r in launchd.get("returns", [])}
    for request in launchd.get("requests", []):
        argv = request.get("argv") or []
        if len(argv) > 1 and argv[1] == label:
            result = returns.get(request.get("sequence"))
            measured["launchd_trampoline"].append({
                "sequence": request.get("sequence"), "path": request.get("path"), "argv": argv,
                "attributes": summarize_attributes(request.get("attributes")),
                "ports": request.get("ports"), "file_actions_bytes_length": len(request.get("file_actions_bytes", "")) // 2,
                "result": None if result is None else result.get("result"),
                "paired_same_thread": None if result is None else result.get("paired_same_thread")})
    xpcproxy = (summary.get("xpcproxy") or {}).get(label)
    if xpcproxy:
        records = xpcproxy.get("records", [])
        call = next((r for r in records if r.get("kind") == "public-call"), None)
        adapter = next((r for r in records if r.get("kind") == "adapter-entry"), None)
        ret = next((r for r in records if r.get("kind") == "public-return"), None)
        legacy = [r for r in records if r.get("kind") == "legacy-backend-entry"]
        measured["xpcproxy_setexec"] = {
            "pid": xpcproxy.get("identity", {}).get("pid"), "starttime": xpcproxy.get("identity", {}).get("starttime"),
            "path": call.get("path") if call else None,
            "attributes": summarize_attributes(call.get("attributes") if call else None),
            "ports": call.get("ports") if call else None,
            "adapter_description": adapter.get("description") if adapter else None,
            "adapter_file_actions_bytes_length": len(adapter.get("file_actions_bytes", "")) // 2 if adapter else None,
            "public_return": None if ret is None else ret.get("result"),
            "paired_same_thread": None if ret is None else ret.get("paired_same_thread"),
            "legacy_backend_entries": len(legacy), "observer_exit_code": xpcproxy.get("exit_code")}
    return measured


def build(configuration, capture_summary=None, extra=None):
    jobs = staged_jobs(configuration)
    manifest = json.loads((Path(configuration) / "manifest.json").read_text())
    inventory = {"kind": "original-ui-spawn-request-inventory", "runtime_apple_files_modified": False,
                 "configuration": str(Path(configuration).resolve()),
                 "configuration_manifest_sha256": hashlib.sha256((Path(configuration) / "manifest.json").read_bytes()).hexdigest(),
                 "xnu_reference": XNU, "v27_known_refusals": V27_KNOWN_REFUSALS,
                 "original_job_plists_sha256": {entry["label"]: entry["sha256"] for entry in manifest["source_files"] if "label" in entry},
                 "jobs": {}, "limitations": [
                     "Static expectations are derived from original plists and are inferences where marked; measured values govern.",
                     "Dynamic values are execution observations of requests and return codes; no daemon main, frame or GUI is proved.",
                     "Jobs without RunAtLoad (notifyd, both cfprefsd) are on-demand and have no measured request until an original lookup demands them."]}
    for name, job in jobs.items():
        entry = {"plist": "jobs/" + name, "static": static_expectation(job)}
        if capture_summary:
            entry["measured"] = measured_from_capture(capture_summary, job["Label"])
        inventory["jobs"][job["Label"]] = entry
    if capture_summary:
        inventory["capture"] = {key: capture_summary.get(key) for key in (
            "runner_evidence", "provider_snapshot_sha256", "original_apple_images_sha256", "stop_reason", "launchd_observed",
            "xpcproxy_observed_labels", "xpcproxy_unobserved_labels", "elapsed_seconds")}
        launchd = capture_summary.get("launchd") or {}
        inventory["capture"]["launchd_gdb_summary"] = launchd.get("gdb_summary")
    if extra:
        inventory.update(extra)
    return inventory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--capture-summary", type=Path, help="capture-summary.json from tools/capture_ui_spawn_requests.py")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = json.loads(args.capture_summary.read_text()) if args.capture_summary else None
    inventory = build(args.configuration, summary, {"command": sys.argv})
    args.output.write_text(json.dumps(inventory, indent=2) + "\n")
    print(json.dumps({label: entry["static"]["kernel_must_honor"] for label, entry in inventory["jobs"].items()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
