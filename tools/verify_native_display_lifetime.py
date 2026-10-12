#!/usr/bin/env python3
"""Verify Darwin weak references, Mach fence disposal, and ulock deadlines."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent.parent
GUEST = "/Volumes/SystemRoot/workspace/.cache/native-display"

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="xsim-display")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/display-shm-prefix")
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/evidence/display-lifetime")
    args = parser.parse_args()
    if args.container == "xsim-native":
        parser.error("Use the isolated display container")
    args.output.mkdir(parents=True, exist_ok=True)
    tests = {
        "weak-map-probe": ["Objective-C weak map zeroed", "CoreFoundation weak map zeroed",
                           "Registered CF weak lookup is nil during finalization"],
        "fence-cancel-probe": ["Mach send-dead handler entered", "Mach source cancel handler completed"],
        "fence-object-probe": ["Object cancel handler entered", "Fence object deallocated after cancellation"],
        "dispatch-timeout-probe": ["returned -60 errno=73", "Incomplete group wait returned"],
    }
    results = {}
    for name, expected in tests.items():
        command = ["docker", "exec", "--env", f"DPREFIX={args.prefix}", args.container,
                   "darling", "shell", "env", "DYLD_FORCE_FLAT_NAMESPACE=1",
                   f"DYLD_INSERT_LIBRARIES={GUEST}/XsimWeakMap.dylib:{GUEST}/XsimUlock.dylib",
                   "XSIM_WEAK_MAP_TRACE=1", f"{GUEST}/{name}"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=15)
        (args.output / f"{name}.log").write_text(result.stdout + result.stderr)
        if result.returncode or any(text not in result.stdout for text in expected):
            raise RuntimeError(f"{name} failed: exit={result.returncode}; inspect {args.output}")
        results[name] = {"exit": result.returncode, "command": command, "expected_events": expected}
    receipt = {"verified": True, "diagnostic": True, "simulator_boot_verified": False,
               "component": "Darwin display object and fence lifetimes", "checks": results}
    (args.output / "verification.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"verified": True, "checks": len(results), "evidence": str(args.output)}))

if __name__ == "__main__":
    main()
