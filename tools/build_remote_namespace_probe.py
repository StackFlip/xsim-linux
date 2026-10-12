#!/usr/bin/env python3
"""Build an independently named host service with actual namespace diagnostics."""
from __future__ import annotations
import hashlib
import json
import argparse
from pathlib import Path
import subprocess
from build_apple_surface_probe import ROOT

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    shared = ROOT / ".cache/native-display"
    sysroot = ROOT / ".cache/darling-root/usr/libexec/darling"
    source = ROOT / "native/display/iosurface_remote_server.c"
    obj = output / "iosurface_remote_namespace.o"
    binary = output / "iosurface-remote-server-namespace"
    commands = [
        ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror",
         "-fno-stack-protector", "-c", str(ROOT / "native/display/bootstrap_legacy.c"), "-o", str(output / "bootstrap_legacy.o")],
        ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror",
         "-fno-stack-protector", "-fblocks", "-DXSIM_REMOTE_NAMESPACE_DIAGNOSTIC", "-c", str(source), "-o", str(obj)],
        ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0", "-syslibroot", str(sysroot),
         "-L" + str(sysroot / "usr/lib"), "-F" + str(sysroot / "System/Library/Frameworks"), "-lSystem",
         "-framework", "Foundation", "-framework", "CoreFoundation", "-framework", "IOKit",
         "-L" + str(sysroot / "usr/lib/system"), "-lxpc", str(shared / "XsimIOSurface.dylib"),
         "-rpath", "/Volumes/SystemRoot/workspace/.cache/native-display", "-o", str(binary), str(obj), str(output / "bootstrap_legacy.o")],
    ]
    for command in commands:
        subprocess.run(command, check=True)
    report = {"binary": str(binary), "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
              "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "commands": commands,
              "diagnostics": "real MIG418 per-user registration context, actual uid/euid/pid, task special bootstrap right, original public self-service lookup",
              "installed": False, "changes_to_original_runtime": False}
    (output / "remote-namespace-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"staged": True, "binary": str(binary)}))

if __name__ == "__main__":
    main()
