#!/usr/bin/env python3
"""Verify actual Qt interactions reach the original Apple Indigo decoder."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import time
from build_apple_surface_probe import ROOT
from build_indigo_probe import HID
from verify_native_display import guest
from verify_runtime_sfb import check_snapshot

def wait_text(path: Path, text: str, process: subprocess.Popen, seconds: float = 35) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if path.exists() and text in path.read_text(): return
        if process.poll() is not None: raise RuntimeError(f"Process exited before {text}: {path.read_text()}")
        time.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for {text}: {path.read_text()}")

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=ROOT / ".cache/evidence/qt-indigo-original")
    parser.add_argument("--xvfb", action="store_true", help="Use an owned X11 server with real XTEST event delivery")
    parser.add_argument("--disconnect-check", action="store_true", help="Close Qt while a key and finger are held and verify real release events")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/display-native-prefix-v1")
    parser.add_argument("--overlay", type=Path, default=ROOT / ".cache/large/display-native-overlay-v1")
    parser.add_argument("--device", type=Path, default=ROOT / ".cache/large/display-native-device-v1")
    parser.add_argument("--snapshot", type=Path, default=ROOT / ".cache/large/display-native-provider-v1/snapshot.json")
    parser.add_argument("--build", type=Path, default=ROOT / ".cache/native-display")
    args = parser.parse_args(); evidence = args.evidence.resolve(); evidence.mkdir(parents=True, exist_ok=True)
    if not args.prefix.startswith("/mnt/DATA/xsim-linux-cache/display-") or not args.overlay.name.startswith("display-") or not args.device.name.startswith("display-"):
        parser.error("Use an independently owned display prefix, overlay and device")
    args.overlay, args.snapshot, args.device, args.build = (path.resolve() for path in (args.overlay, args.snapshot, args.device, args.build))
    installed_check = check_snapshot(args)
    (args.device / "tmp").mkdir(parents=True, exist_ok=True)
    display_path, input_path = ROOT / ".cache/qt-indigo-frame.sock", ROOT / ".cache/qt-indigo-input.sock"
    for path in (display_path, input_path):
        if path.exists(): path.unlink()
    environment = {**os.environ, "DISPLAY": os.environ.get("DISPLAY", ":1"), "QT_QPA_PLATFORM": "xcb", "QT_XCB_NO_XI2": "1"}
    xserver = None
    if args.xvfb:
        xserver = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "800x1000x24", "-nolisten", "tcp"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        number = xserver.stdout.readline().strip()
        if not number.isdecimal(): raise RuntimeError("Owned Xvfb failed to allocate a display")
        environment["DISPLAY"] = ":" + number
    common = ["docker", "exec", "--env", "DPREFIX=" + args.prefix, "xsim-display", "timeout", "--kill-after=5", "60", "darling", "shell"]
    overlay = guest(args.overlay)
    home = guest(args.device)
    env = ["env", "DYLD_ROOT_PATH=" + overlay, "IPHONE_SIMULATOR_ROOT=" + overlay, "SIMULATOR_ROOT=" + overlay,
           "HOME=" + home, "CFFIXED_USER_HOME=" + home, "SIMULATOR_SHARED_RESOURCES_DIRECTORY=" + home,
           "IPHONE_SHARED_RESOURCES_DIRECTORY=" + home, "TMPDIR=" + home + "/tmp/"]
    commands = {"viewer": [str(ROOT / ".cache/native-display-build/xsim-display"), "--socket", str(display_path), "--input-socket", str(input_path), "--report", str(evidence / "frame.json")],
                "host": common + [guest(args.build / "indigo-input-bridge"), guest(input_path), "5"],
                "client": common + env + [guest(args.build / "indigo-runtime-probe-sim"), "/Volumes/SystemRoot" + str(HID.resolve()), "/System/Library/Frameworks/IOKit.framework/IOKit", "5"]}
    if args.disconnect_check:
        commands["host"][-1] = "0"  # Continuous until actual Qt EOF.
        commands["client"][-1] = "4"  # Down key/finger, cleanup finger/key up.
    processes = {}; files = {}; actions = []; started = time.monotonic(); error = None
    try:
        for name in ("viewer", "host", "client"):
            files[name] = (evidence / f"{name}.log").open("w")
            processes[name] = subprocess.Popen(commands[name], stdout=files[name], stderr=subprocess.STDOUT, env=environment)
            if name == "viewer":
                end = time.monotonic() + 5
                while not display_path.exists() or not input_path.exists():
                    if processes[name].poll() is not None or time.monotonic() > end: raise RuntimeError("Qt sockets did not appear")
                    time.sleep(0.02)
                # A plainly marked transport fixture establishes the real
                # viewport geometry. It is not claimed as an Apple frame.
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as frame:
                    frame.connect(str(display_path))
                    frame.sendall(struct.pack("<IIIIQIIIIQ", 0x46535358, 1, 48, 1, 1, 16, 16, 64, 0x42475241, 1024) + bytes((64, 64, 64, 255)) * 256)
            if name == "host": wait_text(evidence / "host.log", "registration listener ready", processes[name])
        wait_text(evidence / "viewer.log", "Darwin Indigo input sender connected", processes["viewer"])
        window = subprocess.check_output(["xdotool", "search", "--all", "--onlyvisible", "--pid", str(processes["viewer"].pid),
                                          "--name", "^IOSurface transport diagnostic$"], env=environment, text=True, timeout=5).splitlines()[0]
        owner = subprocess.check_output(["xdotool", "getwindowpid", window], env=environment, text=True, timeout=5).strip()
        if owner != str(processes["viewer"].pid): raise RuntimeError("Input target is not our Qt viewer")
        geometry = dict(line.split("=", 1) for line in subprocess.check_output(["xdotool", "getwindowgeometry", "--shell", window], env=environment, text=True).splitlines())
        width, height = int(geometry["WIDTH"]), int(geometry["HEIGHT"])
        fitted = min(width, height); top = (height - fitted) // 2; left = (width - fitted) // 2
        def action(*arguments: str) -> None:
            command = ["xdotool", *arguments]; subprocess.run(command, check=True, env=environment, timeout=5); actions.append(command); time.sleep(0.1)
        action("windowfocus", "--sync", window)
        if top > 10:
            action("mousemove", "--window", window, "5", "5")
            action("mousedown", "1"); action("mouseup", "1")
        action("keydown", "a") if args.disconnect_check else action("key", "a")
        action("mousemove", "--window", window, str(left + fitted // 4), str(top + fitted // 4))
        action("mousedown", "1")
        if args.disconnect_check:
            wait_text(evidence / "host.log", "sequence=2 type=1 state=1", processes["host"], 5)
            processes["viewer"].terminate()
            processes["viewer"].wait(timeout=5)
            # Restore the owned X server's physical state only after Qt has
            # closed. Those XTEST releases cannot become Qt input packets.
            action("keyup", "a"); action("mouseup", "1")
        else:
            action("mousemove", "--window", window, str(left + 3 * fitted // 4), str(top + 3 * fitted // 4))
            action("mouseup", "1")
        for name in ("client", "host"): processes[name].wait(timeout=25)
    except Exception as caught: error = str(caught)
    finally:
        for name, process in processes.items():
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=10)
                except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
        for file in files.values(): file.close()
        if xserver is not None: xserver.terminate(); xserver.wait(timeout=5)
    host_log = (evidence / "host.log").read_text() if "host" in files else ""
    client_log = (evidence / "client.log").read_text() if "client" in files else ""
    host_exit = processes["host"].returncode if "host" in processes else None
    client_exit = processes["client"].returncode if "client" in processes else None
    delivered, records = (2, 4) if args.disconnect_check else (5, 6)
    passed = error is None and host_exit == client_exit == 0 and f"delivered={delivered}" in host_log and client_log.count("decoder live touch") == records and \
             "usage4 down=1" in client_log and "usage4 down=0" in client_log and "range=0 touch=0" in client_log
    report = {"passed": passed, "error": error, "host_exit": host_exit, "client_exit": client_exit,
              "actual_qt_keyboard_and_pointer_verified": passed, "actual_mach_input_verified": passed, "original_indigo_decoder_verified": passed,
              "original_hid_system_registration_verified": False, "application_input_verified": False, "genuine_ios_frame_verified": False,
              "simulator_boot_verified": False, "viewport_frame": "explicitly marked Linux transport fixture", "commands": commands, "actions": actions,
              "X11_display": environment["DISPLAY"], "owned_Xvfb": args.xvfb, "Qt_input_injection": "XTEST/xdotool", "production_wayland_input_verified": False,
              "held_input_release_after_actual_qt_disconnect_verified": passed and args.disconnect_check,
              "artifact_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in
                                  (ROOT / ".cache/native-display-build/xsim-display", args.build / "indigo-input-bridge", args.build / "indigo-runtime-probe-sim")},
              "installed_provider_check": installed_check,
              "provider_snapshot": {"path": str(args.snapshot), "sha256": hashlib.sha256(args.snapshot.read_bytes()).hexdigest()},
              "elapsed_seconds": time.monotonic() - started}
    (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("passed", "error", "host_exit", "client_exit", "elapsed_seconds")}))
    raise SystemExit(0 if passed else 1)

if __name__ == "__main__": main()
