#!/usr/bin/env python3
"""Compare genuine Apple CALayer pixels received by the Linux Qt viewer.

This is a bitmap component proof. It does not execute SpringBoard, the
render-server SWContext, original IOSurface allocation or SFB presentation.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from PIL import Image
from build_apple_surface_probe import ROOT


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=ROOT / ".cache/evidence/original-calayer-bitmap")
    args = parser.parse_args()
    evidence = args.evidence.resolve(); evidence.mkdir(parents=True, exist_ok=True)
    socket = ROOT / ".cache/apple-layer-frame.sock"
    viewer = ROOT / ".cache/native-display-build/xsim-display"
    client = ROOT / ".cache/native-display/runtime-layer-probe-sim"
    viewer_command = [str(viewer), "--socket", str(socket), "--save-frame", str(evidence / "frame.png"),
                      "--report", str(evidence / "frame.json"), "--exit-after-frame", "--timeout", "55"]
    overlay = "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-native-overlay-v1"
    home = "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-native-device-v1"
    client_command = ["docker", "exec", "--env", "DPREFIX=/mnt/DATA/xsim-linux-cache/display-native-prefix-v1",
        "xsim-display", "timeout", "--kill-after=5", "60", "darling", "shell", "env",
        "DYLD_ROOT_PATH=" + overlay, "IPHONE_SIMULATOR_ROOT=" + overlay, "SIMULATOR_ROOT=" + overlay,
        "HOME=" + home, "CFFIXED_USER_HOME=" + home, "SIMULATOR_SHARED_RESOURCES_DIRECTORY=" + home,
        "IPHONE_SHARED_RESOURCES_DIRECTORY=" + home, "TMPDIR=" + home + "/tmp/",
        "DYLD_INSERT_LIBRARIES=/Volumes/SystemRoot/workspace/.cache/native-display/XsimCASoftwareSim.dylib",
        "XSIM_CA_SOFTWARE_RENDERER=1", "/Volumes/SystemRoot/workspace/.cache/native-display/runtime-layer-probe-sim",
        "/System/Library/Frameworks/QuartzCore.framework/QuartzCore",
        "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics",
        "/Volumes/SystemRoot/workspace/.cache/apple-layer-frame.sock"]
    env = os.environ.copy(); env["QT_QPA_PLATFORM"] = "xcb"
    started = time.monotonic()
    with (evidence / "viewer.log").open("w") as log:
        gui = subprocess.Popen(viewer_command, env=env, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 10
        while not socket.exists() and gui.poll() is None and time.monotonic() < deadline:
            time.sleep(.05)
        try:
            result = subprocess.run(client_command, capture_output=True, text=True, timeout=70)
        except BaseException:
            gui.terminate(); gui.wait(timeout=5)
            raise
        (evidence / "client.log").write_text(result.stdout + result.stderr)
        if result.returncode and gui.poll() is None:
            gui.terminate()
        try:
            viewer_exit = gui.wait(timeout=60)
        except subprocess.TimeoutExpired:
            gui.terminate(); viewer_exit = gui.wait(timeout=5)
    mismatches = None
    if (evidence / "frame.png").exists():
        image = Image.open(evidence / "frame.png").convert("RGBA")
        mismatches = 0 if image.size == (16, 16) else 256
        if image.size == (16, 16):
            for y in range(16):
                for x in range(16):
                    expected = (0, 0, 255, 255) if 4 <= x < 12 and 4 <= y < 12 else (255, 0, 0, 255)
                    mismatches += image.getpixel((x, y)) != expected
    passed = result.returncode == 0 and viewer_exit == 0 and mismatches == 0 and \
        "Original CALayer bitmap normal cleanup completed; result=0" in result.stdout
    report = {"passed": passed, "client_exit": result.returncode, "viewer_exit": viewer_exit,
        "independent_png_pixel_mismatches": mismatches, "original_calayer_pixels_verified": passed,
        "actual_darwin_to_qt_transfer_verified": passed,
        "original_swcontext_pixels_verified": False, "original_iosurface_allocation_verified": False,
        "original_platform7_sfb_verified": False, "springboard_pixels_verified": False,
        "simulator_boot_verified": False, "component_diagnostic_flag": True,
        "commands": {"viewer": viewer_command, "client": client_command},
        "artifact_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (viewer, client)},
        "elapsed_seconds": time.monotonic() - started}
    (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({name: report[name] for name in ("passed", "client_exit", "viewer_exit", "independent_png_pixel_mismatches")}))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
