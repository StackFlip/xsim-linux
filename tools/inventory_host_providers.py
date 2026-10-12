#!/usr/bin/env python3
"""Check initial simulator imports against runtime, host and adapter providers."""

import argparse
from datetime import datetime, timezone
import hashlib
import gzip
from functools import lru_cache
import json
import posixpath
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.inventory_runtime_abi import inspect


def analyze_imports(images):
    """Resolve static two-level bindings, retaining incomplete namespaces."""
    direct = {name: set(image["exports"]) for name, image in images.items()}
    ordinals = {name: {dep["ordinal"]: dep["resolved_path"] for dep in image["dependencies"]}
                for name, image in images.items()}
    aliases = {}
    for name, image in images.items():
        aliases[name] = {}
        for alias in image["symbol_reexports"]:
            aliases[name].setdefault(alias["symbol"], []).append(
                (ordinals[name][alias["ordinal"]], alias["import_symbol"]))
    reexports = {name: [dep["resolved_path"] for dep in image["dependencies"] if dep["kind"] == "reexport"]
                 for name, image in images.items()}

    @lru_cache(maxsize=None)
    def resolves(name, symbol):
        pending, visited, uncertain = [(name, symbol)], set(), False
        while pending:
            provider, imported = pending.pop()
            if (provider, imported) in visited:
                continue
            visited.add((provider, imported))
            if provider not in images:
                uncertain = True
                continue
            if imported in direct[provider]:
                return True
            pending.extend(aliases[provider].get(imported, []))
            pending.extend((target, imported) for target in reexports[provider])
        return None if uncertain else False

    imports, missing, out_of_scope, special = [], [], [], []
    for name, image in images.items():
        for entry in image["binding_imports"]:
            record = {**entry, "consumer": name, "consumer_origin": image["origin"]}
            if entry["ordinal"] <= 0:
                special.append(record)
                continue
            provider = ordinals[name][entry["ordinal"]]
            record["resolved_provider"] = provider
            if provider not in images:
                record["resolution_reason"] = "provider image outside the inspected closure or unavailable"
                out_of_scope.append(record)
                continue
            record["provider_origin"] = images[provider]["origin"]
            resolution = resolves(provider, entry["symbol"])
            if resolution is None:
                record["resolution_reason"] = "symbol reexport chain reaches an uninspected provider"
                out_of_scope.append(record)
                continue
            record["missing"] = not resolution
            imports.append(record)
            if record["missing"]:
                missing.append(record)
    missing.sort(key=lambda entry: (entry["weak"], entry["provider"], entry["symbol"], entry["consumer"]))
    return imports, missing, out_of_scope, special


def inventory(runtime, host_root, manifest_path, output, entries=None, full_closure=False):
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    snapshot_root = output.parent / "host-provider-snapshots" / hashlib.sha256(manifest_bytes).hexdigest()[:16]
    snapshot_root.mkdir(parents=True, exist_ok=True)
    frozen_paths = {}
    for name, artifact in manifest["artifacts"].items():
        if not name.endswith(".dylib"):
            continue
        original = Path(artifact["path"]).read_bytes()
        if hashlib.sha256(original).hexdigest() != artifact["sha256"]:
            raise ValueError(f"{artifact['path']}: artifact does not match manifest; retry after the build finishes")
        frozen = snapshot_root / name
        if frozen.exists() and frozen.read_bytes() != original:
            raise ValueError(f"{frozen}: saved provider snapshot was modified")
        if not frozen.exists():
            frozen.write_bytes(original)
        frozen_paths[name] = frozen
    if manifest_path.read_bytes() != manifest_bytes:
        raise ValueError("adapter manifest changed while freezing providers; retry after the build finishes")
    (snapshot_root / "source-manifest.json").write_bytes(manifest_bytes)
    overrides = {"/usr/lib/system/" + name: frozen_paths[name]
                 for name, artifact in manifest["artifacts"].items()
                 if name.endswith(".dylib") and not name.endswith("_sim.dylib")}
    if "libxsim_kernel_sim.dylib" in manifest["artifacts"]:
        overrides["/usr/lib/system/libxsim_kernel.dylib"] = frozen_paths["libxsim_kernel_sim.dylib"]
    images, unresolved, external = {}, set(), set()
    initial_entries = list(entries or ["/usr/lib/libSystem.B.dylib"])
    pending = list(initial_entries)
    executable_directory = posixpath.dirname(initial_entries[0])
    artifact_hashes = {frozen_paths[name]: artifact["sha256"]
                      for name, artifact in manifest["artifacts"].items() if name in frozen_paths}

    def logical_target(target, parent, rpaths):
        if target.startswith("@loader_path/"):
            return posixpath.normpath(posixpath.dirname(parent) + target[len("@loader_path"):])
        if target.startswith("@executable_path/"):
            return posixpath.normpath(executable_directory + target[len("@executable_path"):])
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
        if path in artifact_hashes and image["sha256"] != artifact_hashes[path]:
            raise ValueError(f"{path}: artifact does not match adapter manifest; rerun after the build finishes")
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

    imports, missing, out_of_scope, special = analyze_imports(images)
    summary = {"images": len(images), "checked_imports": len(imports),
               "missing_strong_names": sorted({entry["symbol"] for entry in missing if not entry["weak"]}),
               "missing_weak_names": sorted({entry["symbol"] for entry in missing if entry["weak"]}),
               "unresolved_provider_images": sorted(unresolved), "out_of_scope_imports": len(out_of_scope),
               "special_namespace_bindings_not_resolved": len(special)}
    return {"created_utc": datetime.now(timezone.utc).isoformat(), "architecture": "x86_64",
            "scope": ("Full static dependency closure" if full_closure else "Initial libSystem, /usr/lib/system closure and Objective-C provider") + "; namespace selection is a static model",
            "runtime_initialized_verified": False, "semantic_compatibility_verified": False,
            "runtime_root": str(runtime.resolve()), "host_root": str(host_root.resolve()),
            "entries": initial_entries, "adapter_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "adapter_snapshot_root": str(snapshot_root.resolve()),
            "live_manifest_still_matches_snapshot": manifest_path.read_bytes() == manifest_bytes,
            "resolution_limits": ["Provider selection models runtime files and explicit adapter overrides, not dyld execution",
                                  "@rpath uses each image's own paths and /usr/lib/swift, /usr/lib fallbacks; inherited runpath stacks are not modeled"],
            "adapter_manifest": manifest, "images": images, "checked_imports": imports,
            "missing": missing, "out_of_scope_imports": out_of_scope, "external_dependencies": sorted(external),
            "special_namespace_imports": special,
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
    opener = gzip.open if args.output.suffix == ".gz" else open
    with opener(args.output, "wt") as stream:
        json.dump(result, stream, indent=None if args.output.suffix == ".gz" else 2)
        stream.write("\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
