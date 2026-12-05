#!/usr/bin/env python3
"""Stage explicit original-child host authority initialization without installing it."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from build_apple_surface_probe import ROOT, RUNTIME, uuid_x86_64
from build_iosurface_host_bridge import verify
from build_runtime_sfb_probe import SFB


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    xpc = RUNTIME / "usr/lib/system/libxpc.dylib"
    verify(xpc, "5c74d94fa65c39d3823c1f19b994db3d", {0x161ca: bytes.fromhex("554889e54883ec20488b059fe2020048")})
    verify(SFB, "2558e10ed0373bedabcdf81a7285e6c9", {
        0x9533: bytes.fromhex("554889e541565389fb"), 0x95a0: bytes.fromhex("554889e55350")})
    symbols = ["_NDR_record", "___bzero", "_dlopen", "_dlsym", "_dladdr", "_getenv", "_getpid", "_getprogname", "_getuid", "_geteuid",
               "_printf", "_fflush", "___error", "__exit", "_mach_task_self_", "_task_get_special_port", "_mach_port_type",
               "_mach_port_get_refs", "_mach_port_deallocate", "_mach_port_destroy", "_mach_msg", "_mach_msg_destroy",
               "_mach_reply_port", "_memset", "_strcmp"]
    stub = output / "libSystem.tbd"
    stub.write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n"
                    "install-name: '/usr/lib/libSystem.B.dylib'\nexports:\n"
                    "  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    records = []
    commands = []
    for source in ("runtime_host_init.c", "bootstrap_legacy.c", "runtime_host_init_probe.c"):
        commands.append(["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra",
                         "-Werror", "-fno-stack-protector", "-c", str(ROOT / "native/display" / source), "-o", str(output / (Path(source).stem + ".o"))])
    library = output / "XsimRuntimeHostInitSim.dylib"
    probe = output / "runtime-host-init-probe-sim"
    link = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5"]
    commands.append(link + ["-dylib", "-install_name", "@rpath/XsimRuntimeHostInitSim.dylib", "-o", str(library),
                            str(output / "runtime_host_init.o"), str(output / "bootstrap_legacy.o"), str(stub)])
    commands.append(link + ["-o", str(probe), str(output / "runtime_host_init_probe.o"), str(stub)])
    for command in commands:
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append({"command": command, "exit_code": result.returncode, "stdout": result.stdout,
                        "stderr": result.stderr, "elapsed_seconds": time.monotonic() - started})
        if result.returncode:
            (output / "failed-build.json").write_text(json.dumps(records, indent=2) + "\n")
            raise RuntimeError(result.stderr)
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    sources = {name: sha(ROOT / "native/display" / name) for name in
               ("runtime_host_init.c", "runtime_host_init_probe.c", "bootstrap_legacy.c", "apple_image.h", "bootstrap_legacy.h")}
    manifest = {"installed": False, "platform_id": 7, "selector": "XSIM_RUNTIME_HOST_INIT=1",
                "artifacts": {str(path): sha(path) for path in (library, probe)}, "sources": sources, "records": records,
                "original_images": {name: {"path": str(path), "uuid": uuid_x86_64(path), "sha256": sha(path)}
                                    for name, path in (("libxpc", xpc), ("SimFramebuffer", SFB))},
                "required_insertions": ["XsimXPCShmemSim.dylib", "XsimIOSurfaceHostSim.dylib", "XsimHIDHostSim.dylib", "XsimRuntimeHostInitSim.dylib"],
                "required_environment": {"XSIM_IOSURFACE_HOST_BRIDGE": "1", "SIMULATOR_FRAMEBUFFER_FRAMEWORK": "original platform7 SimFramebuffer executable absolute path"},
                "parent_endpoint": "com.apple.CoreSimulator.host.bootstrap_port",
                "authority_contract": "UUID/bytes-checked original libxpc modern lookup in unchanged child Task4; actual parent send right retained separately by IOSurface/HID adapters; actual legacy SFB lookup and original setter exactly once",
                "startup_order": "Canonical parent-host endpoint and all managed host services ready before original UI job execution",
                "failure": "Explicitly enabled failure reports actual phase/result and exits78 before original main; no host-domain fallback",
                "cleanup": "Bounded probe clears only after consumers finish; original daemon configuration lasts its real task lifetime",
                "original_child_host_initialization_verified": False, "original_sfb_fence_verified": False,
                "original_hid_callback_verified": False, "springboard_pixels_verified": False, "simulator_boot_verified": False}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"staged": True, "library": str(library), "probe": str(probe)}))


if __name__ == "__main__":
    main()
