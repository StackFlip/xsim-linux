#!/usr/bin/env python3
"""Verify genuine Apple SFB messages and Darwin IOSurface pixels in Linux Qt.

This is a display component check, not an iOS boot check. It uses the isolated
xsim-display container and an explicit Darling prefix; it never starts/stops
the kernel agent's container or changes supplied Apple files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
APPLE = ROOT / ".cache/large/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Frameworks/SimFramebuffer.framework/Versions/A/SimFramebuffer"


def guest(path: Path) -> str:
    """Map the repository or its large cache through our documented mounts."""
    path = path.resolve()
    if path.is_relative_to(Path("/mnt/DATA/xsim-linux-cache")):
        return "/Volumes/SystemRoot" + str(path)
    try:
        return "/Volumes/SystemRoot/workspace/" + str(path.relative_to(ROOT))
    except ValueError:
        raise ValueError(f"Path is outside the display container's mounts: {path}")


def verify(args: argparse.Namespace) -> dict:
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    socket = ROOT / f".cache/display-{uuid.uuid4().hex[:12]}.sock"
    if len(guest(socket).encode()) >= 104:
        raise ValueError("Darwin Unix socket path is too long")
    image = output / "frame.png"
    receipt = output / "frame.json"
    build = ROOT / ".cache/native-display"
    common = ["docker", "exec", "--env", f"DPREFIX={args.prefix}",
              args.container, "darling", "shell", "env",
              "DYLD_FORCE_FLAT_NAMESPACE=1", f"DYLD_INSERT_LIBRARIES={guest(build / 'XsimLog.dylib')}:{guest(build / 'XsimWeakMap.dylib')}:{guest(build / 'XsimFence.dylib')}:{guest(build / 'XsimUlock.dylib')}",
              f"DYLD_FRAMEWORK_PATH={guest(build)}", "SIMULATOR_FRAMEBUFFER_FRAMEWORK=1", "XSIM_WEAK_MAP_TRACE=1"]
    service = "com.apple.CoreSimulator.SimFramebufferServer" if args.public_client else "org.xsim.SFB." + uuid.uuid4().hex
    if args.cleanup:
        common.append("XSIM_SFB_CLEANUP=1")
    if args.fence_timeout_check:
        common.append("XSIM_SFB_FENCE_TIMEOUT_NS=5000000")
    viewer_cmd = [str(args.viewer), "--socket", str(socket), "--save-frame", str(image),
                  "--report", str(receipt), "--exit-after-frames", str(args.frames), "--timeout", "30"]
    listener_cmd = common + [guest(build / "sfb-listener"), service, guest(socket),
                            "--diagnostic", "--frames", str(args.frames), "--apple-library", guest(args.apple)]
    if args.fence_timeout_check:
        listener_cmd += ["--hold-fence-ms", "100"]
    producer_cmd = common + [guest(build / ("sfb-client-probe" if args.public_client else "sfb-present-probe")), guest(args.apple)]
    if not args.public_client:
        producer_cmd.append(service)
    else:
        producer_cmd.append(str(args.frames))
        if args.fences:
            producer_cmd.append("--fences")
    commands = {"viewer": viewer_cmd, "listener": listener_cmd, "producer": producer_cmd}
    processes: dict[str, subprocess.Popen] = {}
    logs = {}
    try:
        for name in ("viewer", "listener", "producer"):
            if name == "listener":
                deadline = time.monotonic() + 10
                while not socket.exists():
                    if processes["viewer"].poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("Qt did not create its receiving socket")
                    time.sleep(0.05)
            if name == "producer":
                deadline = time.monotonic() + 10
                while "listener ready" not in (output / "listener.log").read_text():
                    if processes["listener"].poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("Darwin listener did not register its Mach service")
                    time.sleep(0.05)
            logs[name] = (output / f"{name}.log").open("w")
            processes[name] = subprocess.Popen(commands[name], cwd=ROOT, stdout=logs[name],
                                                stderr=subprocess.STDOUT, env=os.environ.copy())
        producer_exit = processes["producer"].wait(timeout=35)
        expected_producer_exit = 10 if args.fence_timeout_check else 0
        if producer_exit != expected_producer_exit:
            raise RuntimeError(f"Producer failed with exit {producer_exit}; inspect {output}")
        exits = {"producer": producer_exit}
        for name in ("listener", "viewer"):
            exits[name] = processes[name].wait(timeout=35)
        if exits["listener"] or exits["viewer"]:
            raise RuntimeError(f"Component failed: {exits}; inspect {output}")
        received = Image.open(image).convert("RGBA")
        if received.size != (16, 16):
            raise RuntimeError(f"Unexpected diagnostic dimensions: {received.size}")
        mismatches = sum(received.getpixel((x, y)) != (127 + args.frames, y * 16, x * 16, 255)
                         for y in range(16) for x in range(16))
        if mismatches:
            raise RuntimeError(f"Independent PNG readback found {mismatches} incorrect pixels")
        metadata = json.loads(receipt.read_text())
        if not metadata.get("diagnostic") or metadata.get("simulator_boot_verified") is not False:
            raise RuntimeError("Diagnostic frame receipt made an invalid boot claim")
        if int(metadata.get("received_frames", 0)) != args.frames:
            raise RuntimeError("Qt did not receive the requested number of continuous frames")
        result = {"verified": True, "component": "Apple SFB + Darwin IOSurface + Linux Qt",
                  "apple_public_client": args.public_client, "pixels_checked": 256,
                  "frames_received": args.frames,
                  "surface_reuse_fences_verified": args.fences and not args.fence_timeout_check,
                  "same_surface_reuse_verified": args.fences and args.frames > 1 and not args.fence_timeout_check,
                  "fence_timeout_preserved": args.fence_timeout_check,
                  "normal_client_cleanup_verified": args.cleanup,
                  "pixel_mismatches": mismatches, "process_exits": exits,
                  "apple_library_sha256": hashlib.sha256(args.apple.read_bytes()).hexdigest(),
                  "diagnostic": True, "simulator_boot_verified": False,
                  "commands": commands, "frame": str(image), "receipt": str(receipt)}
        (output / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
        return result
    finally:
        for process in processes.values():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
        for log in logs.values():
            log.close()
        # Only this invocation's random socket path can be removed.
        socket.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="xsim-display")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/display-shm-prefix")
    parser.add_argument("--apple", type=Path, default=APPLE)
    parser.add_argument("--viewer", type=Path, default=ROOT / ".cache/native-display-build/xsim-display")
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/evidence/display-sfb")
    parser.add_argument("--public-client", action="store_true", help="also verify Apple's connection/display/swapchain control API")
    parser.add_argument("--frames", type=int, default=1, help="continuous presentations (1..16; requires --public-client above 1)")
    parser.add_argument("--fences", action="store_true", help="verify Apple's receive-right surface reuse fences")
    parser.add_argument("--cleanup", action="store_true", help="verify normal SFB CoreFoundation object cleanup")
    parser.add_argument("--fence-timeout-check", action="store_true",
                        help="prove an uncompleted consumer fence returns timeout (requires one fenced frame)")
    args = parser.parse_args()
    if args.container == "xsim-native":
        parser.error("Use the isolated display container; xsim-native belongs to the kernel agent")
    if not 1 <= args.frames <= 16 or (args.frames > 1 and not args.public_client):
        parser.error("--frames must be 1..16; multiple frames require --public-client")
    if args.fences and not args.public_client:
        parser.error("--fences requires --public-client")
    if args.cleanup and not args.public_client:
        parser.error("--cleanup requires --public-client")
    if args.fence_timeout_check and (not args.fences or args.frames != 1 or args.cleanup):
        parser.error("--fence-timeout-check requires --fences --frames 1 without --cleanup")
    print(json.dumps(verify(args), indent=2))


if __name__ == "__main__":
    main()
