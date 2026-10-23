#!/usr/bin/env python3
"""Build only the owned original-library Sandbox audit-token probe and its
fixture-only transparent interposer dylib. Never installs.

The probe is a platform-7 simulator binary. The interposer is a separate
dylib (install name /usr/local/lib/sandbox_audit_token_trace.dylib) that is
loaded only with this probe through DYLD_INSERT_LIBRARIES, exactly like the
qualified task-name round's sandbox_query_trace.dylib: it records the exact
56-byte call-2 wire request the original library marshals (both the PID and
the audit-token subject variants) and forwards the provider's result
unchanged."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def undefined(path):
    text = subprocess.check_output(["llvm-nm-19", "--undefined-only", "--just-symbol-name", str(path)], text=True)
    return sorted(set(line for line in text.splitlines() if line and not line.endswith(':')))


def tbd(path, symbols):
    path.write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n"
                    "install-name: /usr/lib/libSystem.B.dylib\nexports:\n"
                    "  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")


def compile(source, obj, extra=()):
    command = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding",
               "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
               *extra, "-c", str(source), "-o", str(obj)]
    subprocess.run(command, check=True)
    return command


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    probe_source = ROOT / "native/sandbox_audit_token_probe.c"
    trace_source = ROOT / "native/sandbox_audit_token_trace.c"
    obj_probe, obj_trace = output / "probe.o", output / "trace.o"
    commands = [compile(probe_source, obj_probe), compile(trace_source, obj_trace, ("-fPIC",))]
    symbols = sorted(set(undefined(obj_probe)))
    tbd(output / "system.tbd", symbols)
    program = output / "sandbox_audit_token_probe_sim"
    commands.append(["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5",
                     str(output / "system.tbd"), str(obj_probe), "-o", str(program)])
    subprocess.run(commands[-1], check=True)
    trace_symbols = sorted(set(undefined(obj_trace)))
    tbd(output / "trace-system.tbd", trace_symbols)
    dylib = output / "sandbox_audit_token_trace.dylib"
    commands.append(["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5",
                     "-dylib", "-install_name", "/usr/local/lib/sandbox_audit_token_trace.dylib",
                     str(output / "trace-system.tbd"), str(obj_trace), "-o", str(dylib)])
    subprocess.run(commands[-1], check=True)
    report = dict(source_sha256={s.name: sha(s) for s in (probe_source, trace_source)},
                  builder_sha256=sha(Path(__file__).resolve()),
                  executable=str(program), executable_sha256=sha(program),
                  interposer_dylib=str(dylib), interposer_dylib_sha256=sha(dylib),
                  commands=commands, compiled_native_dependencies=False)
    (output / "manifest.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output.resolve())
