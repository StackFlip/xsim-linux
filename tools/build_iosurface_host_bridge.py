#!/usr/bin/env python3
"""Stage a checked original-XPC IOSurface host connector, without installing it."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from build_apple_surface_probe import RUNTIME, uuid_x86_64
from build_ca_software import intel_slice

ROOT = Path(__file__).resolve().parent.parent
XPC_UUID = "5c74d94fa65c39d3823c1f19b994db3d"
SURFACE_UUID = "de6d901187273941ae180012fc708e0f"
GATES = {0xB541: bytes.fromhex("8b87c0000000c3"), 0xE45E: bytes.fromhex("c783c000000002000000"),
         0x36CA0: bytes.fromhex("435058403f63707821435058")}

def verify(path: Path, uuid: str, gates: dict[int, bytes]) -> None:
    if uuid_x86_64(path) != uuid: raise ValueError(f"Unsupported image UUID: {path}")
    data = intel_slice(path.read_bytes())
    count, size = struct.unpack_from("<2I", data, 16)
    cursor, segments = 32, []
    for _ in range(count):
        command, length = struct.unpack_from("<2I", data, cursor)
        if length < 8 or cursor + length > 32 + size: raise ValueError("Bad load command")
        if command == 0x19:
            vm, _, offset, length_bytes = struct.unpack_from("<4Q", data, cursor + 24)
            segments.append((vm, offset, length_bytes))
        cursor += length
    for address, expected in gates.items():
        segment = next(s for s in segments if s[0] <= address and address + len(expected) <= s[0] + s[2])
        offset = segment[1] + address - segment[0]
        if data[offset:offset + len(expected)] != expected: raise ValueError(f"Gate failed at {address:#x}")

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=RUNTIME)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display")
    parser.add_argument("--sysroot", type=Path, default=ROOT / ".cache/darling-root/usr/libexec/darling")
    args = parser.parse_args()
    runtime, output, sysroot = args.runtime.resolve(), args.output.resolve(), args.sysroot.resolve()
    output.mkdir(parents=True, exist_ok=True)
    xpc = runtime / "usr/lib/system/libxpc.dylib"
    surface = runtime / "System/Library/Frameworks/IOSurface.framework/IOSurface"
    verify(xpc, XPC_UUID, GATES)
    verify(surface, SURFACE_UUID, {0x8AF5: bytes.fromhex("e80e600000"), 0x8B00: bytes.fromhex("e809600000")})
    stubs = output / "iosurface-host-link-interfaces"; stubs.mkdir(exist_ok=True)
    interfaces = {
        "libSystem": ("/usr/lib/libSystem.B.dylib", ["_NDR_record", "___bzero", "_bootstrap_port", "_dladdr",
            "_fflush", "_getenv", "_mach_msg", "_mach_msg_destroy", "_mach_port_deallocate", "_mach_port_destroy", "_mach_reply_port", "_mach_port_type", "_mach_port_mod_refs", "_mach_port_get_refs", "_mach_port_allocate",
            "_mach_task_self_", "_memset", "_printf", "_task_get_special_port", "__NSConcreteGlobalBlock"]),
        "libxpc": ("/usr/lib/system/libxpc.dylib", ["__xpc_type_connection", "__xpc_type_dictionary", "_xpc_get_type",
            "_xpc_connection_activate", "_xpc_connection_cancel", "_xpc_connection_create_from_endpoint",
            "_xpc_connection_create_mach_service", "_xpc_connection_enable_sim2host_4sim",
            "_xpc_connection_set_event_handler", "_xpc_connection_set_target_queue",
            "_xpc_connection_send_message_with_reply_sync", "_xpc_dictionary_create", "_xpc_dictionary_get_data",
            "_xpc_dictionary_get_uint64", "_xpc_dictionary_set_uint64", "_xpc_endpoint_create_mach_port_4sim", "_xpc_release"]),
    }
    for name, (install, symbols) in interfaces.items():
        (stubs / f"{name}.tbd").write_text("--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n" +
            f"install-name: '{install}'\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ " + ", ".join(symbols) + " ]\n...\n")
    commands = []
    for name in ("bootstrap_legacy.c", "iosurface_host_compat.c", "iosurface_host_wire_probe.c", "iosurface_parent_probe.c"):
        cmd = ["clang-19", "--target=x86_64-apple-ios26.5-simulator", "-ffreestanding", "-O2", "-Wall", "-Wextra",
               "-Werror", "-fno-stack-protector", "-fblocks", "-c", str(ROOT / "native/display" / name),
               "-o", str(output / (Path(name).stem + "_sim.o"))]
        subprocess.run(cmd, check=True); commands.append(cmd)
    dylib = output / "XsimIOSurfaceHostSim.dylib"
    cmd = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5",
           "-dylib", "-install_name", "@rpath/XsimIOSurfaceHostSim.dylib", "-o", str(dylib),
           str(output / "bootstrap_legacy_sim.o"), str(output / "iosurface_host_compat_sim.o"),
           *[str(stubs / f"{name}.tbd") for name in interfaces]]
    subprocess.run(cmd, check=True); commands.append(cmd)
    from verify_native_display import guest
    rpath = guest(output)  # repository or .cache/large build directories, as Darling sees them
    for source, binary in (("iosurface_host_wire_probe", "iosurface-host-wire-probe-sim"),
                           ("iosurface_parent_probe", "iosurface-parent-probe-sim")):
        cmd = ["ld64.lld", "-arch", "x86_64", "-platform_version", "ios-simulator", "26.5", "26.5",
               "-o", str(output / binary), str(output / (source + "_sim.o")),
               str(dylib), "-rpath", rpath, *[str(stubs / f"{name}.tbd") for name in interfaces]]
        subprocess.run(cmd, check=True); commands.append(cmd)
    for name in ("bootstrap_legacy.c", "bootstrap_legacy_probe.c"):
        cmd = ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra",
               "-Werror", "-fno-stack-protector", "-c", str(ROOT / "native/display" / name),
               "-o", str(output / (Path(name).stem + ".o"))]
        subprocess.run(cmd, check=True); commands.append(cmd)
    cmd = ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0", "-syslibroot", str(sysroot),
           "-L" + str(sysroot / "usr/lib"), "-lSystem", str(output / "bootstrap_legacy.o"),
           str(output / "bootstrap_legacy_probe.o"), "-o", str(output / "bootstrap-legacy-probe")]
    subprocess.run(cmd, check=True); commands.append(cmd)
    report = {"installed": False, "platform_id": 7, "selector": "XSIM_IOSURFACE_HOST_BRIDGE=1",
        "service": "com.apple.IOSurface.Remote", "lookup_wire": "Darling launchd job MIG404; on1099 obtain actual per-user context via MIG418 then retry404 once and drop returned context right; owned task_get_special_port(task,4) send right",
        "serializer": "original Apple mode0; magic0x40585043/version5", "original_mode2_magic": "0x58504321",
        "original_default_mode1_magic": "0x7870633f", "connection_platform_field": "0xc0", "activation_state_field": "0x40",
        "caller_create_gate": "IOSurface+0x8afa", "caller_enable_gate": "IOSurface+0x8b05",
        "xpc_uuid": XPC_UUID, "xpc_sha256": hashlib.sha256(xpc.read_bytes()).hexdigest(),
        "iosurface_uuid": SURFACE_UUID, "iosurface_sha256": hashlib.sha256(surface.read_bytes()).hexdigest(),
        "gates": {hex(address): data.hex() for address, data in GATES.items()},
        "parent_bootstrap_contract": "explicit xsim_iosurface_host_use_parent_port(real_parent_send_right) before connections; original modern child lookup resolves host endpoint; clear after last lookup",
        "artifacts": {name: hashlib.sha256((output / name).read_bytes()).hexdigest() for name in
            ("XsimIOSurfaceHostSim.dylib", "iosurface-host-wire-probe-sim", "iosurface-parent-probe-sim", "bootstrap-legacy-probe")},
        "original_apple_wire_verified": False, "genuine_iosurface_client_verified": False,
        "genuine_ios_frame_verified": False, "simulator_boot_verified": False, "commands": commands}
    (output / "iosurface-host-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"staged": True, "installed": False, "xpc_uuid": XPC_UUID}))

if __name__ == "__main__": main()
