#!/usr/bin/env python3
"""Build an isolated darlingserver Phase 1 candidate snapshot with perf and stability fixes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time

DEFAULT_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6d-perf-p1")
DEFAULT_DARLING_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/darling")
DEFAULT_BASE = Path("/mnt/DATA/xsim-linux-cache/v1/b1")
DEFAULT_PARENT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-runner-leak-fix-r2/b-fix")
DEFAULT_CATALOG = Path("/mnt/DATA/xsim-linux-cache/v1s/catalog/server.tsv")
DEFAULT_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6d-p1")
DEFAULT_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6d-perf-phase1.patch"
DEFAULT_BUILDER_IMAGE = "xsim-darling-builder:24.04"
DEFAULT_PUBLISH_IMAGE = "e4dc8a607cc4f214216a22b858a059922747b322002037dda706df3d1eb9c876"

REQUIRED_DUCT_TAPE_OVERRIDES = ("locks.c", "memory.c", "stubs.c", "thread.c")
_DUCT_TAPE_SRC_PREFIX = "src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/"
_SERVER_OBJ_PREFIX = "src/external/darlingserver/CMakeFiles/darlingserver.dir/"
_OPT_FLAG_RE = re.compile(r"^-O(?:[0-3sgz]|fast)?$")


def sha256_file(path: Path) -> str:
    """Return lowercase hex SHA-256 of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def verify_bundle(bundle: Path, expected_snapshot_sha: str | None = None) -> tuple[str, dict]:
    """Verify every file listed in bundle/provider/snapshot.json."""
    provider = bundle / "provider"
    snapshot_path = provider / "snapshot.json"
    digest = sha256_file(snapshot_path)
    if expected_snapshot_sha and digest != expected_snapshot_sha:
        raise ValueError(f"{bundle}: snapshot {digest} != {expected_snapshot_sha}")
    manifest = json.loads(snapshot_path.read_text(encoding="utf-8"))
    files = manifest["files"]
    mismatches = [name for name, want in files.items() if sha256_file(provider / name) != want]
    if mismatches:
        raise ValueError(f"{bundle}: hash mismatch {mismatches}")
    return digest, manifest


def ensure_opt_level(args: list[str], opt: str = "-O2") -> list[str]:
    """Ensure compiler argv uses `-O2`, replacing any existing `-O*` flags."""
    if not args:
        return []
    out: list[str] = [args[0]]
    replaced = False
    for item in args[1:]:
        if _OPT_FLAG_RE.match(item):
            if not replaced:
                out.append(opt)
                replaced = True
        else:
            out.append(item)
    if not replaced:
        out.append(opt)
    return out


def collect_compile_rows(
    compile_commands_path: Path,
    duct_tape_files: tuple[str, ...] | None = None,
) -> list[dict]:
    """Select the 17 darlingserver C++ compile entries plus duct-tape/src C entries."""
    commands = json.loads(compile_commands_path.read_text(encoding="utf-8"))
    server_rows = [
        row
        for row in commands
        if row.get("output", "").startswith(_SERVER_OBJ_PREFIX)
    ]
    if len(server_rows) != 17:
        raise RuntimeError(f"Expected 17 darlingserver compile rows, got {len(server_rows)}")
    dt_rows = [
        row
        for row in commands
        if row.get("output", "").startswith(_DUCT_TAPE_SRC_PREFIX)
        and (duct_tape_files is None or row["file"].rsplit("/", 1)[-1] in duct_tape_files)
    ]
    found_names = {row["file"].rsplit("/", 1)[-1] for row in dt_rows}
    if duct_tape_files is not None and found_names != set(duct_tape_files):
        raise RuntimeError(f"Expected duct-tape files {sorted(duct_tape_files)}, got {sorted(found_names)}")
    missing_required = set(REQUIRED_DUCT_TAPE_OVERRIDES) - found_names
    if missing_required:
        raise RuntimeError(f"Missing required duct-tape overrides: {sorted(missing_required)}")
    dt_rows.sort(key=lambda row: row["file"].rsplit("/", 1)[-1])
    return server_rows + dt_rows


def build_link_args(link_txt: Path, extra_objects: list[str]) -> list[str]:
    """Build linker argv placing overridden duct-tape objects ahead of libdarlingserver_duct_tape.a."""
    args = shlex.split(link_txt.read_text(encoding="utf-8"))
    if extra_objects:
        at = next(i for i, a in enumerate(args) if a.endswith("duct-tape/libdarlingserver_duct_tape.a"))
        args = args[:at] + extra_objects + args[at:]
    return [
        a.replace(
            "duct-tape/libdarlingserver_duct_tape.a",
            "/build/src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a",
        ).replace(
            "../../libsimple-linux/liblibsimple_darlingserver.a",
            "/build/src/libsimple-linux/liblibsimple_darlingserver.a",
        )
        for a in args
    ]


