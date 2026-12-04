#!/usr/bin/env python3
"""Build the isolated Step 6 Wave 3 darlingserver binary with catalog publish-all."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import time

from tools import build_dserver_perf_phase1 as p1

DEFAULT_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave3")
DEFAULT_DARLING_SRC = p1.DEFAULT_DARLING_SRC
DEFAULT_BASE = p1.DEFAULT_BASE
DEFAULT_CATALOG = p1.DEFAULT_CATALOG
DEFAULT_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave3")
DEFAULT_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave3.patch"
DEFAULT_BUILDER_IMAGE = p1.DEFAULT_BUILDER_IMAGE


def build_wave3_compile_args(
    row: dict,
    *,
    catalog: Path,
    catalog_sha: str,
) -> tuple[str, list[str]]:
    """Build container-form compiler argv for one Wave 3 darlingserver or duct-tape unit."""
    args = p1.ensure_opt_level(shlex.split(row["command"]), "-O2")
    rel = row["output"].split("src/external/darlingserver/", 1)[1]
    args[args.index("-o") + 1] = "/out/" + rel
    args.extend(
        [
            f'-DXSIM_CATALOG_PATH="{catalog}"',
            f'-DXSIM_CATALOG_SHA="{catalog_sha}"',
            "-DXSIM_CATALOG_PUBLISH_ALL=1",
        ]
    )
    if "/duct-tape/" not in "/" + rel:
        args.append("-DXSIM_TOKEN_PUBLISH=1")
    return rel, args


def _verify_wave3_source(source: Path) -> None:
    if not source.is_dir():
        raise FileNotFoundError(f"Isolated Wave 3 server source not found: {source}")
    catalog_hdr = source / "xsim/signature_catalog.hpp"
    process_cpp = source / "src/process.cpp"
    if not catalog_hdr.is_file() or "XSIM_CATALOG_PUBLISH_ALL" not in catalog_hdr.read_text(encoding="utf-8"):
        raise RuntimeError(f"Source header missing XSIM_CATALOG_PUBLISH_ALL: {catalog_hdr}")
    if not process_cpp.is_file() or "catalogMatchesApproved" not in process_cpp.read_text(encoding="utf-8"):
        raise RuntimeError(f"Source process.cpp missing Wave 3 in-process catalog commit: {process_cpp}")


def _git_head(repo: Path) -> str | None:
    if not (repo / ".git").exists():
        return None
    res = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 else None


def build_wave3_dserver(
    *,
    source: Path = DEFAULT_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    out_root: Path = DEFAULT_OUT_ROOT,
    patch_path: Path = DEFAULT_PATCH,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    force: bool = False,
) -> dict:
    """Compile darlingserver from the Wave 3 source repo and write binary + receipt."""
    _verify_wave3_source(source)
    if not catalog.is_file():
        raise FileNotFoundError(f"Catalog file not found: {catalog}")
    if not patch_path.is_file():
        raise FileNotFoundError(f"Patch file not found: {patch_path}")

    build_dir = base / "darling/build"
    rows = p1.collect_compile_rows(build_dir / "compile_commands.json")
    dt_override_names = sorted(
        row["file"].rsplit("/", 1)[-1]
        for row in rows
        if row.get("output", "").startswith(p1._DUCT_TAPE_SRC_PREFIX)
    )

    out_dir = out_root / "objects-wave3"
    out_binary = out_root / "darlingserver"
    receipt_path = out_root / "dserver-build-receipt.json"
    if not force and (out_dir.exists() or out_binary.exists() or receipt_path.exists()):
        raise FileExistsError(f"Output already exists under {out_root}; pass --force or pick a fresh root")
    if force:
        if out_dir.exists():
            shutil.rmtree(out_dir)
        if out_binary.exists():
            out_binary.chmod(0o644)
            out_binary.unlink()
        if receipt_path.exists():
            receipt_path.chmod(0o644)
            receipt_path.unlink()

    out_root.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    catalog_sha = p1.sha256_file(catalog)
    patch_sha = p1.sha256_file(patch_path)
    started = time.time()
    builder_mode = "host-clang-18" if use_host_clang else "docker"
    compiler_version = (
        subprocess.check_output(["/usr/bin/clang++-18", "--version"], text=True).splitlines()[0]
        if use_host_clang
        else builder_image
    )

    for idx, row in enumerate(rows):
        rel, args = build_wave3_compile_args(row, catalog=catalog, catalog_sha=catalog_sha)
        (out_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        if use_host_clang:
            host_args = p1.rewrite_args_for_host(
                args,
                source=source,
                darling_src=darling_src,
                build_dir=build_dir,
                out_dir=out_dir,
            )
            p1.run_host(cwd=out_dir, argv=host_args)
        else:
            p1.run_docker(
                image=builder_image,
                name=f"xsim-dserver-wave3-{idx}",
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
        if row.get("output", "").startswith(p1._DUCT_TAPE_SRC_PREFIX)
    ]
    link_args = p1.build_link_args(
        build_dir / "src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt",
        extra_objs,
    )
    if use_host_clang:
        host_link_args = p1.rewrite_args_for_host(
            link_args,
            source=source,
            darling_src=darling_src,
            build_dir=build_dir,
            out_dir=out_dir,
        )
        p1.run_host(cwd=out_dir, argv=host_link_args)
    else:
        p1.run_docker(
            image=builder_image,
            name="xsim-dserver-wave3-link",
            darling_src=darling_src,
            server_src=source,
            build_dir=build_dir,
            out_dir=out_dir,
            cwd="/out",
            argv=link_args,
        )

    shutil.copy2(out_dir / "darlingserver", out_binary)
    out_binary.chmod(0o555)
    dserver_sha = p1.sha256_file(out_binary)

    compile_flags = [
        "-O2",
        f'-DXSIM_CATALOG_PATH="{catalog}"',
        f'-DXSIM_CATALOG_SHA="{catalog_sha}"',
        "-DXSIM_CATALOG_PUBLISH_ALL=1",
        "-DXSIM_TOKEN_PUBLISH=1",
    ]
    receipt = {
        "darlingserver": str(out_binary),
        "darlingserver_sha256": dserver_sha,
        "source": str(source),
        "source_head": _git_head(source),
        "catalog": str(catalog),
        "catalog_sha256": catalog_sha,
        "patch": str(patch_path),
        "patch_sha256": patch_sha,
        "opt_level": "-O2",
        "publish_all": True,
        "token_publish": True,
        "publish_image": None,
        "compile_flags": compile_flags,
        "compile_units": len(rows),
        "duct_tape_overrides": dt_override_names,
        "builder_mode": builder_mode,
        "compiler_version": compiler_version,
        "elapsed_seconds": time.time() - started,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--darling-src", type=Path, default=DEFAULT_DARLING_SRC)
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--patch", type=Path, default=DEFAULT_PATCH)
    parser.add_argument("--use-docker", action="store_true")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    receipt = build_wave3_dserver(
        source=args.source,
        darling_src=args.darling_src,
        base=args.base,
        catalog=args.catalog,
        out_root=args.out_root,
        patch_path=args.patch,
        use_host_clang=not args.use_docker,
        force=args.force,
    )
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
