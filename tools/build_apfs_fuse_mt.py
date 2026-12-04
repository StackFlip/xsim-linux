#!/usr/bin/env python3
"""Offline CMake/Ninja builder for multithreaded apfs-fuse with chunk LRU and RO negative dentry cache."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path("/mnt/DATA/xsim-linux-cache/apfs-fuse-mt")
DEFAULT_HOST_DEPS = Path("/mnt/DATA/xsim-linux-cache/host-deps")
DEFAULT_PATCH = REPO_ROOT / "native/patches/apfs-fuse-mt-lru.patch"


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_disk_floor(quiet_stdout: bool = False) -> None:
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools/disk_floor.py")],
        stdout=sys.stderr if quiet_stdout else None,
        check=True,
    )


def clone_and_patch(upstream: Path, dest: Path, patch_path: Path, quiet_stdout: bool = False) -> None:
    if dest.exists():
        raise FileExistsError(f"refusing to overwrite existing destination: {dest}")
    out_stream = sys.stderr if quiet_stdout else None
    subprocess.run(["git", "clone", "--local", str(upstream), str(dest)], stdout=out_stream, check=True)
    lzfse_sub = upstream / ".git/modules/3rdparty/lzfse"
    if not lzfse_sub.exists():
        lzfse_sub = upstream / "3rdparty/lzfse"
    subprocess.run(
        [
            "git",
            "-C",
            str(dest),
            "-c",
            "protocol.file.allow=always",
            "-c",
            f"submodule.3rdparty/lzfse.url={lzfse_sub}",
            "submodule",
            "update",
            "--init",
        ],
        stdout=out_stream,
        check=True,
    )
    subprocess.run(["git", "-C", str(dest), "submodule", "init"], stdout=out_stream, check=True)
    subprocess.run(["git", "-C", str(dest), "apply", "--check", str(patch_path)], stdout=out_stream, check=True)
    subprocess.run(["git", "-C", str(dest), "apply", str(patch_path)], stdout=out_stream, check=True)


def inspect_binary(binary: Path) -> dict[str, object]:
    if not binary.is_file():
        raise FileNotFoundError(f"built binary missing: {binary}")

    ldd_out = subprocess.check_output(["ldd", str(binary)], text=True)
    unresolved = [line.strip() for line in ldd_out.splitlines() if "not found" in line]
    if unresolved:
        raise RuntimeError(f"unresolved shared library dependencies: {unresolved}")

    objdump_out = subprocess.check_output(["objdump", "-T", str(binary)], text=True)
    versions = sorted(set(re.findall(r"\(([^)]+)\)", objdump_out)))
    fuse_mt_symbols = [
        line.strip()
        for line in objdump_out.splitlines()
        if "fuse_session_loop_mt" in line
    ]
    if not fuse_mt_symbols:
        raise RuntimeError("apfs-fuse binary does not import fuse_session_loop_mt")

    return {
        "path": str(binary),
        "size": binary.stat().st_size,
        "sha256": sha256_file(binary),
        "ldd": [line.strip() for line in ldd_out.splitlines() if line.strip()],
        "symbol_versions": versions,
        "fuse_mt_symbols": fuse_mt_symbols,
    }


def resolve_include_and_lib_flags(host_deps: Path) -> tuple[str, str]:
    cxx_flags: list[str] = []
    ld_flags: list[str] = []

    host_inc = host_deps / "usr/include"
    if (host_inc / "fuse3/fuse_lowlevel.h").is_file():
        cxx_flags.append(f"-I{host_inc}")
    elif not Path("/usr/include/fuse3/fuse_lowlevel.h").is_file():
        raise FileNotFoundError(
            f"fuse3 headers not found under {host_inc / 'fuse3'} or /usr/include/fuse3"
        )

    host_lib = host_deps / "usr/lib/x86_64-linux-gnu"
    if (host_lib / "libfuse3.so").exists() or (host_lib / "libfuse3.so.3").exists():
        ld_flags.append(f"-L{host_lib}")

    return " ".join(cxx_flags), " ".join(ld_flags)


def build_apfs_fuse_mt(
    source: Path,
    build_dir: Path,
    host_deps: Path,
    receipt_path: Path,
    patch_path: Path | None = None,
    clone_from: Path | None = None,
    jobs: int | None = None,
    skip_disk_floor: bool = False,
    quiet_stdout: bool = False,
) -> dict[str, object]:
    source = source.resolve()
    build_dir = build_dir.resolve()
    host_deps = host_deps.resolve()
    receipt_path = receipt_path.resolve()
    out_stream = sys.stderr if quiet_stdout else None

    if not skip_disk_floor:
        run_disk_floor(quiet_stdout=quiet_stdout)

    if clone_from is not None:
        if patch_path is None:
            raise ValueError("--patch is required when using --clone-from")
        clone_and_patch(clone_from.resolve(), source, patch_path.resolve(), quiet_stdout=quiet_stdout)
    elif patch_path is not None and not (source / "ApfsLib/NegativeDentryCache.h").exists():
        subprocess.run(["git", "-C", str(source), "apply", "--check", str(patch_path.resolve())], stdout=out_stream, check=True)
        subprocess.run(["git", "-C", str(source), "apply", str(patch_path.resolve())], stdout=out_stream, check=True)

    if not (source / "CMakeLists.txt").is_file():
        raise FileNotFoundError(f"CMakeLists.txt not found in {source}")
    if not (source / "3rdparty/lzfse/src/lzfse.h").is_file():
        raise FileNotFoundError(f"3rdparty/lzfse submodule not populated in {source}")

    cxx_flags, ld_flags = resolve_include_and_lib_flags(host_deps)

    env = dict(os.environ)
    env["TMPDIR"] = "/tmp"

    cmake_cmd = [
        "cmake",
        "-S",
        str(source),
        "-B",
        str(build_dir),
        "-G",
        "Ninja",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DUSE_FUSE3=ON",
    ]
    if cxx_flags:
        cmake_cmd.append(f"-DCMAKE_CXX_FLAGS={cxx_flags}")
    if ld_flags:
        cmake_cmd.append(f"-DCMAKE_EXE_LINKER_FLAGS={ld_flags}")

    job_count = jobs if jobs and jobs > 0 else (os.cpu_count() or 8)
    build_cmd = ["cmake", "--build", str(build_dir), f"-j{job_count}"]

    started = time.monotonic()
    subprocess.run(cmake_cmd, env=env, stdout=out_stream, check=True)
    subprocess.run(build_cmd, env=env, stdout=out_stream, check=True)
    elapsed = time.monotonic() - started

    binary = build_dir / "apfs-fuse"
    binary_info = inspect_binary(binary)

    target_hashes = {}
    for target in ("apfs-fuse", "apfs-dump", "apfs-dump-quick", "apfsutil", "libapfs.a"):
        p = build_dir / target
        if p.is_file():
            target_hashes[target] = {"size": p.stat().st_size, "sha256": sha256_file(p)}

    git_head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    receipt: dict[str, object] = {
        "status": "ok",
        "source": str(source),
        "git_head": git_head,
        "build_dir": str(build_dir),
        "host_deps": str(host_deps),
        "patch": str(patch_path.resolve()) if patch_path and patch_path.exists() else None,
        "patch_sha256": sha256_file(patch_path.resolve()) if patch_path and patch_path.exists() else None,
        "cmake_command": cmake_cmd,
        "build_command": build_cmd,
        "elapsed_seconds": round(elapsed, 3),
        "binary": binary_info,
        "targets": target_hashes,
        "defaults": {
            "dmg_chunk_lru_mb": 128,
            "negative_dentry_ttl_ms": 86400000,
            "negative_dentry_max_entries": 65536,
            "btree_map_max_nodes": 32768,
            "keep_cache": True,
            "cache_readdir": True,
            "cache_symlinks": True,
            "max_readahead_bytes": 1048576,
            "fuse_loop": "fuse_session_loop_mt",
        },
    }

    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--build-dir", type=Path, default=None)
    parser.add_argument("--host-deps", type=Path, default=DEFAULT_HOST_DEPS)
    parser.add_argument("--patch", type=Path, default=DEFAULT_PATCH)
    parser.add_argument("--clone-from", type=Path, default=None)
    parser.add_argument("--receipt", type=Path, default=None)
    parser.add_argument("--jobs", type=int, default=None)
    parser.add_argument("--skip-disk-floor", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    build_dir = args.build_dir or (args.source / "build")
    receipt_path = args.receipt or (build_dir / "build-receipt.json")
    receipt = build_apfs_fuse_mt(
        source=args.source,
        build_dir=build_dir,
        host_deps=args.host_deps,
        receipt_path=receipt_path,
        patch_path=args.patch,
        clone_from=args.clone_from,
        jobs=args.jobs,
        skip_disk_floor=args.skip_disk_floor,
        quiet_stdout=args.json,
    )
    if args.json:
        print(json.dumps(receipt, indent=2))
    else:
        b = receipt["binary"]
        print(f"ok apfs-fuse-mt: {b['path']} sha256={b['sha256']} receipt={receipt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
