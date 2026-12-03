#!/usr/bin/env python3
"""Build the Metal Step 2 host trace server, simulator probe, and XsimMetalHostSim.dylib bridge."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SYSROOT = Path("/mnt/DATA/xsim-linux-cache/v1/b1/display-sysroot")
DEFAULT_DISPLAY_BASE = Path("/mnt/DATA/xsim-linux-cache/v1b-compare-claude/b-C/display")
DEFAULT_RUNTIME = ROOT / ".cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"
DEFAULT_OUTPUT = ROOT / ".cache/large/metal-step2-build"

XPC_UUID = "5c74d94fa65c39d3823c1f19b994db3d"
XPC_GATES = {
    0xB541: bytes.fromhex("8b87c0000000c3"),
    0xE45E: bytes.fromhex("c783c000000002000000"),
    0x36CA0: bytes.fromhex("435058403f63707821435058"),
}
DRIVER_UUID = "1b77a223cc083c90acf2401df0d4b14a"
DRIVER_GATES = {
    0x31B2: bytes.fromhex("e8590c0200"),
    0x3259: bytes.fromhex("e8e40c0200"),
    0x3273: bytes.fromhex("e8d00c0200"),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def intel_slice(data: bytes, path: Path) -> bytes:
    if data[:4] == b"\xca\xfe\xba\xbe":
        count = struct.unpack_from(">I", data, 4)[0]
        for index in range(count):
            cpu, _, offset, size, _ = struct.unpack_from(">5I", data, 8 + index * 20)
            if cpu == 0x01000007:
                return data[offset:offset + size]
        raise ValueError(f"{path} contains no x86_64 slice")
    return data


def verify_gates(path: Path, expected_uuid: str, gates: dict[int, bytes]) -> None:
    if uuid_x86_64(path) != expected_uuid:
        raise ValueError(f"Unsupported image UUID for {path}: got {uuid_x86_64(path)}, expected {expected_uuid}")
    data = intel_slice(path.read_bytes(), path)
    count, size = struct.unpack_from("<2I", data, 16)
    cursor, segments = 32, []
    for _ in range(count):
        command, length = struct.unpack_from("<2I", data, cursor)
        if length < 8 or cursor + length > 32 + size:
            raise ValueError(f"{path} has invalid Mach-O load command")
        if command == 0x19 and length >= 72:
            vm, _, offset, length_bytes = struct.unpack_from("<4Q", data, cursor + 24)
            segments.append((vm, offset, length_bytes))
        cursor += length
    for address, expected in gates.items():
        segment = next(
            (s for s in segments if s[0] <= address and address + len(expected) <= s[0] + s[2]),
            None,
        )
        if segment is None:
            raise ValueError(f"{path} missing segment covering {address:#x}")
        offset = segment[1] + address - segment[0]
        if data[offset:offset + len(expected)] != expected:
            raise ValueError(f"Instruction gate failed at {path}+{address:#x}")


def uuid_x86_64(path: Path) -> str:
    data = intel_slice(path.read_bytes(), path)
    magic, cpu, _, _, count, size, _, _ = struct.unpack_from("<8I", data)
    if magic != 0xFEEDFACF or cpu != 0x01000007:
        raise ValueError(f"{path} is not x86_64 Mach-O")
    cursor = 32
    for _ in range(count):
        command, length = struct.unpack_from("<2I", data, cursor)
        if length < 8 or cursor + length > 32 + size:
            raise ValueError(f"{path} has invalid Mach-O load command")
        if command == 0x1B and length == 24:
            return data[cursor + 8:cursor + 24].hex()
        cursor += length
    raise ValueError(f"{path} has no LC_UUID")


def write_tbd_stubs(directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    declarations = {
        "libSystem": (
            "/usr/lib/libSystem.B.dylib",
            [
                "_NDR_record",
                "___bzero",
                "_bootstrap_look_up",
                "_bootstrap_port",
                "_dladdr",
                "_dlsym",
                "_fflush",
                "_getenv",
                "_getpid",
                "_getprogname",
                "_getuid",
                "_geteuid",
                "_mach_msg",
                "_mach_msg_destroy",
                "_mach_port_deallocate",
                "_mach_port_destroy",
                "_mach_port_mod_refs",
                "_mach_port_type",
                "_mach_reply_port",
                "_mach_task_self_",
                "_memset",
                "_printf",
                "_snprintf",
                "_task_get_special_port",
            ],
        ),
        "libxpc": (
            "/usr/lib/system/libxpc.dylib",
            [
                "__xpc_type_connection",
                "__xpc_type_dictionary",
                "_xpc_connection_create_from_endpoint",
                "_xpc_connection_create_mach_service",
                "_xpc_connection_enable_sim2host_4sim",
                "_xpc_connection_set_target_queue",
                "_xpc_endpoint_create_mach_port_4sim",
                "_xpc_get_type",
                "_xpc_release",
            ],
        ),
        "libobjc": (
            "/usr/lib/libobjc.A.dylib",
            [
                "_class_getName",
                "_objc_autoreleasePoolPop",
                "_objc_autoreleasePoolPush",
                "_objc_msgSend",
                "_objc_release",
                "_object_getClass",
                "_sel_registerName",
            ],
        ),
        "CoreFoundation": (
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",
            [
                "_CFRelease",
                "_CFStringCreateWithCString",
            ],
        ),
        "Metal": (
            "/System/Library/Frameworks/Metal.framework/Metal",
            [
                "_MTLCreateSystemDefaultDevice",
            ],
        ),
    }
    stubs: dict[str, Path] = {}
    for name, (install_name, symbols) in declarations.items():
        stub = directory / f"{name}.tbd"
        stub.write_text(
            "--- !tapi-tbd\n"
            "tbd-version: 4\n"
            "targets: [ x86_64-ios-simulator ]\n"
            f"install-name: '{install_name}'\n"
            "exports:\n"
            "  - targets: [ x86_64-ios-simulator ]\n"
            "    symbols: [ " + ", ".join(symbols) + " ]\n"
            "...\n"
        )
        stubs[name] = stub
    return stubs


def build_display_provider_snapshot(
    output: Path,
    sysroot: Path,
    display_base: Path = DEFAULT_DISPLAY_BASE,
) -> tuple[Path, list[list[str]], dict[str, str]]:
    """Build updated XsimIOSurface.dylib + iosurface-remote-server into a frozen snapshot."""
    output = output.resolve()
    source_dir = ROOT / "native/display"
    dp = output / "display-provider"
    if dp.exists():
        for item in dp.rglob("*"):
            if not item.is_symlink() and item.is_file():
                item.chmod(0o644)
            elif item.is_dir():
                item.chmod(0o755)
        shutil.rmtree(dp)
    dp.mkdir(parents=True, exist_ok=True)

    commands: list[list[str]] = []
    dp_objs: dict[str, Path] = {}
    for name in (
        "iosurface_cpu.m",
        "iosurface_export.c",
        "iosurface_remote_server.c",
        "bootstrap_legacy.c",
        "bootstrap_host.c",
    ):
        obj = output / (Path(name).stem + "_dp_macos.o")
        cmd = [
            "clang-19",
            "--target=x86_64-apple-macos11.0",
            "-ffreestanding",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fno-stack-protector",
            "-fblocks",
            "-c",
            str(source_dir / name),
            "-o",
            str(obj),
        ]
        subprocess.run(cmd, check=True)
        commands.append(cmd)
        dp_objs[name] = obj

    base_link = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "macos",
        "11.0",
        "11.0",
        "-syslibroot",
        str(sysroot),
        "-L" + str(sysroot / "usr/lib"),
        "-F" + str(sysroot / "System/Library/Frameworks"),
        "-lSystem",
        "-framework",
        "Foundation",
        "-framework",
        "CoreFoundation",
    ]
    iosurface_dylib = dp / "XsimIOSurface.dylib"
    dylib_link = base_link + [
        "-dylib",
        "-install_name",
        "@rpath/XsimIOSurface.dylib",
        "-o",
        str(iosurface_dylib),
        str(dp_objs["iosurface_cpu.m"]),
    ]
    subprocess.run(dylib_link, check=True)
    commands.append(dylib_link)

    remote_server = dp / "iosurface-remote-server"
    remote_link = base_link + [
        "-framework",
        "IOKit",
        "-L" + str(sysroot / "usr/lib/system"),
        "-lxpc",
        str(iosurface_dylib),
        "-rpath",
        "/Volumes/SystemRoot" + str(dp),
        "-o",
        str(remote_server),
        str(dp_objs["iosurface_remote_server.c"]),
        str(dp_objs["iosurface_export.c"]),
        str(dp_objs["bootstrap_legacy.c"]),
        str(dp_objs["bootstrap_host.c"]),
    ]
    subprocess.run(remote_link, check=True)
    commands.append(remote_link)

    fw_a = dp / "IOSurface.framework/Versions/A"
    fw_a.mkdir(parents=True, exist_ok=True)
    (fw_a / "IOSurface").symlink_to("../../../XsimIOSurface.dylib")
    (dp / "IOSurface.framework/IOSurface").symlink_to("Versions/A/IOSurface")

    for name, mode in (
        ("sfb-listener", 0o555),
        ("host-mode-configuration.json", 0o444),
        ("addon.json", 0o444),
    ):
        src = display_base / name
        if not src.exists():
            raise FileNotFoundError(f"Missing frozen display provider file at {src}")
        dst = dp / name
        shutil.copy2(src, dst, follow_symlinks=True)
        dst.chmod(mode)

    iosurface_dylib.chmod(0o555)
    remote_server.chmod(0o555)

    required_rels = (
        "addon.json",
        "host-mode-configuration.json",
        "sfb-listener",
        "iosurface-remote-server",
        "XsimIOSurface.dylib",
        "IOSurface.framework/IOSurface",
        "IOSurface.framework/Versions/A/IOSurface",
    )
    files_map = {rel: sha256(dp / rel) for rel in required_rels}
    snap_path = dp / "snapshot.json"
    snap_path.write_text(json.dumps({"files": files_map}, indent=2) + "\n")
    snap_path.chmod(0o444)
    return dp, commands, files_map


def build(output: Path, sysroot: Path, runtime: Path | None = None) -> dict:
    output = output.resolve()
    sysroot = sysroot.resolve()
    if not (sysroot / "usr/lib/libSystem.B.dylib").exists():
        raise FileNotFoundError(f"Missing macOS display sysroot libSystem at {sysroot}")
    if not (sysroot / "usr/lib/system/libxpc.dylib").exists():
        raise FileNotFoundError(f"Missing macOS display sysroot libxpc at {sysroot}")

    output.mkdir(parents=True, exist_ok=True)
    source_dir = ROOT / "native/display"
    display_provider, dp_cmds, dp_files = build_display_provider_snapshot(output, sysroot)
    commands: list[list[str]] = list(dp_cmds)

    server_sources = ("metal_sim_server.c", "bootstrap_legacy.c", "bootstrap_host.c")
    server_objs: list[Path] = []
    for name in server_sources:
        obj = output / (Path(name).stem + "_macos.o")
        cmd = [
            "clang-19",
            "--target=x86_64-apple-macos11.0",
            "-ffreestanding",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fno-stack-protector",
            "-fblocks",
            "-c",
            str(source_dir / name),
            "-o",
            str(obj),
        ]
        subprocess.run(cmd, check=True)
        commands.append(cmd)
        server_objs.append(obj)

    server_bin = output / "metal-sim-server"
    server_link = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "macos",
        "11.0",
        "11.0",
        "-syslibroot",
        str(sysroot),
        "-L" + str(sysroot / "usr/lib"),
        "-L" + str(sysroot / "usr/lib/system"),
        "-F" + str(sysroot / "System/Library/Frameworks"),
        "-lSystem",
        "-lxpc",
        "-framework",
        "CoreFoundation",
        str(display_provider / "XsimIOSurface.dylib"),
        "-rpath",
        "/Volumes/SystemRoot" + str(display_provider),
        "-o",
        str(server_bin),
        *[str(o) for o in server_objs],
    ]
    subprocess.run(server_link, check=True)
    commands.append(server_link)

    shmem_wire_src = ROOT / "native/xpc_shmem_wire.c"
    shmem_wire_obj = output / "xpc_shmem_wire_macos.o"
    shmem_wire_compile = [
        "clang-19",
        "--target=x86_64-apple-macos11.0",
        "-ffreestanding",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-fno-stack-protector",
        "-c",
        str(shmem_wire_src),
        "-o",
        str(shmem_wire_obj),
    ]
    subprocess.run(shmem_wire_compile, check=True)
    commands.append(shmem_wire_compile)

    shmem_wire_dylib = output / "XsimXPCShmemWire.dylib"
    shmem_wire_link = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "macos",
        "11.0",
        "11.0",
        "-dylib",
        "-install_name",
        "@rpath/XsimXPCShmemWire.dylib",
        "-syslibroot",
        str(sysroot),
        "-L" + str(sysroot / "usr/lib"),
        "-L" + str(sysroot / "usr/lib/system"),
        "-lSystem",
        "-lobjc",
        "-lxpc",
        "-o",
        str(shmem_wire_dylib),
        str(shmem_wire_obj),
    ]
    subprocess.run(shmem_wire_link, check=True)
    commands.append(shmem_wire_link)

    stubs = write_tbd_stubs(output / "metal-sim-link-interfaces")
    probe_obj = output / "metal_sim_probe_sim.o"
    probe_compile = [
        "clang-19",
        "--target=x86_64-apple-ios26.5-simulator",
        "-ffreestanding",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-fno-stack-protector",
        "-c",
        str(source_dir / "metal_sim_probe.c"),
        "-o",
        str(probe_obj),
    ]
    subprocess.run(probe_compile, check=True)
    commands.append(probe_compile)

    probe_bin = output / "metal-sim-probe-sim"
    probe_link = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "ios-simulator",
        "26.5",
        "26.5",
        "-o",
        str(probe_bin),
        str(probe_obj),
        str(stubs["libSystem"]),
        str(stubs["libobjc"]),
        str(stubs["CoreFoundation"]),
        str(stubs["Metal"]),
    ]
    subprocess.run(probe_link, check=True)
    commands.append(probe_link)

    bridge_objs: list[Path] = []
    for name in ("bootstrap_legacy.c", "metal_host_compat.c"):
        obj = output / (Path(name).stem + "_sim.o")
        cmd = [
            "clang-19",
            "--target=x86_64-apple-ios26.5-simulator",
            "-ffreestanding",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fno-stack-protector",
            "-c",
            str(source_dir / name),
            "-o",
            str(obj),
        ]
        subprocess.run(cmd, check=True)
        commands.append(cmd)
        bridge_objs.append(obj)

    tramp_obj = output / "metal_host_trampoline_sim.o"
    tramp_cmd = [
        "clang-19",
        "--target=x86_64-apple-ios26.5-simulator",
        "-c",
        str(source_dir / "metal_host_trampoline.S"),
        "-o",
        str(tramp_obj),
    ]
    subprocess.run(tramp_cmd, check=True)
    commands.append(tramp_cmd)
    bridge_objs.append(tramp_obj)

    bridge_dylib = output / "XsimMetalHostSim.dylib"
    bridge_link = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "ios-simulator",
        "26.5",
        "26.5",
        "-dylib",
        "-install_name",
        "@rpath/XsimMetalHostSim.dylib",
        "-o",
        str(bridge_dylib),
        *[str(o) for o in bridge_objs],
        str(stubs["libSystem"]),
        str(stubs["libxpc"]),
    ]
    subprocess.run(bridge_link, check=True)
    commands.append(bridge_link)

    runtime_images: dict[str, dict[str, str]] = {}
    verified_gates: dict[str, dict] = {}
    if runtime is not None:
        rt = runtime.resolve()
        for label, rel, expected_uuid, gates in (
            ("libxpc", "usr/lib/system/libxpc.dylib", XPC_UUID, XPC_GATES),
            ("MTLSimDriver", "System/Library/PrivateFrameworks/MTLSimDriver.framework/MTLSimDriver", DRIVER_UUID, DRIVER_GATES),
        ):
            img = rt / rel
            if img.exists():
                verify_gates(img, expected_uuid, gates)
                verified_gates[label] = {
                    "uuid": expected_uuid,
                    "gates": {hex(addr): data.hex() for addr, data in gates.items()},
                }
        for label, rel in (
            ("Metal", "System/Library/Frameworks/Metal.framework/Metal"),
            ("MTLSimDriver", "System/Library/PrivateFrameworks/MTLSimDriver.framework/MTLSimDriver"),
            ("libxpc", "usr/lib/system/libxpc.dylib"),
        ):
            img = rt / rel
            if img.exists():
                runtime_images[label] = {
                    "path": str(img),
                    "sha256": sha256(img),
                    "intel_uuid": uuid_x86_64(img),
                }

    manifest = {
        "installed": False,
        "output": str(output),
        "sysroot": str(sysroot),
        "sources": {
            **{
                f"native/display/{name}": sha256(source_dir / name)
                for name in ("metal_sim_server.c", "metal_vulkan_ipc.h",
                             "metal_sim_probe.c", "metal_host_compat.c",
                             "metal_host_trampoline.S", "metal_host_compat.h",
                             "bootstrap_legacy.c", "bootstrap_host.c",
                             "xpc_abi.h", "bootstrap_legacy.h", "apple_image.h")
            },
            "native/xpc_shmem_wire.c": sha256(shmem_wire_src),
        },
        "artifacts": {
            "metal-sim-server": {
                "path": str(server_bin),
                "platform": "macOS",
                "platform_id": 1,
                "sha256": sha256(server_bin),
            },
            "XsimXPCShmemWire.dylib": {
                "path": str(shmem_wire_dylib),
                "platform": "macOS",
                "platform_id": 1,
                "sha256": sha256(shmem_wire_dylib),
            },
            "metal-sim-probe-sim": {
                "path": str(probe_bin),
                "platform": "iOS Simulator",
                "platform_id": 7,
                "sha256": sha256(probe_bin),
            },
            "XsimMetalHostSim.dylib": {
                "path": str(bridge_dylib),
                "platform": "iOS Simulator",
                "platform_id": 7,
                "sha256": sha256(bridge_dylib),
            },
        },
        "tbd_stubs": {name: str(path) for name, path in stubs.items()},
        "link_interfaces": "build-only TAPI public declarations; runtime binds real Apple frameworks",
        "verified_gates": verified_gates,
        "runtime_images": runtime_images,
        "display_provider": {
            "path": str(display_provider),
            "snapshot_sha256": sha256(display_provider / "snapshot.json"),
            "files": dp_files,
        },
        "commands": commands,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--sysroot", type=Path, default=DEFAULT_SYSROOT)
    parser.add_argument("--runtime", type=Path, default=DEFAULT_RUNTIME)
    args = parser.parse_args()
    manifest = build(args.output, args.sysroot, args.runtime)
    print(
        json.dumps(
            {
                "built": True,
                "installed": False,
                "output": manifest["output"],
                "artifacts": {
                    k: v["sha256"] for k, v in manifest["artifacts"].items()
                },
            }
        )
    )


if __name__ == "__main__":
    main()