def freeze_tree(root: Path) -> None:
    """Strip write bits on a snapshot directory and all non-symlink files inside it."""
    for p in [*root.rglob("*"), root]:
        if not p.is_symlink():
            p.chmod(p.stat().st_mode & ~0o222)


def rewrite_args_for_host(
    args: list[str],
    *,
    source: Path,
    darling_src: Path,
    build_dir: Path,
    out_dir: Path,
) -> list[str]:
    """Rewrite container compile/link arguments to host clang-18 and host paths."""
    if not args:
        return []
    compiler_map = {
        "/usr/bin/clang++": "/usr/bin/clang++-18",
        "/usr/bin/clang": "/usr/bin/clang-18",
    }
    path_map = {
        "/src/darling/src/external/darlingserver": str(source),
        "/src/darling": str(darling_src),
        "/build": str(build_dir),
        "/out": str(out_dir),
    }
    pattern = re.compile(
        r"(^|[\"=]|-[ILB])(/src/darling/src/external/darlingserver|/src/darling|/build|/out)(?=/|\"|$)"
    )
    rewritten: list[str] = [compiler_map.get(args[0], args[0])]
    for item in args[1:]:
        rewritten.append(pattern.sub(lambda m: m.group(1) + path_map[m.group(2)], item))
    return rewritten


def run_host(*, cwd: Path, argv: list[str]) -> subprocess.CompletedProcess[str]:
    """Execute one compile or link step directly on the Ubuntu 24.04 host."""
    res = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Host build command failed (rc={res.returncode}): {' '.join(argv)}\n"
            f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
        )
    return res


def run_docker(
    *,
    image: str,
    name: str,
    darling_src: Path,
    server_src: Path,
    build_dir: Path,
    out_dir: Path,
    cwd: str,
    argv: list[str],
) -> subprocess.CompletedProcess[str]:
    """Execute one isolated offline build step inside the pinned builder container."""
    cmd = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "none",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--mount",
        f"type=bind,source={darling_src},target=/src/darling,readonly",
        "--mount",
        f"type=bind,source={server_src},target=/src/darling/src/external/darlingserver,readonly",
        "--mount",
        f"type=bind,source={build_dir},target=/build,readonly",
        "--mount",
        f"type=bind,source={out_dir},target=/out",
        "-w",
        cwd,
        image,
        *argv,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Builder command failed (rc={res.returncode}): {' '.join(argv)}\n"
            f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
        )
    return res


