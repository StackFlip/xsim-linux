#!/usr/bin/env python3
"""Stage a checked original-QuartzCore CPU-fallback selector without installing it."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from build_apple_surface_probe import RUNTIME, uuid_x86_64

ROOT = Path(__file__).resolve().parent.parent
UUID = "cfc8fddc7c8a337e85119c201e360279"
GATES = {
    0x2ED2A2: bytes.fromhex("e8fb870200"),
    0x1A853A: bytes.fromhex("4c89e74889de5b415c415e415f5de927800d00"),
    0x1A8637: bytes.fromhex("e9767f0d00"),
    0x280648: bytes.fromhex("554889e54156534889fb"),
}

def intel_slice(data: bytes) -> bytes:
    if data[:4] != b"\xca\xfe\xba\xbe": return data
    count = struct.unpack_from(">I", data, 4)[0]
    for index in range(count):
        cpu, _, offset, size, _ = struct.unpack_from(">5I", data, 8 + index * 20)
        if cpu == 0x01000007: return data[offset:offset + size]
    raise ValueError("No Intel slice")

def verify_gates(library: Path) -> None:
    if uuid_x86_64(library) != UUID: raise ValueError("Unsupported QuartzCore UUID")
    data = intel_slice(library.read_bytes())
    count, total = struct.unpack_from("<2I", data, 16)
    cursor, segments = 32, []
    for _ in range(count):
        command, size = struct.unpack_from("<2I", data, cursor)
        if size < 8 or cursor + size > 32 + total: raise ValueError("Invalid load command")
        if command == 0x19:
            vm, _, offset, length = struct.unpack_from("<4Q", data, cursor + 24)
            segments.append((vm, offset, length))
        cursor += size
    for address, expected in GATES.items():
        segment = next(s for s in segments if s[0] <= address and address + len(expected) <= s[0] + s[2])
        offset = segment[1] + address - segment[0]
        if data[offset:offset + len(expected)] != expected:
            raise ValueError(f"QuartzCore instruction gate failed at {address:#x}")

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=RUNTIME)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display")
    args = parser.parse_args()
    library = args.runtime.resolve() / "System/Library/Frameworks/QuartzCore.framework/QuartzCore"
    verify_gates(library)
    output = args.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    declarations = output / "ca-software-link-interfaces"; declarations.mkdir(exist_ok=True)
    interfaces = {
        "libSystem": ("/usr/lib/libSystem.B.dylib", ["_dladdr", "_dlerror", "_dlopen", "_dlsym", "_getenv", "_printf", "_fflush"]),
        "Metal": ("/System/Library/Frameworks/Metal.framework/Metal", ["_MTLCreateSystemDefaultDevice"]),
    }
    for name, (install, symbols) in interfaces.items():
        (declarations / f"{name}.tbd").write_text("--- !tapi-tbd\ntbd-version: 4\n"
            "targets: [ x86_64-ios-simulator ]\n" + f"install-name: '{install}'\n"
            "exports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    commands = []
    for source, target, dylib in (("ca_software_compat.c", "XsimCASoftwareSim.dylib", True),
                                  ("ca_software_probe.c", "ca-software-probe-sim", False)):
        object_path = output / (Path(source).stem + ".o")
        command = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2",
                   "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-c",
                   str(ROOT / "native/display" / source), "-o", str(object_path)]
        subprocess.run(command, check=True); commands.append(command)
        command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5",
                   str(declarations / "libSystem.tbd"), str(object_path), "-o", str(output / target)]
        if dylib:
            command += ["-dylib", "-install_name", "@rpath/XsimCASoftwareSim.dylib", str(declarations / "Metal.tbd")]
        subprocess.run(command, check=True); commands.append(command)
    report = {
        "installed": False, "platform_id": 7, "quartzcore": str(library), "quartzcore_x86_uuid": UUID,
        "quartzcore_sha256": hashlib.sha256(library.read_bytes()).hexdigest(),
        "instruction_gates": {hex(address): data.hex() for address, data in GATES.items()},
        "artifacts": {name: hashlib.sha256((output / name).read_bytes()).hexdigest()
                      for name in ("XsimCASoftwareSim.dylib", "ca-software-probe-sim")},
        "selector": "XSIM_CA_SOFTWARE_RENDERER=1", "compositor_call_return_offset": "0x2ed2a7",
        "action": "return no MTLDevice at checked CAMetalContextCreate callsite; other callers forward unchanged",
        "software_renderer_verified": False, "genuine_ios_frame_verified": False,
        "simulator_boot_verified": False, "commands": commands,
        "link_interfaces": "build-only TAPI public declarations; no runtime implementation",
    }
    (output / "ca-software-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"staged": True, "installed": False, "quartzcore_x86_uuid": UUID}))

if __name__ == "__main__": main()
