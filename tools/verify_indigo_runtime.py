#!/usr/bin/env python3
"""Run original SimulatorHID decoding with real Mach messages in xsim-display."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
from build_apple_surface_probe import ROOT
from build_indigo_probe import HID

def guest(path: Path) -> str:
    return "/Volumes/SystemRoot/workspace/" + str(path.relative_to(ROOT))

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=ROOT / ".cache/evidence/indigo-original")
    args = parser.parse_args(); evidence = args.evidence.resolve(); evidence.mkdir(parents=True, exist_ok=True)
    device = ROOT / ".cache/large/display-native-device-v1"
    (device / "tmp").mkdir(parents=True, exist_ok=True)
    home = "/Volumes/SystemRoot" + str(device.resolve())
    overlay = "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-native-overlay-v1"
    common = ["docker", "exec", "--env", "DPREFIX=/mnt/DATA/xsim-linux-cache/display-native-prefix-v1", "xsim-display", "timeout", "--kill-after=5", "60", "darling", "shell"]
    env = ["env", "DYLD_ROOT_PATH=" + overlay, "IPHONE_SIMULATOR_ROOT=" + overlay, "SIMULATOR_ROOT=" + overlay,
           "HOME=" + home, "CFFIXED_USER_HOME=" + home, "SIMULATOR_SHARED_RESOURCES_DIRECTORY=" + home,
           "IPHONE_SHARED_RESOURCES_DIRECTORY=" + home, "TMPDIR=" + home + "/tmp/"]
    host_command = common + [guest(ROOT / ".cache/native-display/indigo-host-probe")]
    client_command = common + env + [guest(ROOT / ".cache/native-display/indigo-runtime-probe-sim"),
                                    "/Volumes/SystemRoot" + str(HID.resolve()), "/System/Library/Frameworks/IOKit.framework/IOKit"]
    started = time.monotonic()
    with (evidence / "host.log").open("w") as output:
        host = subprocess.Popen(host_command, stdout=output, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and host.poll() is None:
            if "registration listener ready" in (evidence / "host.log").read_text(): break
            time.sleep(0.1)
        client = subprocess.run(client_command, capture_output=True, text=True, timeout=70)
        (evidence / "client.log").write_text(client.stdout + client.stderr)
        try: host_code = host.wait(timeout=35)
        except subprocess.TimeoutExpired:
            host.terminate(); host_code = host.wait(timeout=10)
    host_output = (evidence / "host.log").read_text()
    expected = ["Original SimulatorHID UUID and decoder0x5e3c bytes verified", "page7 usage4 down=1 timestamp retained",
                "page7 usage4 down=0 timestamp retained", "record0 x0.25 y0.75 range1 touch1", "record1 x0.25 y0.75 range1 touch1",
                "Original Indigo Mach transport/decoder cleanup completed"]
    passed = client.returncode == 0 and host_code == 0 and all(s in client.stdout for s in expected) and "bytes=352" in host_output
    report = {"passed": passed, "host_exit": host_code, "client_exit": client.returncode, "host_command": host_command, "client_command": client_command,
              "actual_mach_transport_verified": passed, "original_indigo_decoder_verified": passed,
              "original_hid_system_registration_verified": False, "application_input_verified": False, "simulator_boot_verified": False,
              "elapsed_seconds": time.monotonic() - started}
    (evidence / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if passed else 1)

if __name__ == "__main__": main()
