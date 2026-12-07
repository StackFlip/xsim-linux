#!/usr/bin/env python3
"""Build the Metal Step 2 host trace server, simulator probe, and XsimMetalHostSim.dylib bridge."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.metal_host_config import verify_metal_snapshot

DEFAULT_SYSROOT = Path("/mnt/DATA/xsim-linux-cache/v1/b1/display-sysroot")
DEFAULT_DISPLAY_BASE = Path("/mnt/DATA/xsim-linux-cache/v1b-compare-claude/b-C/display")
DEFAULT_RUNTIME = ROOT / ".cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"
DEFAULT_OUTPUT = ROOT / ".cache/large/metal-step2-build"
DEFAULT_VULKAN_HOST_BIN = Path("/mnt/DATA/xsim-linux-cache/m2v-target/release/metal-vulkan-host")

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
IOSURFACE_UUID = "de6d901187273941ae180012fc708e0f"
IOSURFACE_GATES = {
    0x8AF5: bytes.fromhex("e80e600000"),
    0x8B00: bytes.fromhex("e809600000"),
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
                "___error",
                "__exit",
                "_bootstrap_look_up",
                "_bootstrap_port",
                "_close",
                "_dladdr",
                "_dlopen",
                "_dlsym",
                "_dup2",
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
                "_mach_port_get_refs",
                "_mach_port_mod_refs",
                "_mach_port_type",
                "_mach_reply_port",
                "_mach_task_self_",
                "_memset",
                "_open",
                "_printf",
                "_snprintf",
                "_task_get_special_port",
                "_write",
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
        "sfb_listener.c",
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

    sfb_listener_bin = dp / "sfb-listener"
    sfb_link = base_link + [
        str(iosurface_dylib),
        "-rpath",
        "@executable_path",
        "-rpath",
        "/Volumes/SystemRoot" + str(dp),
        "-o",
        str(sfb_listener_bin),
        str(dp_objs["sfb_listener.c"]),
        str(dp_objs["iosurface_export.c"]),
        str(dp_objs["bootstrap_legacy.c"]),
        str(dp_objs["bootstrap_host.c"]),
    ]
    subprocess.run(sfb_link, check=True)
    commands.append(sfb_link)

    fw_a = dp / "IOSurface.framework/Versions/A"
    fw_a.mkdir(parents=True, exist_ok=True)
    (fw_a / "IOSurface").symlink_to("../../../XsimIOSurface.dylib")
    (dp / "IOSurface.framework/IOSurface").symlink_to("Versions/A/IOSurface")

    for name, mode in (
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
    sfb_listener_bin.chmod(0o555)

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

    diag_obj = output / "xsim_diag_stderr_sim.o"
    diag_compile = [
        "clang-19",
        "--target=x86_64-apple-ios26.5-simulator",
        "-ffreestanding",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-fno-stack-protector",
        "-c",
        str(source_dir / "xsim_diag_stderr.c"),
        "-o",
        str(diag_obj),
    ]
    subprocess.run(diag_compile, check=True)
    commands.append(diag_compile)

    diag_dylib = output / "XsimDiagStderrSim.dylib"
    diag_link = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "ios-simulator",
        "26.5",
        "26.5",
        "-dylib",
        "-install_name",
        "@rpath/XsimDiagStderrSim.dylib",
        "-o",
        str(diag_dylib),
        str(diag_obj),
        str(stubs["libSystem"]),
    ]
    subprocess.run(diag_link, check=True)
    commands.append(diag_link)

    bootstrap_legacy_sim_obj = output / "bootstrap_legacy_sim.o"
    extra_sim_specs = (
        (
            "runtime_host_init.c",
            "runtime_host_init_sim.o",
            "XsimRuntimeHostInitSim.dylib",
            "@rpath/XsimRuntimeHostInitSim.dylib",
            (stubs["libSystem"],),
        ),
        (
            "iosurface_host_compat.c",
            "iosurface_host_compat_sim.o",
            "XsimIOSurfaceHostSim.dylib",
            "@rpath/XsimIOSurfaceHostSim.dylib",
            (stubs["libSystem"], stubs["libxpc"]),
        ),
    )
    extra_sim_dylibs: dict[str, Path] = {}
    for src_name, obj_name, dylib_name, install_name, link_stubs in extra_sim_specs:
        obj_path = output / obj_name
        c_cmd = [
            "clang-19",
            "--target=x86_64-apple-ios26.5-simulator",
            "-ffreestanding",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fno-stack-protector",
            "-c",
            str(source_dir / src_name),
            "-o",
            str(obj_path),
        ]
        subprocess.run(c_cmd, check=True)
        commands.append(c_cmd)

        dylib_path = output / dylib_name
        l_cmd = [
            "ld64.lld",
            "-arch",
            "x86_64",
            "-platform_version",
            "ios-simulator",
            "26.5",
            "26.5",
            "-dylib",
            "-install_name",
            install_name,
            "-o",
            str(dylib_path),
            str(obj_path),
            str(bootstrap_legacy_sim_obj),
            *[str(s) for s in link_stubs],
        ]
        subprocess.run(l_cmd, check=True)
        commands.append(l_cmd)
        extra_sim_dylibs[dylib_name] = dylib_path

    host_init_dylib = extra_sim_dylibs["XsimRuntimeHostInitSim.dylib"]
    iosurface_host_dylib = extra_sim_dylibs["XsimIOSurfaceHostSim.dylib"]

    runtime_images: dict[str, dict[str, str]] = {}
    verified_gates: dict[str, dict] = {}
    if runtime is not None:
        rt = runtime.resolve()
        for label, rel, expected_uuid, gates in (
            ("libxpc", "usr/lib/system/libxpc.dylib", XPC_UUID, XPC_GATES),
            ("MTLSimDriver", "System/Library/PrivateFrameworks/MTLSimDriver.framework/MTLSimDriver", DRIVER_UUID, DRIVER_GATES),
            ("IOSurface", "System/Library/Frameworks/IOSurface.framework/IOSurface", IOSURFACE_UUID, IOSURFACE_GATES),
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
            ("IOSurface", "System/Library/Frameworks/IOSurface.framework/IOSurface"),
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
                             "runtime_host_init.c", "iosurface_host_compat.c",
                             "iosurface_host_compat.h",
                             "sfb_listener.c",
                             "iosurface_export.c",
                             "iosurface_export.h",
                             "xsim_diag_stderr.c",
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
            "XsimRuntimeHostInitSim.dylib": {
                "path": str(host_init_dylib),
                "platform": "iOS Simulator",
                "platform_id": 7,
                "sha256": sha256(host_init_dylib),
            },
            "XsimIOSurfaceHostSim.dylib": {
                "path": str(iosurface_host_dylib),
                "platform": "iOS Simulator",
                "platform_id": 7,
                "sha256": sha256(iosurface_host_dylib),
            },
            "XsimDiagStderrSim.dylib": {
                "path": str(diag_dylib),
                "platform": "iOS Simulator",
                "platform_id": 7,
                "sha256": sha256(diag_dylib),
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


def _unfreeze_tree(path: Path) -> None:
    if not path.exists():
        return
    for item in [path, *path.rglob("*")]:
        if not item.is_symlink():
            item.chmod(0o755 if item.is_dir() else 0o644)


def freeze_metal_host_snapshot(
    build_dir: Path,
    snapshot_dir: Path,
    vulkan_host_bin: Path = DEFAULT_VULKAN_HOST_BIN,
) -> Path:
    """Copy Metal host binaries and display-provider into an immutable frozen snapshot."""
    build_dir = Path(build_dir).resolve()
    snapshot_dir = Path(snapshot_dir).resolve()
    vulkan_host_bin = Path(vulkan_host_bin).resolve()

    if snapshot_dir.exists() or snapshot_dir.is_symlink():
        raise FileExistsError(f"Snapshot directory already exists: {snapshot_dir}")
    if not vulkan_host_bin.is_file():
        raise FileNotFoundError(f"Missing metal-vulkan-host binary: {vulkan_host_bin}")

    top_sources: list[tuple[Path, str]] = []
    for name in ("metal-sim-server", "XsimXPCShmemWire.dylib", "XsimMetalHostSim.dylib"):
        src = build_dir / name
        if not src.is_file():
            raise FileNotFoundError(f"Missing built Metal artifact: {src}")
        top_sources.append((src, name))
    top_sources.append((vulkan_host_bin, "metal-vulkan-host"))

    dp_src = build_dir / "display-provider"
    if not (dp_src / "snapshot.json").is_file():
        dp_src, _, _ = build_display_provider_snapshot(build_dir, DEFAULT_SYSROOT)

    dp_snap = dp_src / "snapshot.json"
    if dp_snap.is_symlink() or not dp_snap.is_file():
        raise RuntimeError(f"Invalid display-provider snapshot.json: {dp_snap}")
    if dp_snap.stat().st_mode & 0o222:
        raise RuntimeError(f"display-provider/snapshot.json must be read-only: {dp_snap}")
    for entry in dp_src.rglob("*"):
        if not entry.is_symlink() and entry.is_file() and (entry.stat().st_mode & 0o222):
            raise RuntimeError(f"Writable file in display-provider: {entry}")
    dp_manifest = json.loads(dp_snap.read_text(encoding="utf-8"))
    for rel, expected in dp_manifest.get("files", {}).items():
        target = dp_src / rel
        if not target.resolve().is_relative_to(dp_src.resolve()):
            raise RuntimeError(f"display-provider link escapes root: {target}")
        if sha256(target) != expected:
            raise RuntimeError(f"display-provider hash mismatch: {target}")

    snapshot_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = snapshot_dir.parent / f".{snapshot_dir.name}.staging.{os.getpid()}"
    if staging.exists():
        _unfreeze_tree(staging)
        shutil.rmtree(staging)

    try:
        staging.mkdir(parents=True, exist_ok=False)
        for src, name in top_sources:
            dst = staging / name
            shutil.copy2(src, dst)
            dst.chmod(0o555)

        dp_dst = staging / "display-provider"
        shutil.copytree(dp_src, dp_dst, symlinks=True)
        for item in dp_dst.rglob("*"):
            if item.is_symlink() or item.is_dir():
                continue
            item.chmod(0o444 if item.suffix == ".json" else 0o555)

        files_map: dict[str, str] = {
            name: sha256(staging / name) for _, name in top_sources
        }
        for rel in sorted(dp_manifest["files"]):
            files_map[f"display-provider/{rel}"] = sha256(dp_dst / rel)
        files_map["display-provider/snapshot.json"] = sha256(dp_dst / "snapshot.json")

        build_manifest_path = build_dir / "manifest.json"
        build_manifest = (
            json.loads(build_manifest_path.read_text(encoding="utf-8"))
            if build_manifest_path.is_file()
            else {}
        )
        sources = dict(build_manifest.get("sources", {}))
        sources["metal-vulkan-host"] = sha256(staging / "metal-vulkan-host")

        snapshot_doc = {
            "owner": "display",
            "frozen": True,
            "runtime_apple_files_modified": False,
            "build_dir": str(build_dir),
            "vulkan_host_source": str(vulkan_host_bin),
            "display_provider_snapshot_sha256": sha256(dp_dst / "snapshot.json"),
            "sources": sources,
            "files": files_map,
        }
        snap_out = staging / "snapshot.json"
        snap_out.write_text(json.dumps(snapshot_doc, indent=2) + "\n", encoding="utf-8")
        snap_out.chmod(0o444)

        for directory in sorted((p for p in staging.rglob("*") if p.is_dir() and not p.is_symlink()), reverse=True):
            directory.chmod(0o555)
        staging.chmod(0o555)
        staging.rename(snapshot_dir)
    except BaseException:
        if staging.exists():
            _unfreeze_tree(staging)
            shutil.rmtree(staging, ignore_errors=True)
        raise

    verify_metal_snapshot(snapshot_dir)
    return snapshot_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--sysroot", type=Path, default=DEFAULT_SYSROOT)
    parser.add_argument("--runtime", type=Path, default=DEFAULT_RUNTIME)
    parser.add_argument("--freeze-snapshot", type=Path, default=None)
    parser.add_argument("--vulkan-host-bin", type=Path, default=DEFAULT_VULKAN_HOST_BIN)
    args = parser.parse_args()
    if args.freeze_snapshot is not None:
        if args.freeze_snapshot.exists() or args.freeze_snapshot.is_symlink():
            raise FileExistsError(f"Snapshot directory already exists: {args.freeze_snapshot}")
        if not args.vulkan_host_bin.is_file():
            raise FileNotFoundError(f"Missing metal-vulkan-host binary: {args.vulkan_host_bin}")
    manifest = build(args.output, args.sysroot, args.runtime)
    result = {
        "built": True,
        "installed": False,
        "output": manifest["output"],
        "artifacts": {
            k: v["sha256"] for k, v in manifest["artifacts"].items()
        },
    }
    if args.freeze_snapshot is not None:
        frozen_dir = freeze_metal_host_snapshot(
            args.output, args.freeze_snapshot, args.vulkan_host_bin
        )
        result["snapshot"] = str(frozen_dir)
        result["snapshot_sha256"] = sha256(frozen_dir / "snapshot.json")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