def build_candidate_bundle(
    *,
    source: Path,
    darling_src: Path,
    base: Path,
    parent: Path,
    catalog: Path,
    out_root: Path,
    patch_path: Path,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    publish_image: str = DEFAULT_PUBLISH_IMAGE,
    use_host_clang: bool = True,
) -> dict:
    """Compile darlingserver from isolated source and freeze b-fix/provider snapshot."""
    if not source.is_dir():
        raise FileNotFoundError(f"Isolated server source not found: {source}")
    if not catalog.is_file():
        raise FileNotFoundError(f"Catalog file not found: {catalog}")
    if not patch_path.is_file():
        raise FileNotFoundError(f"Patch file not found: {patch_path}")

    parent_snap_sha, parent_manifest = verify_bundle(parent)
    build_dir = base / "darling/build"
    rows = collect_compile_rows(build_dir / "compile_commands.json")
    dt_override_names = sorted(
        row["file"].rsplit("/", 1)[-1]
        for row in rows
        if row.get("output", "").startswith(_DUCT_TAPE_SRC_PREFIX)
    )

    out_dir = out_root / "objects-fix"
    bundle_dir = out_root / "b-fix"
    if out_dir.exists() or bundle_dir.exists():
        raise FileExistsError(f"Output already exists under {out_root}: clean it or pick a fresh root")

    out_root.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    catalog_sha = sha256_file(catalog)
    patch_sha = sha256_file(patch_path)
    started = time.time()
    pid = os.getpid()
    builder_mode = "host-clang-18" if use_host_clang else "docker"
    compiler_version = (
        subprocess.check_output(["/usr/bin/clang++-18", "--version"], text=True).splitlines()[0]
        if use_host_clang
        else builder_image
    )

    for idx, row in enumerate(rows):
        args = ensure_opt_level(shlex.split(row["command"]), "-O2")
        rel = row["output"].split("src/external/darlingserver/", 1)[1]
        (out_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        args[args.index("-o") + 1] = "/out/" + rel
        args.extend(
            [
                f'-DXSIM_CATALOG_PATH="{catalog}"',
                f'-DXSIM_CATALOG_SHA="{catalog_sha}"',
                f'-DXSIM_CATALOG_PUBLISH_IMAGE="{publish_image}"',
            ]
        )
        if "/duct-tape/" not in "/" + rel:
            args.append("-DXSIM_TOKEN_PUBLISH=1")
        if use_host_clang:
            host_args = rewrite_args_for_host(
                args,
                source=source,
                darling_src=darling_src,
                build_dir=build_dir,
                out_dir=out_dir,
            )
            run_host(cwd=out_dir, argv=host_args)
        else:
            run_docker(
                image=builder_image,
                name=f"xsim-dserver-p1-{pid}-c{idx}",
                darling_src=darling_src,
                server_src=source,
                build_dir=build_dir,
                out_dir=out_dir,
                cwd=row["directory"],
                argv=args,
            )

    extra_objs = [
        "/out/" + row["output"].split("src/external/darlingserver/", 1)[1]
        for row in rows
        if row.get("output", "").startswith(_DUCT_TAPE_SRC_PREFIX)
    ]
    link_args = build_link_args(
        build_dir / "src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt",
        extra_objs,
    )
    if use_host_clang:
        host_link_args = rewrite_args_for_host(
            link_args,
            source=source,
            darling_src=darling_src,
            build_dir=build_dir,
            out_dir=out_dir,
        )
        run_host(cwd=out_dir, argv=host_link_args)
    else:
        run_docker(
            image=builder_image,
            name=f"xsim-dserver-p1-{pid}-link",
            darling_src=darling_src,
            server_src=source,
            build_dir=build_dir,
            out_dir=out_dir,
            cwd="/out",
            argv=link_args,
        )

    bundle_dir.mkdir(parents=True)
    for item in parent.iterdir():
        if item.name == "provider":
            continue
        if item.name == "helpers":
            shutil.copytree(item, bundle_dir / item.name, symlinks=True)
        else:
            (bundle_dir / item.name).symlink_to(
                os.path.relpath(item.resolve(), bundle_dir),
                target_is_directory=item.is_dir(),
            )

    dest_provider = bundle_dir / "provider"
    dest_provider.mkdir()
    parent_provider = parent / "provider"
    for name in parent_manifest["files"]:
        dst = dest_provider / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        src = out_dir / "darlingserver" if name == "darlingserver" else parent_provider / name
        shutil.copy2(src, dst)

    new_files = {name: sha256_file(dest_provider / name) for name in parent_manifest["files"]}
    changed = sorted(name for name in new_files if new_files[name] != parent_manifest["files"][name])
    if changed != ["darlingserver"]:
        raise RuntimeError(f"Expected only darlingserver to change vs parent, changed={changed}")

    new_manifest = {
        **parent_manifest,
        "files": new_files,
        "parent_snapshot_sha256": parent_snap_sha,
        "qualification": "candidate Step 6d Phase 1 perf + stability fix; live check pending",
        "composition": {
            **parent_manifest.get("composition", {}),
            "server_source": str(source),
            "server_bundle": str(bundle_dir),
            "parent_bundle": str(parent),
            "patch": str(patch_path),
            "patch_sha256": patch_sha,
            "duct_tape_overrides": dt_override_names,
            "compile_units": len(rows),
            "builder_mode": builder_mode,
            "compiler_version": compiler_version,
        },
    }
    (dest_provider / "snapshot.json").write_text(json.dumps(new_manifest, indent=2) + "\n", encoding="utf-8")
    freeze_tree(dest_provider)

    snap_sha, _ = verify_bundle(bundle_dir)
    receipt = {
        "bundle": str(bundle_dir),
        "provider_snapshot_sha256": snap_sha,
        "parent_snapshot_sha256": parent_snap_sha,
        "darlingserver_sha256": new_files["darlingserver"],
        "patch": str(patch_path),
        "patch_sha256": patch_sha,
        "compile_units": len(rows),
        "duct_tape_overrides": dt_override_names,
        "changed_files": changed,
        "builder_mode": builder_mode,
        "compiler_version": compiler_version,
        "elapsed_seconds": time.time() - started,
    }
    (out_root / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--darling-src", type=Path, default=DEFAULT_DARLING_SRC)
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--parent", type=Path, default=DEFAULT_PARENT)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--patch", type=Path, default=DEFAULT_PATCH)
    parser.add_argument("--use-docker", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    receipt = build_candidate_bundle(
        source=args.source,
        darling_src=args.darling_src,
        base=args.base,
        parent=args.parent,
        catalog=args.catalog,
        out_root=args.out_root,
        patch_path=args.patch,
        use_host_clang=not args.use_docker,
    )
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
