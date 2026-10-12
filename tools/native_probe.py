#!/usr/bin/env python3
"""Run a real iOS Simulator executable through the Linux compatibility layer."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="xsim-native")
    parser.add_argument("--prefix", default=os.environ.get("XSIM_DARLING_PREFIX"),
                        help="Isolated Darling prefix, or set XSIM_DARLING_PREFIX")
    parser.add_argument("--runtime", default="iOS 26.5.simruntime")
    parser.add_argument("--runtime-root", help="Absolute RuntimeRoot path inside Darling, including overlays")
    parser.add_argument("--program", default="usr/bin/truncate")
    parser.add_argument("--data-root", help="Existing absolute writable device-data path inside Darling")
    parser.add_argument("--timeout", type=int, default=60,
                        help="Loading the full supplied runtime can take about 20 seconds")
    parser.add_argument("--report", type=Path, default=Path(".cache/evidence/native-probe.json"))
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.prefix:
        parser.error("set --prefix or XSIM_DARLING_PREFIX to an isolated Darling prefix")
    relative = Path(args.program)
    if relative.is_absolute() or ".." in relative.parts:
        parser.error("program must be relative to RuntimeRoot")
    if args.timeout < 1:
        parser.error("timeout must be positive")
    root = args.runtime_root or (
        "/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/"
        f"Profiles/Runtimes/{args.runtime}/Contents/Resources/RuntimeRoot")
    if not Path(root).is_absolute():
        parser.error("runtime-root must be an absolute path inside Darling")
    if args.data_root and not Path(args.data_root).is_absolute():
        parser.error("data-root must be an absolute path inside Darling")
    environment = [f"DYLD_ROOT_PATH={root}", f"IPHONE_SIMULATOR_ROOT={root}",
                   f"SIMULATOR_ROOT={root}"]
    if args.data_root:
        environment += [f"{key}={args.data_root}" for key in
                        ("HOME", "CFFIXED_USER_HOME", "SIMULATOR_SHARED_RESOURCES_DIRECTORY",
                         "IPHONE_SHARED_RESOURCES_DIRECTORY")]
        environment.append(f"TMPDIR={args.data_root.rstrip(chr(47))}/tmp/")
    arguments = args.arguments or ["--help"]
    if arguments and arguments[0] == "--":
        arguments = arguments[1:]
    command = ["docker", "exec", "--env", f"DPREFIX={args.prefix}", args.container,
               "timeout", "--kill-after=5", str(args.timeout), "darling", "shell", "env",
               *environment, f"{root}/{relative}", *arguments]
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
