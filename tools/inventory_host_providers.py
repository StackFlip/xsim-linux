#!/usr/bin/env python3
"""Check initial simulator imports against runtime, host and adapter providers."""

import argparse
from datetime import datetime, timezone
import json
import posixpath
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.inventory_runtime_abi import inspect


def inventory(runtime, host_root, manifest_path, output, entries=None, full_closure=False):
    manifest = json.loads(manifest_path.read_text())
    overrides = {"/usr/lib/system/" + name: Path(artifact["path"])
                 for name, artifact in manifest["artifacts"].items()
                 if name.endswith(".dylib") and not name.endswith("_sim.dylib")}
    if "libxsim_kernel_sim.dylib" in manifest["artifacts"]:
        overrides["/usr/lib/system/libxsim_kernel.dylib"] = Path(
            manifest["artifacts"]["libxsim_kernel_sim.dylib"]["path"])
    images, unresolved, external = {}, set(), set()
    pending = entries or ["/usr/lib/libSystem.B.dylib"]

    def logical_target(target, parent, rpaths):
        if target.startswith("@loader_path/"):
            return posixpath.normpath(posixpath.dirname(parent) + target[len("@loader_path"):])
        if target.startswith("@executable_path/"):
            base = posixpath.dirname(pending[0]) if pending else "/usr/bin"
            return posixpath.normpath(base + target[len("@executable_path"):])
        if target.startswith("@rpath/"):
            relative = target[len("@rpath/"):]
            for directory in [*rpaths, "/usr/lib/swift", "/usr/lib"]:
                resolved = logical_target(directory, parent, [])
                candidate = posixpath.normpath(resolved + "/" + relative)
                if candidate in overrides or (runtime / candidate.lstrip("/")).exists() or \
                        (host_root / candidate.lstrip("/")).exists():
                    return candidate
        return target
    while pending:
        name = pending.pop()
        if name in images or name in unresolved:
            continue
        if name in overrides:
            path, origin = overrides[name], "native-adapter"
        elif (runtime / name.lstrip("/")).exists():
            path, origin = runtime / name.lstrip("/"), "apple-runtime"
        else:
            path, origin = host_root / name.lstrip("/"), "darling-host"
        if not path.exists():
            unresolved.add(name)
            continue
        image = inspect(path, "llvm-objdump-19", "llvm-nm-19", output.parent / "host-provider-tools")
        image["origin"] = origin
        images[name] = image
        for dependency in image["dependencies"]:
            target = logical_target(dependency["path"], name, image["rpaths"])
            dependency["resolved_path"] = target
            if full_closure or target.startswith("/usr/lib/system/") or target in (
                    "/usr/lib/libSystem.B.dylib", "/usr/lib/libobjc.A.dylib"):
                pending.append(target)
            else:
                external.add(target)

    def resolves(name, symbol, visited=None):
        visited = set() if visited is None else visited
        key = (name, symbol)
        if key in visited or name not in images:
            return False
        visited.add(key)
        if symbol in images[name]["exports"]:
            return True
        for alias in images[name]["symbol_reexports"]:
            target = next(dependency["resolved_path"] for dependency in images[name]["dependencies"]
                          if dependency["ordinal"] == alias["ordinal"])
            if alias["symbol"] == symbol and resolves(target, alias["import_symbol"], visited):
                return True
        for dependency in images[name]["dependencies"]:
            if dependency["kind"] == "reexport" and resolves(dependency["resolved_path"], symbol, visited):
                return True
        return False

    imports, missing, out_of_scope = [], [], []
    for name, image in images.items():
        for entry in image["binding_imports"]:
            if entry["ordinal"] <= 0:
                continue
            record = {**entry, "consumer": name, "consumer_origin": image["origin"]}
            provider = next(dependency["resolved_path"] for dependency in image["dependencies"]
                            if dependency["ordinal"] == entry["ordinal"])
            record["resolved_provider"] = provider
            if provider not in images:
                out_of_scope.append(record)
                continue
            record["provider_origin"] = images[provider]["origin"]
            record["missing"] = not resolves(provider, entry["symbol"])
            imports.append(record)
            if record["missing"]:
                missing.append(record)
    missing.sort(key=lambda entry: (entry["weak"], entry["provider"], entry["symbol"], entry["consumer"]))
    summary = {"images": len(images), "checked_imports": len(imports),
               "missing_strong_names": sorted({entry["symbol"] for entry in missing if not entry["weak"]}),
               "missing_weak_names": sorted({entry["symbol"] for entry in missing if entry["weak"]}),
               "unresolved_provider_images": sorted(unresolved), "out_of_scope_imports": len(out_of_scope)}
    return {"created_utc": datetime.now(timezone.utc).isoformat(), "architecture": "x86_64",
            "scope": ("Full static dependency closure" if full_closure else "Initial libSystem, /usr/lib/system closure and Objective-C provider") + "; namespace selection is a static model",
            "runtime_initialized_verified": False, "semantic_compatibility_verified": False,
            "runtime_root": str(runtime.resolve()), "host_root": str(host_root.resolve()),
            "adapter_manifest": manifest, "images": images, "checked_imports": imports,
            "missing": missing, "out_of_scope_imports": out_of_scope, "external_dependencies": sorted(external),
            "summary": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--host-root", type=Path, default=Path(".cache/darling-root/usr/libexec/darling"))
    parser.add_argument("--manifest", type=Path, default=Path(".cache/native-kernel/manifest.json"))
    parser.add_argument("--output", type=Path, default=Path(".cache/evidence/initial-host-provider-abi.json"))
    parser.add_argument("--entry", action="append", help="Logical absolute executable/library path; repeat to add entries")
    parser.add_argument("--full-closure", action="store_true", help="Follow framework and C++/Swift dependencies too")
    args = parser.parse_args()
    result = inventory(args.runtime_root, args.host_root, args.manifest, args.output, args.entry, args.full_closure)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
