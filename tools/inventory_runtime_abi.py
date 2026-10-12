#!/usr/bin/env python3
"""Inventory an actual x86_64 iOS runtime's initial host-kernel symbol needs.

This is a static, read-only ABI inventory. An exported name does not prove that
its syscall, Mach protocol, initialization or threading semantics work.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO

KERNEL = "/usr/lib/system/libsystem_kernel.dylib"
SIM_KERNEL = "/usr/lib/system/libsystem_sim_kernel.dylib"
SIM_HOST = "/usr/lib/system/libsystem_sim_kernel_host.dylib"
LOAD_COMMANDS = {0xC: "load", 0x80000018: "weak", 0x8000001F: "reexport",
                 0x20: "lazy", 0x80000023: "upward"}


def string_at(data, offset):
    if not 0 <= offset < len(data):
        raise ValueError("string offset outside data")
    end = data.find(b"\0", offset)
    if end < 0:
        raise ValueError("unterminated string")
    return data[offset:end].decode("utf-8")


def metadata(image):
    dependencies, undefined, chained = [], [], []
    platforms = []
    rpaths = []
    uuids = []
    identifier = None
    for kind, offset, size in image.commands:
        if kind == 0x1B:
            if size != 24:
                raise ValueError("invalid UUID command")
            uuids.append(str(uuid.UUID(bytes=image.data[offset + 8:offset + 24])).upper())
        if kind == 0x8000001C:
            if size < 12:
                raise ValueError("truncated rpath command")
            name_offset = struct.unpack_from("<I", image.data, offset + 8)[0]
            rpaths.append(string_at(image.data[offset:offset + size], name_offset))
        if kind == 0x32:
            if size < 24:
                raise ValueError("truncated build-version command")
            platform, minimum, sdk = struct.unpack_from("<3I", image.data, offset + 8)
            platforms.append({"command": "LC_BUILD_VERSION", "platform": platform,
                              "minimum_os": minimum, "sdk": sdk})
        if kind in LOAD_COMMANDS or kind == 0xD:
            if size < 24:
                raise ValueError("truncated dylib command")
            name_offset = struct.unpack_from("<I", image.data, offset + 8)[0]
            name = string_at(image.data[offset:offset + size], name_offset)
            if kind == 0xD:
                identifier = name
            else:
                dependencies.append({"ordinal": len(dependencies) + 1,
                                     "path": name, "kind": LOAD_COMMANDS[kind]})
    by_ordinal = {entry["ordinal"]: entry["path"] for entry in dependencies}

    def imported(name, ordinal, weak):
        if ordinal > len(dependencies):
            raise ValueError("import ordinal outside dylib list")
        return {"symbol": name, "ordinal": ordinal, "weak": bool(weak),
                "provider": by_ordinal.get(ordinal, {0: "this-image", -1: "main-executable",
                                                     -2: "flat-lookup", -3: "weak-lookup"}.get(ordinal))}

    for kind, offset, size in image.commands:
        if kind == 2:
            table, count, strings, string_size = struct.unpack_from("<4I", image.data, offset + 8)
            names = image.data[strings:strings + string_size]
            for index in range(count):
                name, symbol_type, _, description, _ = struct.unpack_from(
                    "<IBBHQ", image.data, table + 16 * index)
                if symbol_type & 0xE0 or symbol_type & 0xE or not symbol_type & 1:
                    continue
                ordinal = description >> 8
                if ordinal >= 0xFD:
                    ordinal -= 256
                undefined.append(imported(string_at(names, name), ordinal, description & 0x40))
        elif kind == 0x80000034:
            location, length = struct.unpack_from("<II", image.data, offset + 8)
            if length < 28 or location > len(image.data) or length > len(image.data) - location:
                raise ValueError("chained fixup data outside file")
            data = image.data[location:location + length]
            version, _, imports, symbols, count, form, symbols_form = struct.unpack_from("<7I", data)
            if version or symbols_form or form not in (1, 2, 3):
                raise ValueError("unsupported chained import format")
            entry_size = {1: 4, 2: 8, 3: 16}[form]
            if imports > length or count > (length - imports) // entry_size or symbols >= length:
                raise ValueError("chained import table outside data")
            for index in range(count):
                at = imports + entry_size * index
                word = struct.unpack_from("<Q" if form == 3 else "<I", data, at)[0]
                bits = 16 if form == 3 else 8
                ordinal = word & ((1 << bits) - 1)
                if ordinal >= (1 << bits) - 3:
                    ordinal -= 1 << bits
                weak = (word >> bits) & 1
                name_offset = word >> (32 if form == 3 else 9)
                chained.append(imported(string_at(data[symbols:], name_offset), ordinal, weak))
    return {"install_name": identifier, "dependencies": dependencies, "platforms": platforms, "rpaths": rpaths,
            "uuids": uuids,
            "undefined_imports": undefined, "chained_imports": chained}


def inspect(path, objdump, nm, output_dir):
    original = path.read_bytes()
    image = MachO(original)
    result = metadata(image)
    result.update({"path": str(path.resolve()), "sha256": hashlib.sha256(original).hexdigest(),
                   "size": len(original)})
    stem = result["sha256"][:12] + "-" + path.name
    empty_export_trie = False
    for kind, offset, _ in image.commands:
        if kind == 0x80000033:
            location, length = struct.unpack_from("<II", image.data, offset + 8)
            if location > len(image.data) or length > len(image.data) - location:
                raise ValueError("exports trie outside file")
            trie = image.data[location:location + length]
            empty_export_trie = len(trie) >= 2 and not any(trie)
    # LLVM 19 rejects the empty root used by Apple's Accelerate umbrella.
    # The first two zero bytes mean terminal-size zero and child-count zero;
    # any remaining bytes are verified zero alignment padding. There
    # are no direct exports; its LC_REEXPORT_DYLIB providers remain relevant.
    if empty_export_trie:
        exports_output = "Exports trie: empty root (terminal_size=0, child_count=0)\n"
    else:
        exports_output = subprocess.run([objdump, "--macho", "--arch=x86_64", "--exports-trie", str(path)],
                                        capture_output=True, text=True, check=True).stdout
    result["exports_trie_empty_verified"] = empty_export_trie
    nm_output = subprocess.run([nm, "--arch=x86_64", "--no-dyldinfo", "--undefined-only", "--format=darwin", str(path)],
                              capture_output=True, text=True, check=True).stdout
    chained_output = subprocess.run([objdump, "--macho", "--arch=x86_64", "--chained-fixups", str(path)],
                                   capture_output=True, text=True, check=True).stdout
    result["exports"] = sorted({match[1] for line in exports_output.splitlines()
                                if (match := re.match(r"^0x[0-9A-Fa-f]+\s+(\S+)", line))})
    result["symbol_reexports"] = []
    for line in exports_output.splitlines():
        match = re.match(r"^\[re-export\] (\S+) \((?:(\S+) )?from ([^)]+)\)$", line)
        if not match:
            continue
        candidates = [dependency for dependency in result["dependencies"]
                      if Path(dependency["path"]).stem == match[3] or
                      Path(dependency["path"]).stem.rsplit(".", 1)[0] == match[3]]
        if len(candidates) != 1:
            raise ValueError(f"{path}: ambiguous symbol reexport provider {match[3]}")
        result["symbol_reexports"].append({"symbol": match[1], "import_symbol": match[2] or match[1],
                                            "provider": candidates[0]["path"], "ordinal": candidates[0]["ordinal"]})
    llvm_undefined = {(match[2], bool(match[1])) for line in nm_output.splitlines()
                      if (match := re.match(r"^\s*\(undefined\) (weak )?external (\S+)", line))}
    parsed_undefined = {(entry["symbol"], entry["weak"]) for entry in result["undefined_imports"]}
    if parsed_undefined != llvm_undefined:
        raise ValueError(f"{path}: parsed undefined symbols disagree with LLVM nm")
    if result["chained_imports"]:
        chained_external = {(entry["symbol"], entry["ordinal"], entry["weak"])
                            for entry in result["chained_imports"] if entry["ordinal"] > 0}
        nlist_external = {(entry["symbol"], entry["ordinal"], entry["weak"])
                          for entry in result["undefined_imports"] if entry["ordinal"] > 0}
        # Modern stripped Swift images can omit hundreds of chained imports
        # from LC_SYMTAB. Verify the actual binding table independently against
        # LLVM rather than treating nlist as a complete dyld binding inventory.
        llvm_chained = [(match[3], int(match[1]), bool(int(match[2])))
                        for match in re.finditer(
                            r"dyld chained import\[\d+\]\n\s+lib_ordinal = (-?\d+)[^\n]*\n"
                            r"\s+weak_import = ([01])\n\s+name_offset = \d+ \(([^\n]*)\)",
                            chained_output)]
        parsed_chained = [(entry["symbol"], entry["ordinal"], entry["weak"])
                          for entry in result["chained_imports"]]
        if parsed_chained != llvm_chained:
            raise ValueError(f"{path}: parsed chained imports disagree with LLVM objdump")
        result["chained_imports_without_nlist_entry"] = sorted(
            [{"symbol": name, "ordinal": ordinal, "weak": weak}
             for name, ordinal, weak in chained_external - nlist_external],
            key=lambda entry: (entry["symbol"], entry["ordinal"]))
        result["nlist_imports_without_chained_binding"] = sorted(
            [{"symbol": name, "ordinal": ordinal, "weak": weak}
             for name, ordinal, weak in nlist_external - chained_external],
            key=lambda entry: (entry["symbol"], entry["ordinal"]))
        result["binding_imports"] = result["chained_imports"]
    else:
        result["binding_imports"] = result["undefined_imports"]
    if path.read_bytes() != original:
        raise ValueError(f"{path}: input changed during inventory; rerun after the build finishes")
    output_dir.mkdir(parents=True, exist_ok=True)
    for suffix, text in (("exports", exports_output), ("undefined", nm_output), ("chained", chained_output)):
        (output_dir / f"{stem}.{suffix}.txt").write_text(text)
    result["raw_evidence_prefix"] = str(output_dir / stem)
    result["symbol_metadata_verified"] = True
    return result


def inventory(runtime, host_root, kernel, patched_kernel, adapter, objdump, nm, raw_dir):
    images, pending = {}, ["/usr/lib/libSystem.B.dylib"]
    missing_files, outside_scope = [], set()
    while pending:
        name = pending.pop()
        if name in images:
            continue
        path = runtime / name.lstrip("/")
        origin = "runtime"
        if not path.exists():
            path = host_root / name.lstrip("/")
            origin = "darling-host"
            if not path.exists():
                missing_files.append(name)
                continue
        image = inspect(path, objdump, nm, raw_dir)
        image["origin"] = origin
        images[name] = image
        for dependency in image["dependencies"]:
            target = dependency["path"]
            if target.startswith("/usr/lib/system/") and target != KERNEL:
                if target not in images:
                    pending.append(target)
            else:
                outside_scope.add(target)
    host = inspect(kernel, objdump, nm, raw_dir)
    patched = inspect(patched_kernel, objdump, nm, raw_dir)
    extension = inspect(adapter, objdump, nm, raw_dir)
    if not any(dependency["kind"] == "reexport" and dependency["path"] == extension["install_name"]
               for dependency in patched["dependencies"]):
        raise ValueError("patched host kernel does not reexport the supplied adapter")

    def provider_exports(provider, adapted):
        if provider == KERNEL:
            available = set((patched if adapted else host)["exports"])
            if adapted:
                available.update(extension["exports"])
            return available
        image = images[provider]
        available = set(image["exports"])
        for dependency in image["dependencies"]:
            if dependency["kind"] == "reexport":
                if dependency["path"] not in (KERNEL, SIM_HOST, SIM_KERNEL):
                    raise ValueError("unexpected host-kernel reexport target")
                available.update(provider_exports(dependency["path"], adapted))
        return available

    needs = {}
    for consumer, image in images.items():
        for entry in image["binding_imports"]:
            provider = entry["provider"]
            if provider not in (KERNEL, SIM_HOST, SIM_KERNEL):
                continue
            key = (entry["symbol"], entry["weak"])
            record = needs.setdefault(key, {"symbol": entry["symbol"], "weak": entry["weak"],
                                            "consumers": [], "baseline_missing": False,
                                            "adapted_missing": False})
            record["consumers"].append({"image": consumer, "provider": provider,
                                         "ordinal": entry["ordinal"]})
            record["baseline_missing"] |= entry["symbol"] not in provider_exports(provider, False)
            record["adapted_missing"] |= entry["symbol"] not in provider_exports(provider, True)
    entries = sorted(needs.values(), key=lambda item: (item["weak"], item["symbol"]))
    summary = {"runtime_images": sum(image["origin"] == "runtime" for image in images.values()),
               "host_dependency_images": sum(image["origin"] == "darling-host" for image in images.values()),
               "host_kernel_needs_by_strength": len(entries),
               "unique_host_kernel_symbols": len({entry["symbol"] for entry in entries}),
               "baseline_kernel_exports": len(host["exports"]), "adapter_exports": len(extension["exports"]),
               "baseline_missing_strong": [e["symbol"] for e in entries if e["baseline_missing"] and not e["weak"]],
               "adapted_missing_strong": [e["symbol"] for e in entries if e["adapted_missing"] and not e["weak"]],
               "adapted_missing_weak": [e["symbol"] for e in entries if e["adapted_missing"] and e["weak"]]}
    return {"created_utc": datetime.now(timezone.utc).isoformat(), "architecture": "x86_64",
            "scope": "libSystem.B.dylib and its recursive /usr/lib/system dependency closure",
            "semantic_compatibility_verified": False, "summary": summary,
            "runtime_root": str(runtime.resolve()), "runtime_images": images,
            "host_kernel": host, "patched_host_kernel": patched, "adapter": extension,
            "kernel_needs": entries, "missing_runtime_files": sorted(set(missing_files)),
            "dependencies_outside_scope": sorted(outside_scope)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--host-root", type=Path, default=Path(".cache/darling-root/usr/libexec/darling"))
    parser.add_argument("--host-kernel", type=Path,
                        default=Path(".cache/darling-root/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib"))
    parser.add_argument("--patched-kernel", type=Path, default=Path(".cache/native-eventlink/libsystem_kernel.dylib"))
    parser.add_argument("--adapter", type=Path, default=Path(".cache/native-eventlink/libxsim_kernel.dylib"))
    parser.add_argument("--objdump", default="llvm-objdump-19")
    parser.add_argument("--nm", default="llvm-nm-19")
    parser.add_argument("--output", type=Path, default=Path(".cache/evidence/runtime-host-kernel-abi.json"))
    args = parser.parse_args()
    try:
        result = inventory(args.runtime_root, args.host_root, args.host_kernel, args.patched_kernel, args.adapter,
                           args.objdump, args.nm, args.output.parent / "runtime-abi-tools")
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
