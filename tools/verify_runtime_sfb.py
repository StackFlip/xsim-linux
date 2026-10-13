#!/usr/bin/env python3
"""Verify original CALayer pixels through original platform7 IOSurface and SFB.

The standalone client runs in the explicitly selected parent host domain.
This component check does not prove a Simulator child domain or SpringBoard.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid

from PIL import Image
from build_apple_surface_probe import ROOT
from build_runtime_sfb_probe import SFB
from verify_native_display import APPLE, guest


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_snapshot(args: argparse.Namespace) -> dict:
    snapshot = json.loads(args.snapshot.read_text())
    if snapshot.get("container") != "xsim-display" or snapshot.get("installed") is not True:
        raise ValueError("Use the installed display snapshot from prepare_display_native.py")
    if snapshot.get("prefix") != args.prefix or Path(snapshot["overlay"]).resolve() != args.overlay:
        raise ValueError("Snapshot prefix/overlay do not match this invocation")
    paths = {name: "/usr/libexec/darling/usr/lib/system/" + name for name in
             ("libsystem_kernel.dylib", "libsystem_pthread.dylib", "libsystem_platform.dylib", "libxsim_kernel.dylib")}
    paths.update({"dyld": "/usr/libexec/darling/usr/lib/dyld", "darlingserver": "/usr/bin/darlingserver",
                  "libxsim_kernel_sim.dylib": str(args.overlay / "usr/lib/system/libxsim_kernel.dylib"),
                  "libsystem_sim_kernel.dylib": str(args.overlay / "usr/lib/system/libsystem_sim_kernel.dylib")})
    for name in paths:
        item = snapshot["files"][name]
        if sha256(Path(item["snapshot"])) != item["sha256"]:
            raise ValueError(f"Frozen display artifact changed: {name}")
    command = ["docker", "exec", "xsim-display", "sha256sum", *paths.values()]
    result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=10)
    subprocess.run(["docker", "exec", "xsim-display", "test", "-x", "/usr/bin/darlingserver"], check=True, timeout=5)
    lines = result.stdout.splitlines()
    if len(lines) != len(paths):
        raise ValueError("Installed-provider hash check returned an incomplete result")
    checked = {}
    for name, path, line in zip(paths, paths.values(), lines, strict=True):
        value, actual_path = line.split(maxsplit=1)
        if actual_path != path or value != snapshot["files"][name]["sha256"]:
            raise ValueError(f"Installed display artifact differs from the snapshot: {name}")
        checked[name] = {"path": path, "sha256": value}
    return {"command": command, "checked": checked}


def wait_ready(process: subprocess.Popen, log: Path, marker: str, timeout: float = 25) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if marker in log.read_text():
            return
        if process.poll() is not None:
            raise RuntimeError(f"Process exited before {marker!r}; inspect {log}")
        time.sleep(.05)
    raise TimeoutError(f"Process did not report {marker!r}; inspect {log}")


def verify(args: argparse.Namespace) -> dict:
    args.output.mkdir(parents=True, exist_ok=True)
    (args.device / "tmp").mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    token = uuid.uuid4().hex[:12]
    socket = ROOT / f".cache/rsfb-{token}.sock"
    if len(guest(socket).encode()) >= 104:
        raise ValueError("Darwin Unix socket path is too long")
    build = args.host_build
    shmem_build = build if (build / "XsimXPCShmem.dylib").exists() else ROOT / ".cache/native-xpc-shmem"
    client_build = args.client_build
    run = ROOT / ".cache/native-display-runs" / token
    run.mkdir(parents=True)
    # Unique executable paths let cleanup target only this invocation's
    # Darwin children. The long-running service has no original-client exit RPC.
    copies = {}
    for name, binary in (("server", "iosurface-remote-server"), ("listener", "sfb-listener"),
                         ("client", "runtime-sfb-probe-sim")):
        target = run / binary
        shutil.copy2((client_build if name == "client" else args.host_build) / binary, target)
        copies[name] = target
    client_manifest = json.loads((client_build / "runtime-sfb-probe-manifest.json").read_text())
    if sha256(copies["client"]) != client_manifest["executable_sha256"]:
        raise ValueError("Original component probe differs from its build manifest")
    images = client_manifest["images"]
    for name, item in images.items():
        if sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"Original Apple image changed since the probe build: {name}")
    host = ["docker", "exec", "--env", "DPREFIX=" + args.prefix, "xsim-display",
            "timeout", "--kill-after=5", "150", "darling", "shell", "env", "DYLD_FORCE_FLAT_NAMESPACE=1"]
    listener_injections = [build / name for name in ("XsimLog.dylib", "XsimWeakMap.dylib", "XsimFence.dylib", "XsimUlock.dylib")]
    client_injections = [shmem_build / "XsimXPCShmemSim.dylib", args.iosurface_host_bridge]
    server_injections = [build / "XsimUlock.dylib", shmem_build / "XsimXPCShmem.dylib"]
    home, overlay = guest(args.device), guest(args.overlay)
    commands = {
        "viewer": [str(args.viewer), "--socket", str(socket), "--save-frame", str(args.output / "frame.png"),
                   "--report", str(args.output / "frame.json"), "--exit-after-frame", "--timeout", "130"],
        "server": host + ["DYLD_INSERT_LIBRARIES=" + ":".join(map(guest, server_injections)),
                          guest(copies["server"]), "--service", "com.apple.IOSurface.Remote"],
        "listener": host + ["DYLD_INSERT_LIBRARIES=" + ":".join(map(guest, listener_injections)),
                            "DYLD_FRAMEWORK_PATH=" + guest(build), "SIMULATOR_FRAMEBUFFER_FRAMEWORK=1",
                            guest(copies["listener"]), "com.apple.CoreSimulator.SimFramebufferServer", guest(socket),
                            "--diagnostic", "--frames", "1", "--apple-library", guest(APPLE)],
        "client": ["docker", "exec", "--env", "DPREFIX=" + args.prefix, "xsim-display", "timeout", "--kill-after=5",
                   "110", "darling", "shell", "env", "DYLD_ROOT_PATH=" + overlay, "IPHONE_SIMULATOR_ROOT=" + overlay,
                   "SIMULATOR_ROOT=" + overlay, "HOME=" + home, "CFFIXED_USER_HOME=" + home,
                   "SIMULATOR_SHARED_RESOURCES_DIRECTORY=" + home, "IPHONE_SHARED_RESOURCES_DIRECTORY=" + home,
                   "TMPDIR=" + home + "/tmp/", "XSIM_IOSURFACE_HOST_BRIDGE=1", "DYLD_PRINT_INTERPOSING=1",
                   "DYLD_INSERT_LIBRARIES=" + ":".join(map(guest, client_injections)), guest(copies["client"]),
                   "/System/Library/Frameworks/IOSurface.framework/IOSurface", guest(SFB),
                   "/System/Library/Frameworks/QuartzCore.framework/QuartzCore",
                   "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", "/usr/lib/system/libxpc.dylib"],
    }
    report = {"passed": False, "commands": commands, "namespace": "explicit standalone parent host domain",
              "provider_snapshot": {"path": str(args.snapshot), "sha256": sha256(args.snapshot)},
              "apple_images": images, "host_sfb_sha256": sha256(APPLE),
              "artifact_sha256": {str(p): sha256(p) for p in [args.viewer, *copies.values(), *client_injections, *server_injections, *listener_injections]},
              "original_iosurface_allocation_verified": False, "original_calayer_pixels_verified": False,
              "original_platform7_sfb_verified": False, "consumer_reuse_fence_verified": False,
              "normal_client_cleanup_verified": False, "remote_release_verified": False,
              "springboard_pixels_verified": False, "original_swcontext_pixels_verified": False,
              "simulator_boot_verified": False, "diagnostic": True}
    (args.output / "commands.json").write_text(json.dumps(report, indent=2) + "\n")
    if args.plan_only:
        report["plan_only"] = True
        return report
    for name in ("frame.png", "frame.json"):
        (args.output / name).unlink(missing_ok=True)
    processes, logs, exits = {}, {}, {}
    cleanup = []
    failure = None
    try:
        report["installed_provider_check"] = check_snapshot(args)
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "xcb"
        for name in ("viewer", "server", "listener", "client"):
            logs[name] = (args.output / f"{name}.log").open("w")
            processes[name] = subprocess.Popen(commands[name], stdout=logs[name], stderr=subprocess.STDOUT, env=env)
            if name == "viewer":
                deadline = time.monotonic() + 10
                while not socket.exists():
                    if processes[name].poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("Qt did not create its receiving socket")
                    time.sleep(.05)
            elif name == "server":
                wait_ready(processes[name], args.output / "server.log", "IOSurface.Remote ready")
            elif name == "listener":
                wait_ready(processes[name], args.output / "listener.log", "presentation listener ready")
        exits["client"] = processes["client"].wait(timeout=120)
        if exits["client"]:
            raise RuntimeError(f"Original component client exited {exits['client']}")
        for name in ("listener", "viewer"):
            exits[name] = processes[name].wait(timeout=15)
        # Original IOSurface release is asynchronous. Observe its actual RPC
        # before terminating the host daemon owned by this invocation.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if "IOSurface.Remote method=3 result=0x0 allocations=0" in (args.output / "server.log").read_text():
                break
            time.sleep(.05)
    except (RuntimeError, subprocess.SubprocessError, OSError, ValueError, TimeoutError) as error:
        failure = str(error)
    finally:
        for name, path in copies.items():
            if name not in processes:
                continue
            pattern = "^" + re.escape(guest(path)) + "( |$)"
            command = ["docker", "exec", "xsim-display", "pkill", "-TERM", "-f", pattern]
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            cleanup.append({"process": name, "command": command, "exit": result.returncode})
        for name, process in processes.items():
            if process.poll() is None:
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill(); process.wait(timeout=3)
            exits[name] = process.returncode
        for log in logs.values():
            log.close()
        socket.unlink(missing_ok=True)
    client_text = (args.output / "client.log").read_text() if "client" in logs else ""
    server_text = (args.output / "server.log").read_text() if "server" in logs else ""
    listener_text = (args.output / "listener.log").read_text() if "listener" in logs else ""
    originals_verified = all(f"UUID={item['intel_uuid']}" in client_text for item in images.values())
    report["original_iosurface_allocation_verified"] = originals_verified and "Original IOSurface allocation mapped:" in client_text
    report["original_calayer_pixels_verified"] = originals_verified and "Original CALayer rendered 256 pixels into original IOSurface; mismatches=0" in client_text
    report["consumer_reuse_fence_verified"] = "Original platform7 SFB presented the Apple-rendered component and received its reuse fence" in client_text
    report["normal_client_cleanup_verified"] = exits.get("client") == 0 and "Original platform7 SFB/CALayer normal cleanup completed" in client_text
    report["remote_release_verified"] = "IOSurface.Remote method=3 result=0x0 allocations=0" in server_text
    report["original_platform7_sfb_verified"] = originals_verified and report["consumer_reuse_fence_verified"] and "Apple SFB swapchain destroyed" in listener_text and "Apple SFB client teardown observed" in listener_text
    mismatches = None
    if (args.output / "frame.png").exists():
        image = Image.open(args.output / "frame.png").convert("RGBA")
        mismatches = 256 if image.size != (16, 16) else sum(
            image.getpixel((x, y)) != ((0, 0, 255, 255) if 4 <= x < 12 and 4 <= y < 12 else (255, 0, 0, 255))
            for y in range(16) for x in range(16))
    receipt = json.loads((args.output / "frame.json").read_text()) if (args.output / "frame.json").exists() else {}
    receipt_ok = receipt.get("diagnostic") is True and receipt.get("simulator_boot_verified") is False and receipt.get("received_frames") == 1
    report.update({"process_exits": exits, "cleanup": cleanup, "failure": failure,
                   "independent_png_pixel_mismatches": mismatches, "qt_receipt_valid": receipt_ok,
                   "host_daemon_shutdown": "explicit TERM after observing original release; not a normal server exit",
                   "elapsed_seconds": time.monotonic() - started})
    checks = ("original_iosurface_allocation_verified", "original_calayer_pixels_verified", "consumer_reuse_fence_verified",
              "normal_client_cleanup_verified", "remote_release_verified", "original_platform7_sfb_verified")
    report["passed"] = failure is None and all(report[name] for name in checks) and mismatches == 0 and receipt_ok and all(exits.get(name) == 0 for name in ("client", "listener", "viewer"))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--overlay", type=Path, required=True)
    parser.add_argument("--device", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/evidence/original-runtime-sfb")
    parser.add_argument("--viewer", type=Path, default=ROOT / ".cache/native-display-build/xsim-display")
    parser.add_argument("--host-build", type=Path, default=ROOT / ".cache/native-display",
                        help="IOSurface.Remote/SFB host artifacts with genuine per-user registration")
    parser.add_argument("--client-build", type=Path, default=ROOT / ".cache/native-display",
                        help="separately staged original component probe and build manifest")
    parser.add_argument("--iosurface-host-bridge", type=Path, default=ROOT / ".cache/native-display/XsimIOSurfaceHostSim.dylib",
                        help="separately staged explicit parent-bootstrap-port adapter")
    parser.add_argument("--plan-only", action="store_true", help="write reviewable commands without starting any process")
    args = parser.parse_args()
    for name in ("overlay", "device", "snapshot", "output", "viewer", "host_build", "client_build", "iosurface_host_bridge"):
        setattr(args, name, getattr(args, name).resolve())
    if not args.prefix.startswith("/mnt/DATA/xsim-linux-cache/display-") or not args.overlay.name.startswith("display-") or not args.device.name.startswith("display-"):
        parser.error("Only independently owned display prefixes, overlays and devices are permitted")
    report = verify(args)
    (args.output / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("passed", "original_calayer_pixels_verified", "original_platform7_sfb_verified")}))
    raise SystemExit(0 if report.get("plan_only") or report["passed"] else 1)


if __name__ == "__main__":
    main()
