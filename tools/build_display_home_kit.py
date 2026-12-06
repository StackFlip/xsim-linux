#!/usr/bin/env python3
"""Build xsim-display and indigo-input-bridge with Home button support and freeze a cloned host-kit."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LARGE = Path("/mnt/DATA/xsim-linux-cache")
DEFAULT_BASE_KIT = LARGE / "metal-dserver-step6-wave6_18/b-fix/host-kit"
DEFAULT_SYSROOT = ROOT / ".cache/darling-root/usr/libexec/darling"
DEFAULT_OUTPUT = LARGE / "display-host-kit-home-v1/host-kit"
DEFAULT_BUILD_DIR = LARGE / "display-host-kit-home-v1/build"

PROTECTED_PATHS = (
    LARGE / "v1",
    LARGE / "metal-dserver-step6-wave6_18/b-fix",
    LARGE / "v1-o2-clients",
    LARGE / "v1-o2-clients-wave6_11",
    LARGE / "display-host-bridge-installable-v3",
    LARGE / "wave6_18-tree",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_protected(path: Path) -> bool:
    resolved = path.resolve(strict=False)
    for protected in PROTECTED_PATHS:
        p_res = protected.resolve(strict=False)
        if resolved == p_res or resolved.is_relative_to(p_res) or p_res.is_relative_to(resolved):
            return True
    for part in resolved.parts:
        if part.startswith("server-step6-"):
            return True
    return False


def validate_kit_paths(base_kit: Path, output: Path, build_dir: Path) -> tuple[Path, Path, Path]:
    """Validate source host-kit and ensure output/build paths never alias protected assets."""
    base_res = Path(base_kit).resolve()
    out_res = Path(output).resolve(strict=False)
    build_res = Path(build_dir).resolve(strict=False)
    if not (base_res / "snapshot.json").is_file() or not (base_res / "bridge").is_dir():
        raise FileNotFoundError(f"Base host-kit missing snapshot.json or bridge/: {base_res}")
    for dest in (out_res, build_res):
        if dest == base_res or dest.is_relative_to(base_res) or base_res.is_relative_to(dest):
            raise ValueError(f"Destination {dest} must not overlap base kit {base_res}")
        if _is_protected(dest):
            raise ValueError(f"Refusing to write into protected path: {dest}")
    if out_res == build_res or out_res.is_relative_to(build_res) or build_res.is_relative_to(out_res):
        raise ValueError(f"Output {out_res} and build_dir {build_res} must be disjoint")
    return base_res, out_res, build_res


def _rmtree_writable(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or path.is_file():
        path.chmod(0o700)
        path.unlink()
        return
    for root, dirs, files in os.walk(path, topdown=False, followlinks=False):
        rpath = Path(root)
        for name in files:
            p = rpath / name
            if not p.is_symlink():
                p.chmod(0o600)
            p.unlink()
        for name in dirs:
            p = rpath / name
            if p.is_symlink():
                p.unlink()
            else:
                p.chmod(0o700)
                p.rmdir()
    path.chmod(0o700)
    path.rmdir()


def _make_tree_writable(path: Path) -> None:
    for root, dirs, files in os.walk(path, followlinks=False):
        rpath = Path(root)
        rpath.chmod((rpath.stat().st_mode & 0o777) | stat.S_IWUSR)
        for name in files:
            p = rpath / name
            if not p.is_symlink():
                p.chmod((p.stat().st_mode & 0o777) | stat.S_IWUSR)
        for name in dirs:
            p = rpath / name
            if not p.is_symlink():
                p.chmod((p.stat().st_mode & 0o777) | stat.S_IWUSR)


def freeze_kit_snapshot(kit_dir: Path, executables: tuple[str, ...] = ()) -> dict[str, str]:
    """Hash every regular file in kit_dir into snapshot.json and strip all write bits."""
    kit_dir = Path(kit_dir).resolve()
    exec_names = set(executables)
    snap_path = kit_dir / "snapshot.json"
    if snap_path.exists():
        snap_path.chmod(0o600)
        snap_path.unlink()
    candidates = [
        p
        for p in sorted(kit_dir.rglob("*"))
        if p.is_file() and p.name != "snapshot.json"
    ]
    for p in candidates:
        if not p.is_symlink():
            is_exec = bool(p.stat().st_mode & 0o111) or (p.name in exec_names)
            p.chmod(0o555 if is_exec else 0o444)
    files: dict[str, str] = {}
    for p in candidates:
        rel = str(p.relative_to(kit_dir))
        files[rel] = _sha256(p)
    snap_path.write_text(json.dumps({"files": files}, indent=2) + "\n")
    snap_path.chmod(0o444)
    return files


def build_viewer_and_bridge(build_dir: Path, sysroot: Path) -> tuple[Path, Path]:
    """Compile xsim-display and indigo-input-bridge cleanly into build_dir."""
    source_dir = ROOT / "native/display"
    viewer_build = build_dir / "viewer"
    viewer_build.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "cmake",
            "-S",
            str(source_dir),
            "-B",
            str(viewer_build),
            "-G",
            "Ninja",
            "-DCMAKE_CXX_FLAGS=-O2",
        ],
        check=True,
    )
    subprocess.run(["cmake", "--build", str(viewer_build), "--target", "xsim-display"], check=True)
    viewer_bin = viewer_build / "xsim-display"

    bridge_build = build_dir / "bridge-obj"
    bridge_build.mkdir(parents=True, exist_ok=True)
    objs: list[Path] = []
    for src, extra in (
        ("indigo_input_bridge.c", []),
        ("iosurface_export.c", ["-DXSIM_DYNAMIC_ONLY"]),
        ("bootstrap_legacy.c", []),
        ("bootstrap_host.c", []),
    ):
        obj = bridge_build / f"{Path(src).stem}_indigo.o"
        subprocess.run(
            [
                "clang-19",
                "--target=x86_64-apple-macos11.0",
                "-ffreestanding",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fno-stack-protector",
                *extra,
                "-c",
                str(source_dir / src),
                "-o",
                str(obj),
            ],
            check=True,
        )
        objs.append(obj)

    bridge_bin = build_dir / "indigo-input-bridge"
    subprocess.run(
        [
            "ld64.lld",
            "-arch",
            "x86_64",
            "-platform_version",
            "macos",
            "11.0",
            "11.0",
            "-syslibroot",
            str(sysroot),
            "-L" + str(sysroot / "usr/lib"),
            "-lSystem",
            "-o",
            str(bridge_bin),
            *[str(o) for o in objs],
        ],
        check=True,
    )
    return viewer_bin, bridge_bin


def build_home_host_kit(
    *,
    base_kit: Path = DEFAULT_BASE_KIT,
    sysroot: Path = DEFAULT_SYSROOT,
    output: Path = DEFAULT_OUTPUT,
    build_dir: Path = DEFAULT_BUILD_DIR,
    force: bool = False,
) -> dict:
    """Build xsim-display and indigo-input-bridge and freeze them inside a cloned host-kit."""
    base_res, out_res, build_res = validate_kit_paths(base_kit, output, build_dir)
    sysroot_res = Path(sysroot).resolve()
    if not (sysroot_res / "usr/lib").is_dir():
        raise FileNotFoundError(f"Darling sysroot missing usr/lib: {sysroot_res}")

    for dest in (out_res, build_res):
        if dest.exists():
            if not force:
                raise FileExistsError(f"Destination exists ({dest}); pass --force to replace")
            _rmtree_writable(dest)

    viewer_bin, bridge_bin = build_viewer_and_bridge(build_res, sysroot_res)
    out_res.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(base_res, out_res, symlinks=True)
    _make_tree_writable(out_res)

    target_bridge = out_res / "bridge"
    shutil.copy2(viewer_bin, target_bridge / "xsim-display")
    shutil.copy2(bridge_bin, target_bridge / "indigo-input-bridge")
    (target_bridge / "xsim-display").chmod(0o555)
    (target_bridge / "indigo-input-bridge").chmod(0o555)

    files = freeze_kit_snapshot(
        out_res, executables=("xsim-display", "indigo-input-bridge")
    )
    return {
        "base_kit": str(base_res),
        "output": str(out_res),
        "build_dir": str(build_res),
        "file_count": len(files),
        "xsim_display_sha256": files["bridge/xsim-display"],
        "indigo_input_bridge_sha256": files["bridge/indigo-input-bridge"],
        "snapshot_sha256": _sha256(out_res / "snapshot.json"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-kit", type=Path, default=DEFAULT_BASE_KIT)
    parser.add_argument("--sysroot", type=Path, default=DEFAULT_SYSROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    report = build_home_host_kit(
        base_kit=args.base_kit,
        sysroot=args.sysroot,
        output=args.output,
        build_dir=args.build_dir,
        force=args.force,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
