#!/usr/bin/env python3
"""Allow requested interposition through Darling's Simulator policy callback.

The existing Darling callback is a policy stub, not Apple's AMFI service. Its
0x3f result omits the bit that modern original dyld_sim requires before using
an inserted library's __interpose section. Only a separate Darling loader
copy is changed. Original Apple images and the frozen input stay untouched.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO

GATE = bytes.fromhex("554889e548897df8488975f0488b45f048c7003f00000031c05dc3")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / ".cache/large/display-native-provider-v1/dyld")
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/native-display/dyld-interpose")
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    source, target = args.input.resolve(), args.output.resolve()
    if source == target:
        raise ValueError("Output must be a separate Darling loader copy")
    image = MachO.open(source)
    address = image.symbols["_amfi_check_dyld_policy_self"]
    offset = image.file_offset(address)
    if image.data[offset:offset + len(GATE)] != GATE:
        raise ValueError("Unsupported Darling policy callback; refusing mutation")
    data = bytearray(image.data)
    data[offset + 19] = 0x7f
    MachO(bytes(data))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    target.chmod(0o755)
    commands = []
    if args.install:
        commands = [["docker", "stop", "--time", "10", "xsim-display"],
                    ["docker", "cp", str(target), "xsim-display:/usr/libexec/darling/usr/lib/dyld"],
                    ["docker", "start", "xsim-display"]]
        for command in commands:
            subprocess.run(command, check=True)
    report = {
        "source": str(source), "source_sha256": hashlib.sha256(image.data).hexdigest(),
        "output": str(target), "output_sha256": hashlib.sha256(data).hexdigest(),
        "callback_address": hex(address), "callback_file_offset": hex(offset),
        "before": GATE.hex(), "after": data[offset:offset + len(GATE)].hex(),
        "changed_byte_offset": offset + 19, "changed_bit": "AMFI_DYLD_OUTPUT_ALLOW_LIBRARY_INTERPOSING=0x40",
        "original_apple_files_modified": False, "installed_in": "xsim-display" if args.install else None,
        "runtime_interposition_verified": False, "commands": commands,
        "source_evidence": ".cache/large/vibedarling/src/external/dyld/src/dyld2.cpp:104,5575",
    }
    target.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"staged": str(target), "installed": args.install,
                      "source_preserved": True, "changed_bytes": 1}))


if __name__ == "__main__":
    main()
