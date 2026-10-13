#!/usr/bin/env python3
"""Stage independent SFB sender-audit and Qt payload provenance artifacts."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--viewer-build", type=Path, required=True)
    parser.add_argument("--base-snapshot", type=Path, default=ROOT / ".cache/large/display-host-provider-v2a/snapshot.json")
    parser.add_argument("--sysroot", type=Path, default=ROOT / ".cache/darling-root/usr/libexec/darling")
    args = parser.parse_args()
    output, viewer_build, snapshot_path, sysroot = (getattr(args, name).resolve() for name in
                                                  ("output", "viewer_build", "base_snapshot", "sysroot"))
    large = Path("/mnt/DATA/xsim-linux-cache")
    if not output.is_relative_to(large) or not viewer_build.is_relative_to(large):
        raise ValueError("Display binaries and build directories belong under .cache/large")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty build destination")
    output.mkdir(parents=True, exist_ok=True)
    snapshot = json.loads(snapshot_path.read_text())
    base = snapshot_path.parent
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    if snapshot.get("owner") != "display" or snapshot.get("frozen") is not True:
        raise ValueError("Use an immutable display-owned base host snapshot")
    for name, digest in snapshot["files"].items():
        path = base / name
        if path.stat().st_mode & 0o222 or sha(path) != digest:
            raise ValueError(f"Frozen base host payload changed: {name}")
    commands = []
    for source in ("sfb_listener.c", "iosurface_export.c", "bootstrap_legacy.c", "bootstrap_host.c", "host_process_observer.c", "indigo_input_bridge.c"):
        commands.append(["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra",
                         "-Werror", "-fno-stack-protector", "-fblocks", "-c", str(ROOT / "native/display" / source),
                         "-o", str(output / (Path(source).stem + ".o"))])
    commands.append(["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
                     "-syslibroot", str(sysroot), "-L" + str(sysroot / "usr/lib"), "-F" + str(sysroot / "System/Library/Frameworks"),
                     "-lSystem", "-framework", "Foundation", "-framework", "CoreFoundation", str(base / "XsimIOSurface.dylib"),
                     "-rpath", "/Volumes/SystemRoot" + str(base), "-o", str(output / "sfb-listener"),
                     *[str(output / (name + ".o")) for name in ("sfb_listener", "iosurface_export", "bootstrap_legacy", "bootstrap_host")]])
    commands.append(["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
                     "-syslibroot", str(sysroot), "-L" + str(sysroot / "usr/lib"), "-lSystem",
                     "-o", str(output / "host-process-observer"), str(output / "host_process_observer.o"),
                     str(output / "bootstrap_legacy.o")])
    commands.append(["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
                     "-syslibroot", str(sysroot), "-L"+str(sysroot/"usr/lib"), "-F"+str(sysroot/"System/Library/Frameworks"),
                     "-lSystem", "-framework", "Foundation", "-framework", "CoreFoundation", str(base/"XsimIOSurface.dylib"),
                     "-rpath", "/Volumes/SystemRoot"+str(base), "-o", str(output/"indigo-input-bridge"),
                     *[str(output/(name+".o")) for name in ("indigo_input_bridge", "iosurface_export", "bootstrap_legacy", "bootstrap_host")]])
    commands.extend([["cmake", "-S", str(ROOT / "native/display"), "-B", str(viewer_build), "-G", "Ninja"],
                     ["cmake", "--build", str(viewer_build)]])
    records = []
    for command in commands:
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append({"command": command, "exit_code": result.returncode, "stdout": result.stdout,
                        "stderr": result.stderr, "elapsed_seconds": time.monotonic() - started})
        if result.returncode:
            (output / "failed-build.json").write_text(json.dumps(records, indent=2) + "\n")
            raise RuntimeError(result.stderr)
    shutil.copy2(viewer_build / "xsim-display", output / "xsim-display")
    sources = ["sfb_listener.c", "iosurface_export.c", "iosurface_export.h", "frame_sha256.h", "viewer.cpp",
               "protocol.h", "input_protocol.h", "indigo_input_bridge.c", "indigo_wire.h", "bootstrap_legacy.c", "bootstrap_legacy.h", "bootstrap_host.c", "host_process_observer.c", "CMakeLists.txt"]
    manifest = {"owner": "display", "installed": False, "base_snapshot": {"path": str(snapshot_path), "sha256": sha(snapshot_path)},
                "sources": {name: sha(ROOT / "native/display" / name) for name in sources}, "records": records,
                "artifacts": {name: sha(output / name) for name in ("sfb-listener", "xsim-display", "host-process-observer", "indigo-input-bridge")},
                "listener_selector": "--trace-origin 1; audit trailer requested independently of --runtime/--diagnostic frame flags",
                "source_identity": "Actual received Mach audit token; unavailable or zero identities remain explicit",
                "payload_identity": "SHA256 of exact locked surface bytes copied to socket, matched independently by Qt raw payload hash and PNG RGBA readback",
                "frame_protocol_changed": False, "original_apple_files_modified": False,
                "input_observer": "XSIM_INDIGO_TRACE_ORIGIN=1 requests actual registration audit and hashes real outgoing messages; payload and flags unchanged; cleanup releases identified separately",
                "original_hid_registration_verified": False, "application_input_verified": False,
                "original_runtime_frame_verified": False, "springboard_pixels_verified": False, "simulator_boot_verified": False}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"staged": True, "listener": str(output / "sfb-listener"), "viewer": str(output / "xsim-display")}))


if __name__ == "__main__":
    main()
