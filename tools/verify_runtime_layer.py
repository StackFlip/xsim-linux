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
from verify_native_display import guest
from verify_runtime_sfb import check_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=ROOT / ".cache/evidence/original-calayer-bitmap")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/display-native-prefix-v1")
    parser.add_argument("--overlay", type=Path, default=ROOT / ".cache/large/display-native-overlay-v1")
    parser.add_argument("--device", type=Path, default=ROOT / ".cache/large/display-native-device-v1")
    parser.add_argument("--snapshot", type=Path, default=ROOT / ".cache/large/display-native-provider-v1/snapshot.json")
    parser.add_argument("--client-build", type=Path, default=ROOT / ".cache/native-display",
                        help="separately staged original bitmap component probe")
    args = parser.parse_args()
    if not args.prefix.startswith("/mnt/DATA/xsim-linux-cache/display-") or not args.overlay.name.startswith("display-") or not args.device.name.startswith("display-"):
        parser.error("Only independently owned display prefixes, overlays and device directories are permitted")
    args.overlay = args.overlay.resolve()
    args.snapshot = args.snapshot.resolve()
    snapshot = args.snapshot
    installed_check = check_snapshot(args)
    evidence = args.evidence.resolve(); evidence.mkdir(parents=True, exist_ok=True)
    socket = ROOT / ".cache/apple-layer-frame.sock"
    viewer = ROOT / ".cache/native-display-build/xsim-display"
    client = args.client_build.resolve() / "runtime-layer-probe-sim"
    manifest = json.loads((args.client_build.resolve() / "runtime-layer-probe-manifest.json").read_text())
    if hashlib.sha256(client.read_bytes()).hexdigest() != manifest["executable_sha256"]:
        raise ValueError("Original bitmap probe differs from its build manifest")
    images = manifest["images"]
    for name, item in images.items():
        if hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"Original Apple bitmap image changed since the probe build: {name}")
    ca_adapter = ROOT / ".cache/native-display/XsimCASoftwareSim.dylib"
    ca_manifest = json.loads((ca_adapter.parent / "ca-software-manifest.json").read_text())
    if hashlib.sha256(ca_adapter.read_bytes()).hexdigest() != ca_manifest["artifacts"][ca_adapter.name]:
        raise ValueError("CALayer software adapter differs from its build manifest")
    viewer_command = [str(viewer), "--socket", str(socket), "--save-frame", str(evidence / "frame.png"),
                      "--report", str(evidence / "frame.json"), "--exit-after-frame", "--timeout", "55"]
    overlay = "/Volumes/SystemRoot" + str(args.overlay.resolve())
    home = "/Volumes/SystemRoot" + str(args.device.resolve())
    (args.device.resolve() / "tmp").mkdir(parents=True, exist_ok=True)
    client_command = ["docker", "exec", "--env", "DPREFIX=" + args.prefix,
        "xsim-display", "timeout", "--kill-after=5", "60", "darling", "shell", "env",
        "DYLD_ROOT_PATH=" + overlay, "IPHONE_SIMULATOR_ROOT=" + overlay, "SIMULATOR_ROOT=" + overlay,
        "HOME=" + home, "CFFIXED_USER_HOME=" + home, "SIMULATOR_SHARED_RESOURCES_DIRECTORY=" + home,
        "IPHONE_SHARED_RESOURCES_DIRECTORY=" + home, "TMPDIR=" + home + "/tmp/",
        "DYLD_INSERT_LIBRARIES=" + guest(ca_adapter),
        "XSIM_CA_SOFTWARE_RENDERER=1", guest(client),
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
        "apple_images": images,
        "artifact_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (viewer, client, ca_adapter)},
        "provider_snapshot": {"path": str(snapshot), "sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest()},
        "installed_provider_check": installed_check,
        "elapsed_seconds": time.monotonic() - started}
    (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({name: report[name] for name in ("passed", "client_exit", "viewer_exit", "independent_png_pixel_mismatches")}))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
