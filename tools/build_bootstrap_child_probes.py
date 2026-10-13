#!/usr/bin/env python3
"""Freeze source-owned original-task and original-liblaunch diagnostic clients."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or output.parent != Path("/mnt/DATA/xsim-linux-cache") or not output.name.startswith("bootstrap-"):
        parser.error("output must be a new bootstrap-owned directory under the large cache")
    output.mkdir()
    system = ROOT / ".cache/darling-root/usr/libexec/darling"
    records = []
    for source, binary in (("bootstrap_task_exec.c", "bootstrap-task-exec"),
                           ("bootstrap_runtime_launch.c", "bootstrap-runtime-launch")):
        object_path = output / (source + ".o")
        for command in (["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-std=c11", "-O2",
                         "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-I" + str(ROOT / "native"),
                         "-c", str(ROOT / "native" / source), "-o", str(object_path)],
                        ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11", "11", "-syslibroot", str(system),
                         "-L" + str(system / "usr/lib"), "-lSystem", str(object_path), "-o", str(output / binary)]):
            started = time.monotonic()
            result = subprocess.run(command, capture_output=True, text=True)
            records.append(dict(command=command, exit_code=result.returncode, stdout=result.stdout,
                                stderr=result.stderr, elapsed_seconds=time.monotonic() - started))
            (output / "build.json").write_text(json.dumps(records, indent=2) + "\n")
            if result.returncode:
                raise RuntimeError("build failed; see " + str(output / "build.json"))
        object_path.unlink()
        shutil.copyfile(ROOT / "native" / source, output / source)
    shutil.copyfile(ROOT / "native/display/apple_image.h", output / "apple_image.h")
    client = args.runtime_root / "usr/lib/system/host/liblaunch_sim.dylib"
    manifest = {"owner": "bootstrap", "frozen": True, "runtime_apple_files_modified": False,
                "original_client_sha256": sha256(client), "runtime_execution_verified": False,
                "scope": "Actual-task Task4 diagnostic and pinned original spawn/wait ABI; build-only until owned execution",
                "files": {p.name: sha256(p) for p in output.iterdir()}}
    (output / "snapshot.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for path in output.iterdir():
        path.chmod(0o555 if path.name in ("bootstrap-task-exec", "bootstrap-runtime-launch") else 0o444)
    output.chmod(0o555)
    print(json.dumps({"snapshot": str(output / "snapshot.json"),
                      "snapshot_sha256": sha256(output / "snapshot.json"), "runtime_execution_verified": False}, indent=2))


if __name__ == "__main__":
    main()
