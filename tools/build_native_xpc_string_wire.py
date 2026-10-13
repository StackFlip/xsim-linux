#!/usr/bin/env python3
"""Build the opt-in Darling host XPC string wire correction without installing."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sysroot", type=Path,
                        default=ROOT / ".cache/darling-root/usr/libexec/darling")
    args = parser.parse_args()
    output, sysroot = args.output.resolve(), args.sysroot.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "native/xpc_string_wire.c"
    obj, library = output / "xpc_string_wire.o", output / "XsimXPCStringWire.dylib"
    commands = [
        ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2",
         "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-c", str(source), "-o", str(obj)],
        ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
         "-dylib", "-install_name", "@rpath/XsimXPCStringWire.dylib", "-syslibroot", str(sysroot),
         "-L" + str(sysroot / "usr/lib"), "-lSystem", "-lobjc",
         "-L" + str(sysroot / "usr/lib/system"), "-lxpc", "-o", str(library), str(obj)],
    ]
    records = []
    for command in commands:
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append(dict(command=command, exit_code=result.returncode,
                            stdout=result.stdout, stderr=result.stderr,
                            elapsed_seconds=time.monotonic() - started))
        if result.returncode:
            raise RuntimeError(result.stderr)
    manifest = dict(platform="macOS", installed=False, commands=records,
                    source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    library_sha256=hashlib.sha256(library.read_bytes()).hexdigest(),
                    opt_in="XSIM_HOST_XPC_STRING_WIRE=1", original_apple_files_modified=False)
    (output / "xpc-string-wire-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(library)


if __name__ == "__main__":
    main()
