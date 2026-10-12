#!/usr/bin/env python3
"""Stage a platform-7 probe of the original Apple IOSurface client; do not install it."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / ".cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"

def uuid_x86_64(path: Path) -> str:
    data = path.read_bytes()
    if data[:4] == b"\xca\xfe\xba\xbe":
        count = struct.unpack_from(">I", data, 4)[0]
        for index in range(count):
            cpu, _, offset, size, _ = struct.unpack_from(">5I", data, 8 + index * 20)
            if cpu == 0x01000007:
                data = data[offset:offset + size]
                break
        else: raise ValueError("Apple IOSurface contains no Intel slice")
    magic, cpu, _, _, count, size, _, _ = struct.unpack_from("<8I", data)
    if magic != 0xfeedfacf or cpu != 0x01000007: raise ValueError("Expected Intel Mach-O")
    cursor = 32
    for _ in range(count):
        command, length = struct.unpack_from("<2I", data, cursor)
        if length < 8 or cursor + length > 32 + size: raise ValueError("Invalid Mach-O load command")
        if command == 0x1b and length == 24: return data[cursor + 8:cursor + 24].hex()
        cursor += length
    raise ValueError("Apple IOSurface has no image UUID")

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=RUNTIME)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display")
    args = parser.parse_args()
    runtime, output = args.runtime.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "native/display"
    commands = []
    for name, extra in (("apple_surface_probe.c", []), ("iosurface_export.c", ["-DXSIM_DYNAMIC_ONLY"])):
        command = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2",
                   "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", *extra,
                   "-c", str(source / name), "-o", str(output / (Path(name).stem + "_sim.o"))]
        subprocess.run(command, check=True); commands.append(command)
    executable = output / "apple-surface-probe-sim"
    # Build-only SDK declarations avoid ld64 recursively inspecting macOS
    # host reexports in the supplied Simulator libSystem. They implement no
    # functions. Runtime binding still uses Apple's exact canonical IDs.
    interfaces = {
        "libSystem": ("/usr/lib/libSystem.B.dylib", ["___error", "_close", "_connect", "_setsockopt", "_socket",
                      "_write", "_dladdr", "_dlerror", "_dlopen", "_dlsym", "_fflush", "_getenv",
                      "_mach_port_deallocate", "_mach_task_self_", "_printf", "_task_get_special_port"]),
        "libobjc": ("/usr/lib/libobjc.A.dylib", ["_objc_autoreleasePoolPop", "_objc_autoreleasePoolPush"]),
        "CoreFoundation": ("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",
                           ["_CFDictionaryCreate", "_CFNumberCreate", "_CFRelease",
                            "_kCFTypeDictionaryKeyCallBacks", "_kCFTypeDictionaryValueCallBacks"]),
    }
    stubs = output / "ios-simulator-link-interfaces"
    stubs.mkdir(exist_ok=True)
    for name, (install_name, symbols) in interfaces.items():
        (stubs / f"{name}.tbd").write_text("--- !tapi-tbd\ntbd-version: 4\n"
            "targets: [ x86_64-ios-simulator ]\n" + f"install-name: '{install_name}'\n"
            "exports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5",
               *[str(stubs / f"{name}.tbd") for name in interfaces],
               "-o", str(executable), str(output / "apple_surface_probe_sim.o"),
               str(output / "iosurface_export_sim.o")]
    subprocess.run(command, check=True); commands.append(command)
    library = runtime / "System/Library/Frameworks/IOSurface.framework/IOSurface"
    report = {"platform": "iOS Simulator", "platform_id": 7, "installed": False,
              "executable": str(executable), "executable_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
              "apple_iosurface": str(library), "apple_iosurface_sha256": hashlib.sha256(library.read_bytes()).hexdigest(),
              "apple_iosurface_x86_uuid": uuid_x86_64(library), "commands": commands,
              "link_interfaces": "build-only TAPI declarations; no implementation or runtime replacement",
              "genuine_iosurface_client_verified": False, "simulator_boot_verified": False}
    (output / "apple-surface-probe-sim.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"staged": True, "executable": str(executable), "apple_iosurface_x86_uuid": report["apple_iosurface_x86_uuid"]}))

if __name__ == "__main__": main()
