#!/usr/bin/env python3
"""Build and verify the frozen Layer 2 Simulator networking host snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/sim-networking-l2-wave6_27b")
ARTIFACTS = ("xsim_mdns_bridge", "xsim_configd_host")

MDNS_SOURCE = ROOT / "native/xsim_mdns_bridge.c"
CONFIGD_SOURCE = ROOT / "native/xsim_configd_host.c"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _make_writable_tree(path: Path) -> None:
    if not path.exists():
        return
    for item in [path, *path.rglob("*")]:
        try:
            os.chmod(item, 0o755 if item.is_dir() else 0o644)
        except OSError:
            pass


def _build_mdns_bridge(work_dir: Path, out_path: Path) -> dict:
    cmd = [
        "clang-19",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pthread",
        str(MDNS_SOURCE),
        "-lresolv",
        "-o",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    out_path.chmod(0o555)
    return {
        "command": cmd,
        "source": str(MDNS_SOURCE.resolve()),
        "source_sha256": sha256_file(MDNS_SOURCE),
        "output": str(out_path.resolve()),
        "sha256": sha256_file(out_path),
        "kind": "linux-x86_64-elf",
    }


def _build_configd_host(work_dir: Path, out_path: Path) -> dict:
    obj = work_dir / "xsim_configd_host.o"
    tbd = work_dir / "xsim_configd_host.tbd"
    compile_cmd = [
        "clang-19",
        "--target=x86_64-apple-ios26.5-simulator",
        "-ffreestanding",
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-fno-stack-protector",
        "-c",
        str(CONFIGD_SOURCE),
        "-o",
        str(obj),
    ]
    subprocess.run(compile_cmd, check=True)
    symbols = subprocess.check_output(
        ["llvm-nm-19", "--undefined-only", "--just-symbol-name", str(obj)],
        text=True,
    ).splitlines()
    tbd.write_text(
        "--- !tapi-tbd\n"
        "tbd-version: 4\n"
        "targets: [ x86_64-ios-simulator ]\n"
        "install-name: /usr/lib/libSystem.B.dylib\n"
        "exports:\n"
        "  - targets: [ x86_64-ios-simulator ]\n"
        f"    symbols: [ {', '.join(symbols)} ]\n"
        "...\n",
        encoding="utf-8",
    )
    link_cmd = [
        "ld64.lld",
        "-arch",
        "x86_64",
        "-platform_version",
        "ios-simulator",
        "26.5",
        "26.5",
        str(tbd),
        str(obj),
        "-o",
        str(out_path),
    ]
    subprocess.run(link_cmd, check=True)
    out_path.chmod(0o555)
    return {
        "commands": [compile_cmd, link_cmd],
        "source": str(CONFIGD_SOURCE.resolve()),
        "source_sha256": sha256_file(CONFIGD_SOURCE),
        "output": str(out_path.resolve()),
        "sha256": sha256_file(out_path),
        "kind": "ios-simulator-platform7-macho",
        "undefined_symbols": symbols,
    }


def build_networking_l2_snapshot(
    out_root: Path = DEFAULT_OUT_ROOT,
    *,
    force: bool = False,
) -> dict:
    """Compile xsim_mdns_bridge + xsim_configd_host and freeze read-only snapshot.json."""
    out_root = Path(out_root)
    if not MDNS_SOURCE.is_file():
        raise FileNotFoundError(f"Missing mDNS bridge source: {MDNS_SOURCE}")
    if not CONFIGD_SOURCE.is_file():
        raise FileNotFoundError(f"Missing configd host source: {CONFIGD_SOURCE}")

    subprocess.run(["python3", str(ROOT / "tools/disk_floor.py")], check=True)
    if out_root.exists():
        if not force:
            raise FileExistsError(f"Output directory already exists (pass --force): {out_root}")
        _make_writable_tree(out_root)
        shutil.rmtree(out_root)

    out_root.mkdir(parents=True, exist_ok=True)
    work_dir = out_root / ".work"
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        mdns_info = _build_mdns_bridge(work_dir, out_root / "xsim_mdns_bridge")
        configd_info = _build_configd_host(work_dir, out_root / "xsim_configd_host")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    snapshot = {
        "artifacts": {
            "xsim_mdns_bridge": mdns_info["sha256"],
            "xsim_configd_host": configd_info["sha256"],
        },
        "sources": {
            "xsim_mdns_bridge": mdns_info["source_sha256"],
            "xsim_configd_host": configd_info["source_sha256"],
        },
        "builds": {
            "xsim_mdns_bridge": mdns_info,
            "xsim_configd_host": configd_info,
        },
    }
    snap_path = out_root / "snapshot.json"
    snap_path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    snap_path.chmod(0o444)
    return {
        "out_root": str(out_root),
        "snapshot_json": str(snap_path),
        "snapshot_sha256": sha256_file(snap_path),
        **snapshot,
    }


def verify_networking_l2_snapshot(snapshot_dir: Path) -> dict:
    """Verify Layer 2 snapshot directory and SHA-256 digests of frozen artifacts."""
    snapshot_dir = Path(snapshot_dir)
    snap_path = snapshot_dir / "snapshot.json"
    if not snap_path.is_file():
        raise FileNotFoundError(f"Missing Layer 2 snapshot manifest: {snap_path}")
    data = json.loads(snap_path.read_text(encoding="utf-8"))
    artifacts = data.get("artifacts") if isinstance(data, dict) else None
    if not isinstance(artifacts, dict):
        raise ValueError(f"Invalid snapshot.json schema (missing artifacts): {snap_path}")

    verified: dict[str, str] = {}
    for name in ARTIFACTS:
        want = artifacts.get(name)
        fpath = snapshot_dir / name
        if not want or not fpath.is_file():
            raise FileNotFoundError(f"Missing snapshot artifact {name}: {fpath}")
        got = sha256_file(fpath)
        if got != want:
            raise ValueError(f"Snapshot SHA mismatch for {name}: got={got!r}, want={want!r}")
        verified[name] = got
    return {
        "snapshot_dir": str(snapshot_dir),
        "snapshot_sha256": sha256_file(snap_path),
        "artifacts": verified,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    result = build_networking_l2_snapshot(out_root=args.out_root, force=args.force)
    print(json.dumps({"out_root": result["out_root"], "snapshot_sha256": result["snapshot_sha256"], "artifacts": result["artifacts"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
