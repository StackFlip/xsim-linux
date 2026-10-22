#!/usr/bin/env python3
"""Build only the call 12 measurement probe against a pinned accepted adapter.

No native adapter or server source is compiled. The probe expects ENOSYS and
must not be used to qualify a new access-policy implementation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO

ADAPTER_SHA = "2ccc49f6431bff58fe68165274550091ed9bf08a491837ee7c5f8249e85ce307"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output, adapter):
    if sha(adapter) != ADAPTER_SHA:
        raise ValueError("requires the qualified v75 simulator adapter")
    output.mkdir(parents=True, exist_ok=False)
    raw_fork = MachO.open(adapter).symbols["_xsim_original_sys_fork"]
    source = ROOT / "native/sandbox_passthrough_probe.c"
    obj = output / "probe.o"
    program = output / "sandbox_passthrough_probe_sim"
    commands = [["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding",
                 "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
                 "-DXSIM_RAW_FORK_VM=" + str(raw_fork) + "ULL", "-c", str(source), "-o", str(obj)]]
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
                  adapter_path=str(adapter), adapter_sha256=sha(adapter), raw_fork_vm=raw_fork,
                  executable=str(program), executable_sha256=sha(program), commands=commands,
                  policy_implementation_qualified=False, compiled_native_dependencies=False)
    (output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    args = parser.parse_args()
    build(args.output.resolve(), args.adapter.resolve())
