#!/usr/bin/env python3
"""Force early wake and termination ordering in extracted pinned server code.

This is a scheduler-boundary fixture, not a substitute for live server tests.
It compiles actual block/unblock functions and the doWork epilogue, with small
hooks that force the reviewed interleavings. It never installs or starts a server.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def extract_function(source, signature):
    start = source.index(signature)
    start = source.rfind("\n", 0, start) + 1
    end = source.index("\n};", start) + 3
    return source[start:end]


def command(argv, timeout=30):
    started = time.monotonic()
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        status, stdout, stderr = result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired as error:
        status = 124
        stdout = (error.stdout or b"").decode() if isinstance(error.stdout, bytes) else (error.stdout or "")
        stderr = (error.stderr or b"").decode() if isinstance(error.stderr, bytes) else (error.stderr or "")
    return dict(command=argv, exit_code=status, stdout=stdout, stderr=stderr,
                elapsed_seconds=time.monotonic() - started)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    output = args.output.resolve()
    output.relative_to((ROOT / ".cache/large").resolve())
    output.mkdir(parents=True, exist_ok=False)
    server = source_root / "darlingserver"
    support = source_root / "support/src/libsimple"
    records = []
    lock = output / "lock.o"
    result = command(["clang-19", "-D_GNU_SOURCE", "-DLIBSIMPLE_LINUX=1",
                      "-I" + str(support / "include"), "-c", str(support / "src/lock.c"),
                      "-o", str(lock)])
    records.append(result)
    if result["exit_code"]:
        raise RuntimeError(result)
    paths = ["duct-tape/src/thread.c", "src/thread.cpp",
             "duct-tape/internal-include/darlingserver/duct-tape/thread.h"]
    before = output / "before"
    for name in paths:
        target = before / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((server / name).read_bytes())
    result = command(["patch", "-R", "--batch", "--fuzz=0", "-p1", "-d", str(before),
                      "-i", str(ROOT / "native/patches/darlingserver-wait-publication.patch")])
    records.append(result)
    if result["exit_code"]:
        raise RuntimeError(result)
    for name, directory in [("before", before), ("after", server)]:
        for mode in ["wake", "termination"]:
            build = output / (mode + "-" + name)
            build.mkdir()
            if mode == "wake":
                source = (directory / paths[0]).read_text()
                extracted = extract_function(source, "wait_result_t thread_block_parameter")
                extracted += "\n" + extract_function(source, "boolean_t thread_unblock").replace(
                    "boolean_t thread_unblock", "static boolean_t thread_unblock")
                (build / "production.inc").write_text(extracted)
                fixture = ROOT / "native/wait_publication_probe.c"
                program = build / "probe.c"
                flags = ["clang-19", "-std=c11", "-D_GNU_SOURCE", "-DFALSE=0"]
                expected = 5 if name == "before" else 0
            else:
                source = (directory / paths[1]).read_text()
                start = source.index("doneWorking:")
                end = source.index("\t_runningCondvar.notify_all();", start)
                end += len("\t_runningCondvar.notify_all();")
                (build / "epilogue.inc").write_text(source[start:end])
                fixture = ROOT / "native/wait_publication_termination_probe.cpp"
                program = build / "probe.cpp"
                flags = ["clang++-19", "-std=c++17"]
                expected = 124 if name == "before" else 0
            program.write_bytes(fixture.read_bytes())
            result = command([*flags, "-pthread", "-I" + str(support / "include"),
                              str(program), str(lock), "-o", str(build / "probe")])
            records.append(result)
            if result["exit_code"]:
                raise RuntimeError(result)
            result = command([str(build / "probe")], timeout=2)
            result.update(case=name, mode=mode, expected_exit_code=expected,
                          source_sha256=hashlib.sha256(source.encode()).hexdigest())
            records.append(result)
            (output / "verification.json").write_text(json.dumps(records, indent=2) + "\n")
            if result["exit_code"] != expected:
                raise RuntimeError(result)
    print(output / "verification.json")


if __name__ == "__main__":
    main()
