#!/usr/bin/env python3
"""Add the experimental file-signature adapter to a copy of Darling's dyld.

The original is never changed. The checked eight-byte prologue contains no
relative references. Its trampoline re-enters the original immediately after
those instructions. Every other fcntl command retains the original behavior.
This is an x86_64 bring-up adapter, to be replaced by a normal Darling source patch.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO


def align(value, boundary=4096):
    return (value+boundary-1)//boundary*boundary


def build_payload(directory, address, pread_address, codesign_source=None):
    directory.mkdir(parents=True, exist_ok=True)
    trampoline_address = address+0x10000
    flags = ["-O2", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fPIC",
             "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
             "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
             "-fvisibility=hidden", "-mno-red-zone"]
    defines = [f"-DXSIM_ENTRY_ADDRESS={address}ULL",
               f"-DXSIM_PREAD_ADDRESS={pread_address}ULL",
               f"-DXSIM_TRAMPOLINE_ADDRESS={trampoline_address}ULL"]
    for name in ["codesign", "darling_fcntl"]:
        source = codesign_source if name == "codesign" and codesign_source else ROOT/f"native/{name}.c"
        subprocess.run(["cc", *flags, *defines, "-c", str(source),
                        "-o", str(directory/f"{name}.o")], check=True)
    script = directory/"payload.ld"
    script.write_text(f"""SECTIONS {{
  . = {address};
  .text : {{ *(.text.xsim.entry) *(.text*) }}
  .rodata : {{ *(.rodata*) }}
  .data : {{ *(.data*) }}
  .bss : {{ *(.bss*) }}
  /DISCARD/ : {{ *(.comment) *(.note*) *(.eh_frame*) }}
}}
""")
    elf = directory/"payload.elf"
    subprocess.run(["ld", "--no-undefined", "-nostdlib", "-T", str(script),
                    "-e", "xsim_fcntl", "-o", str(elf),
                    str(directory/"codesign.o"), str(directory/"darling_fcntl.o")], check=True)
    symbols = subprocess.run(["nm", "-n", str(elf)], capture_output=True,
                             text=True, check=True).stdout
    entry = next(int(line.split()[0], 16) for line in symbols.splitlines()
                 if line.split()[-1] == "xsim_fcntl")
    if entry != address:
        raise ValueError("adapter entry is not at its declared address")
    output = directory/"payload.bin"
    subprocess.run(["objcopy", "-O", "binary", str(elf), str(output)], check=True)
    payload = output.read_bytes()
    if len(payload) > 0x10000:
        raise ValueError("adapter overlaps its trampoline")
    return payload, trampoline_address


def patch(original, destination, build_directory, allow_interposing=False):
    image = MachO.open(original)
    if any(s.name == "__XSIM" for s in image.segments):
        raise ValueError("input already contains an adapter")
    fcntl_address = image.symbols["_sys_fcntl_nocancel"]
    pread_address = image.symbols["_sys_pread_nocancel"]
    offset = image.file_offset(fcntl_address)
    prologue = bytes.fromhex("554889e54883ec60")
    if image.data[offset:offset+len(prologue)] != prologue:
        raise ValueError("unsupported fcntl prologue; refusing to patch")
    command_end = 32+image.command_size
    if command_end+72 > 4096 or any(image.data[command_end:command_end+72]):
        raise ValueError("no safe load-command padding")
    address = align(max(s.address+s.size for s in image.segments))
    file_offset = align(len(image.data))
    payload, trampoline_address = build_payload(build_directory, address, pread_address)
    segment = bytearray(0x10000+13)
    segment[:len(payload)] = payload
    trampoline = prologue+b"\xe9"+struct.pack("<i", fcntl_address+8-(trampoline_address+13))
    segment[0x10000:] = trampoline
    output = bytearray(image.data)
    output[offset:offset+8] = b"\xe9"+struct.pack("<i", address-(fcntl_address+5))+b"\x90"*3
    command = struct.pack("<II16s4Q4I", 0x19, 72, b"__XSIM", address,
                          align(len(segment)), file_offset, len(segment), 5, 5, 0, 0)
    output[command_end:command_end+72] = command
    struct.pack_into("<II", output, 16, image.command_count+1, image.command_size+72)
    output.extend(b"\0"*(file_offset-len(output)))
    output.extend(segment)
    policy = None
    if allow_interposing:
        # This is Darling's emulated AMFI policy callback. Apple's unchanged
        # dyld_sim requires bit6 before applying requested __interpose pairs.
        policy_address = image.symbols["_amfi_check_dyld_policy_self"]
        policy_offset = image.file_offset(policy_address)
        gate = bytes.fromhex("554889e548897df8488975f0488b45f048c7003f00000031c05dc3")
        if image.data[policy_offset:policy_offset+len(gate)] != gate:
            raise ValueError("unsupported Darling policy callback; refusing to patch")
        output[policy_offset+19] = 0x7f
        policy = {"callback_address": policy_address, "file_offset": policy_offset,
                  "before": gate.hex(), "after": output[policy_offset:policy_offset+len(gate)].hex(),
                  "added_bit": "AMFI_DYLD_OUTPUT_ALLOW_LIBRARY_INTERPOSING=0x40",
                  "runtime_evidence": ".cache/evidence/ca-software-policy-fixed/verification.json"}
    MachO(bytes(output))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(output)
    destination.chmod(0o755)
    report = {"original": str(original.resolve()),
              "original_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
              "patched_sha256": hashlib.sha256(output).hexdigest(),
              "fcntl_address": fcntl_address, "pread_address": pread_address,
              "adapter_address": address, "trampoline_address": trampoline_address,
              "integrity_only": True, "architecture": "x86_64",
              "darling_interposition_policy": policy, "original_apple_files_modified": False}
    destination.with_suffix(".json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--build-directory", type=Path, default=Path(".cache/native-adapter"))
    parser.add_argument("--allow-interposing", action="store_true",
                        help="Enable requested interpose pairs through Darling's checked policy callback")
    args = parser.parse_args()
    if args.original.resolve() == args.destination.resolve():
        parser.error("destination must differ from the original")
    patch(args.original, args.destination, args.build_directory, args.allow_interposing)


if __name__ == "__main__":
    main()
