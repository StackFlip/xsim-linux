#!/usr/bin/env python3
"""Run a real iOS Simulator executable through the Linux compatibility layer."""

import argparse
import json
from pathlib import Path
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="xsim-native")
    parser.add_argument("--prefix", default="/mnt/DATA/xsim-linux-cache/native-adapter-prefix")
    parser.add_argument("--runtime", default="iOS 26.5.simruntime")
    parser.add_argument("--program", default="usr/bin/truncate")
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument("--report", type=Path, default=Path(".cache/evidence/native-probe.json"))
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    relative = Path(args.program)
    if relative.is_absolute() or ".." in relative.parts:
        parser.error("program must be relative to RuntimeRoot")
    if args.timeout < 1:
        parser.error("timeout must be positive")
    root = ("/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/"
            f"Profiles/Runtimes/{args.runtime}/Contents/Resources/RuntimeRoot")
    arguments = args.arguments or ["--help"]
    if arguments and arguments[0] == "--":
        arguments = arguments[1:]
    command = ["docker", "exec", "--env", f"DPREFIX={args.prefix}", args.container,
               "timeout", str(args.timeout), "darling", "shell", "env",
               f"DYLD_ROOT_PATH={root}", f"{root}/{relative}", *arguments]
    started = time.monotonic()
    result = subprocess.run(command, capture_output=True, text=True)
    report = {"command": command, "exit_code": result.returncode,
              "stdout": result.stdout, "stderr": result.stderr,
              "elapsed_seconds": time.monotonic()-started,
              "simulator_booted": False}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
