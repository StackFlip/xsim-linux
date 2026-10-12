#!/usr/bin/env python3
"""Build the separate POSIX/XPC compatibility module without installing it."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-xpc-shmem")
    parser.add_argument("--sysroot", type=Path, default=ROOT / ".cache/darling-root/usr/libexec/darling")
    parser.add_argument("--simulator-root", type=Path, help="Also build a platform-7 map interposer against this actual runtime")
    parser.add_argument("--darwin-output", default="/Volumes/SystemRoot/workspace/.cache/native-xpc-shmem")
    args = parser.parse_args()
    output, sysroot = args.output.resolve(), args.sysroot.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "native/xpc_shmem.c"
    object_file = output / "xpc_shmem.o"
    library = output / "XsimXPCShmem.dylib"
    compile_command = ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2",
                       "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-c", str(source),
                       "-o", str(object_file)]
    link_command = ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
                    "-dylib", "-install_name", "@rpath/XsimXPCShmem.dylib", "-syslibroot", str(sysroot),
                    "-L" + str(sysroot / "usr/lib"), "-lSystem", "-o", str(library), str(object_file)]
    subprocess.run(compile_command, check=True)
    subprocess.run(link_command, check=True)
    probe_object = output / "xpc_shmem_probe.o"
    probe = output / "xpc-shmem-probe"
    probe_compile = compile_command[:-4] + ["-c", str(ROOT / "native/xpc_shmem_probe.c"), "-o", str(probe_object)]
    subprocess.run(probe_compile, check=True)
    probe_link = ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
                  "-syslibroot", str(sysroot), "-L" + str(sysroot / "usr/lib"), "-lSystem", str(library),
                  "-rpath", args.darwin_output, "-o", str(probe), str(probe_object)]
    subprocess.run(probe_link, check=True)
    manifest = {"platform": "macOS", "installed": False,
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "header_sha256": hashlib.sha256((ROOT / "native/xpc_shmem.h").read_bytes()).hexdigest(),
        "library": str(library), "library_sha256": hashlib.sha256(library.read_bytes()).hexdigest(),
        "probe": str(probe), "probe_sha256": hashlib.sha256(probe.read_bytes()).hexdigest(),
        "commands": [compile_command, link_command, probe_compile, probe_link]}
    if args.simulator_root:
        runtime = args.simulator_root.resolve()
        sim_object = output / "xpc_shmem_sim.o"
        interpose_object = output / "xpc_shmem_interpose.o"
        sim_library = output / "XsimXPCShmemSim.dylib"
        linked_library = output / "XsimXPCShmemSim.macos-linked.dylib"
        sim_compile = ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2",
                       "-Wall", "-Wextra", "-Werror", "-fno-stack-protector",
                       "-DXSIM_XPC_NO_PUBLIC_HOOKS", "-DXSIM_XPC_DYLD_INTERPOSE"]
        sim_commands = [sim_compile + ["-c", str(source), "-o", str(sim_object)],
                        sim_compile + ["-c", str(ROOT / "native/xpc_shmem_interpose.c"), "-o", str(interpose_object)],
                        ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11.0", "11.0",
                         "-dylib", "-install_name", "@rpath/XsimXPCShmemSim.dylib", "-syslibroot", str(sysroot),
                         "-L" + str(sysroot / "usr/lib"), "-lSystem", "-o", str(linked_library),
                         str(sim_object), str(interpose_object)]]
        for command in sim_commands:
            subprocess.run(command, check=True)
        # Only our ABI-identical, integer/pointer-only Darwin code is retagged.
        # Its canonical libSystem import binds the simulator's actual provider;
        # no Apple file or runtime implementation is changed. Direct linking
        # against RuntimeRoot cannot find its host-kernel reexports on disk.
        image = MachO.open(linked_library)
        data = bytearray(image.data)
        tags = [(kind, at) for kind, at, _ in image.commands if kind == 0x32]
        if len(tags) != 1 or struct.unpack_from("<I", data, tags[0][1] + 8)[0] != 1:
            raise ValueError("unexpected platform tag in our simulator module")
        struct.pack_into("<3I", data, tags[0][1] + 8, 7, (26 << 16) | (5 << 8), (26 << 16) | (5 << 8))
        sim_library.write_bytes(data)
        manifest["simulator"] = {"platform": 7, "library": str(sim_library),
            "library_sha256": hashlib.sha256(sim_library.read_bytes()).hexdigest(),
            "runtime_root": str(runtime), "runtime_libSystem_sha256": hashlib.sha256(
                (runtime / "usr/lib/libSystem.B.dylib").read_bytes()).hexdigest(),
            "interpose_source_sha256": hashlib.sha256((ROOT / "native/xpc_shmem_interpose.c").read_bytes()).hexdigest(),
            "own_binary_retagged": True, "linked_library": str(linked_library),
            "linked_library_sha256": hashlib.sha256(linked_library.read_bytes()).hexdigest(),
            "provider_binding": "Canonical /usr/lib/libSystem.B.dylib; actual simulator mapping must be verified",
            "map_interposition_runtime_verified": False, "commands": sim_commands}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(library)


if __name__ == "__main__":
    main()
