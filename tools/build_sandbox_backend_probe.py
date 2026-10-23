#!/usr/bin/env python3
"""Build only the owned original-library Sandbox backend probe. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    source = ROOT / "native/sandbox_backend_probe.c"
    obj, program = output / "probe.o", output / "sandbox_backend_probe_sim"
    commands = [["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding",
                 "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
                 "-c", str(source), "-o", str(obj)]]
    subprocess.run(commands[-1], check=True)
    commands.append(["llvm-nm-19", "--undefined-only", "--just-symbol-name", str(obj)])
    symbols = sorted(set(subprocess.check_output(commands[-1], text=True).split()))
    tbd = output / "system.tbd"
    tbd.write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n"
                   "install-name: /usr/lib/libSystem.B.dylib\nexports:\n"
                   "  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    commands.append(["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5",
                     str(tbd), str(obj), "-o", str(program)])
    subprocess.run(commands[-1], check=True)
    report = dict(source_sha256=sha(source), builder_sha256=sha(Path(__file__).resolve()),
                  executable=str(program), executable_sha256=sha(program), commands=commands,
                  compiled_native_dependencies=False)
    (output / "manifest.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output.resolve())
