#!/usr/bin/env python3
"""Summarize a verified provider inventory and identify its x86_64 images."""

import argparse
from collections import Counter, deque
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import struct
import uuid


def x86_uuid(path):
    """Read bounded Mach-O headers without copying each entire framework."""
    with path.open("rb") as stream:
        prefix = stream.read(8)
        base = 0
        if prefix[:4] == b"\xca\xfe\xba\xbe":
            count = struct.unpack_from(">I", prefix, 4)[0]
            if count > 128:
                raise ValueError(f"{path}: excessive architecture count")
            table = stream.read(count * 20)
            if len(table) != count * 20:
                raise ValueError(f"{path}: truncated architecture table")
            architectures = [struct.unpack_from(">5I", table, index * 20) for index in range(count)]
            candidates = [entry for entry in architectures if entry[0] == 0x01000007]
            if len(candidates) != 1:
                raise ValueError(f"{path}: ambiguous or absent x86_64 architecture")
            base = candidates[0][2]
        stream.seek(base)
        header = stream.read(32)
        if len(header) != 32 or header[:4] != b"\xcf\xfa\xed\xfe" or \
                struct.unpack_from("<I", header, 4)[0] != 0x01000007:
            raise ValueError(f"{path}: expected x86_64 Mach-O header")
        count, length = struct.unpack_from("<II", header, 16)
        if length > 16 * 1024 * 1024:
            raise ValueError(f"{path}: excessive load-command size")
        commands = stream.read(length)
        if len(commands) != length:
            raise ValueError(f"{path}: truncated load commands")
        offset, identities = 0, []
        for _ in range(count):
            if len(commands) - offset < 8:
                raise ValueError(f"{path}: truncated load command")
            kind, size = struct.unpack_from("<II", commands, offset)
            if size < 8 or size > len(commands) - offset:
                raise ValueError(f"{path}: invalid load command")
            if kind == 0x1B:
                if size != 24:
                    raise ValueError(f"{path}: invalid UUID command")
                identities.append(str(uuid.UUID(bytes=commands[offset + 8:offset + 24])).upper())
            offset += size
        if offset != len(commands):
            raise ValueError(f"{path}: command count does not match size")
        return identities


def summarize(report):
    images = report["images"]
    closures = {}
    for entry in report["entries"]:
        pending, reached = deque([entry]), set()
        while pending:
            name = pending.popleft()
            if name in reached:
                continue
            reached.add(name)
            if name not in images:
                continue
            pending.extend(dep["resolved_path"] for dep in images[name]["dependencies"]
                           if dep["kind"] in ("load", "reexport"))
        closures[entry] = reached

    missing_groups = {}
    for record in report["missing"]:
        key = (record["symbol"], record["resolved_provider"], record["weak"])
        group = missing_groups.setdefault(key, {"symbol": key[0], "provider": key[1], "weak": key[2],
                                               "consumers": [], "strong_load_paths_from": []})
        group["consumers"].append(record["consumer"])
    for group in missing_groups.values():
        group["consumers"] = sorted(set(group["consumers"]))
        group["strong_load_paths_from"] = [entry for entry, closure in closures.items()
                                           if any(name in closure for name in group["consumers"])]

    special = Counter()
    identities = {}
    unavailable_dependencies = []
    for name, image in images.items():
        identities[name] = {"origin": image["origin"], "source_path": image["path"],
                            "sha256": image["sha256"], "install_name": image["install_name"],
                            "platforms": image["platforms"], "uuids": x86_uuid(Path(image["path"]))}
        for record in image["binding_imports"]:
            if record["ordinal"] <= 0:
                special[(record["ordinal"], record["weak"])] += 1
        for dependency in image["dependencies"]:
            if dependency["resolved_path"] not in images:
                unavailable_dependencies.append({"consumer": name, **dependency})

    return {"created_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "Static provider availability and image identities; actual loader mapping and semantics remain unverified",
            "inventory_summary": report["summary"],
            "runtime_initialized_verified": False, "gui_boot_verified": False,
            "adapter_manifest_sha256": report["adapter_manifest_sha256"],
            "live_manifest_still_matches_snapshot": report["live_manifest_still_matches_snapshot"],
            "entry_strong_load_closure_sizes": {entry: len(closure) for entry, closure in closures.items()},
            "special_namespace_bindings_not_resolved": [
                {"ordinal": ordinal, "weak": weak, "count": count}
                for (ordinal, weak), count in sorted(special.items())],
            "missing_exports": sorted(missing_groups.values(), key=lambda group: (group["weak"], group["provider"], group["symbol"])),
            "unavailable_provider_dependencies": unavailable_dependencies,
            "unresolved_imports": report["out_of_scope_imports"],
            "image_identities": identities,
            "identity_limits": ["UUIDs can survive binary patching; compare source hash and provenance as well",
                                "Canonical install names do not prove the loader selected these physical files",
                                "Per-image @rpath modeling does not reproduce inherited dyld runpath stacks"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".cache/evidence/runtime-provider-summary.json"))
    args = parser.parse_args()
    opener = gzip.open if args.inventory.suffix == ".gz" else open
    with opener(args.inventory, "rt") as stream:
        report = json.load(stream)
    result = summarize(report)
    result["source_inventory"] = str(args.inventory.resolve())
    with args.inventory.open("rb") as stream:
        result["source_inventory_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ("inventory_summary", "special_namespace_bindings_not_resolved",
                                                "entry_strong_load_closure_sizes")}, indent=2))


if __name__ == "__main__":
    main()
