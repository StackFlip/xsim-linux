#!/usr/bin/env python3
"""Build and freeze the bootstrap owner's original-client host rendezvous helper."""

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
    if output.parent != Path("/mnt/DATA/xsim-linux-cache") or not output.name.startswith("bootstrap-"):
        parser.error("output must belong to bootstrap under the large cache")
    if output.exists():
        parser.error("frozen output must be new")
    output.mkdir()
    source = ROOT / "native/bootstrap_host_rendezvous.c"
    numeric_source = ROOT / "native/bootstrap_numeric_exec.c"
    client = args.runtime_root / "usr/lib/system/host/liblaunch_sim.dylib"
    system = ROOT / ".cache/darling-root/usr/libexec/darling"
    binary = output / "bootstrap-host-rendezvous"
    commands = [
        ["llvm-nm", "--arch=x86_64", str(client)],
        ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-std=c11", "-O2",
         "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-c", str(source), "-o", str(output / "helper.o")],
        ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11", "11", "-syslibroot", str(system),
         "-L" + str(system / "usr/lib"), "-lSystem", str(output / "helper.o"), "-o", str(binary)],
        ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-std=c11", "-O2",
         "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-c", str(numeric_source), "-o", str(output / "numeric.o")],
        ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11", "11", "-syslibroot", str(system),
         "-L" + str(system / "usr/lib"), "-lSystem", str(output / "numeric.o"), "-o", str(output / "bootstrap-numeric-exec")],
    ]
    records = []
    for command in commands:
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append({"command": command, "exit_code": result.returncode, "stdout": result.stdout,
                        "stderr": result.stderr, "elapsed_seconds": time.monotonic() - started})
        (output / "build.json").write_text(json.dumps(records, indent=2) + "\n")
        if result.returncode:
            raise RuntimeError("build failed; see " + str(output / "build.json"))
        if command[0] == "llvm-nm" and any(name not in result.stdout for name in (
                "_launch_sim_register_endpoint", "_launch_sim_find_endpoint", "_launch_sim_unregister_endpoint")):
            raise ValueError("original liblaunch_sim is missing the required endpoint ABI")
    shutil.copyfile(source, output / source.name)
    shutil.copyfile(numeric_source, output / numeric_source.name)
    manifest = {"original_client": str(client.resolve()), "original_client_sha256": sha256(client),
                "source_sha256": sha256(source), "runtime_execution_verified": False,
                "numeric_source_sha256": sha256(numeric_source),
                "scope": "Real managed-host rights with opt-in temporary registrar euid1000; numeric Darwin credential exec uses the accepted backend. Linux credentials stay unchanged."}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "helper.o").unlink()
    (output / "numeric.o").unlink()
    files = {path.name: sha256(path) for path in output.iterdir()}
    snapshot = {"owner": "bootstrap", "runtime_apple_files_modified": False, "frozen": True,
                "files": files, "original_client_sha256": manifest["original_client_sha256"],
                "runtime_execution_verified": False}
    (output / "snapshot.json").write_text(json.dumps(snapshot, indent=2) + "\n")
    for path in output.iterdir():
        path.chmod(0o555 if path in (binary, output / "bootstrap-numeric-exec") else 0o444)
    output.chmod(0o555)
    print(json.dumps({"snapshot": str(output / "snapshot.json"),
                      "snapshot_sha256": sha256(output / "snapshot.json"), "runtime_execution_verified": False}, indent=2))


if __name__ == "__main__":
    main()
