#!/usr/bin/env python3
"""Apply the loader-only patch to pinned sources and execute real stack code.

No container, provider installation or shared builder changes are performed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "mldr.c": "de07d3198792372c19a3a85b41fdd7b683ff25c3131a464a60a6cdd7bbaf7a26",
    "loader.h": "3e48f0a37678086c9c822f24c980f3e1346ed1c412bed434187ff49282e16e38",
    "stack.c": "9742bd6cfcb5b8feddaacf929b3ead586702a45afe12b105239f811457a47499",
    "elfcalls/elfcalls.h": "5c57ec3670d9cf02c912f22e052768a6474563c69ea523d65ef247f6b317fdce",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".cache/large/native-mldr-lifecycle-reproducible/source")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    if not output.is_relative_to((ROOT / ".cache/large").resolve()):
        raise ValueError("Output must stay under .cache/large")
    for name, expected in EXPECTED.items():
        if sha(source / name) != expected:
            raise ValueError(f"Unpinned input: {name}")
    output.mkdir(parents=True, exist_ok=False)
    for name in EXPECTED:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
    # Only SYSTEM_ROOT is needed by stack.c; no provider or RPC header is mocked.
    (output / "darling-config.h").write_text('#define SYSTEM_ROOT "/Volumes/SystemRoot"\n')
    records = []

    def run(command):
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append(dict(command=command, exit_code=result.returncode,
                            stdout=result.stdout, stderr=result.stderr,
                            elapsed_seconds=time.monotonic() - started))
        (output / "commands.json").write_text(json.dumps(records, indent=2) + "\n")
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)

    patch = ROOT / "native/mldr-spawn-policy.patch"
    run(["patch", "--batch", "--fuzz=0", "-p4", "-d", str(output), "-i", str(patch)])
    for width in (32, 64):
        run(["cc", "-std=gnu11", "-g", "-O1", "-fsanitize=undefined", "-fno-sanitize-recover=all",
             f"-DGEN_{width}BIT", "-I", str(output), "-c", str(output / "stack.c"),
             "-o", str(output / f"stack{width}.o")])
    fixture = ROOT / "native/mldr_stack_probe.c"
    run(["cc", "-std=gnu11", "-g", "-O1", "-fsanitize=undefined", "-fno-sanitize-recover=all",
         "-I", str(output), str(fixture), str(output / "stack32.o"), str(output / "stack64.o"),
         "-o", str(output / "probe")])
    run([str(output / "probe")])
    verification = dict(passed=True, runtime_apple_files_modified=False,
                        runtime_acceptance=False, input_sha256=EXPECTED,
                        patch_sha256=sha(patch), fixture_sha256=sha(fixture),
                        runner_sha256=sha(Path(__file__)),
                        output_sha256={name: sha(output / name) for name in EXPECTED},
                        command_records_sha256=sha(output / "commands.json"))
    (output / "verification.json").write_text(json.dumps(verification, indent=2) + "\n")
    print(json.dumps(verification, indent=2))


if __name__ == "__main__":
    main()
