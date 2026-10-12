#!/usr/bin/env python3
"""Verify the IOSurface.Remote service component through real Darwin XPC and Qt."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

from PIL import Image
from verify_native_display import guest

ROOT = Path(__file__).resolve().parent.parent

def verify(args: argparse.Namespace) -> dict:
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:12]
    socket = ROOT / f".cache/remote-{token}.sock"
    service = f"org.xsim.IOSurface.Remote.{token}"
    build = ROOT / ".cache/native-display"
    common = ["docker", "exec", "--env", f"DPREFIX={args.prefix}", args.container,
              "darling", "shell", "env", "DYLD_FORCE_FLAT_NAMESPACE=1",
              f"DYLD_INSERT_LIBRARIES={guest(build / 'XsimUlock.dylib')}:{guest(args.shmem)}"]
    commands = {
        "viewer": [str(args.viewer), "--socket", str(socket), "--save-frame", str(output / "frame.png"),
                   "--report", str(output / "frame.json"), "--exit-after-frame", "--timeout", "30"],
        "server": common + [guest(build / "iosurface-remote-server"), "--service", service, "--diagnostic"],
        "client": common + [guest(build / "iosurface-remote-probe"), service, guest(socket)],
    }
    processes = {}
    logs = {}
    try:
        for name in ("viewer", "server", "client"):
            if name != "viewer":
                deadline = time.monotonic() + 10
                while not socket.exists():
                    if processes["viewer"].poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("Qt did not start its receiver")
                    time.sleep(0.05)
            if name == "client":
                deadline = time.monotonic() + 10
                while "IOSurface.Remote ready" not in (output / "server.log").read_text():
                    if processes["server"].poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("Remote service did not register its actual Mach endpoint")
                    time.sleep(0.05)
            logs[name] = (output / f"{name}.log").open("w")
            processes[name] = subprocess.Popen(commands[name], cwd=ROOT, stdout=logs[name],
                                               stderr=subprocess.STDOUT, env=os.environ.copy())
        exits = {"client": processes["client"].wait(timeout=30)}
        if exits["client"]:
            raise RuntimeError(f"Remote client exited {exits['client']}; inspect {output}")
        for name in ("server", "viewer"):
            exits[name] = processes[name].wait(timeout=15)
        if any(exits.values()):
            raise RuntimeError(f"Remote component failed: {exits}; inspect {output}")
        pixels = Image.open(output / "frame.png").convert("RGBA")
        if pixels.size != (16, 16):
            raise RuntimeError("Remote framebuffer dimensions do not match")
        mismatches = sum(pixels.getpixel((x, y)) != (128, y * 16, x * 16, 255)
                         for y in range(16) for x in range(16))
        if mismatches:
            raise RuntimeError(f"Remote readback has {mismatches} incorrect pixels")
        metadata = json.loads((output / "frame.json").read_text())
        if not metadata.get("diagnostic") or metadata.get("simulator_boot_verified") is not False:
            raise RuntimeError("Diagnostic remote frame made a boot claim")
        client_log = (output / "client.log").read_text()
        server_log = (output / "server.log").read_text()
        if "256 pixels, shared write and release verified" not in client_log or \
            "IOSurface.Remote diagnostic cleanup complete" not in server_log:
            raise RuntimeError("Remote service lifecycle checks were incomplete")
        result = {"verified": True, "component": "Darwin IOSurface.Remote XPC + POSIX mapping + Mach-port lookup + Qt",
                  "diagnostic": True, "genuine_iosurface_client_verified": False,
                  "simulator_boot_verified": False, "pixels_checked": 256, "pixel_mismatches": mismatches,
                  "shared_write_verified": True, "remote_seed_verified": True,
                  "remote_lookup_release_verified": True, "process_exits": exits,
                  "memory_object_contract": "XsimPOSIXSharedMemory v1 compatibility dictionary",
                  "commands": commands}
        (output / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
        return result
    finally:
        # A failed docker exec can leave its Darwin child alive. Match only
        # this invocation's exact unique service command; never stop dserver.
        if "server" in processes and processes["server"].poll() is None:
            pattern = "^" + guest(build / "iosurface-remote-server").replace(".", r"\.") + \
                      " --service " + service.replace(".", r"\.") + " --diagnostic$"
            subprocess.run(["docker", "exec", args.container, "pkill", "-TERM", "-f", pattern],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        for process in processes.values():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=3)
        for log in logs.values(): log.close()
        socket.unlink(missing_ok=True)

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="xsim-display")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/display-shm-prefix")
    parser.add_argument("--viewer", type=Path, default=ROOT / ".cache/native-display-build/xsim-display")
    parser.add_argument("--shmem", type=Path, default=ROOT / ".cache/native-xpc-shmem/XsimXPCShmem.dylib")
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/evidence/iosurface-remote")
    args = parser.parse_args()
    if args.container == "xsim-native": parser.error("Use the isolated display container")
    result = verify(args)
    print(json.dumps({"verified": result["verified"], "pixels_checked": result["pixels_checked"],
                      "process_exits": result["process_exits"], "evidence": str(args.output)}))

if __name__ == "__main__": main()
