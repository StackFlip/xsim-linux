#!/usr/bin/env python3
"""Shared Metal-on-Vulkan configuration constants, snapshot verification, and host env helpers."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re

DEFAULT_METAL_TARGET_PROG = "backboardd,iconservicesagent,SpringBoard,Preferences"
DEFAULT_METAL_SERVICE = "com.apple.metal.simulator"
DEFAULT_VK_ICD_LAVAPIPE = "/usr/share/vulkan/icd.d/lvp_icd.json"
DEFAULT_VK_ICD_NVIDIA = "/usr/share/vulkan/icd.d/nvidia_icd.json"
DEFAULT_METAL_SNAPSHOT = Path("/mnt/DATA/xsim-linux-cache/metal-host-snapshot-v1")
DEFAULT_M2V_CACHE_DIR = Path("/mnt/DATA/xsim-linux-cache/m2v-pipeline-cache")

REQUIRED_METAL_PAYLOADS = (
    "metal-sim-server",
    "XsimXPCShmemWire.dylib",
    "XsimMetalHostSim.dylib",
    "metal-vulkan-host",
)
REQUIRED_DISPLAY_PROVIDER_FILES = (
    "addon.json",
    "host-mode-configuration.json",
    "sfb-listener",
    "iosurface-remote-server",
    "XsimIOSurface.dylib",
    "IOSurface.framework/IOSurface",
    "IOSurface.framework/Versions/A/IOSurface",
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _checked_rel_path(root: Path, relative: str) -> Path:
    if not relative or relative == ".":
        raise RuntimeError(f"Invalid empty relative path in snapshot: {relative!r}")
    posix = PurePosixPath(relative)
    if posix.is_absolute() or ".." in posix.parts:
        raise RuntimeError(f"Snapshot entry escapes root: {relative!r}")
    return root / posix


def _verify_symlink(link_path: Path, root: Path, allowed_root: Path) -> None:
    raw_target = os.readlink(link_path)
    if Path(raw_target).is_absolute():
        raise RuntimeError(f"Absolute symlink forbidden in frozen snapshot: {link_path} -> {raw_target}")
    resolved = link_path.resolve()
    if not resolved.is_relative_to(allowed_root) or not resolved.is_relative_to(root):
        raise RuntimeError(f"Escaping symlink in frozen snapshot: {link_path} -> {resolved}")
    if not link_path.exists():
        raise RuntimeError(f"Broken symlink in frozen snapshot: {link_path} -> {raw_target}")


def verify_metal_snapshot(snapshot_dir: Path) -> dict:
    """Verify an immutable frozen Metal-on-Vulkan host snapshot directory."""
    snapshot_dir = Path(snapshot_dir)
    if snapshot_dir.is_symlink() or not snapshot_dir.is_dir():
        raise RuntimeError(f"Invalid or missing metal snapshot directory: {snapshot_dir}")
    root = snapshot_dir.resolve()
    if root.stat().st_mode & 0o222:
        raise RuntimeError(f"Metal snapshot directory is writable: {root}")

    snap_path = root / "snapshot.json"
    if snap_path.is_symlink() or not snap_path.is_file():
        raise RuntimeError(f"Missing metal snapshot manifest: {snap_path}")
    if snap_path.stat().st_mode & 0o222:
        raise RuntimeError(f"Metal snapshot manifest is writable: {snap_path}")

    manifest = json.loads(snap_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise RuntimeError(f"Metal snapshot manifest must be a JSON object: {snap_path}")
    if manifest.get("runtime_apple_files_modified") is not False:
        raise RuntimeError(f"Metal snapshot must preserve runtime Apple files untouched: {snap_path}")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise RuntimeError(f"Metal snapshot manifest has empty files map: {snap_path}")

    dp_dir = root / "display-provider"
    if dp_dir.is_symlink() or not dp_dir.is_dir():
        raise RuntimeError(f"Missing display-provider directory in metal snapshot: {dp_dir}")
    dp_resolved = dp_dir.resolve()
    if dp_resolved.stat().st_mode & 0o222:
        raise RuntimeError(f"Writable display-provider directory in metal snapshot: {dp_dir}")

    for entry in [root, *root.rglob("*")]:
        if entry.is_symlink():
            rel = entry.relative_to(root)
            if rel.parts[:2] != ("display-provider", "IOSurface.framework"):
                raise RuntimeError(f"Unexpected symlink outside display-provider/IOSurface.framework: {entry}")
            _verify_symlink(entry, root, dp_resolved)
        elif entry.stat().st_mode & 0o222:
            raise RuntimeError(f"Writable entry in frozen metal snapshot: {entry}")

    for name in REQUIRED_METAL_PAYLOADS:
        if name not in files:
            raise RuntimeError(f"Metal snapshot missing required payload entry {name!r}")
        payload = root / name
        if payload.is_symlink() or not payload.is_file():
            raise RuntimeError(f"Metal snapshot payload must be a regular file: {payload}")

    for rel, expected in files.items():
        if not isinstance(expected, str) or not _SHA256_RE.fullmatch(expected):
            raise RuntimeError(f"Invalid SHA-256 digest for {rel!r} in {snap_path}")
        target = _checked_rel_path(root, rel)
        if target.is_symlink():
            _verify_symlink(target, root, dp_resolved)
        if not target.is_file():
            raise RuntimeError(f"Missing metal snapshot payload file: {target}")
        if _sha256_file(target) != expected:
            raise RuntimeError(f"Metal snapshot SHA-256 mismatch for {target}")

    dp_snap = dp_dir / "snapshot.json"
    if dp_snap.is_symlink() or not dp_snap.is_file():
        raise RuntimeError(f"Missing display-provider snapshot.json: {dp_snap}")
    dp_manifest = json.loads(dp_snap.read_text(encoding="utf-8"))
    dp_files = dp_manifest.get("files") if isinstance(dp_manifest, dict) else None
    if not isinstance(dp_files, dict) or not dp_files:
        raise RuntimeError(f"Invalid display-provider manifest: {dp_snap}")
    for rel in REQUIRED_DISPLAY_PROVIDER_FILES:
        if rel not in dp_files:
            raise RuntimeError(f"display-provider snapshot missing {rel!r}")
    for rel, expected in dp_files.items():
        if not isinstance(expected, str) or not _SHA256_RE.fullmatch(expected):
            raise RuntimeError(f"Invalid display-provider SHA-256 for {rel!r}")
        target = _checked_rel_path(dp_resolved, rel)
        if target.is_symlink():
            _verify_symlink(target, root, dp_resolved)
        if not target.is_file():
            raise RuntimeError(f"Missing display-provider payload: {target}")
        actual = _sha256_file(target)
        if actual != expected:
            raise RuntimeError(f"display-provider SHA-256 mismatch for {target}")
        top_key = f"display-provider/{rel}"
        if top_key in files and files[top_key] != actual:
            raise RuntimeError(f"Top-level snapshot disagrees with display-provider for {top_key}")

    return manifest


def validate_guest_socket_path(sock_path: Path) -> str:
    """Validate that the guest /Volumes/SystemRoot AF_UNIX path fits in Darling sun_path (104B)."""
    guest = "/Volumes/SystemRoot" + str(Path(sock_path))
    byte_len = len(guest.encode("utf-8"))
    if byte_len >= 104:
        raise ValueError(
            f"Guest AF_UNIX socket path must be < 104 UTF-8 bytes (got {byte_len}): {guest}"
        )
    return guest


def select_vk_icd(requested: str | None = None, *, exists_fn=None) -> str:
    """Select Vulkan ICD JSON path: explicit request -> XSIM_VK_ICD -> NVIDIA if present -> Lavapipe."""
    if requested:
        return requested
    env_icd = os.environ.get("XSIM_VK_ICD")
    if env_icd:
        return env_icd
    check = (lambda p: Path(p).exists()) if exists_fn is None else exists_fn
    if check(Path(DEFAULT_VK_ICD_NVIDIA)):
        return DEFAULT_VK_ICD_NVIDIA
    return DEFAULT_VK_ICD_LAVAPIPE


def build_vulkan_host_env(
    vk_icd: str = DEFAULT_VK_ICD_LAVAPIPE,
    lp_threads: int | None = None,
    base_env: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build host environment variables for launching metal-vulkan-host with the selected ICD."""
    env = dict(os.environ if base_env is None else base_env)
    env["VK_ICD_FILENAMES"] = vk_icd
    if lp_threads is not None:
        env["LP_NUM_THREADS"] = str(lp_threads)
    elif "lvp_icd" in vk_icd:
        env["LP_NUM_THREADS"] = "1"
    else:
        env.pop("LP_NUM_THREADS", None)
    return env
