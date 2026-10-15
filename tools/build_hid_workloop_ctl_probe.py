#!/usr/bin/env python3
"""Build the original-HID ctl530 contract probe, without modifying Apple files."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "native/display/workloop_ctl_probe.c"
    libc = args.runtime_root / "usr/lib/system/libsystem_c.dylib"
    original = libc.read_bytes()
    image = MachO(original)
    offset = next(offset for kind, offset, _ in image.commands if kind == 0x1b)
    uuid = image.data[offset + 8:offset + 24].hex()
    obj = output / "hid-workloop-ctl-probe.o"
    executable = output / "hid-workloop-ctl-probe-sim"
    records = []

    def run(command):
        start = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append(dict(command=command, exit_code=result.returncode,
                            stdout=result.stdout, stderr=result.stderr,
                            elapsed_seconds=time.monotonic() - start))
        (output / "build-commands.json").write_text(json.dumps(records, indent=2) + "\n")
        result.check_returncode()
        return result.stdout

    run(["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding",
         "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
         f'-DXSIM_APPLE_LIBC_UUID="{uuid}"', "-c", str(source), "-o", str(obj)])
    symbols = run(["llvm-nm-19", "--undefined-only", "--just-symbol-name", str(obj)]).splitlines()
    interface = output / "libSystem.tbd"
    interface.write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n"
                         "install-name: /usr/lib/libSystem.B.dylib\nexports:\n"
                         "  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " +
                         ", ".join(symbols) + " ]\n...\n")
    run(["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator",
         "26.5", "26.5", str(interface), str(obj), "-o", str(executable)])
    report = dict(executable=str(executable), platform=7,
                  sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  apple_libc_path=str(libc.resolve()), apple_libc_uuid=uuid,
                  apple_libc_sha256=hashlib.sha256(original).hexdigest(),
                  runtime_apple_files_modified=False, runtime_execution_verified=False,
                  scope="Control ABI and empty-queue lifetime only; no scheduling or HID acceptance",
                  commands=records)
    (output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
