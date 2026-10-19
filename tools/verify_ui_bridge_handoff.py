#!/usr/bin/env python3
"""Run the frozen UI-bridge handoff in the owned display container's standalone domain.

Order: preflight hashes, Qt receiver, managed IOSurface/SFB/Indigo hosts, the
platform-7 probe through the per-user context exec helper, Qt frame readback,
continuous-bridge re-registration, managed removal, server survival, next Mach
callback. Every command is recorded with exit code, output and elapsed time.
With --qt-input, the production continuous Indigo bridge replaces the finite
sender and actual Qt XTEST events must reach the original HID callbacks.
This is a component result in the explicit parent host domain, not a child
launchd_sim domain, SpringBoard, GUI or Simulator boot.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
from pathlib import Path
import os
import re
import subprocess
import time
import uuid

from build_apple_surface_probe import ROOT
from build_indigo_probe import HID
from build_runtime_sfb_probe import SFB
from run_simulator_bootstrap import verify_snapshot
from verify_native_display import APPLE, guest
from sfb_mode_configuration import load_mode_configuration, mode_arguments

LARGE = Path("/mnt/DATA/xsim-linux-cache")
EXPECTED_PAYLOAD_SHA256_PREFIX = "5e446768"  # prior accepted 16x16 red/blue CALayer frame
EXPECTED_RGBA_SHA256_PREFIX = "81f61f2b"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class Runner:
    def __init__(self, evidence: Path):
        self.evidence = evidence
        self.records = []

    def run(self, phase: str, command: list[str], bound: float = 60, env: dict | None = None) -> dict:
        started = time.monotonic()
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=bound, env=env)
            code, out, err = result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired as error:
            code = None
            out = (error.stdout or b"").decode(errors="replace") if isinstance(error.stdout, bytes) else (error.stdout or "")
            err = (error.stderr or b"").decode(errors="replace") if isinstance(error.stderr, bytes) else (error.stderr or "")
        record = {"phase": phase, "command": command, "exit_code": code, "stdout": out, "stderr": err,
                  "elapsed_seconds": time.monotonic() - started, "utc": utc()}
        self.records.append(record)
        (self.evidence / f"{phase}.json").write_text(json.dumps(record, indent=2) + "\n")
        return record


def wait_marker(path: Path, marker: str, timeout: float, process: subprocess.Popen | None = None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and marker in path.read_text(errors="replace"):
            return True
        if process is not None and process.poll() is not None:
            return False
        time.sleep(0.1)
    return False


def qt_input_probe(runner, command, seconds, processes, environment):
    """Drive the actual Qt window after the original HID consumer registers."""
    evidence = runner.evidence
    started = time.monotonic()
    stdout = evidence / "probe.stdout"
    stderr = evidence / "probe.stderr"
    with stdout.open("w") as out, stderr.open("w") as err:
        process = subprocess.Popen(command, stdout=out, stderr=err)
        processes["probe"] = process
        try:
            if not wait_marker(stdout, "indigo_registration=1", seconds, process):
                raise RuntimeError("Original HID consumer did not register before Qt input")
            viewer = processes["viewer"]
            if not wait_marker(evidence / "viewer.log", "Darwin Indigo input sender connected", 10, viewer):
                raise RuntimeError("Production Indigo bridge did not connect to Qt")
            found = runner.run("qt-window", ["xdotool", "search", "--all", "--onlyvisible", "--pid",
                               str(viewer.pid), "--name", "^iOS runtime display$"], 5, environment)
            if found["exit_code"] != 0 or not found["stdout"].strip():
                raise RuntimeError("Original CALayer component frame has no owned Qt window")
            window = found["stdout"].splitlines()[0]
            owner = runner.run("qt-window-owner", ["xdotool", "getwindowpid", window], 5, environment)
            if owner["exit_code"] != 0 or owner["stdout"].strip() != str(viewer.pid):
                raise RuntimeError("Input target is not the owned Qt receiver")
            geometry = runner.run("qt-window-geometry", ["xdotool", "getwindowgeometry", "--shell", window], 5, environment)
            fields = dict(line.split("=", 1) for line in geometry["stdout"].splitlines())
            width, height = int(fields["WIDTH"]), int(fields["HEIGHT"])
            fitted = min(width, height)  # The original component frame is square.
            x, y = (width - fitted) // 2 + fitted // 4, (height - fitted) // 2 + 3 * fitted // 4
            actions = [("focus", ["windowfocus", "--sync", window]),
                       ("key-down", ["keydown", "a"]), ("key-up", ["keyup", "a"]),
                       ("pointer-position", ["mousemove", "--window", window, str(x), str(y)]),
                       ("pointer-down", ["mousedown", "1"]), ("pointer-up", ["mouseup", "1"])]
            for phase, arguments in actions:
                action = runner.run("qt-" + phase, ["xdotool", *arguments], 5, environment)
                if action["exit_code"] != 0:
                    raise RuntimeError("Qt XTEST action failed: " + phase)
            process.wait(timeout=seconds + 10)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=5)
    record = {"phase": "probe", "command": command, "exit_code": process.returncode,
              "stdout": stdout.read_text(), "stderr": stderr.read_text(),
              "elapsed_seconds": time.monotonic() - started, "utc": utc()}
    runner.records.append(record)
    (evidence / "probe.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handoff", type=Path, default=LARGE / "display-ui-bridge-handoff-v1")
    parser.add_argument("--managed-launcher", type=Path, help="launchctl-context from a separate frozen snapshot")
    parser.add_argument("--probe", type=Path, help="platform-7 diagnostic from a separate frozen snapshot")
    parser.add_argument("--host-mode-configuration", type=Path,
                        help="Explicit measured mode JSON; defaults to the frozen handoff's configuration")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/display-native-prefix-ctl-v6")
    parser.add_argument("--overlay", type=Path, default=LARGE / "display-native-overlay-ctl-v6")
    parser.add_argument("--device", type=Path, default=LARGE / "display-native-device-ctl-v6")
    parser.add_argument("--provider", type=Path, default=LARGE / "display-native-provider-ctl-v6/snapshot.json")
    parser.add_argument("--evidence", type=Path, default=ROOT / ".cache/evidence/display-ui-bridge-handoff-v1")
    parser.add_argument("--run-id", default="UIBridgeV1")
    parser.add_argument("--server-pid", type=int, default=45)
    parser.add_argument("--server-starttime", default="1225279")
    parser.add_argument("--next-mach-probe", type=Path, default=LARGE / "display-host-provider-v2a/dispatch-mach-source-probe")
    parser.add_argument("--probe-seconds", type=int, default=120)
    parser.add_argument("--qt-input", action="store_true",
                        help="Use Qt XTEST keyboard/pointer events and the production continuous Indigo bridge")
    parser.add_argument("--xvfb", action="store_true", help="Use an owned X server for --qt-input")
    parser.add_argument("--require-pointer-up", action="store_true", help="Require the original HID digitizer release callback too")
    args = parser.parse_args()
    if args.xvfb and not args.qt_input:
        parser.error("--xvfb requires --qt-input")
    if args.require_pointer_up and not args.qt_input:
        parser.error("--require-pointer-up requires --qt-input")
    if not args.prefix.startswith("/mnt/DATA/xsim-linux-cache/display-"):
        parser.error("this tool may run only an owned display prefix")
    handoff, overlay, device, evidence = (getattr(args, n).resolve() for n in ("handoff", "overlay", "device", "evidence"))
    evidence.mkdir(parents=True, exist_ok=True)
    (device / "tmp").mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    runner = Runner(evidence)
    report = {"tool": "verify_ui_bridge_handoff", "run_id": args.run_id, "container": "xsim-display", "prefix": args.prefix,
              "overlay": str(overlay), "device": str(device), "namespace": "explicit standalone parent host domain",
              "passed": False, "failure": None, "utc_started": utc(),
              "simulator_boot_verified": False, "springboard_frame_verified": False, "application_input_verified": False,
              "backboardd_verified": False, "child_domain_verified": False}
    docker_root = ["docker", "exec", "--user", "root", "xsim-display"]
    darling = ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + args.prefix, "xsim-display",
               "timeout", "--kill-after=5", "60", "darling", "shell"]
    token = uuid.uuid4().hex[:8]
    frame_socket = ROOT / f".cache/ubh-{token}-frame.sock"
    input_socket = ROOT / f".cache/ubh-{token}-input.sock"
    labels = {name: f"org.xsim.display.{args.run_id}.{name}" for name in ("IOSurface", "SFB", "Indigo", "IndigoBridge")}
    processes: dict[str, subprocess.Popen] = {}
    xserver = None
    submitted = []
    try:
        # Preflight: frozen handoff, installed provider, original images, server identity.
        snapshot = verify_snapshot(handoff)
        report["handoff_snapshot"] = {"path": str(handoff / "snapshot.json"), "sha256": sha256(handoff / "snapshot.json"),
                                      "payloads": len(snapshot["files"])}
        manifest = json.loads((handoff / "ui-bridge-manifest.json").read_text())
        mode_path = args.host_mode_configuration or handoff / "host-mode-configuration.json"
        host_mode_configuration = load_mode_configuration(mode_path)
        report["host_mode_configuration"] = {"path": str(mode_path), "sha256": sha256(mode_path),
                                             "configuration": host_mode_configuration}
        client_probe = args.probe.resolve() if args.probe else handoff / "ui-bridge-probe-sim"
        if args.probe:
            probe_snapshot = verify_snapshot(client_probe.parent)
            probe_sha = probe_snapshot["files"][client_probe.name]
            report["diagnostic_probe"] = {"path": str(client_probe), "sha256": probe_sha,
                                           "snapshot_sha256": sha256(client_probe.parent / "snapshot.json")}
        managed_launcher = args.managed_launcher.resolve() if args.managed_launcher else handoff / "launchctl-context"
        if args.managed_launcher:
            launcher_snapshot = verify_snapshot(managed_launcher.parent)
            launcher_sha = launcher_snapshot["files"][managed_launcher.name]
            report["managed_launcher"] = {"path": str(managed_launcher), "sha256": launcher_sha,
                                           "snapshot_sha256": sha256(managed_launcher.parent / "snapshot.json")}
        provider = json.loads(args.provider.read_text())["files"]
        report["provider_snapshot"] = {"path": str(args.provider), "sha256": sha256(args.provider)}
        expected = {"/usr/libexec/darling/usr/lib/system/" + n: provider[n]["sha256"] for n in
                    ("libsystem_kernel.dylib", "libsystem_pthread.dylib", "libsystem_platform.dylib", "libxsim_kernel.dylib")}
        expected.update({"/usr/libexec/darling/sbin/launchd": provider["host-launchd"]["sha256"],
                         "/usr/libexec/darling/usr/lib/dyld": provider["dyld"]["sha256"],
                         "/usr/bin/darlingserver": provider["darlingserver"]["sha256"]})
        if "mldr" in provider:
            expected["/usr/libexec/darling/usr/libexec/darling/mldr"] = provider["mldr"]["sha256"]
        for source, dest in (("libxsim_kernel_sim.dylib", "libxsim_kernel.dylib"), ("libsystem_sim_kernel.dylib", "libsystem_sim_kernel.dylib")):
            expected[str(overlay / "usr/lib/system" / dest)] = provider[source]["sha256"]
        for name, item in manifest["original_images"].items():
            path = item["path"].replace(str(ROOT / ".cache/large/runtime26-mount"), "/ios-mount-root").replace(str(ROOT / ".cache/large"), str(LARGE))
            expected[path] = item["sha256"]
        for name in ("ui-bridge-probe-sim", "bootstrap-context-exec", "launchctl-context", "iosurface-remote-server", "sfb-listener",
                     "indigo-host-probe", "indigo-input-bridge", "XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib",
                     "XsimHIDHostSim.dylib", "XsimCASoftwareSim.dylib", "XsimXPCStringWire.dylib"):
            expected[str(handoff / name)] = snapshot["files"][name]
        if args.managed_launcher:
            expected[str(managed_launcher)] = launcher_sha
        if args.probe:
            expected[str(client_probe)] = probe_sha
        record = runner.run("preflight-hashes", docker_root + ["sha256sum", *expected], 120)
        actual = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in record["stdout"].splitlines()}
        if record["exit_code"] != 0 or actual != expected:
            raise RuntimeError("Installed provider, original image or handoff hashes differ from the frozen expectations")
        report["preflight_hashes"] = expected
        dmg = evidence / "runtime-image-sha256.txt"
        report["original_runtime_image"] = {"path": "/runtime-image.dmg", "sha256_record": str(dmg),
                                            "sha256": dmg.read_text().split()[0] if dmg.exists() and dmg.read_text().strip() else "pending"}
        before = runner.run("server-before", docker_root + ["cat", f"/proc/{args.server_pid}/stat"], 10)
        if before["exit_code"] != 0 or before["stdout"].split(") ", 1)[1].split()[19] != args.server_starttime:
            raise RuntimeError("Owned server identity differs from the expected PID/starttime")
        runner.run("processes-before", docker_root + ["ps", "-eo", "pid,uid,args"], 10)
        # Qt receiver on Linux.
        viewer_command = [str(handoff / "xsim-display"), "--socket", str(frame_socket), "--input-socket", str(input_socket),
                          "--save-frame", str(evidence / "frame.png"), "--report", str(evidence / "frame.json"),
                          "--timeout", str(args.probe_seconds + 60)]
        if not args.qt_input:
            viewer_command.append("--exit-after-frame")
        report["viewer_command"] = viewer_command
        env = dict(os.environ, QT_QPA_PLATFORM="xcb", QT_XCB_NO_XI2="1")
        if args.xvfb:
            xserver = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "800x1000x24", "-nolisten", "tcp"],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            number = xserver.stdout.readline().strip()
            if not number.isdecimal():
                raise RuntimeError("Owned X server did not allocate a display")
            env["DISPLAY"] = ":" + number
        report["input_route"] = {"production_continuous_bridge": args.qt_input, "XTEST": args.qt_input,
                                  "owned_Xvfb": args.xvfb, "DISPLAY": env.get("DISPLAY"),
                                  "namespace": "explicit parent host domain; child launchd_sim route unverified",
                                  "viewport": "original 16x16 CALayer component frame; no iOS screen"}
        logs = {"viewer": (evidence / "viewer.log").open("w")}
        processes["viewer"] = subprocess.Popen(viewer_command, stdout=logs["viewer"], stderr=subprocess.STDOUT, env=env)
        deadline = time.monotonic() + 15
        while not (frame_socket.exists() and input_socket.exists()):
            if processes["viewer"].poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("Qt receiver did not create its sockets")
            time.sleep(0.05)
        # Managed hosts, in the manifest order, through the frozen launcher.
        d = guest(handoff)
        launcher = [guest(managed_launcher), "submit"]
        host_env = ["XSIM_HOST_BOOTSTRAP_CONTEXT=inherited", "DYLD_FORCE_FLAT_NAMESPACE=1", "DYLD_FRAMEWORK_PATH=" + d]
        def submit(name: str, extra_env: list[str], argv: list[str]) -> None:
            log = evidence / f"{name}.log"
            log.unlink(missing_ok=True)
            command = darling + launcher + ["-l", labels[name], "-o", guest(log), "-e", guest(log), "--", "/usr/bin/env",
                                            *host_env, *extra_env, *argv]
            record = runner.run(f"submit-{name}", command, 70)
            if record["exit_code"] != 0:
                raise RuntimeError(f"Managed submit failed: {name}")
            submitted.append(name)
        submit("IOSurface", ["XSIM_HOST_XPC_STRING_WIRE=1",
                             f"DYLD_INSERT_LIBRARIES={d}/XsimUlock.dylib:{d}/XsimXPCShmem.dylib:{d}/XsimXPCStringWire.dylib"],
               [f"{d}/iosurface-remote-server", "--service", "com.apple.IOSurface.Remote"])
        if not wait_marker(evidence / "IOSurface.log", "IOSurface.Remote ready", 30):
            raise RuntimeError("IOSurface.Remote host did not report readiness")
        submit("SFB", ["SIMULATOR_FRAMEBUFFER_FRAMEWORK=1",
                       f"DYLD_INSERT_LIBRARIES={d}/XsimLog.dylib:{d}/XsimWeakMap.dylib:{d}/XsimFence.dylib:{d}/XsimUlock.dylib"],
               [f"{d}/sfb-listener", "com.apple.CoreSimulator.SimFramebufferServer", guest(frame_socket), "--runtime",
                *mode_arguments(host_mode_configuration), "--apple-library", guest(APPLE), "--trace-origin", "1"])
        if not wait_marker(evidence / "SFB.log", "presentation listener ready", 30):
            raise RuntimeError("SFB listener did not report readiness")
        indigo_name = "IndigoBridge" if args.qt_input else "Indigo"
        indigo_argv = [f"{d}/indigo-input-bridge", guest(input_socket)] if args.qt_input else [f"{d}/indigo-host-probe"]
        submit(indigo_name, ["XSIM_INDIGO_TRACE_ORIGIN=1"] if args.qt_input else [], indigo_argv)
        if not wait_marker(evidence / f"{indigo_name}.log", "registration listener ready", 30):
            raise RuntimeError("Indigo host probe did not report readiness")
        # The platform-7 probe through the per-user context helper.
        inserts = ":".join(f"{d}/{n}" for n in ("XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib", "XsimHIDHostSim.dylib", "XsimCASoftwareSim.dylib"))
        probe_command = ["docker", "exec", "--user", "root", "--env", "DPREFIX=" + args.prefix, "xsim-display",
                         "timeout", "--kill-after=5", str(args.probe_seconds), "darling", "shell", "env",
                         "SIMULATOR_HID_SYSTEM_MANAGER=" + guest(HID.parent), "SIMULATOR_FRAMEBUFFER_FRAMEWORK=" + guest(SFB),
                         "XSIM_UI_BRIDGE_REQUIRE_POINTER_UP=" + ("1" if args.require_pointer_up else "0"),
                         "XSIM_CA_SOFTWARE_RENDERER=1", f"{d}/bootstrap-context-exec", guest(overlay), guest(device), inserts,
                         guest(client_probe), "--parent-host-domain"]
        report["probe_command"] = probe_command
        probe = qt_input_probe(runner, probe_command, args.probe_seconds, processes, env) if args.qt_input else runner.run("probe", probe_command, args.probe_seconds + 15)
        (evidence / "probe.stdout").write_text(probe["stdout"])
        text = probe["stdout"]
        final = re.search(r"ui_bridge result (.*)", text)
        fields = dict(item.split("=", 1) for item in final.group(1).split()) if final else {}
        report["probe"] = {"exit_code": probe["exit_code"], "elapsed_seconds": probe["elapsed_seconds"], "result_line": final.group(0) if final else None,
                           "fields": fields,
                           "lookups": re.findall(r"ui_bridge lookup .*", text),
                           "callbacks": re.findall(r"ui_bridge hid callback=.*", text),
                           "stages": re.findall(r"ui_bridge stage=.*", text)}
        # Qt frame readback and listener provenance.
        frame_ok = wait_marker(evidence / "frame.json", "payload", 20)
        if args.qt_input:
            processes["viewer"].terminate()
        try:
            report["viewer_exit"] = processes["viewer"].wait(timeout=20)
        except subprocess.TimeoutExpired:
            report["viewer_exit"] = None
        frame = json.loads((evidence / "frame.json").read_text()) if frame_ok else {}
        report["frame"] = frame
        sfb_log = (evidence / "SFB.log").read_text(errors="replace")
        report["sfb_provenance"] = re.findall(r"SFB frame provenance: .*", sfb_log)
        indigo_log = (evidence / f"{indigo_name}.log").read_text(errors="replace")
        report["indigo_host"] = {"events_sent": len(re.findall(r"Qt input delivered as actual Indigo Mach event" if args.qt_input else r"Indigo actual Mach event delivered", indigo_log)),
                                 "digitizer_bytes_352": "bytes=352" in indigo_log, "log": indigo_log[-2000:]}
        if args.qt_input:
            callbacks = report["probe"]["callbacks"]
            inputs = (evidence / "viewer.log").read_text()
            input_ok = all(marker in text for marker in ("usage=4 down=1", "usage=4 down=0", "digitizer x=0.250000 y=0.750000 range=1 touch=1"))
            input_ok = input_ok and len(callbacks) >= 3 and inputs.count("Qt input emitted:") >= 3 and report["indigo_host"]["events_sent"] >= 3
            pointer_up = "digitizer x=0.250000 y=0.750000 range=0 touch=0" in text
            pointer_up = pointer_up and "callbacks_mask=15 callback_removed=1" in text
            if args.require_pointer_up:
                input_ok = input_ok and pointer_up and len(callbacks) >= 4 and report["indigo_host"]["events_sent"] >= 4
            report["original_pointer_up_callback_required"] = args.require_pointer_up
            report["original_pointer_up_callback_verified"] = pointer_up
            report["actual_qt_to_original_hid_callback_verified"] = input_ok
            report["original_hid_system_registration_verified"] = input_ok
            report["production_wayland_input_verified"] = False
            report["passed"] = bool(probe["exit_code"] == 0 and fields.get("passed") == "1" and frame_ok and input_ok)
        if not args.qt_input:
            # The managed launcher restarts an exited submit job, so the finite Indigo
            # host is removed explicitly before the continuous bridge registers.
            report["indigo_host"]["listener_ready_count"] = indigo_log.count("registration listener ready")
            remove_indigo = runner.run("remove-Indigo", darling + [guest(managed_launcher), "remove", labels["Indigo"]], 70)
            submitted.remove("Indigo")
            report["indigo_host"]["remove_exit_code"] = remove_indigo["exit_code"]
            absent_deadline = time.monotonic() + 20
            listing = None
            while time.monotonic() < absent_deadline:
                listing = subprocess.run(docker_root + ["ps", "-eo", "pid,uid,args"], capture_output=True, text=True, timeout=10).stdout
                if f"{d}/indigo-host-probe" not in listing:
                    break
                time.sleep(0.5)
            runner.run("processes-after-indigo-remove", docker_root + ["ps", "-eo", "pid,uid,args"], 10)
            report["indigo_host"]["absent_after_remove"] = listing is not None and f"{d}/indigo-host-probe" not in listing
            submit("IndigoBridge", [], [f"{d}/indigo-input-bridge", guest(input_socket)])
            report["continuous_bridge_reregistered"] = wait_marker(evidence / "IndigoBridge.log", "Continuous Indigo registration listener ready", 20)
            report["passed"] = bool(probe["exit_code"] == 0 and fields.get("passed") == "1" and fields.get("software_renderer") == "1"
                                    and fields.get("sfb_presentation") == "1" and fields.get("iosurface_remote") == "1"
                                    and fields.get("indigo_hid") == "1" and frame_ok and report["indigo_host"]["events_sent"] == 3
                                    and report["continuous_bridge_reregistered"])
    except (RuntimeError, subprocess.SubprocessError, OSError, ValueError, KeyError) as error:
        report["failure"] = repr(error)
    finally:
        for name in submitted:
            runner.run(f"remove-{name}", darling + [guest(managed_launcher), "remove", labels[name]], 70)
        pattern = "^" + re.escape(guest(handoff)) + "/(iosurface-remote-server|sfb-listener|indigo-host-probe|indigo-input-bridge)( |$)"
        runner.run("pkill-hosts", docker_root + ["pkill", "-TERM", "-f", pattern], 10)
        for name, process in processes.items():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=5)
        for log in logs.values() if "logs" in locals() else []:
            log.close()
        if xserver is not None:
            xserver.terminate(); xserver.wait(timeout=5)
        for socket in (frame_socket, input_socket):
            socket.unlink(missing_ok=True)
        after = runner.run("server-after", docker_root + ["cat", f"/proc/{args.server_pid}/stat"], 10)
        report["server"] = {"pid": args.server_pid, "expected_starttime": args.server_starttime,
                            "survived": after["exit_code"] == 0 and after["stdout"].split(") ", 1)[1].split()[19] == args.server_starttime
                            and after["stdout"].split(") ", 1)[1].split()[0] != "Z"}
        runner.run("processes-after", docker_root + ["ps", "-eo", "pid,uid,args"], 10)
        if report["server"]["survived"] and args.next_mach_probe.exists():
            nxt = runner.run("next-mach", darling + [guest(args.next_mach_probe)], 70)
            report["next_mach"] = {"exit_code": nxt["exit_code"], "elapsed_seconds": nxt["elapsed_seconds"]}
        report["records"] = [r["phase"] for r in runner.records]
        report["elapsed_seconds"] = time.monotonic() - started
        report["utc_finished"] = utc()
        (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": report["passed"], "failure": report["failure"], "probe_exit": report.get("probe", {}).get("exit_code"),
                      "result": report.get("probe", {}).get("result_line"), "server_survived": report.get("server", {}).get("survived"),
                      "elapsed_seconds": report["elapsed_seconds"]}, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
