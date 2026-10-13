#!/usr/bin/env python3
"""Bound one original launchctl UI import after genuine canonical rendezvous.

The namespace helper changes only its own Task4. Original launchctl and
launchd_sim retain all job policy and process creation. No spawn fileports,
Apple private-state edits or diagnostic display host are used.
"""

import argparse
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.run_simulator_bootstrap import Recorder, process_capture, sha256, staged_configuration, verify_snapshot


def import_command(manifest, deferred, helper, target_pid):
    return ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + manifest["prefix"],
            "xsim-bootstrap", "timeout", "--kill-after=3", "90", "darling", "shell", "env",
            "XPC_SIMULATOR_LAUNCHD_NAME=" + manifest["parent_service"],
            "/Volumes/SystemRoot" + str(helper / "bootstrap-task-exec"), str(target_pid),
            manifest["darwin_runtime_root"], manifest["darwin_data_root"], "",
            manifest["darwin_runtime_root"] + "/bin/launchctl", "bootstrap", "system",
            "/Volumes/SystemRoot" + deferred["configuration"] + "/jobs"]


def spawn_import_command(manifest, deferred, helper, evidence, environment):
    environment = {key: value for key, value in environment.items() if key != "DYLD_INSERT_LIBRARIES"}
    environment["XPC_SIMULATOR_LAUNCHD_NAME"] = manifest["parent_service"]
    logs = "/Volumes/SystemRoot/workspace/" + str(evidence.relative_to(ROOT))
    return ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + manifest["prefix"],
            "xsim-bootstrap", "timeout", "--kill-after=3", "130", "darling", "shell", "env",
            "XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO=1",
            "/Volumes/SystemRoot" + str(helper / "bootstrap-runtime-launch"),
            manifest["darwin_runtime_root"] + "/usr/lib/system/host/liblaunch_sim.dylib",
            manifest["parent_service"], manifest["darwin_data_root"], logs + "/unused.stdout", logs + "/unused.stderr",
            "/bin/launchctl", "bootstrap", "system",
            "/Volumes/SystemRoot" + deferred["configuration"] + "/jobs", "--",
            *[key + "=" + value for key, value in sorted(environment.items())]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("configuration", "deferred-configuration", "provider-snapshot", "host-snapshot",
                 "display-provenance-snapshot", "rendezvous-snapshot", "task-helper-snapshot", "evidence"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--spawn-original-launchctl", action="store_true",
                        help="Use original liblaunch_sim with real fd=-1 defaults instead of copying the parent Task4")
    args = parser.parse_args()
    evidence = args.evidence.absolute()
    if evidence.parent != ROOT / ".cache/evidence" or evidence.exists():
        parser.error("evidence must be a new directory directly under .cache/evidence")
    evidence.mkdir()
    recorder = Recorder(evidence)
    started = time.monotonic()
    report = {"acceptance_checks_verified": [False] * 4, "original_ui_main_verified": False,
              "execution_requested": args.execute}
    runner, streams = None, []
    try:
        manifest, _ = staged_configuration(args.configuration)
        deferred, _ = staged_configuration(args.deferred_configuration)
        for key in ("device_udid", "parent_service", "prefix", "darwin_runtime_root", "data_root"):
            if manifest[key] != deferred[key]:
                raise ValueError("deferred UI configuration differs from the actual child: " + key)
        labels = {entry.get("label") for entry in deferred["source_files"]}
        if not {"com.apple.backboardd", "com.apple.SpringBoard"}.issubset(labels):
            raise ValueError("deferred configuration lacks original UI jobs")
        for name in ("provider", "host", "display_provenance", "rendezvous", "task_helper"):
            path = getattr(args, name + "_snapshot")
            snapshot = verify_snapshot(path)
            report[name + "_snapshot_sha256"] = sha256(path / "snapshot.json")
            if name == "task_helper" and "bootstrap-task-exec" not in snapshot["files"]:
                raise ValueError("task helper snapshot lacks the genuine Task4 executor")
            if name == "task_helper" and args.spawn_original_launchctl and "bootstrap-runtime-launch" not in snapshot["files"]:
                raise ValueError("task helper snapshot lacks the original spawn/wait client")
        report["original_launchctl_sha256"] = sha256(Path(manifest["runtime_root"]) / "bin/launchctl")
        originals = {}
        for entry in deferred["source_files"]:
            if "runtime_path" in entry:
                original = Path(deferred["runtime_root"]) / entry["runtime_path"]
                if sha256(original) != entry["sha256"]:
                    raise ValueError("original deferred UI source changed: " + entry["runtime_path"])
                originals[entry["runtime_path"]] = entry["sha256"]
        for job_file in (args.deferred_configuration / "jobs").glob("*.plist"):
            job = plistlib.loads(job_file.read_bytes())
            program = job.get("Program") or job["ProgramArguments"][0]
            if not program.startswith(manifest["darwin_runtime_root"] + "/"):
                raise ValueError("deferred UI executable differs from original runtime root")
            relative = program.removeprefix(manifest["darwin_runtime_root"] + "/")
            originals[relative] = sha256(Path(manifest["runtime_root"]) / relative)
        report["original_apple_ui_images_sha256"] = originals
        parent_evidence = evidence.with_name(evidence.name + "-original")
        command = [sys.executable, str(ROOT / "tools/run_simulator_bootstrap.py"),
                   "--configuration", str(args.configuration), "--provider-snapshot", str(args.provider_snapshot),
                   "--host-snapshot", str(args.host_snapshot), "--display-provenance-snapshot", str(args.display_provenance_snapshot),
                   "--rendezvous-snapshot", str(args.rendezvous_snapshot), "--canonical-parent-only",
                   "--evidence", str(parent_evidence), "--observe-seconds", "180"]
        report["original_runner_command"] = command + (["--execute"] if args.execute else [])
        report["original_runner_evidence"] = str(parent_evidence)
        if not args.execute:
            report["preflight_passed"] = recorder.run("original-launch-preflight", command)["exit_code"] == 0
            if not report["preflight_passed"]:
                raise RuntimeError("original launch preflight failed")
        else:
            streams = [(evidence / name).open("w") for name in ("runner.stdout", "runner.stderr")]
            runner = subprocess.Popen(report["original_runner_command"], stdout=streams[0], stderr=streams[1])
            deadline = time.monotonic() + 160
            while time.monotonic() < deadline and runner.poll() is None:
                try:
                    rows = json.loads((parent_evidence / "commands.json").read_text())
                    if any(row["phase"] == "register-original-host-endpoints" and row["exit_code"] == 0 for row in rows):
                        break
                except (OSError, json.JSONDecodeError):
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError("actual canonical rendezvous did not complete")
            processes = process_capture(recorder, "before-ui-import")
            for name in ("iosurface-remote-server", "sfb-listener", "indigo-input-bridge"):
                live = [process for process in processes if process["command"].split()
                        and Path(process["command"].split()[0]).name == name
                        and "State:\tZ" not in process["status"]]
                if len(live) != 1:
                    raise RuntimeError("current managed host is not unique and live: " + name)
            parents = [process for process in processes if "/RuntimeRoot/sbin/launchd_sim" in process["maps"]]
            if len(parents) != 1:
                raise RuntimeError("original child launchd mapping is not unique")
            parent = parents[0]
            namespace_pids = next(line.split()[1:] for line in parent["status"].splitlines() if line.startswith("NSpid:"))
            target_pid = int(namespace_pids[-1])
            report.update(original_launchd_container_pid=parent["pid"], original_launchd_namespace_pid=target_pid,
                          canonical_registration_completed=True, current_three_hosts_unique_and_live=True)
            if args.spawn_original_launchctl:
                environment = json.loads((args.configuration / "environment.json").read_text())
                launch = spawn_import_command(manifest, deferred, args.task_helper_snapshot.resolve(), evidence, environment)
            else:
                launch = import_command(manifest, deferred, args.task_helper_snapshot.resolve(), target_pid)
            record = recorder.run("original-launchctl-ui-import", launch, timeout=140)
            report["original_launchctl_import_exit_code"] = record["exit_code"]
            deadline = time.monotonic() + 60
            sample = 0
            while time.monotonic() < deadline and runner.poll() is None:
                process_capture(recorder, "ui-observed-" + str(sample))
                sample += 1
                time.sleep(2)
    except (OSError, ValueError, RuntimeError, KeyError, StopIteration) as error:
        report["error"] = str(error)
    finally:
        if runner:
            report["original_runner_exit_code"] = runner.wait(timeout=420)
        for stream in streams:
            stream.close()
        report["elapsed_seconds"] = time.monotonic() - started
        report["command"] = sys.argv
        (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 1 if "error" in report else 0


if __name__ == "__main__":
    sys.exit(main())
