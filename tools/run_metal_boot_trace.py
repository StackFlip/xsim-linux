#!/usr/bin/env python3
"""Boot an isolated clean display tree on xsim-metal-step2 and trace iconservicesagent Metal traffic."""
from __future__ import annotations

import argparse
import base64
from collections.abc import Callable
import concurrent.futures
import contextvars
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.build_sim_networking_l2 import verify_networking_l2_snapshot
from tools.clean_prefix_accounts import ensure_system_accounts
from tools.metal_host_config import (
    DEFAULT_VK_ICD_LAVAPIPE,
    DEFAULT_VK_ICD_NVIDIA,
    build_vulkan_host_env,
    validate_guest_socket_path,
)
from tools.prepare_simulator_bootstrap import RUNTIME_JOB_DIRS, resolve_runtime_job_plist

CACHE_BASE = Path("/mnt/DATA/xsim-linux-cache")
DEFAULT_BUILD = CACHE_BASE / "metal-dserver-runner-leak-fix-r2/b-fix"
DEFAULT_CONTROLLER = DEFAULT_BUILD / "controller"
DEFAULT_STEP2_BUILD = CACHE_BASE / "metal-step2-build"
DEFAULT_TREE = CACHE_BASE / "metal-boot-r1"
DEFAULT_CONTAINER = "xsim-clean-metal-step2"
HOST_RUNTIME_ROOT = (
    CACHE_BASE
    / "runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes"
    / "iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"
)
WIDGET_JOBS = ("com.apple.chronod", "com.apple.pluginkit.pkd", "com.apple.FileCoordination")
WALLPAPER_JOBS = ("com.apple.PosterBoard", "com.apple.pluginkit.pkd")
DASD_JOBS = ("com.apple.dasd",)
NETWORKING_L2_ORIGINAL_JOBS = (
    "com.apple.configd_sim",
    "com.apple.trustd",
    "com.apple.distnoted.xpc.daemon",
    "com.apple.geod",
)
CONFIGD_HOST_ADAPTER_LABEL = "org.xsim.configd-host"
DEFAULT_NETWORKING_L2_SNAPSHOT = CACHE_BASE / "sim-networking-l2-wave6_27b"

WIDGET_TARGET_PROGS = (
    "WidgetRenderer_Default",
    "chronod",
    "GeneralMapsWidget",
    "com.apple.MapKit.SnapshotService",
    "CalendarWidgetExtension",
    "BatteriesAvocadoWidgetExtension",
    "FitnessWidget",
    "HealthPlansWidgetExtension",
    "HealthMentalHealthWidgetExtension",
    "HealthMedicationsWidgetExtension",
    "HealthCycleTrackingWidgetExtension",
    "SleepWidgetExtension",
    "MirroredWidgetExtension",
    "NewsToday2",
    "NewsTag",
)
WALLPAPER_TARGET_PROGS = (
    "PosterBoard",
    "CollectionsPoster",
    "MercuryPosterExtension",
    "PridePosterExtension",
    "PhotosAmbientPosterProvider",
    "AmbientPhotoFramePosterProvider",
    "EmojiPosterExtension",
    "GradientPosterExtension",
    "PhotosPosterProvider",
    "WeatherPoster",
    "AegirPoster",
    "ClockPosterExtension",
    "Unity2025Poster",
    "UnityPoster",
    "ExtragalacticPoster",
    "InfographPoster",
)
_REUSE_TREE_KEEP_NAMES = (
    "device",
    "ui-device",
    "prefix",
    "overlay",
    "configuration",
    "ui-configuration",
    "installed-report.json",
    "receiving.json",
    "composition.json",
    "host-account.json",
    "server-log-level",
)
_REPO_ROOT = Path(__file__).resolve().parent.parent
STEP6_LOG_TOKENS = (
    "iconservices",
    "SpringBoard",
    "lsd",
    "runningboard",
    "backboard",
    "Preferences",
    "containermanagerd",
    "diagnosticd",
    "chronod",
    "pkd",
    "PosterBoard",
    "WidgetRenderer",
    "dasd",
    "configd_sim",
    "trustd",
    "distnoted",
    "geod",
    "org.xsim.configd-host",
)
DEFAULT_M2V_CLI = CACHE_BASE / "m2v-target/debug/metal2vulkan"
DEFAULT_M2V_PROFILE = Path(
    "/home/sal/repo/steelbrain/metal2vulkan/crates/metal2vulkan-validation/profiles/lavapipe.json"
)
DEFAULT_VULKAN_HOST_BIN = CACHE_BASE / "m2v-target/release/metal-vulkan-host"
DEFAULT_M2V_CACHE_DIR = CACHE_BASE / "m2v-pipeline-cache"
DEFAULT_VK_ICD = DEFAULT_VK_ICD_LAVAPIPE
DEFAULT_EVIDENCE = (
    Path(__file__).resolve().parent.parent
    / ".cache/evidence/metal/20261203-step2b-shmem-and-iconservices-r1/phase2"
)

METAL_SERVICE_LABEL = "org.xsim.display.managed29.metal-sim-server"
METAL_SERVICE_NAME = "com.apple.metal.simulator.iconservicesagent"

_PEER_RE = re.compile(r"^metal-sim-server peer_connected peer=(\d+) client_pid=(\d+)\s*$")
_RECV_RE = re.compile(
    r"^metal-sim-server recv seq=(\d+) peer=(\d+) client_pid=(\d+) "
    r"has_messageType=(\d+) messageType=(\d+) connectionType=(\d+) "
    r"in_processRef=(\d+) in_version=(\d+)\s*$"
)
_FIELD_RE = re.compile(
    r"^metal-sim-server field seq=(\d+) key=([^\s]+) type=([^\s]+)(?: (.*))?$"
)
_SHMEM_RE = re.compile(
    r"^metal-sim-server shmem seq=(\d+) key=([^\s]+) port=(\d+) "
    r"declared_len=(\d+) mapped_bytes=(\d+) addr=([^\s]+) errno=(\d+)(?: (.*))?$"
)
_BLOB_RE = re.compile(
    r"^metal-sim-server blob seq=(\d+) messageType=(\d+) tag=([^\s]+) bytes=(\d+)(?: (.*))?$"
)
_REPLY_RE = re.compile(r"^metal-sim-server reply seq=(\d+) (.*)$")
_DELETE_RE = re.compile(
    r"^metal-sim-server delete seq=(\d+)(?: peer=(\d+) processRef=(\d+))? "
    r"op=(\d+)(?: total_size=(\d+))? ref=(\d+)\s*$"
)
_BUFFER_REF_RE = re.compile(r"\bbufferRef=(\d+)\b")
_QUEUE_REF_RE = re.compile(r"\bcommandQueueRef=(\d+)\b")
_TEXTURE_REF_RE = re.compile(r"\btextureRef=(\d+)\b")
_SAMPLER_REF_RE = re.compile(r"\bsamplerRef=(\d+)\b")
_DEPTH_STENCIL_REF_RE = re.compile(r"\bdepthStencilRef=(\d+)\b")
_FUNCTION_REF_RE = re.compile(r"\bfunctionRef=(\d+)\b")
_RENDER_PIPELINE_REF_RE = re.compile(
    r"^metal-sim-server reply .*messageType=12 op=14 renderPipelineRef=(\d+)\b"
)
_TEXTURE_VIEW_REF_RE = re.compile(
    r"^metal-sim-server reply .*\bop=7\s+textureViewRef=(\d+)\b"
)
_IOSURFACE_TEXTURE_REF_RE = re.compile(r"\biosurfaceTextureRef=(\d+)\b")
_IOSURFACE_WRITEBACK_RE = re.compile(
    r"^metal-sim-server iosurface_writeback seq=(\d+) tex=(\d+) width=(\d+) height=(\d+) "
    r"bpr=(\d+) fmt=0x([0-9a-fA-F]+) bytes=(\d+) nz=(\d+) first_nz=(\d+)(?:\s|$)"
)
_SUBMIT_RESULT_RE = re.compile(
    r"^metal-sim-server submit seq=(\d+) commandBufferRef=(\d+) "
    r"commandQueue=(\d+) segments=(\d+) synced_bufs=(-?\d+) "
    r"vulkan_rc=(-?\d+) status=(\d+) error=(\d+) sent_100_101=(-?\d+)"
    r"(?: skipped_bufs=(\d+))?\s*$"
)
_PEER_NULL_EVENT_RE = re.compile(r"^metal-sim-server peer_event .*type=0x0\b")
_SUBMIT_COMMAND_BUFFER_RE = re.compile(r"^metal-sim-server recv .*messageType=6\b")
_REPLACE_REGION_OK_RE = re.compile(r"\bop=2\s+replaceRegion=ok\b")
_GET_BYTES_OK_RE = re.compile(r"\bop=5\s+getBytes=ok\b")

_ICONS_CACHE_SUFFIX = Path(
    "data/Containers/Shared/SystemGroup/"
    "systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
)
_ICONS_CACHE_REL = Path("device") / _ICONS_CACHE_SUFFIX


def _quiesce_and_stop_iconservicesagent(
    container: str,
    tree: Path,
    *,
    stable_seconds: float = 0.30,
    max_wait_seconds: float = 1.5,
    poll_seconds: float = 0.10,
) -> dict:
    """Wait briefly for IconsCache writes to stabilize without killing iconservicesagent."""
    cache_roots = (
        tree / "device" / _ICONS_CACHE_SUFFIX,
        tree / "ui-device" / _ICONS_CACHE_SUFFIX,
    )

    def _snapshot() -> tuple[tuple[str, int, int], ...]:
        items: list[tuple[str, int, int]] = []
        for root in cache_roots:
            if not root.exists():
                continue
            for path in sorted(root.rglob("*")):
                try:
                    if path.is_file():
                        st = path.stat()
                        items.append((str(path), st.st_size, st.st_mtime_ns))
                except OSError:
                    continue
        return tuple(items)

    started = time.monotonic()
    deadline = started + max(0.0, float(max_wait_seconds))
    last_snap = _snapshot()
    last_change = started
    while True:
        now = time.monotonic()
        if (now - last_change) >= stable_seconds or now >= deadline:
            break
        remaining_stable = max(0.0, stable_seconds - (now - last_change))
        remaining_total = max(0.0, deadline - now)
        time.sleep(min(max(0.01, float(poll_seconds)), remaining_stable, remaining_total))
        cur_snap = _snapshot()
        if cur_snap != last_snap:
            last_snap = cur_snap
            last_change = time.monotonic()

    waited = round(time.monotonic() - started, 4)
    return {
        "waited_seconds": waited,
        "cache_file_count": len(last_snap),
        "docker_rc": 0,
        "killed_pids": [],
    }
_ICONS_CACHE_UUID_RE = re.compile(
    r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$"
)
_MAX_ISDATA_COPY_BYTES = 4 * 1024 * 1024

_ICONS_CACHE_SCAN_SCRIPT = """
import base64, hashlib, json, os, sys
from pathlib import Path

root = Path(sys.argv[1])
max_copy = int(sys.argv[2])
if not root.is_dir():
    print(json.dumps({"exists": False, "cache_dir": str(root), "files": []}))
    sys.exit(0)

files = []
for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
    dirnames.sort()
    filenames.sort()
    for name in filenames:
        full = Path(dirpath) / name
        if full.is_symlink() or not full.is_file():
            continue
        rel = full.relative_to(root).as_posix()
        h = hashlib.sha256()
        size = 0
        chunks = []
        collect = rel.endswith(".isdata")
        with full.open("rb") as fh:
            while True:
                block = fh.read(65536)
                if not block:
                    break
                h.update(block)
                size += len(block)
                if collect:
                    if size <= max_copy:
                        chunks.append(block)
                    else:
                        collect = False
                        chunks.clear()
        item = {"rel_path": rel, "size": size, "sha256": h.hexdigest()}
        if collect and size <= max_copy:
            item["content_b64"] = base64.b64encode(b"".join(chunks)).decode("ascii")
        files.append(item)

print(json.dumps({"exists": True, "cache_dir": str(root), "files": files}))
""".strip()


_RESEED_LSD_SCRIPT = """
import json, sys
from pathlib import Path

tree = Path(sys.argv[1]).resolve()
removed = []
for dev in ("device", "ui-device"):
    lsd_dir = tree / dev / "data/var/db/lsd"
    if not lsd_dir.is_dir() or lsd_dir.is_symlink():
        continue
    for path in sorted(lsd_dir.glob("*com.apple.LaunchServices-*.csstore*")):
        if path.is_symlink() or not path.is_file():
            continue
        if not path.resolve().is_relative_to(tree):
            continue
        path.unlink()
        removed.append(str(path))
print(json.dumps({"removed": removed}))
""".strip()

_LSD_STORE_SUFFIX = Path("data/var/db/lsd")
_LSD_STORE_REL = Path("device") / _LSD_STORE_SUFFIX
_MAX_LSD_STORE_COPY_BYTES = 32 * 1024 * 1024
_POSTER_STORE_SUFFIX = Path("data/Library/Application Support/PRBPosterExtensionDataStore/61")

_ENSURE_ICONS_ACCOUNTS_SCRIPT = """
import json, sys
from pathlib import Path

etc_dir = Path(sys.argv[1]) / "private/etc"
accounts = (
    (
        "_iconservices",
        "240",
        {
            "passwd": "_iconservices:*:240:240:IconServices:/var/empty:/usr/bin/false",
            "master.passwd": "_iconservices:*:240:240::0:0:IconServices:/var/empty:/usr/bin/false",
            "group": "_iconservices:*:240:",
        },
    ),
    (
        "_trustd",
        "282",
        {
            "passwd": "_trustd:*:282:282:Trust Evaluation Agent:/var/empty:/usr/bin/false",
            "master.passwd": "_trustd:*:282:282::0:0:Trust Evaluation Agent:/var/empty:/usr/bin/false",
            "group": "_trustd:*:282:",
        },
    ),
    (
        "_securityd",
        "64",
        {
            "passwd": "_securityd:*:64:64:securityd:/var/empty:/usr/bin/false",
            "master.passwd": "_securityd:*:64:64::0:0:securityd:/var/empty:/usr/bin/false",
            "group": "_securityd:*:64:",
        },
    ),
    (
        "_distnote",
        "241",
        {
            "passwd": "_distnote:*:241:241:DistNote:/var/empty:/usr/bin/false",
            "master.passwd": "_distnote:*:241:241::0:0:DistNote:/var/empty:/usr/bin/false",
            "group": "_distnote:*:241:",
        },
    ),
    (
        "_locationd",
        "205",
        {
            "passwd": "_locationd:*:205:205:Location Services:/var/db/locationd:/usr/bin/false",
            "master.passwd": "_locationd:*:205:205::0:0:Location Services:/var/db/locationd:/usr/bin/false",
            "group": "_locationd:*:205:",
        },
    ),
)
updated = []
for account_name, account_id, entries in accounts:
    for name, entry in entries.items():
        path = etc_dir / name
        if not path.is_file():
            continue
        text = path.read_text()
        lines = text.splitlines()
        matches = [
            line
            for line in lines
            if len(parts := line.split(":")) > 2
            and (parts[0] == account_name or parts[2] == account_id)
        ]
        if not matches:
            prefix_nl = "\\n" if text and not text.endswith("\\n") else ""
            with path.open("a") as stream:
                stream.write(prefix_nl + entry + "\\n")
            path_str = str(path)
            if path_str not in updated:
                updated.append(path_str)
resolv_src = Path("/etc/resolv.conf")
resolv_synced = False
if etc_dir.is_dir() and resolv_src.is_file():
    try:
        src_bytes = resolv_src.read_bytes()
        resolv_dst = etc_dir / "resolv.conf"
        if resolv_dst.is_symlink():
            resolv_dst.unlink()
        if not resolv_dst.is_file() or resolv_dst.read_bytes() != src_bytes:
            resolv_dst.write_bytes(src_bytes)
            resolv_dst.chmod(0o644)
        resolv_synced = True
    except OSError:
        resolv_synced = False
print(json.dumps({"updated": updated, "resolv_synced": resolv_synced}))
""".strip()

_ICONS_CACHE_OWNERSHIP_SCRIPT = """
import json, os, shutil, subprocess, sys
from pathlib import Path

uid = int(sys.argv[1])
gid = int(sys.argv[2])
cache_dir = Path(sys.argv[3])
if cache_dir.name != "com.apple.IconsCache" or cache_dir.is_symlink() or not cache_dir.is_dir():
    print(json.dumps({"cache_dir": str(cache_dir), "exists": False, "dirs": 0, "files": 0}))
    sys.exit(0)

subprocess.run(["chown", "-Rh", f"{uid}:{gid}", str(cache_dir)], check=True)
setfacl_bin = shutil.which("setfacl")
if setfacl_bin:
    subprocess.run([setfacl_bin, "-b", "-R", "-P", str(cache_dir)], capture_output=True, check=False)


def _strip_acl_xattrs(target: Path) -> None:
    for attr in ("system.posix_acl_access", "system.posix_acl_default"):
        try:
            os.removexattr(target, attr, follow_symlinks=False)
        except OSError:
            pass


dirs_updated = 0
files_updated = 0
_strip_acl_xattrs(cache_dir)
os.chmod(cache_dir, 0o775)
dirs_updated += 1

for dirpath, dirnames, filenames in os.walk(cache_dir, followlinks=False):
    dirnames.sort()
    filenames.sort()
    dp = Path(dirpath)
    for dname in dirnames:
        dpath = dp / dname
        if dpath.is_symlink() or not dpath.is_dir():
            continue
        _strip_acl_xattrs(dpath)
        os.chmod(dpath, 0o775)
        dirs_updated += 1
    for fname in filenames:
        fpath = dp / fname
        if fpath.is_symlink() or not fpath.is_file():
            continue
        _strip_acl_xattrs(fpath)
        os.chmod(fpath, 0o664)
        files_updated += 1

print(json.dumps({"cache_dir": str(cache_dir), "exists": True, "dirs": dirs_updated, "files": files_updated}))
""".strip()

_CONTAINER_SEED_POSTER_SCRIPT = """
import json, os, shutil, sys
from pathlib import Path

src = Path(sys.argv[1])
dst = Path(sys.argv[2])
dst.parent.mkdir(parents=True, exist_ok=True)
if dst.is_symlink():
    dst.unlink()
elif dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst, symlinks=True)

os.chmod(dst, 0o755)
copied_files = 0
for dirpath, dirnames, filenames in os.walk(dst, followlinks=False):
    dp = Path(dirpath)
    for dname in dirnames:
        dpath = dp / dname
        if not dpath.is_symlink() and dpath.is_dir():
            os.chmod(dpath, 0o755)
    for fname in filenames:
        fpath = dp / fname
        if not fpath.is_symlink() and fpath.is_file():
            os.chmod(fpath, 0o644)
            copied_files += 1
print(json.dumps({"copied_files": copied_files}))
""".strip()

_CONTAINER_CLEAR_POSTER_SCRIPT = """
import shutil, sys
from pathlib import Path

dst = Path(sys.argv[1])
dst.parent.mkdir(parents=True, exist_ok=True)
if dst.is_symlink():
    dst.unlink()
elif dst.exists():
    shutil.rmtree(dst)
""".strip()

_CONTAINER_CHMOD_POSTER_SCRIPT = """
import json, os, sys
from pathlib import Path

dst = Path(sys.argv[1])
if not dst.is_dir() or dst.is_symlink():
    print(json.dumps({"copied_files": 0}))
    sys.exit(0)
os.chmod(dst, 0o755)
copied_files = 0
for dirpath, dirnames, filenames in os.walk(dst, followlinks=False):
    dp = Path(dirpath)
    for dname in dirnames:
        dpath = dp / dname
        if not dpath.is_symlink() and dpath.is_dir():
            os.chmod(dpath, 0o755)
    for fname in filenames:
        fpath = dp / fname
        if not fpath.is_symlink() and fpath.is_file():
            os.chmod(fpath, 0o644)
            copied_files += 1
print(json.dumps({"copied_files": copied_files}))
""".strip()

_LSD_STORE_SCAN_SCRIPT = """
import base64, hashlib, json, os, shutil, sys
from pathlib import Path

root = Path(sys.argv[1])
max_copy = int(sys.argv[2])
direct_dir_raw = sys.argv[3] if len(sys.argv) > 3 else ""
direct_uid = int(sys.argv[4]) if len(sys.argv) > 4 else 1000
direct_gid = int(sys.argv[5]) if len(sys.argv) > 5 else 1000
direct_dir = Path(direct_dir_raw) if direct_dir_raw else None
use_direct = direct_dir is not None and direct_dir.is_dir() and not direct_dir.is_symlink()

if not root.is_dir():
    print(json.dumps({"exists": False, "store_dir": str(root), "files": []}))
    sys.exit(0)

files = []
for full in sorted(root.glob("*com.apple.LaunchServices-*.csstore*")):
    if full.is_symlink() or not full.is_file():
        continue
    h = hashlib.sha256()
    size = 0
    chunks = []
    collect = True
    with full.open("rb") as fh:
        while True:
            block = fh.read(65536)
            if not block:
                break
            h.update(block)
            size += len(block)
            if not use_direct and collect:
                if size <= max_copy:
                    chunks.append(block)
                else:
                    collect = False
                    chunks.clear()
    item = {"name": full.name, "size": size, "sha256": h.hexdigest()}
    if use_direct and size <= max_copy:
        dst = direct_dir / full.name
        shutil.copy2(full, dst)
        os.chmod(dst, 0o644)
        os.chown(dst, direct_uid, direct_gid)
        item["direct_copied"] = True
    elif collect and size <= max_copy:
        item["content_b64"] = base64.b64encode(b"".join(chunks)).decode("ascii")
    files.append(item)

print(json.dumps({"exists": True, "store_dir": str(root), "files": files}))
""".strip()

_POSTER_STORE_SCAN_SCRIPT = """
import base64, hashlib, json, os, shutil, sys
from pathlib import Path

root = Path(sys.argv[1])
max_total_bytes = int(sys.argv[2])
direct_dir_raw = sys.argv[3] if len(sys.argv) > 3 else ""
direct_uid = int(sys.argv[4]) if len(sys.argv) > 4 else 1000
direct_gid = int(sys.argv[5]) if len(sys.argv) > 5 else 1000
direct_dir = Path(direct_dir_raw) if direct_dir_raw else None
use_direct = direct_dir is not None and direct_dir.is_dir() and not direct_dir.is_symlink()

if not root.is_dir():
    print(json.dumps({"exists": False, "store_dir": str(root), "files": []}))
    sys.exit(0)

files = []
collected_total = 0
for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
    dirnames.sort()
    dp = Path(dirpath)
    for fname in sorted(filenames):
        full = dp / fname
        if full.is_symlink() or not full.is_file():
            continue
        rel = full.relative_to(root).as_posix()
        h = hashlib.sha256()
        size = 0
        chunks = []
        collect = not use_direct and (collected_total < max_total_bytes)
        with full.open("rb") as fh:
            while True:
                block = fh.read(65536)
                if not block:
                    break
                h.update(block)
                size += len(block)
                if collect:
                    if collected_total + size <= max_total_bytes:
                        chunks.append(block)
                    else:
                        collect = False
                        chunks.clear()
        item = {"rel_path": rel, "size": size, "sha256": h.hexdigest()}
        if use_direct and collected_total + size <= max_total_bytes:
            dst = direct_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            for anc in [direct_dir, *dst.parent.parents]:
                if anc == direct_dir.parent:
                    break
                try:
                    os.chmod(anc, 0o755)
                    os.chown(anc, direct_uid, direct_gid)
                except OSError:
                    pass
                if anc == direct_dir:
                    break
            # Set intermediate dirs under direct_dir
            cur = direct_dir
            for part in Path(rel).parent.parts:
                cur = cur / part
                os.chmod(cur, 0o755)
                os.chown(cur, direct_uid, direct_gid)
            shutil.copy2(full, dst)
            os.chmod(dst, 0o644)
            os.chown(dst, direct_uid, direct_gid)
            collected_total += size
            item["direct_copied"] = True
        elif collect and collected_total + size <= max_total_bytes:
            collected_total += size
            item["content_b64"] = base64.b64encode(b"".join(chunks)).decode("ascii")
        files.append(item)

print(json.dumps({"exists": True, "store_dir": str(root), "files": files}))
""".strip()

_CONTAINER_PREPARE_REUSED_TREE_SCRIPT = """
import json, os, shutil, sys
from pathlib import Path

payload = json.loads(sys.argv[1])
tree = Path(payload["root"])
keep = set(payload["keep_names"])
uid = int(payload.get("uid", 1000))
gid = int(payload.get("gid", 1000))

if not tree.is_dir() or tree.is_symlink():
    raise RuntimeError(f"Missing or invalid tree directory: {tree}")

removed_top = []
for entry in sorted(tree.iterdir()):
    if entry.name in keep:
        continue
    if entry.is_dir() and not entry.is_symlink():
        shutil.rmtree(entry)
    else:
        entry.unlink()
    removed_top.append(entry.name)

recreated_logs = []
for log_name in ("logs", "ui-logs"):
    log_dir = tree / log_name
    log_dir.mkdir(parents=True, exist_ok=True)
    os.chown(log_dir, uid, gid)
    recreated_logs.append(str(log_dir))

prefix = tree / "prefix"
removed_transient = []
if prefix.is_dir() and not prefix.is_symlink():
    candidates = [
        *sorted(prefix.glob(".init.pid*")),
        prefix / ".darlingserver.sock",
        prefix / "var/run/mDNSResponder",
        prefix / "private/var/run/mDNSResponder",
        prefix / "private/var/log/dserver.log",
        *sorted(prefix.glob("private/var/tmp/org.xsim.device.*.launchd_sim/*")),
        *sorted(prefix.glob("private/tmp/launchd-*")),
    ]
    for path in candidates:
        try:
            exists = path.exists() or path.is_symlink()
        except OSError:
            exists = False
        if not exists:
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
        removed_transient.append(str(path))

resolv_src = Path("/etc/resolv.conf")
etc_dir = prefix / "private/etc"
resolv_synced = False
if prefix.is_dir() and not prefix.is_symlink() and etc_dir.is_dir() and resolv_src.is_file():
    try:
        src_bytes = resolv_src.read_bytes()
        resolv_dst = etc_dir / "resolv.conf"
        if resolv_dst.is_symlink():
            resolv_dst.unlink()
        if not resolv_dst.is_file() or resolv_dst.read_bytes() != src_bytes:
            resolv_dst.write_bytes(src_bytes)
            resolv_dst.chmod(0o644)
        os.chown(resolv_dst, uid, gid)
        resolv_synced = True
    except OSError:
        resolv_synced = False

print(
    json.dumps(
        {
            "removed_top": removed_top,
            "recreated_logs": recreated_logs,
            "removed_transient": removed_transient,
            "resolv_synced": resolv_synced,
        }
    )
)
""".strip()

_CLEAR_LSD_TARGET_SCRIPT = """
import sys
from pathlib import Path

target = Path(sys.argv[1]).resolve()
if target.is_dir() and not target.is_symlink():
    for p in sorted(target.glob("*com.apple.LaunchServices-*.csstore*")):
        if not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(target):
            p.unlink()
""".strip()


def reseed_lsd_in_tree(tree: Path, *, container: str) -> list[str]:
    """Delete copied LaunchServices .csstore* files inside tree via root without touching DATA."""
    proc = subprocess.run(
        [
            "docker",
            "exec",
            "--user",
            "root",
            container,
            "python3",
            "-B",
            "-c",
            _RESEED_LSD_SCRIPT,
            str(tree),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    if not proc.stdout.strip():
        return []
    payload = json.loads(proc.stdout)
    return list(payload.get("removed", []))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _append_colon_path(existing_raw: str, guest_item: str) -> str:
    items = [item for item in existing_raw.split(":") if item]
    if guest_item not in items:
        items.append(guest_item)
    return ":".join(items)


def _replace_colon_basename(
    existing_raw: str,
    basename: str,
    replacement: str,
    *,
    prepend: bool = True,
) -> str:
    """Replace any segment matching basename with replacement while preserving order."""
    items = [item for item in existing_raw.split(":") if item]
    replaced = False
    out: list[str] = []
    suffix = f"/{basename}"
    for item in items:
        is_match = item == basename or item.endswith(suffix)
        candidate = replacement if is_match else item
        if is_match:
            replaced = True
        if candidate not in out:
            out.append(candidate)
    if not replaced:
        if prepend:
            out = [replacement, *[item for item in out if item != replacement]]
        else:
            out.append(replacement)
    return ":".join(out)


def _remove_colon_basename(existing_raw: str, basename: str) -> str:
    """Remove any segment matching basename from a colon-separated path string."""
    suffix = f"/{basename}"
    out: list[str] = []
    for item in existing_raw.split(":"):
        if not item:
            continue
        if item == basename or item.endswith(suffix):
            continue
        if item not in out:
            out.append(item)
    return ":".join(out)


def _target_includes_prog(target_prog: str, prog: str) -> bool:
    if not target_prog:
        return True
    tokens = [tok.strip() for tok in target_prog.split(",") if tok.strip()]
    return prog in tokens


def _patch_job_plist_for_metal(
    plist_path: Path,
    guest_dylib: str,
    target_prog: str,
    *,
    disable_ca_software_renderer: bool = False,
) -> tuple[str, dict[str, str]]:
    """Inject XsimMetalHostSim.dylib and Metal targeting env vars into a launchd job plist."""
    data = plistlib.loads(plist_path.read_bytes())
    env = data.setdefault("EnvironmentVariables", {})
    env["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
        env.get("DYLD_INSERT_LIBRARIES", ""),
        Path(guest_dylib).name,
        guest_dylib,
        prepend=False,
    )
    env["XSIM_METAL_HOST_BRIDGE"] = "1"
    if disable_ca_software_renderer:
        env["XSIM_CA_SOFTWARE_RENDERER"] = "0"
    if target_prog:
        env["XSIM_METAL_HOST_TARGET_PROG"] = target_prog
    else:
        env.pop("XSIM_METAL_HOST_TARGET_PROG", None)
    plist_path.write_bytes(plistlib.dumps(data, sort_keys=False))
    return sha256_file(plist_path), env


def _resolve_host_runtime_root(
    manifest_runtime: Path,
    runtime_root_override: Path | None = None,
) -> Path:
    if runtime_root_override is not None:
        return Path(runtime_root_override)
    if manifest_runtime.exists():
        return manifest_runtime
    raw = str(manifest_runtime)
    if raw.startswith("/ios-mount-root/"):
        mapped = CACHE_BASE / "runtime26-mount" / raw.removeprefix("/ios-mount-root/")
        if mapped.exists():
            return mapped
    if HOST_RUNTIME_ROOT.exists():
        return HOST_RUNTIME_ROOT
    return manifest_runtime


def _hash_manifest_entry(
    config_dir: Path,
    name: str,
    *,
    host_runtime: Path | None = None,
    previous_digest: str | None = None,
) -> str | None:
    path = config_dir / name
    if path.exists():
        return sha256_file(path)
    if path.is_symlink() and name.startswith("jobs/") and name.endswith(".plist"):
        if host_runtime is not None and host_runtime.exists():
            candidate = resolve_runtime_job_plist(host_runtime, path.stem)
            if candidate.is_file():
                return sha256_file(candidate)
        if previous_digest:
            return previous_digest
    return None


def _refresh_manifest_hashes(
    config_dir: Path,
    *,
    runtime_root_override: Path | None = None,
) -> str:
    manifest_path = config_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text())
    runtime_raw = manifest.get("runtime_root")
    host_runtime = (
        _resolve_host_runtime_root(Path(runtime_raw), runtime_root_override=runtime_root_override)
        if runtime_raw
        else None
    )
    refreshed: dict[str, str] = {}
    for name, prev in manifest["generated_files"].items():
        digest = _hash_manifest_entry(
            config_dir,
            name,
            host_runtime=host_runtime,
            previous_digest=prev if isinstance(prev, str) else None,
        )
        if digest is not None:
            refreshed[name] = digest
    manifest["generated_files"] = refreshed
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return sha256_file(manifest_path)


def collect_step6_original_jobs(
    *,
    stage_widgets: bool = False,
    stage_wallpaper: bool = False,
    stage_dasd: bool = False,
    extra_original_jobs: str | list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Build the ordered, deduplicated list of optional Step 6 original RuntimeRoot jobs."""
    selected: list[str] = []

    def add_label(raw: str) -> None:
        label = raw.strip()
        if not label:
            return
        if not label.startswith("com.apple.") or "/" in label:
            raise ValueError(f"expected original Apple job label: {label}")
        if label not in selected:
            selected.append(label)

    if stage_widgets:
        for lbl in WIDGET_JOBS:
            add_label(lbl)
    if stage_wallpaper:
        for lbl in WALLPAPER_JOBS:
            add_label(lbl)
    if stage_dasd:
        for lbl in DASD_JOBS:
            add_label(lbl)
    if extra_original_jobs:
        raw_items = (
            extra_original_jobs.split(",")
            if isinstance(extra_original_jobs, str)
            else extra_original_jobs
        )
        for item in raw_items:
            add_label(item)
    return selected


def stage_original_jobs_in_tree(
    tree: Path,
    labels: list[str] | tuple[str, ...],
    *,
    runtime_root_override: Path | None = None,
) -> dict:
    """Stage untouched relative symlinks across LaunchDaemons/LaunchAngels and update manifest."""
    if not labels:
        return {"staged_labels": [], "jobs": []}
    tree = Path(tree)
    config_dir = tree / "configuration"
    manifest_path = config_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text())
    if "runtime_root" not in manifest:
        raise ValueError(f"Manifest {manifest_path} lacks runtime_root")

    manifest_runtime = Path(manifest["runtime_root"])
    host_runtime = _resolve_host_runtime_root(
        manifest_runtime, runtime_root_override=runtime_root_override
    )
    jobs_dir = config_dir / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)

    deduped = collect_step6_original_jobs(extra_original_jobs=list(labels))
    staged_records: list[dict] = []
    source_files = list(manifest.get("source_files", []))

    for label in deduped:
        host_source = resolve_runtime_job_plist(host_runtime, label)
        if not host_source.is_file():
            raise FileNotFoundError(f"Missing original runtime job plist for {label}: {host_source}")
        original = host_source.read_bytes()
        parsed = plistlib.loads(original)
        if parsed.get("Label") != label:
            raise ValueError(f"Unexpected Label {parsed.get('Label')!r} in {host_source}, expected {label!r}")
        rel_from_runtime = host_source.relative_to(host_runtime)
        symlink_abs = manifest_runtime / rel_from_runtime
        link_rel = os.path.relpath(symlink_abs, jobs_dir)
        job_link = jobs_dir / f"{label}.plist"
        job_link.unlink(missing_ok=True)
        job_link.symlink_to(link_rel)

        digest = hashlib.sha256(original).hexdigest()
        gen_rel = f"jobs/{label}.plist"
        manifest.setdefault("generated_files", {})[gen_rel] = digest
        source_entry = {
            "runtime_path": rel_from_runtime.as_posix(),
            "sha256": digest,
            "label": label,
            "changed_fields": [],
            "symlink": link_rel,
        }
        replaced = False
        for idx, existing in enumerate(source_files):
            if existing.get("label") == label:
                source_files[idx] = source_entry
                replaced = True
                break
        if not replaced:
            source_files.append(source_entry)
        staged_records.append(source_entry)

    manifest["source_files"] = source_files
    manifest["step6_staged_labels"] = list(deduped)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    manifest_sha = _refresh_manifest_hashes(
        config_dir, runtime_root_override=runtime_root_override
    )
    return {
        "staged_labels": deduped,
        "manifest_sha256": manifest_sha,
        "jobs": staged_records,
    }


def stage_configd_host_adapter_in_tree(
    tree: Path,
    snapshot_dir: Path,
    *,
    runtime_root_override: Path | None = None,
) -> dict:
    """Stage the minimal org.xsim.configd-host Mach responder job and update manifest."""
    tree = Path(tree)
    snapshot_dir = Path(snapshot_dir).resolve()
    snap_info = verify_networking_l2_snapshot(snapshot_dir)

    config_dir = tree / "configuration"
    manifest_path = config_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text())

    jobs_dir = config_dir / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = tree / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    resolved_tree = tree.resolve()
    plist_obj = {
        "Label": CONFIGD_HOST_ADAPTER_LABEL,
        "ProgramArguments": [
            "/Volumes/SystemRoot" + str(snapshot_dir / "xsim_configd_host"),
        ],
        "RootedSimulatorPath": True,
        "MachServices": {
            "com.apple.SystemConfiguration.configd": True,
        },
        "LimitLoadToSessionType": "System",
        "StandardOutPath": "/Volumes/SystemRoot"
        + str(resolved_tree / "logs" / f"{CONFIGD_HOST_ADAPTER_LABEL}.stdout.log"),
        "StandardErrorPath": "/Volumes/SystemRoot"
        + str(resolved_tree / "logs" / f"{CONFIGD_HOST_ADAPTER_LABEL}.stderr.log"),
    }
    plist_bytes = plistlib.dumps(plist_obj, sort_keys=False)
    job_path = jobs_dir / f"{CONFIGD_HOST_ADAPTER_LABEL}.plist"
    if job_path.is_symlink():
        job_path.unlink()
    job_path.write_bytes(plist_bytes)
    job_path.chmod(0o644)

    gen_rel = f"jobs/{CONFIGD_HOST_ADAPTER_LABEL}.plist"
    digest = hashlib.sha256(plist_bytes).hexdigest()
    manifest.setdefault("generated_files", {})[gen_rel] = digest
    adapter_labels = list(manifest.get("xsim_adapter_labels") or [])
    if CONFIGD_HOST_ADAPTER_LABEL not in adapter_labels:
        adapter_labels.append(CONFIGD_HOST_ADAPTER_LABEL)
    manifest["xsim_adapter_labels"] = adapter_labels
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    manifest_sha = _refresh_manifest_hashes(
        config_dir, runtime_root_override=runtime_root_override
    )
    return {
        "label": CONFIGD_HOST_ADAPTER_LABEL,
        "plist_path": str(job_path),
        "plist_sha256": digest,
        "manifest_sha256": manifest_sha,
        "snapshot_dir": snap_info["snapshot_dir"],
        "snapshot_sha256": snap_info["snapshot_sha256"],
        "xsim_configd_host_sha256": snap_info["artifacts"]["xsim_configd_host"],
    }


def unstage_configd_host_adapter_in_tree(config_dir: Path, manifest: dict) -> bool:
    """Remove org.xsim.configd-host.plist and its manifest tracking from config_dir."""
    changed = False
    job_path = Path(config_dir) / "jobs" / f"{CONFIGD_HOST_ADAPTER_LABEL}.plist"
    if job_path.is_symlink() or job_path.exists():
        job_path.unlink()
        changed = True
    gen_files = manifest.get("generated_files")
    if (
        isinstance(gen_files, dict)
        and gen_files.pop(f"jobs/{CONFIGD_HOST_ADAPTER_LABEL}.plist", None) is not None
    ):
        changed = True
    adapters = manifest.get("xsim_adapter_labels")
    if isinstance(adapters, list) and CONFIGD_HOST_ADAPTER_LABEL in adapters:
        remaining = [lbl for lbl in adapters if lbl != CONFIGD_HOST_ADAPTER_LABEL]
        if remaining:
            manifest["xsim_adapter_labels"] = remaining
        else:
            manifest.pop("xsim_adapter_labels", None)
        changed = True
    return changed


def seed_icons_cache_dir(
    tree: Path,
    seed_dir: Path,
    *,
    container: str | None = None,
) -> dict:
    """Seed warm com.apple.IconsCache files into device (and ui-device if present)."""
    tree = Path(tree)
    seed_dir = Path(seed_dir)
    if not seed_dir.is_dir():
        raise FileNotFoundError(f"Missing seed icons cache directory: {seed_dir}")

    rel_files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(seed_dir, followlinks=False):
        dirnames.sort()
        filenames.sort()
        for fname in filenames:
            src = Path(dirpath) / fname
            if src.is_symlink() or not src.is_file():
                continue
            rel_files.append(src.relative_to(seed_dir).as_posix())
    rel_set = set(rel_files)
    uuid_stores = {
        rel.split("/", 1)[0]
        for rel in rel_files
        if rel.count("/") == 1
        and rel.endswith("/store.index")
        and _ICONS_CACHE_UUID_RE.fullmatch(rel.split("/", 1)[0])
    }
    has_uuid_subdir_store = any(
        f"{store_uuid}/store-source-registry.map" in rel_set
        for store_uuid in uuid_stores
    )
    seed_dir_name = seed_dir.resolve().name if seed_dir.name in ("", ".") else seed_dir.name
    is_direct_uuid_dir = bool(_ICONS_CACHE_UUID_RE.fullmatch(seed_dir_name))
    has_direct_store = "store.index" in rel_set and "store-source-registry.map" in rel_set
    has_isdata = any(rel.endswith(".isdata") for rel in rel_files)

    if has_uuid_subdir_store:
        file_pairs = [(rel, rel) for rel in rel_files]
    elif is_direct_uuid_dir and has_direct_store:
        file_pairs = [(rel, f"{seed_dir_name}/{rel}") for rel in rel_files]
    elif not is_direct_uuid_dir and has_direct_store:
        file_pairs = [(rel, rel) for rel in rel_files]
    else:
        raise ValueError(
            f"Seed icons cache {seed_dir} must contain store.index and store-source-registry.map "
            f"(uuid_subdirs={has_uuid_subdir_store}, direct_uuid={is_direct_uuid_dir}, "
            f"direct_store={has_direct_store}, has_isdata={has_isdata})"
        )
    if not has_isdata:
        raise ValueError(
            f"Seed icons cache {seed_dir} must contain .isdata files, store.index, and store-source-registry.map "
            f"(uuid_subdirs={has_uuid_subdir_store}, direct_uuid={is_direct_uuid_dir}, "
            f"direct_store={has_direct_store}, has_isdata={has_isdata})"
        )

    targets = [tree / "device" / _ICONS_CACHE_SUFFIX]
    if (tree / "ui-device").is_dir():
        targets.append(tree / "ui-device" / _ICONS_CACHE_SUFFIX)

    copied_total = 0
    for dst_root in targets:
        try:
            dst_root.mkdir(parents=True, exist_ok=True)
            for src_rel, dst_rel in file_pairs:
                src = seed_dir / src_rel
                dst = dst_root / dst_rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                dst.chmod(0o644)
                copied_total += 1
        except PermissionError:
            if not container:
                raise
            subprocess.run(
                ["docker", "exec", "--user", "root", container, "mkdir", "-p", str(dst_root)],
                check=True,
            )
            for src_rel, dst_rel in file_pairs:
                src = seed_dir / src_rel
                dst = dst_root / dst_rel
                if "/" in dst_rel:
                    subprocess.run(
                        ["docker", "exec", "--user", "root", container, "mkdir", "-p", str(dst.parent)],
                        check=True,
                    )
                subprocess.run(
                    ["docker", "cp", str(src), f"{container}:{dst}"],
                    check=True,
                )
                subprocess.run(
                    ["docker", "exec", "--user", "root", container, "chmod", "0644", str(dst)],
                    check=True,
                )
                copied_total += 1

    return {
        "seed_dir": str(seed_dir),
        "targets": [str(t) for t in targets],
        "files": [dst_rel for _, dst_rel in file_pairs],
        "copied_files_total": copied_total,
    }


def seed_lsd_store_dir(
    tree: Path,
    seed_dir: Path,
    *,
    container: str | None = None,
) -> dict:
    """Seed warm LaunchServices .csstore* files into device (and ui-device if present)."""
    tree = Path(tree)
    seed_dir = Path(seed_dir)
    if not seed_dir.is_dir():
        raise FileNotFoundError(f"Missing seed lsd store directory: {seed_dir}")

    src_files = [
        p
        for p in sorted(seed_dir.glob("*com.apple.LaunchServices-*.csstore*"))
        if not p.is_symlink() and p.is_file()
    ]
    has_nonempty_csstore = any(
        p.name.endswith(".csstore") and p.stat().st_size > 0 for p in src_files
    )
    if not has_nonempty_csstore:
        raise ValueError(
            f"Seed lsd store {seed_dir} must contain at least one non-empty .csstore file"
        )

    targets = [tree / "device" / _LSD_STORE_SUFFIX]
    if (tree / "ui-device").is_dir():
        targets.append(tree / "ui-device" / _LSD_STORE_SUFFIX)

    copied_total = 0
    for dst_root in targets:
        try:
            dst_root.mkdir(parents=True, exist_ok=True)
            for old in sorted(dst_root.glob("*com.apple.LaunchServices-*.csstore*")):
                if not old.is_symlink() and old.is_file():
                    old.unlink()
            for src in src_files:
                dst = dst_root / src.name
                shutil.copy2(src, dst)
                dst.chmod(0o644)
                copied_total += 1
        except PermissionError:
            if not container:
                raise
            subprocess.run(
                ["docker", "exec", "--user", "root", container, "mkdir", "-p", str(dst_root)],
                check=True,
            )
            subprocess.run(
                [
                    "docker",
                    "exec",
                    "--user",
                    "root",
                    container,
                    "python3",
                    "-B",
                    "-c",
                    _CLEAR_LSD_TARGET_SCRIPT,
                    str(dst_root),
                ],
                check=True,
            )
            for src in src_files:
                dst = dst_root / src.name
                subprocess.run(
                    ["docker", "cp", str(src), f"{container}:{dst}"],
                    check=True,
                )
                subprocess.run(
                    ["docker", "exec", "--user", "root", container, "chmod", "0644", str(dst)],
                    check=True,
                )
                copied_total += 1

    return {
        "seed_dir": str(seed_dir),
        "targets": [str(t) for t in targets],
        "files": [f.name for f in src_files],
        "copied_files_total": copied_total,
    }


def _validate_seed_poster_store_dir(seed_dir: Path) -> Path:
    seed_dir = Path(seed_dir)
    if not seed_dir.is_dir():
        raise FileNotFoundError(f"Missing seed poster store directory: {seed_dir}")
    has_db = (seed_dir / "PBFPosterExtensionDataStoreSQLiteDatabase.sqlite3").is_file()
    has_ext = (seed_dir / "Extensions").is_dir()
    if not has_db and not has_ext:
        raise ValueError(
            f"Seed poster store {seed_dir} must contain "
            "PBFPosterExtensionDataStoreSQLiteDatabase.sqlite3 or Extensions/"
        )
    return seed_dir


def _chmod_poster_tree_and_count(root: Path) -> int:
    os.chmod(root, 0o755)
    copied_files = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dp = Path(dirpath)
        for dname in dirnames:
            dpath = dp / dname
            if not dpath.is_symlink() and dpath.is_dir():
                os.chmod(dpath, 0o755)
        for fname in filenames:
            fpath = dp / fname
            if not fpath.is_symlink() and fpath.is_file():
                os.chmod(fpath, 0o644)
                copied_files += 1
    return copied_files


def _count_regular_files(root: Path) -> int:
    count = 0
    try:
        for dirpath, _dirnames, filenames in os.walk(root, followlinks=False):
            dp = Path(dirpath)
            for fname in filenames:
                fpath = dp / fname
                if not fpath.is_symlink() and fpath.is_file():
                    count += 1
    except PermissionError:
        return 0
    return count


def _is_permission_copytree_error(exc: Exception) -> bool:
    if isinstance(exc, PermissionError):
        return True
    if isinstance(exc, shutil.Error) and exc.args:
        return any("Permission denied" in str(item) or "Errno 13" in str(item) for item in exc.args[0])
    return False


def _seed_poster_store_via_container(container: str, seed_dir: Path, dst_root: Path) -> int:
    container_seed = _map_dir_to_container_path(seed_dir)
    if container_seed:
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-B",
                "-c",
                _CONTAINER_SEED_POSTER_SCRIPT,
                container_seed,
                str(dst_root),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        if proc.stdout and proc.stdout.strip():
            return int(json.loads(proc.stdout).get("copied_files", 0))
        return _count_regular_files(seed_dir)

    subprocess.run(
        [
            "docker",
            "exec",
            "--user",
            "root",
            container,
            "python3",
            "-B",
            "-c",
            _CONTAINER_CLEAR_POSTER_SCRIPT,
            str(dst_root),
        ],
        check=True,
    )
    subprocess.run(
        ["docker", "cp", str(seed_dir), f"{container}:{dst_root}"],
        check=True,
    )
    proc = subprocess.run(
        [
            "docker",
            "exec",
            "--user",
            "root",
            container,
            "python3",
            "-B",
            "-c",
            _CONTAINER_CHMOD_POSTER_SCRIPT,
            str(dst_root),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    if proc.stdout and proc.stdout.strip():
        return int(json.loads(proc.stdout).get("copied_files", 0))
    return _count_regular_files(seed_dir)


def seed_poster_store_dir(
    tree: Path,
    seed_dir: Path,
    *,
    container: str | None = None,
) -> dict:
    """Seed warm PRBPosterExtensionDataStore/61 directory into device (and ui-device if present)."""
    tree = Path(tree)
    seed_dir = _validate_seed_poster_store_dir(seed_dir)

    targets = [tree / "device" / _POSTER_STORE_SUFFIX]
    if (tree / "ui-device").is_dir():
        targets.append(tree / "ui-device" / _POSTER_STORE_SUFFIX)

    copied_total = 0
    for dst_root in targets:
        try:
            dst_root.parent.mkdir(parents=True, exist_ok=True)
            if dst_root.is_symlink():
                dst_root.unlink()
            elif dst_root.exists():
                shutil.rmtree(dst_root)
            shutil.copytree(seed_dir, dst_root, symlinks=True)
            copied_total += _chmod_poster_tree_and_count(dst_root)
        except (PermissionError, shutil.Error) as exc:
            if not _is_permission_copytree_error(exc) or not container:
                raise
            copied_total += _seed_poster_store_via_container(container, seed_dir, dst_root)

    return {
        "seed_dir": str(seed_dir),
        "targets": [str(t) for t in targets],
        "copied_files_total": copied_total,
    }


def _validate_seed_sample_content_dir(seed_dir: Path) -> Path:
    seed_dir = Path(seed_dir).resolve()
    photos_db = seed_dir / "Media" / "PhotoData" / "Photos.sqlite"
    if not seed_dir.is_dir() or not photos_db.is_file():
        raise FileNotFoundError(
            f"Missing SampleContent Media/PhotoData/Photos.sqlite in: {seed_dir}"
        )
    return seed_dir


def _copy_seed_tree_with_fallback(
    src: Path,
    dst: Path,
    *,
    container: str | None = None,
) -> int:
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_symlink():
            dst.unlink()
        elif dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, symlinks=True)
        return _chmod_poster_tree_and_count(dst)
    except OSError as exc:
        if container and _is_permission_copytree_error(exc):
            return _seed_poster_store_via_container(container, src, dst)
        raise


def _remove_file_if_exists_with_fallback(
    path: Path,
    *,
    container: str | None = None,
) -> bool:
    """Remove an existing file or symlink, falling back to container root on EACCES."""
    try:
        if not path.exists() and not path.is_symlink():
            return False
        path.unlink()
        return True
    except PermissionError:
        if not container:
            raise
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-c",
                "import os, sys; p = sys.argv[1]; existed = os.path.lexists(p); existed and os.unlink(p); print('1' if existed else '0')",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout.strip() == "1"


def _write_binary_plist_with_fallback(
    path: Path,
    payload: dict,
    *,
    container: str | None = None,
) -> None:
    """Write a binary property list at path with mode 0o644, falling back to container root on EACCES."""
    data = plistlib.dumps(payload, fmt=plistlib.FMT_BINARY)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            path.unlink()
        path.write_bytes(data)
        path.chmod(0o644)
        return
    except PermissionError:
        if not container:
            raise
        b64 = base64.b64encode(data).decode("ascii")
        subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-c",
                (
                    "import base64, os, pathlib, sys; "
                    "p = pathlib.Path(sys.argv[1]); "
                    "p.parent.mkdir(parents=True, exist_ok=True); "
                    "p.is_symlink() and p.unlink(); "
                    "p.write_bytes(base64.b64decode(sys.argv[2])); "
                    "os.chown(p, 1000, 1000); "
                    "os.chmod(p, 0o644)"
                ),
                str(path),
                b64,
            ],
            capture_output=True,
            text=True,
            check=True,
        )


def seed_sample_content_dir(
    tree: Path,
    seed_dir: Path,
    *,
    container: str | None = None,
) -> dict:
    """Seed SampleContent Media and Library/AddressBook into device/data and write upgrade migration plist."""
    tree = Path(tree)
    seed_dir = _validate_seed_sample_content_dir(seed_dir)
    data_roots = [tree / "device" / "data"]
    ui_data_root = tree / "ui-device" / "data"
    if ui_data_root.is_dir():
        data_roots.append(ui_data_root)

    copied_total = 0
    targets: list[str] = []
    written_migration_plists: list[str] = []
    for data_root in data_roots:
        for rel in (Path("Media"), Path("Library") / "AddressBook"):
            src = seed_dir / rel
            if not src.is_dir():
                continue
            dst = data_root / rel
            copied_total += _copy_seed_tree_with_fallback(src, dst, container=container)
            targets.append(str(dst))
        mig_plist = data_root / "Library" / "Preferences" / "com.apple.migration.plist"
        _write_binary_plist_with_fallback(
            mig_plist,
            {"LastSystemVersion": "20A1"},
            container=container,
        )
        written_migration_plists.append(str(mig_plist))

    return {
        "seed_dir": str(seed_dir),
        "targets": targets,
        "copied_files_total": copied_total,
        "migration_plists_written": written_migration_plists,
    }


_CONTAINER_ENSURE_NETWORKING_DIRS_SCRIPT = """
import json, os, stat, sys
from pathlib import Path

root = Path(sys.argv[1])
uid = int(sys.argv[2])
gid = int(sys.argv[3])
created = []

targets = [
    (root / "prefix/var", (("run", True),)),
    (root / "prefix/private/var", (("run", True),)),
]
for data_name in ("device/data", "ui-device/data"):
    base = root / data_name
    if base.is_dir() and not base.is_symlink():
        targets.append((base, (
            ("private/var/protected/trustd/private", False),
            ("Library/Keychains/Analytics", False),
            ("Library/Caches/locationd", False),
            ("private/var/root/Library/Caches/locationd", False),
            ("private/var/db/locationd", False),
            ("Library/Caches/GeoServices/Navd", False),
        )))

for base, rel_specs in targets:
    if not base.is_dir() or base.is_symlink():
        continue
    for rel, leaf_only_777 in rel_specs:
        cur = base
        parts = Path(rel).parts
        for idx, part in enumerate(parts):
            cur = cur / part
            existed = cur.is_dir()
            cur.mkdir(exist_ok=True)
            if not existed:
                os.chown(cur, uid, gid)
                created.append(str(cur))
            if leaf_only_777:
                os.chmod(cur, 0o777)
            elif part in ("trustd", "private", "Keychains", "Analytics", "locationd", "Navd") and idx >= (len(parts) - 2):
                os.chmod(cur, 0o777)
            else:
                mode = stat.S_IMODE(cur.stat().st_mode)
                if (mode & 0o755) != 0o755:
                    os.chmod(cur, mode | 0o755)
print(json.dumps({"created": created}))
""".strip()


def ensure_networking_writable_dirs(
    tree: Path,
    *,
    container: str,
    uid: int = 1000,
    gid: int = 1000,
) -> list[str]:
    """Ensure prefix/private/var/run, trustd/private, and Library/Keychains/Analytics exist and are writable."""
    import stat

    tree = Path(tree)
    created: list[str] = []
    targets: list[tuple[Path, tuple[tuple[str, bool], ...]]] = [
        (tree / "prefix/var", (("run", True),)),
        (tree / "prefix/private/var", (("run", True),)),
    ]
    for data_name in ("device/data", "ui-device/data"):
        base = tree / data_name
        targets.append(
            (
                base,
                (
                    ("private/var/protected/trustd/private", False),
                    ("Library/Keychains/Analytics", False),
                    ("Library/Caches/locationd", False),
                    ("private/var/root/Library/Caches/locationd", False),
                    ("private/var/db/locationd", False),
                    ("Library/Caches/GeoServices/Navd", False),
                ),
            )
        )
    try:
        for base, rel_specs in targets:
            if not base.is_dir() or base.is_symlink():
                continue
            for rel, leaf_only_777 in rel_specs:
                cur = base
                parts = Path(rel).parts
                for idx, part in enumerate(parts):
                    cur = cur / part
                    if not cur.exists():
                        cur.mkdir()
                        created.append(str(cur))
                    if leaf_only_777 or (
                        part in ("trustd", "private", "Keychains", "Analytics", "locationd", "Navd")
                        and idx >= (len(parts) - 2)
                    ):
                        os.chmod(cur, 0o777)
                    else:
                        mode = stat.S_IMODE(cur.stat().st_mode)
                        if (mode & 0o755) != 0o755:
                            os.chmod(cur, mode | 0o755)
    except PermissionError:
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-B",
                "-c",
                _CONTAINER_ENSURE_NETWORKING_DIRS_SCRIPT,
                str(tree),
                str(uid),
                str(gid),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        if proc.stdout and proc.stdout.strip():
            created = list(json.loads(proc.stdout).get("created", []))
    return created


_CONTAINER_ENSURE_MDNS_SYMLINKS_SCRIPT = """
import json, os, sys
from pathlib import Path

tree = Path(sys.argv[1])
target_str = sys.argv[2]
prefix = tree / "prefix"
ensured = []

if prefix.is_dir() and not prefix.is_symlink():
    for rel in ("var/run/mDNSResponder", "private/var/run/mDNSResponder"):
        link_path = prefix / rel
        link_path.parent.mkdir(parents=True, exist_ok=True)
        if link_path.is_symlink() or link_path.exists():
            link_path.unlink()
        os.symlink(target_str, link_path)
        try:
            os.lchown(link_path, 1000, 1000)
        except OSError:
            pass
        ensured.append(str(link_path))

print(json.dumps({"ensured": ensured}))
""".strip()


def ensure_mdns_socket_symlinks(
    tree: Path,
    mdns_sock_path: Path,
    *,
    container: str,
) -> list[str]:
    """Point prefix/var/run/mDNSResponder and prefix/private/var/run/mDNSResponder at /Volumes/SystemRoot<mdns_sock_path>."""
    tree = Path(tree)
    prefix = tree / "prefix"
    target_str = "/Volumes/SystemRoot" + str(Path(mdns_sock_path).resolve())
    ensured: list[str] = []

    if not prefix.is_dir() or prefix.is_symlink():
        return ensured

    try:
        for rel in ("var/run/mDNSResponder", "private/var/run/mDNSResponder"):
            link_path = prefix / rel
            link_path.parent.mkdir(parents=True, exist_ok=True)
            if link_path.is_symlink() or link_path.exists():
                link_path.unlink()
            os.symlink(target_str, link_path)
            ensured.append(str(link_path))
    except PermissionError:
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-B",
                "-c",
                _CONTAINER_ENSURE_MDNS_SYMLINKS_SCRIPT,
                str(tree),
                target_str,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        if proc.stdout and proc.stdout.strip():
            ensured = list(json.loads(proc.stdout).get("ensured", []))
    return ensured


def _mdns_live_link_command(mdns_sock_path: Path) -> list[str]:
    """Build the in-guest command that links /var/run/mDNSResponder after Darling startup."""
    target = "/Volumes/SystemRoot" + str(Path(mdns_sock_path).resolve())
    return [
        "/bin/sh",
        "-c",
        (
            "mkdir -p /var/run /private/var/run "
            "&& rm -f /var/run/mDNSResponder /private/var/run/mDNSResponder "
            '&& ln -sf "$1" /var/run/mDNSResponder '
            '&& ln -sf "$1" /private/var/run/mDNSResponder'
        ),
        "_",
        target,
    ]


def ensure_icons_cache_ownership(
    tree: Path,
    *,
    container: str,
) -> dict:
    """Ensure _iconservices (240:240) account exists and warm IconsCache dirs are 240:1000 without ACLs."""
    tree = Path(tree)
    prefix = tree / "prefix"
    passwd_path = prefix / "private/etc/passwd"
    accounts_updated: list[str] = []
    accounts_via_container = False

    try:
        has_passwd = passwd_path.is_file()
    except PermissionError:
        has_passwd = True

    if has_passwd:
        try:
            accounts_updated = ensure_system_accounts(prefix)
        except PermissionError:
            accounts_via_container = True
            proc = subprocess.run(
                [
                    "docker",
                    "exec",
                    "--user",
                    "root",
                    container,
                    "python3",
                    "-B",
                    "-c",
                    _ENSURE_ICONS_ACCOUNTS_SCRIPT,
                    str(prefix),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            if proc.stdout and proc.stdout.strip():
                accounts_updated = list(json.loads(proc.stdout).get("updated", []))

    forbidden = {tree, tree / "device", tree / "ui-device"}
    targets: list[Path] = []
    for dev in ("device", "ui-device"):
        cache_dir = tree / dev / _ICONS_CACHE_SUFFIX
        if cache_dir in forbidden:
            continue
        try:
            present = cache_dir.is_dir() and not cache_dir.is_symlink()
        except PermissionError:
            present = True
        if present:
            targets.append(cache_dir)

    details: list[dict] = []
    for cache_dir in targets:
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-B",
                "-c",
                _ICONS_CACHE_OWNERSHIP_SCRIPT,
                "240",
                "1000",
                str(cache_dir),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        if proc.stdout and proc.stdout.strip():
            details.append(json.loads(proc.stdout))
        else:
            details.append({"cache_dir": str(cache_dir)})

    net_dirs_created = ensure_networking_writable_dirs(tree, container=container)

    return {
        "accounts_updated": accounts_updated,
        "accounts_via_container": accounts_via_container,
        "cache_dirs": [str(t) for t in targets],
        "details": details,
        "networking_dirs_created": net_dirs_created,
    }


def suppress_iokitd_override(
    tree: Path,
    *,
    container: str | None = None,
) -> dict:
    """Disable Darling's crash-looping host org.darlinghq.iokitd daemon via launchd overrides.plist."""
    tree = Path(tree)
    overrides_path = tree / "prefix/private/var/db/launchd.db/com.apple.launchd/overrides.plist"
    existing: dict = {}
    if overrides_path.is_file():
        loaded = plistlib.loads(overrides_path.read_bytes())
        if isinstance(loaded, dict):
            existing = dict(loaded)
    existing["org.darlinghq.iokitd"] = {"Disabled": True}
    payload = plistlib.dumps(existing, sort_keys=False)
    try:
        overrides_path.parent.mkdir(parents=True, exist_ok=True)
        overrides_path.write_bytes(payload)
        overrides_path.chmod(0o644)
    except PermissionError:
        if not container:
            raise
        subprocess.run(
            ["docker", "exec", "--user", "root", container, "mkdir", "-p", str(overrides_path.parent)],
            check=True,
        )
        with tempfile.NamedTemporaryFile("wb", delete=False) as tmp:
            tmp.write(payload)
            tmp_path = Path(tmp.name)
        try:
            subprocess.run(
                ["docker", "cp", str(tmp_path), f"{container}:{overrides_path}"],
                check=True,
            )
            subprocess.run(
                ["docker", "exec", "--user", "root", container, "chmod", "0644", str(overrides_path)],
                check=True,
            )
        finally:
            tmp_path.unlink(missing_ok=True)
    return {
        "overrides_path": str(overrides_path),
        "disabled_labels": ["org.darlinghq.iokitd"],
    }


def chown_post_prepare_paths(
    tree: Path,
    *,
    container: str,
    seed_icons_targets: list[str] | tuple[str, ...] = (),
    seed_lsd_targets: list[str] | tuple[str, ...] = (),
    seed_poster_targets: list[str] | tuple[str, ...] = (),
) -> list[str]:
    """Chown only post-prepare modified subpaths, skipping untouched device/ui-device roots."""
    tree = Path(tree)
    forbidden = {tree, tree / "device", tree / "ui-device"}
    candidates: list[Path] = [
        tree / "configuration",
        tree / "ui-configuration",
        tree / "diag-logs",
        tree / "prefix/private/var/db/launchd.db",
    ]
    for raw_target in seed_icons_targets:
        target = Path(raw_target)
        chosen = target
        for dev in ("device", "ui-device"):
            suffix_root = tree / dev / _ICONS_CACHE_SUFFIX
            sg_container = (
                tree
                / dev
                / "data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache"
            )
            if target == suffix_root or target.is_relative_to(sg_container):
                try:
                    sg_exists = sg_container.exists()
                except PermissionError:
                    sg_exists = True
                if sg_exists:
                    chosen = sg_container
                break
        if chosen not in forbidden and chosen not in candidates:
            candidates.append(chosen)

    for raw_target in (*seed_lsd_targets, *seed_poster_targets):
        target = Path(raw_target)
        if target not in forbidden and target not in candidates:
            candidates.append(target)

    existing: list[str] = []
    for path in candidates:
        if path in forbidden:
            continue
        try:
            present = path.exists() or path.is_symlink()
        except PermissionError:
            present = True
        if present:
            existing.append(str(path))
    if existing:
        subprocess.run(
            ["docker", "exec", "--user", "root", container, "chown", "-Rh", "1000:1000", *existing],
            check=True,
        )
    return existing


def _normalize_diag_progs(raw: str | None) -> str:
    if not raw:
        return ""
    tokens = [tok.strip() for tok in raw.split(",") if tok.strip()]
    return ",".join(tokens)


def _apply_diag_stderr_env(
    env: dict[str, str],
    guest_diag_dylib: str,
    guest_diag_dir: str,
    diag_progs: str,
) -> None:
    env["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
        env.get("DYLD_INSERT_LIBRARIES", ""),
        Path(guest_diag_dylib).name,
        guest_diag_dylib,
        prepend=False,
    )
    env["XSIM_DIAG_STDERR_DIR"] = guest_diag_dir
    env["XSIM_DIAG_STDERR_PROGS"] = diag_progs


def _strip_diag_stderr_from_env(
    env: dict[str, str],
    diag_basename: str,
    *,
    drop_empty_dyld: bool = True,
) -> bool:
    changed = False
    for key in ("XSIM_DIAG_STDERR_DIR", "XSIM_DIAG_STDERR_PROGS"):
        if key in env:
            env.pop(key, None)
            changed = True
    if "DYLD_INSERT_LIBRARIES" in env:
        old_val = str(env["DYLD_INSERT_LIBRARIES"])
        new_val = _remove_colon_basename(old_val, diag_basename)
        if new_val != old_val:
            if new_val or not drop_empty_dyld:
                env["DYLD_INSERT_LIBRARIES"] = new_val
            else:
                env.pop("DYLD_INSERT_LIBRARIES", None)
            changed = True
    return changed


def _strip_diag_stderr_from_config_dir(
    config_dir: Path,
    diag_basename: str = "XsimDiagStderrSim.dylib",
) -> str | None:
    """Remove previously injected diag stderr dylib/env from Bootstrap.Child, environment.json, and non-symlink jobs."""
    bp_path = config_dir / "launchd_bootstrap.plist"
    if not bp_path.is_file():
        return None
    changed = False

    bp_data = plistlib.loads(bp_path.read_bytes())
    child_env = bp_data["Bootstrap"]["Child"]
    if _strip_diag_stderr_from_env(child_env, diag_basename, drop_empty_dyld=False):
        bp_path.write_bytes(plistlib.dumps(bp_data, sort_keys=False))
        changed = True

    env_json_path = config_dir / "environment.json"
    if env_json_path.is_file():
        env_data = json.loads(env_json_path.read_text())
        if isinstance(env_data, dict) and _strip_diag_stderr_from_env(env_data, diag_basename):
            env_json_path.write_text(json.dumps(env_data, indent=2) + "\n")
            changed = True

    jobs_dir = config_dir / "jobs"
    if jobs_dir.is_dir():
        for job_plist in sorted(jobs_dir.glob("*.plist")):
            if job_plist.is_symlink() or not job_plist.is_file():
                continue
            if job_plist.stem == CONFIGD_HOST_ADAPTER_LABEL:
                continue
            job_data = plistlib.loads(job_plist.read_bytes())
            job_env = job_data.get("EnvironmentVariables")
            if isinstance(job_env, dict) and _strip_diag_stderr_from_env(job_env, diag_basename):
                job_plist.write_bytes(plistlib.dumps(job_data, sort_keys=False))
                changed = True

    if changed and (config_dir / "manifest.json").is_file():
        return _refresh_manifest_hashes(config_dir)
    return None


def _validate_dyld_shared_cache_dir(cache_dir: Path) -> Path:
    cache_dir = Path(cache_dir)
    if not cache_dir.is_dir():
        raise FileNotFoundError(f"Missing dyld shared cache directory: {cache_dir}")
    has_sim_cache = (cache_dir / "dyld_sim_shared_cache_x86_64").is_file()
    has_host_cache = (cache_dir / "dyld_shared_cache_x86_64").is_file()
    if not has_sim_cache and not has_host_cache:
        raise ValueError(
            f"dyld shared cache directory {cache_dir} must contain "
            "dyld_sim_shared_cache_x86_64 or dyld_shared_cache_x86_64"
        )
    return cache_dir


def _reconcile_dyld_shared_cache_in_config_dir(
    config_dir: Path,
    guest_dyld_cache_dir: str | None,
    *,
    refresh_manifest: bool = True,
    runtime_root_override: Path | None = None,
    trim_self_inserts: bool = False,
) -> str | None:
    """Inject or strip DYLD_SHARED_CACHE_DIR in Bootstrap.{Child,Self} and environment.json."""
    bp_path = config_dir / "launchd_bootstrap.plist"
    if not bp_path.is_file():
        return None
    changed = False

    bp_data = plistlib.loads(bp_path.read_bytes())
    bootstrap = bp_data.get("Bootstrap", {})
    bp_changed = False
    if isinstance(bootstrap, dict):
        for role in ("Child", "Self"):
            role_env = bootstrap.get(role)
            if not isinstance(role_env, dict):
                continue
            if guest_dyld_cache_dir is not None:
                if role_env.get("DYLD_SHARED_CACHE_DIR") != guest_dyld_cache_dir:
                    role_env["DYLD_SHARED_CACHE_DIR"] = guest_dyld_cache_dir
                    bp_changed = True
                if (
                    role == "Self"
                    and trim_self_inserts
                    and "DYLD_INSERT_LIBRARIES" in role_env
                ):
                    role_env.pop("DYLD_INSERT_LIBRARIES", None)
                    bp_changed = True
            elif "DYLD_SHARED_CACHE_DIR" in role_env:
                role_env.pop("DYLD_SHARED_CACHE_DIR", None)
                bp_changed = True
    if bp_changed:
        bp_path.write_bytes(plistlib.dumps(bp_data, sort_keys=False))
        changed = True

    env_json_path = config_dir / "environment.json"
    if env_json_path.is_file():
        env_data = json.loads(env_json_path.read_text())
        if isinstance(env_data, dict):
            env_changed = False
            if guest_dyld_cache_dir is not None:
                if env_data.get("DYLD_SHARED_CACHE_DIR") != guest_dyld_cache_dir:
                    env_data["DYLD_SHARED_CACHE_DIR"] = guest_dyld_cache_dir
                    env_changed = True
            elif "DYLD_SHARED_CACHE_DIR" in env_data:
                env_data.pop("DYLD_SHARED_CACHE_DIR", None)
                env_changed = True
            if env_changed:
                env_json_path.write_text(json.dumps(env_data, indent=2) + "\n")
                changed = True

    if changed and refresh_manifest and (config_dir / "manifest.json").is_file():
        return _refresh_manifest_hashes(config_dir, runtime_root_override=runtime_root_override)
    return None


def _set_activity_env(
    env_map: dict,
    *,
    quiet_os_log: bool,
    os_activity_debug: bool,
    set_activity_log: bool = True,
) -> bool:
    """Apply quiet_os_log / os_activity_debug env overrides; never touch OS_ACTIVITY_DT_MODE."""
    changed = False
    if quiet_os_log:
        if "ACTIVITY_LOG_STDERR" in env_map:
            env_map.pop("ACTIVITY_LOG_STDERR", None)
            changed = True
        if env_map.get("OS_ACTIVITY_MODE") != "off":
            env_map["OS_ACTIVITY_MODE"] = "off"
            changed = True
        return changed
    if (set_activity_log or os_activity_debug) and env_map.get("ACTIVITY_LOG_STDERR") != "1":
        env_map["ACTIVITY_LOG_STDERR"] = "1"
        changed = True
    if os_activity_debug:
        if env_map.get("OS_ACTIVITY_MODE") != "debug":
            env_map["OS_ACTIVITY_MODE"] = "debug"
            changed = True
    elif "OS_ACTIVITY_MODE" in env_map:
        env_map.pop("OS_ACTIVITY_MODE", None)
        changed = True
    return changed


def _apply_activity_env_to_config_dir(
    config_dir: Path,
    manifest: dict | None,
    *,
    quiet_os_log: bool,
    os_activity_debug: bool,
    set_activity_log: bool = True,
) -> int:
    """Reconcile ACTIVITY_LOG_STDERR and OS_ACTIVITY_MODE across one launchd config dir."""
    bp_path = config_dir / "launchd_bootstrap.plist"
    if bp_path.is_file():
        bp_data = plistlib.loads(bp_path.read_bytes())
        bp_changed = False
        for domain in ("Self", "Child"):
            dom_map = bp_data.get("Bootstrap", {}).get(domain)
            if isinstance(dom_map, dict) and _set_activity_env(
                dom_map,
                quiet_os_log=quiet_os_log,
                os_activity_debug=os_activity_debug,
                set_activity_log=set_activity_log,
            ):
                bp_changed = True
        if bp_changed:
            bp_path.write_bytes(plistlib.dumps(bp_data, sort_keys=False))

    parent_plist = config_dir / "parent-job.plist"
    if parent_plist.is_file() and not parent_plist.is_symlink():
        pdata = plistlib.loads(parent_plist.read_bytes())
        penv = pdata.setdefault("EnvironmentVariables", {})
        if _set_activity_env(
            penv,
            quiet_os_log=quiet_os_log,
            os_activity_debug=os_activity_debug,
            set_activity_log=set_activity_log,
        ):
            parent_plist.write_bytes(plistlib.dumps(pdata, sort_keys=False))

    env_json_path = config_dir / "environment.json"
    if env_json_path.is_file():
        env_data = json.loads(env_json_path.read_text())
        if isinstance(env_data, dict):
            env_changed = False
            if quiet_os_log:
                if "ACTIVITY_LOG_STDERR" in env_data:
                    env_data.pop("ACTIVITY_LOG_STDERR", None)
                    env_changed = True
                if env_data.get("OS_ACTIVITY_MODE") != "off":
                    env_data["OS_ACTIVITY_MODE"] = "off"
                    env_changed = True
            elif os_activity_debug:
                if env_data.get("ACTIVITY_LOG_STDERR") != "1":
                    env_data["ACTIVITY_LOG_STDERR"] = "1"
                    env_changed = True
                if env_data.get("OS_ACTIVITY_MODE") != "debug":
                    env_data["OS_ACTIVITY_MODE"] = "debug"
                    env_changed = True
            elif "OS_ACTIVITY_MODE" in env_data:
                env_data.pop("OS_ACTIVITY_MODE", None)
                env_changed = True
            if env_changed:
                env_json_path.write_text(json.dumps(env_data, indent=2) + "\n")

    updated_jobs = 0
    jobs_dir = config_dir / "jobs"
    if jobs_dir.is_dir():
        for job_plist in sorted(jobs_dir.glob("*.plist")):
            if job_plist.is_symlink() or not job_plist.is_file():
                continue
            if job_plist.stem == CONFIGD_HOST_ADAPTER_LABEL:
                continue
            jdata = plistlib.loads(job_plist.read_bytes())
            jenv = jdata.setdefault("EnvironmentVariables", {})
            if _set_activity_env(
                jenv,
                quiet_os_log=quiet_os_log,
                os_activity_debug=os_activity_debug,
                set_activity_log=set_activity_log,
            ):
                job_plist.write_bytes(plistlib.dumps(jdata, sort_keys=False))
                updated_jobs += 1

    if isinstance(manifest, dict):
        exc_log = manifest.get("exception_logging")
        if isinstance(exc_log, dict):
            if quiet_os_log:
                exc_log.pop("os_log_environment", None)
            elif set_activity_log or os_activity_debug:
                os_log_env = {"ACTIVITY_LOG_STDERR": "1"}
                if os_activity_debug:
                    os_log_env["OS_ACTIVITY_MODE"] = "debug"
                exc_log["os_log_environment"] = os_log_env
    return updated_jobs


def _reconcile_reused_config_dir(
    config_dir: Path,
    *,
    quiet_os_log: bool,
    os_activity_debug: bool = False,
    step6_labels: list[str] | tuple[str, ...] | None = None,
    enable_networking_l2: bool = False,
    runtime_root_override: Path | None = None,
    dyld_shared_cache_dir: Path | None = None,
    trim_self_inserts: bool = False,
) -> dict:
    """Reconcile ACTIVITY_LOG_STDERR, OS_ACTIVITY_MODE and optional Step 6 symlinks in a reused launchd config dir."""
    manifest_path = config_dir / "manifest.json"
    bp_path = config_dir / "launchd_bootstrap.plist"
    if not manifest_path.is_file() or not bp_path.is_file():
        raise FileNotFoundError(f"Missing reused configuration files in {config_dir}")

    manifest = json.loads(manifest_path.read_text())
    removed_optional_jobs: list[str] = []
    if step6_labels is not None:
        base_labels = set((manifest.get("receiving_selection") or {}).get("labels") or ())
        optional_pool = (
            set(WIDGET_JOBS)
            | set(WALLPAPER_JOBS)
            | set(DASD_JOBS)
            | set(NETWORKING_L2_ORIGINAL_JOBS)
            | set(manifest.get("step6_staged_labels") or ())
        ) - base_labels
        wanted = set(step6_labels)
        jobs_dir = config_dir / "jobs"
        gen_files = manifest.setdefault("generated_files", {})
        src_files = list(manifest.get("source_files", []))
        for lbl in sorted(optional_pool - wanted):
            job_link = jobs_dir / f"{lbl}.plist"
            if job_link.is_symlink() or job_link.exists():
                job_link.unlink()
                removed_optional_jobs.append(lbl)
            gen_files.pop(f"jobs/{lbl}.plist", None)
            src_files = [entry for entry in src_files if entry.get("label") != lbl]
        manifest["source_files"] = src_files
        manifest["step6_staged_labels"] = list(step6_labels)
    if not enable_networking_l2:
        if unstage_configd_host_adapter_in_tree(config_dir, manifest):
            removed_optional_jobs.append(CONFIGD_HOST_ADAPTER_LABEL)

    updated_jobs = _apply_activity_env_to_config_dir(
        config_dir,
        manifest,
        quiet_os_log=quiet_os_log,
        os_activity_debug=os_activity_debug,
        set_activity_log=True,
    )

    guest_dyld_cache_dir = (
        "/Volumes/SystemRoot" + str(_validate_dyld_shared_cache_dir(dyld_shared_cache_dir).resolve())
        if dyld_shared_cache_dir is not None
        else None
    )
    _reconcile_dyld_shared_cache_in_config_dir(
        config_dir,
        guest_dyld_cache_dir,
        refresh_manifest=False,
        trim_self_inserts=trim_self_inserts,
    )

    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    manifest_sha = _refresh_manifest_hashes(
        config_dir, runtime_root_override=runtime_root_override
    )
    return {
        "config_dir": str(config_dir),
        "quiet_os_log": bool(quiet_os_log),
        "os_activity_debug": bool(os_activity_debug and not quiet_os_log),
        "removed_optional_jobs": removed_optional_jobs,
        "updated_job_plists": updated_jobs,
        "manifest_sha256": manifest_sha,
    }


_EXECUTABLE_PROVIDER_NAMES = frozenset({"darlingserver", "dyld", "mldr", "host-launchd"})

_CONTAINER_RECONCILE_PROVIDERS_SCRIPT = """
import hashlib, json, os, shutil, sys
from pathlib import Path

def sha256_path(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()

plan = json.loads(sys.argv[1])
updated = []
for item in plan:
    dst = Path(item["installed_path"])
    src = Path(item["snapshot"])
    want = item["sha256"]
    cur = sha256_path(dst) if dst.is_file() else None
    if cur != want:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() or dst.is_symlink():
            try:
                dst.chmod(0o644)
            except OSError:
                pass
        shutil.copyfile(src, dst)
        os.chmod(dst, int(item["mode"]))
        actual = sha256_path(dst)
        if actual != want:
            raise RuntimeError(f"Reconciled provider hash mismatch for {dst}: {actual} != {want}")
        updated.append(item["name"])

print(json.dumps({"checked": len(plan), "updated": updated}))
""".strip()


def reconcile_reused_tree_providers(
    tree: Path,
    build: Path,
    *,
    container: str = DEFAULT_CONTAINER,
) -> dict:
    """Ensure container and overlay provider paths match a reused tree's installed-report.json."""
    tree = Path(tree)
    build = Path(build)
    report_path = tree / "installed-report.json"
    if not report_path.is_file():
        return {"skipped": True, "reason": "missing_installed_report", "updated": []}

    report = json.loads(report_path.read_text())
    report_files = report.get("files") if isinstance(report, dict) else None
    if not isinstance(report_files, dict) or not report_files:
        return {"skipped": True, "reason": "missing_installed_report", "updated": []}

    snap_path = build / "provider/snapshot.json"
    snap = json.loads(snap_path.read_text())
    snap_files = snap.get("files") if isinstance(snap, dict) else None
    if not isinstance(snap_files, dict):
        raise ValueError(f"Invalid provider snapshot schema: {snap_path}")

    provider_root = (build / "provider").resolve()
    plan: list[dict] = []
    for name, row in sorted(report_files.items()):
        if name.endswith(".json"):
            continue
        if not isinstance(row, dict):
            raise ValueError(f"Invalid installed-report entry for {name!r} in {report_path}")
        installed_path = row.get("installed_path")
        snapshot_raw = row.get("snapshot")
        expected_sha = row.get("sha256")
        if not installed_path or not snapshot_raw or not expected_sha:
            raise ValueError(f"Incomplete installed-report entry for {name!r} in {report_path}")
        snapshot_file = Path(snapshot_raw).resolve()
        if not snapshot_file.is_relative_to(provider_root):
            raise ValueError(
                f"Provider snapshot path {snapshot_file} escapes frozen provider dir {provider_root}"
            )
        if not snapshot_file.is_file():
            raise FileNotFoundError(f"Missing frozen provider file {snapshot_file} for {name!r}")
        if snap_files.get(name) != expected_sha:
            raise ValueError(
                f"Provider SHA mismatch vs snapshot.json for {name!r}: "
                f"report={expected_sha!r}, snapshot={snap_files.get(name)!r}"
            )
        actual_snap_sha = sha256_file(snapshot_file)
        if actual_snap_sha != expected_sha:
            raise ValueError(
                f"Frozen provider file {snapshot_file} modified: {actual_snap_sha} != {expected_sha}"
            )
        plan.append(
            {
                "name": name,
                "snapshot": str(snapshot_file),
                "installed_path": str(installed_path),
                "sha256": expected_sha,
                "mode": 0o555 if name in _EXECUTABLE_PROVIDER_NAMES else 0o444,
            }
        )

    if not plan:
        return {"skipped": False, "checked": 0, "updated": []}

    proc = subprocess.run(
        [
            "docker",
            "exec",
            "--user",
            "root",
            container,
            "python3",
            "-B",
            "-c",
            _CONTAINER_RECONCILE_PROVIDERS_SCRIPT,
            json.dumps(plan),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    res = json.loads(proc.stdout) if proc.stdout.strip() else {"checked": len(plan), "updated": []}
    return {"skipped": False, **res}


def prepare_reused_boot_tree(
    tree: Path,
    build: Path,
    *,
    container: str = DEFAULT_CONTAINER,
    quiet_os_log: bool = False,
    os_activity_debug: bool = False,
    step6_labels: list[str] | tuple[str, ...] = (),
    enable_networking_l2: bool = False,
    runtime_root_override: Path | None = None,
    dyld_shared_cache_dir: Path | None = None,
    trim_self_inserts: bool = False,
) -> dict:
    """Validate and clean an existing boot tree in-place for warm-prefix reuse."""
    tree = Path(tree)
    build = Path(build)
    if not tree.is_dir():
        raise FileNotFoundError(f"Cannot reuse missing tree {tree}")
    snap_path = build / "provider/snapshot.json"
    if not snap_path.is_file():
        raise FileNotFoundError(f"Missing provider snapshot: {snap_path}")
    recv_path = tree / "receiving.json"
    if not recv_path.is_file():
        raise FileNotFoundError(f"Cannot reuse tree {tree}: missing {recv_path}")

    recv = json.loads(recv_path.read_text())
    expected_sha = sha256_file(snap_path)
    actual_sha = recv.get("provider_sha256")
    if actual_sha != expected_sha:
        raise ValueError(
            f"Cannot reuse tree {tree}: provider_sha256 mismatch "
            f"(tree={actual_sha!r}, build={expected_sha!r})"
        )

    providers_reconciled = reconcile_reused_tree_providers(tree, build, container=container)

    payload = {
        "root": str(tree),
        "keep_names": list(_REUSE_TREE_KEEP_NAMES),
        "uid": 1000,
        "gid": 1000,
    }
    proc = subprocess.run(
        [
            "docker",
            "exec",
            "--user",
            "root",
            container,
            "python3",
            "-B",
            "-c",
            _CONTAINER_PREPARE_REUSED_TREE_SCRIPT,
            json.dumps(payload),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    cleanup = json.loads(proc.stdout) if proc.stdout.strip() else {}
    config_reconcile = _reconcile_reused_config_dir(
        tree / "configuration",
        quiet_os_log=quiet_os_log,
        os_activity_debug=os_activity_debug,
        step6_labels=step6_labels,
        enable_networking_l2=enable_networking_l2,
        runtime_root_override=runtime_root_override,
        dyld_shared_cache_dir=dyld_shared_cache_dir,
        trim_self_inserts=trim_self_inserts,
    )
    ui_config = tree / "ui-configuration"
    ui_config_reconcile = (
        _reconcile_reused_config_dir(
            ui_config,
            quiet_os_log=quiet_os_log,
            os_activity_debug=os_activity_debug,
            step6_labels=None,
            runtime_root_override=runtime_root_override,
            dyld_shared_cache_dir=dyld_shared_cache_dir,
            trim_self_inserts=trim_self_inserts,
        )
        if ui_config.is_dir()
        else None
    )
    chowned = chown_post_prepare_paths(tree, container=container)
    iokitd_info = suppress_iokitd_override(tree, container=container)
    icons_own_info = ensure_icons_cache_ownership(tree, container=container)
    return {
        "tree": str(tree),
        "provider_sha256": expected_sha,
        "providers_reconciled": providers_reconciled,
        "cleanup": cleanup,
        "config_reconcile": config_reconcile,
        "ui_config_reconcile": ui_config_reconcile,
        "chowned_paths": chowned,
        "iokitd_suppressed": iokitd_info,
        "icons_cache_ownership": icons_own_info,
    }


def _inject_diag_stderr_into_config_dir(
    config_dir: Path,
    guest_diag_dylib: str,
    guest_diag_dir: str,
    diag_progs: str,
) -> str | None:
    """Inject XsimDiagStderrSim.dylib and diag env vars into Bootstrap.Child and non-symlink jobs."""
    bp_path = config_dir / "launchd_bootstrap.plist"
    if not bp_path.is_file():
        return None
    bp_data = plistlib.loads(bp_path.read_bytes())
    child_env = bp_data["Bootstrap"]["Child"]
    _apply_diag_stderr_env(child_env, guest_diag_dylib, guest_diag_dir, diag_progs)
    bp_path.write_bytes(plistlib.dumps(bp_data, sort_keys=False))

    env_json_path = config_dir / "environment.json"
    if env_json_path.is_file():
        env_data = json.loads(env_json_path.read_text())
        if isinstance(env_data, dict):
            _apply_diag_stderr_env(env_data, guest_diag_dylib, guest_diag_dir, diag_progs)
            env_json_path.write_text(json.dumps(env_data, indent=2) + "\n")

    jobs_dir = config_dir / "jobs"
    if jobs_dir.is_dir():
        for job_plist in sorted(jobs_dir.glob("*.plist")):
            if job_plist.is_symlink() or not job_plist.is_file():
                continue
            if job_plist.stem == CONFIGD_HOST_ADAPTER_LABEL:
                continue
            job_data = plistlib.loads(job_plist.read_bytes())
            job_env = job_data.setdefault("EnvironmentVariables", {})
            _apply_diag_stderr_env(job_env, guest_diag_dylib, guest_diag_dir, diag_progs)
            job_plist.write_bytes(plistlib.dumps(job_data, sort_keys=False))

    if (config_dir / "manifest.json").is_file():
        return _refresh_manifest_hashes(config_dir)
    return None


def _replace_dylib_in_config_dir(
    config_dir: Path,
    basename: str,
    guest_replacement: str,
) -> str | None:
    """Replace basename in DYLD_INSERT_LIBRARIES across bootstrap, env, and regular jobs."""
    bp_path = config_dir / "launchd_bootstrap.plist"
    if not bp_path.is_file():
        return None
    bp_data = plistlib.loads(bp_path.read_bytes())
    bootstrap = bp_data["Bootstrap"]
    child_env = bootstrap["Child"]
    child_env["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
        child_env.get("DYLD_INSERT_LIBRARIES", ""), basename, guest_replacement
    )
    self_env = bootstrap.get("Self")
    if isinstance(self_env, dict) and "DYLD_INSERT_LIBRARIES" in self_env:
        self_env["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
            self_env.get("DYLD_INSERT_LIBRARIES", ""), basename, guest_replacement
        )
    bp_path.write_bytes(plistlib.dumps(bp_data, sort_keys=False))

    env_json_path = config_dir / "environment.json"
    if env_json_path.is_file():
        env_data = json.loads(env_json_path.read_text())
        if isinstance(env_data, dict):
            env_data["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
                env_data.get("DYLD_INSERT_LIBRARIES", ""), basename, guest_replacement
            )
            env_json_path.write_text(json.dumps(env_data, indent=2) + "\n")

    jobs_dir = config_dir / "jobs"
    if jobs_dir.is_dir():
        for job_plist in sorted(jobs_dir.glob("*.plist")):
            if job_plist.is_symlink() or not job_plist.is_file():
                continue
            job_data = plistlib.loads(job_plist.read_bytes())
            job_env = job_data.get("EnvironmentVariables")
            if isinstance(job_env, dict) and "DYLD_INSERT_LIBRARIES" in job_env:
                job_env["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
                    job_env["DYLD_INSERT_LIBRARIES"], basename, guest_replacement
                )
                job_plist.write_bytes(plistlib.dumps(job_data, sort_keys=False))

    if (config_dir / "manifest.json").is_file():
        return _refresh_manifest_hashes(config_dir)
    return None


def patch_boot_config_for_metal(
    root: Path,
    metal_dylib_path: Path,
    target_prog: str = "iconservicesagent",
    enable_backboardd_metal: bool = False,
    *,
    diag_stderr_dylib: Path | None = None,
    diag_stderr_progs: str = "",
    xpc_shmem_dylib: Path | None = None,
    runtime_host_init_dylib: Path | None = None,
    iosurface_host_dylib: Path | None = None,
    dyld_shared_cache_dir: Path | None = None,
    os_activity_debug: bool = False,
    quiet_os_log: bool = False,
    trim_self_inserts: bool = False,
) -> dict:
    """Inject XsimMetalHostSim.dylib (and optional XsimDiagStderrSim.dylib) into boot launchd configs."""
    root = Path(root)
    guest_dyld_cache_dir = (
        "/Volumes/SystemRoot" + str(_validate_dyld_shared_cache_dir(dyld_shared_cache_dir).resolve())
        if dyld_shared_cache_dir is not None
        else None
    )
    config = root / "configuration"
    bp_path = config / "launchd_bootstrap.plist"
    manifest_path = config / "manifest.json"
    icon_plist = config / "jobs/com.apple.iconservices.iconservicesagent.plist"

    if not bp_path.is_file():
        raise FileNotFoundError(f"Missing {bp_path}")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {manifest_path}")
    if not icon_plist.is_symlink():
        raise ValueError(f"Expected unmodified symlink at {icon_plist}")

    guest_dylib = "/Volumes/SystemRoot" + str(Path(metal_dylib_path))
    metal_basename = Path(guest_dylib).name
    plist_data = plistlib.loads(bp_path.read_bytes())
    child_env = plist_data["Bootstrap"]["Child"]
    child_env["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
        child_env.get("DYLD_INSERT_LIBRARIES", ""),
        metal_basename,
        guest_dylib,
        prepend=False,
    )
    child_env["XSIM_METAL_HOST_BRIDGE"] = "1"
    if enable_backboardd_metal:
        # launchd_sim boots from configuration/launchd_bootstrap.plist and treats its
        # Bootstrap.Child keys as reserved even for imported ui-configuration jobs.
        child_env.pop("XSIM_CA_SOFTWARE_RENDERER", None)
    if target_prog:
        child_env["XSIM_METAL_HOST_TARGET_PROG"] = target_prog
    else:
        child_env.pop("XSIM_METAL_HOST_TARGET_PROG", None)

    bp_path.write_bytes(plistlib.dumps(plist_data, sort_keys=False))
    manifest_sha = _refresh_manifest_hashes(config)

    result = {
        "launchd_bootstrap_sha256": sha256_file(bp_path),
        "manifest_sha256": manifest_sha,
        "dyld_insert_libraries": child_env["DYLD_INSERT_LIBRARIES"],
        "target_prog": child_env.get("XSIM_METAL_HOST_TARGET_PROG", ""),
        "enable_backboardd_metal": bool(enable_backboardd_metal),
    }

    if enable_backboardd_metal:
        ui_config = root / "ui-configuration"
        ui_bp_path = ui_config / "launchd_bootstrap.plist"
        bb_plist_path = ui_config / "jobs/com.apple.backboardd.plist"
        if not ui_bp_path.is_file():
            raise FileNotFoundError(f"Missing {ui_bp_path}")
        if not bb_plist_path.is_file():
            raise FileNotFoundError(f"Missing {bb_plist_path}")

        ui_bp_data = plistlib.loads(ui_bp_path.read_bytes())
        ui_child_env = ui_bp_data["Bootstrap"]["Child"]
        ui_child_env["DYLD_INSERT_LIBRARIES"] = _replace_colon_basename(
            ui_child_env.get("DYLD_INSERT_LIBRARIES", ""),
            metal_basename,
            guest_dylib,
            prepend=False,
        )
        ui_child_env["XSIM_METAL_HOST_BRIDGE"] = "1"
        # launchd_sim treats keys in Bootstrap.Child as reserved and ignores per-job overrides.
        # Clear XSIM_CA_SOFTWARE_RENDERER here so backboardd's "0" and SpringBoard's "1" apply.
        ui_child_env.pop("XSIM_CA_SOFTWARE_RENDERER", None)
        if target_prog:
            ui_child_env["XSIM_METAL_HOST_TARGET_PROG"] = target_prog
        else:
            ui_child_env.pop("XSIM_METAL_HOST_TARGET_PROG", None)
        ui_bp_path.write_bytes(plistlib.dumps(ui_bp_data, sort_keys=False))

        bb_sha, bb_env = _patch_job_plist_for_metal(
            bb_plist_path,
            guest_dylib,
            target_prog,
            disable_ca_software_renderer=True,
        )
        sb_plist_path = ui_config / "jobs/com.apple.SpringBoard.plist"
        sb_sha: str | None = None
        if sb_plist_path.is_file() and _target_includes_prog(target_prog, "SpringBoard"):
            sb_sha, _ = _patch_job_plist_for_metal(
                sb_plist_path,
                guest_dylib,
                target_prog,
                disable_ca_software_renderer=False,
            )

        ui_manifest_sha = _refresh_manifest_hashes(ui_config)
        result.update(
            {
                "ui_launchd_bootstrap_sha256": sha256_file(ui_bp_path),
                "backboardd_plist_sha256": bb_sha,
                "ui_manifest_sha256": ui_manifest_sha,
                "backboardd_ca_software_renderer": bb_env.get("XSIM_CA_SOFTWARE_RENDERER", ""),
            }
        )
        if sb_sha is not None:
            result["springboard_plist_sha256"] = sb_sha

    diag_progs = _normalize_diag_progs(diag_stderr_progs)
    if diag_progs:
        diag_dylib = (
            Path(diag_stderr_dylib)
            if diag_stderr_dylib is not None
            else Path(metal_dylib_path).with_name("XsimDiagStderrSim.dylib")
        )
        guest_diag_dylib = "/Volumes/SystemRoot" + str(diag_dylib.resolve())
        diag_logs_dir = root / "diag-logs"
        diag_logs_dir.mkdir(parents=True, exist_ok=True)
        diag_logs_dir.chmod(0o777)
        guest_diag_dir = "/Volumes/SystemRoot" + str(diag_logs_dir.resolve())

        cfg_manifest_sha = _inject_diag_stderr_into_config_dir(
            config, guest_diag_dylib, guest_diag_dir, diag_progs
        )
        updated_cfg_bp = plistlib.loads(bp_path.read_bytes())["Bootstrap"]["Child"]
        result.update(
            {
                "launchd_bootstrap_sha256": sha256_file(bp_path),
                "manifest_sha256": cfg_manifest_sha or result["manifest_sha256"],
                "dyld_insert_libraries": updated_cfg_bp["DYLD_INSERT_LIBRARIES"],
                "diag_stderr_progs": diag_progs,
                "diag_stderr_dir": guest_diag_dir,
                "diag_logs_host_dir": str(diag_logs_dir),
                "diag_stderr_dylib": guest_diag_dylib,
            }
        )

        ui_config = root / "ui-configuration"
        ui_bp_path = ui_config / "launchd_bootstrap.plist"
        if ui_bp_path.is_file():
            ui_manifest_sha = _inject_diag_stderr_into_config_dir(
                ui_config, guest_diag_dylib, guest_diag_dir, diag_progs
            )
            result["ui_launchd_bootstrap_sha256"] = sha256_file(ui_bp_path)
            if ui_manifest_sha is not None:
                result["ui_manifest_sha256"] = ui_manifest_sha
            if enable_backboardd_metal:
                bb_plist_path = ui_config / "jobs/com.apple.backboardd.plist"
                if bb_plist_path.is_file():
                    result["backboardd_plist_sha256"] = sha256_file(bb_plist_path)
                sb_plist_path = ui_config / "jobs/com.apple.SpringBoard.plist"
                if "springboard_plist_sha256" in result and sb_plist_path.is_file():
                    result["springboard_plist_sha256"] = sha256_file(sb_plist_path)
    else:
        cfg_manifest_sha = _strip_diag_stderr_from_config_dir(config)
        if cfg_manifest_sha is not None:
            updated_cfg_bp = plistlib.loads(bp_path.read_bytes())["Bootstrap"]["Child"]
            result.update(
                {
                    "launchd_bootstrap_sha256": sha256_file(bp_path),
                    "manifest_sha256": cfg_manifest_sha,
                    "dyld_insert_libraries": updated_cfg_bp.get("DYLD_INSERT_LIBRARIES", ""),
                }
            )
        ui_config = root / "ui-configuration"
        ui_bp_path = ui_config / "launchd_bootstrap.plist"
        if ui_bp_path.is_file():
            ui_manifest_sha = _strip_diag_stderr_from_config_dir(ui_config)
            if ui_manifest_sha is not None:
                result["ui_launchd_bootstrap_sha256"] = sha256_file(ui_bp_path)
                result["ui_manifest_sha256"] = ui_manifest_sha
                if enable_backboardd_metal:
                    bb_plist_path = ui_config / "jobs/com.apple.backboardd.plist"
                    if bb_plist_path.is_file():
                        result["backboardd_plist_sha256"] = sha256_file(bb_plist_path)
                    sb_plist_path = ui_config / "jobs/com.apple.SpringBoard.plist"
                    if "springboard_plist_sha256" in result and sb_plist_path.is_file():
                        result["springboard_plist_sha256"] = sha256_file(sb_plist_path)

    for override_dylib, basename, key_prefix in (
        (xpc_shmem_dylib, "XsimXPCShmemSim.dylib", "xpc_shmem_dylib"),
        (runtime_host_init_dylib, "XsimRuntimeHostInitSim.dylib", "runtime_host_init_dylib"),
        (iosurface_host_dylib, "XsimIOSurfaceHostSim.dylib", "iosurface_host_dylib"),
    ):
        if override_dylib is None:
            continue
        host_path = Path(override_dylib)
        guest_override = "/Volumes/SystemRoot" + str(host_path.resolve())
        cfg_manifest_sha = _replace_dylib_in_config_dir(
            config, basename, guest_override
        )
        updated_cfg_bp = plistlib.loads(bp_path.read_bytes())["Bootstrap"]["Child"]
        result.update(
            {
                "launchd_bootstrap_sha256": sha256_file(bp_path),
                "manifest_sha256": cfg_manifest_sha or result["manifest_sha256"],
                "dyld_insert_libraries": updated_cfg_bp["DYLD_INSERT_LIBRARIES"],
                key_prefix: guest_override,
                f"{key_prefix}_sha256": sha256_file(host_path),
            }
        )
        ui_config = root / "ui-configuration"
        ui_bp_path = ui_config / "launchd_bootstrap.plist"
        if ui_bp_path.is_file():
            ui_manifest_sha = _replace_dylib_in_config_dir(
                ui_config, basename, guest_override
            )
            result["ui_launchd_bootstrap_sha256"] = sha256_file(ui_bp_path)
            if ui_manifest_sha is not None:
                result["ui_manifest_sha256"] = ui_manifest_sha
            if enable_backboardd_metal:
                bb_plist_path = ui_config / "jobs/com.apple.backboardd.plist"
                if bb_plist_path.is_file():
                    result["backboardd_plist_sha256"] = sha256_file(bb_plist_path)
                sb_plist_path = ui_config / "jobs/com.apple.SpringBoard.plist"
                if "springboard_plist_sha256" in result and sb_plist_path.is_file():
                    result["springboard_plist_sha256"] = sha256_file(sb_plist_path)

    cfg_cache_manifest = _reconcile_dyld_shared_cache_in_config_dir(
        config,
        guest_dyld_cache_dir,
        trim_self_inserts=trim_self_inserts,
    )
    if cfg_cache_manifest is not None:
        result["launchd_bootstrap_sha256"] = sha256_file(bp_path)
        result["manifest_sha256"] = cfg_cache_manifest

    ui_config = root / "ui-configuration"
    ui_bp_path = ui_config / "launchd_bootstrap.plist"
    if ui_bp_path.is_file():
        ui_cache_manifest = _reconcile_dyld_shared_cache_in_config_dir(
            ui_config,
            guest_dyld_cache_dir,
            trim_self_inserts=trim_self_inserts,
        )
        if ui_cache_manifest is not None:
            result["ui_launchd_bootstrap_sha256"] = sha256_file(ui_bp_path)
            result["ui_manifest_sha256"] = ui_cache_manifest

    if os_activity_debug or quiet_os_log:
        for cfg_dir, is_ui in ((config, False), (ui_config, True)):
            if not (cfg_dir / "launchd_bootstrap.plist").is_file():
                continue
            m_path = cfg_dir / "manifest.json"
            m_data = json.loads(m_path.read_text()) if m_path.is_file() else None
            _apply_activity_env_to_config_dir(
                cfg_dir,
                m_data,
                quiet_os_log=quiet_os_log,
                os_activity_debug=os_activity_debug,
                set_activity_log=False,
            )
            if isinstance(m_data, dict):
                m_path.write_text(json.dumps(m_data, indent=2) + "\n")
            refreshed = _refresh_manifest_hashes(cfg_dir) if m_path.is_file() else None
            if is_ui:
                result["ui_launchd_bootstrap_sha256"] = sha256_file(ui_bp_path)
                if refreshed is not None:
                    result["ui_manifest_sha256"] = refreshed
                if enable_backboardd_metal:
                    bb_plist_path = cfg_dir / "jobs/com.apple.backboardd.plist"
                    if bb_plist_path.is_file():
                        result["backboardd_plist_sha256"] = sha256_file(bb_plist_path)
                    sb_plist_path = cfg_dir / "jobs/com.apple.SpringBoard.plist"
                    if "springboard_plist_sha256" in result and sb_plist_path.is_file():
                        result["springboard_plist_sha256"] = sha256_file(sb_plist_path)
            else:
                result["launchd_bootstrap_sha256"] = sha256_file(bp_path)
                if refreshed is not None:
                    result["manifest_sha256"] = refreshed

    result["dyld_shared_cache_dir"] = guest_dyld_cache_dir
    result["os_activity_debug"] = bool(os_activity_debug and not quiet_os_log)
    return result


def summarize_metal_server_log(log_text: str, dump_dir: Path | None = None) -> dict:
    """Parse metal-sim-server stdout/stderr and optional dumped blobs into structured JSON."""
    peers: list[dict] = []
    messages: dict[int, dict] = {}
    message_type_counts: dict[str, int] = {}
    keys_by_message_type: dict[str, list[str]] = {}
    shmems: list[dict] = []
    blobs: list[dict] = []
    replies: list[dict] = []
    deletes: list[dict] = []
    vulkan_buffer_refs: list[int] = []
    vulkan_queue_refs: list[int] = []
    vulkan_texture_refs: list[int] = []
    vulkan_sampler_refs: list[int] = []
    vulkan_depth_stencil_refs: list[int] = []
    vulkan_function_refs: list[int] = []
    vulkan_render_pipeline_refs: list[int] = []
    vulkan_texture_view_refs: list[int] = []
    vulkan_iosurface_texture_refs: list[int] = []
    vulkan_iosurface_writebacks: list[dict] = []
    vulkan_submit_results: list[dict] = []
    vulkan_replace_region_count = 0
    vulkan_get_bytes_count = 0
    peer_null_events = 0
    submit_command_buffer_count = 0
    ready_line: str | None = None

    for raw in log_text.splitlines():
        line = raw.strip()
        if line.startswith("metal-sim-server ready "):
            ready_line = line
            continue
        if _PEER_NULL_EVENT_RE.match(line):
            peer_null_events += 1
            continue
        if _SUBMIT_COMMAND_BUFFER_RE.match(line):
            submit_command_buffer_count += 1
        wb_match = _IOSURFACE_WRITEBACK_RE.match(line)
        if wb_match:
            vulkan_iosurface_writebacks.append(
                {
                    "seq": int(wb_match.group(1)),
                    "tex": int(wb_match.group(2)),
                    "width": int(wb_match.group(3)),
                    "height": int(wb_match.group(4)),
                    "bpr": int(wb_match.group(5)),
                    "pixel_format": wb_match.group(6).lower(),
                    "bytes": int(wb_match.group(7)),
                    "nz": int(wb_match.group(8)),
                    "first_nz": int(wb_match.group(9)),
                }
            )
            continue
        sub_match = _SUBMIT_RESULT_RE.match(line)
        if sub_match:
            sub_item = {
                "seq": int(sub_match.group(1)),
                "command_buffer_ref": int(sub_match.group(2)),
                "command_queue": int(sub_match.group(3)),
                "segments": int(sub_match.group(4)),
                "synced_bufs": int(sub_match.group(5)),
                "vulkan_rc": int(sub_match.group(6)),
                "status": int(sub_match.group(7)),
                "error": int(sub_match.group(8)),
                "sent_100_101": int(sub_match.group(9)),
            }
            if sub_match.group(10) is not None:
                sub_item["skipped_bufs"] = int(sub_match.group(10))
            vulkan_submit_results.append(sub_item)
            continue
        rp_match = _RENDER_PIPELINE_REF_RE.match(line)
        if rp_match:
            vulkan_render_pipeline_refs.append(int(rp_match.group(1)))
        tv_match = _TEXTURE_VIEW_REF_RE.match(line)
        if tv_match:
            vulkan_texture_view_refs.append(int(tv_match.group(1)))
        m = _PEER_RE.match(line)
        if m:
            peers.append({"peer": int(m.group(1)), "client_pid": int(m.group(2))})
            continue
        m = _RECV_RE.match(line)
        if m:
            seq = int(m.group(1))
            msg_type = int(m.group(5))
            rec = {
                "seq": seq,
                "peer": int(m.group(2)),
                "client_pid": int(m.group(3)),
                "has_messageType": int(m.group(4)),
                "messageType": msg_type,
                "connectionType": int(m.group(6)),
                "in_processRef": int(m.group(7)),
                "in_version": int(m.group(8)),
                "fields": [],
            }
            messages[seq] = rec
            key_str = str(msg_type)
            message_type_counts[key_str] = message_type_counts.get(key_str, 0) + 1
            keys_by_message_type.setdefault(key_str, [])
            continue
        m = _FIELD_RE.match(line)
        if m:
            seq = int(m.group(1))
            key = m.group(2)
            ftype = m.group(3)
            extra = m.group(4) or ""
            if seq in messages:
                messages[seq]["fields"].append({"key": key, "type": ftype, "detail": extra})
                mt_key = str(messages[seq]["messageType"])
                if key not in keys_by_message_type.setdefault(mt_key, []):
                    keys_by_message_type[mt_key].append(key)
            continue
        m = _SHMEM_RE.match(line)
        if m:
            shmems.append(
                {
                    "seq": int(m.group(1)),
                    "key": m.group(2),
                    "port": int(m.group(3)),
                    "declared_len": int(m.group(4)),
                    "mapped_bytes": int(m.group(5)),
                    "addr": m.group(6),
                    "errno": int(m.group(7)),
                    "extra": m.group(8) or "",
                }
            )
            continue
        m = _BLOB_RE.match(line)
        if m:
            blobs.append(
                {
                    "seq": int(m.group(1)),
                    "messageType": int(m.group(2)),
                    "tag": m.group(3),
                    "bytes": int(m.group(4)),
                    "extra": m.group(5) or "",
                }
            )
            continue
        m = _DELETE_RE.match(line)
        if m:
            item = {
                "seq": int(m.group(1)),
                "op": int(m.group(4)),
                "ref": int(m.group(6)),
            }
            if m.group(2) is not None:
                item["peer"] = int(m.group(2))
            if m.group(3) is not None:
                item["processRef"] = int(m.group(3))
            if m.group(5) is not None:
                item["total_size"] = int(m.group(5))
            deletes.append(item)
            continue
        m = _REPLY_RE.match(line)
        if m:
            detail = m.group(2)
            replies.append({"seq": int(m.group(1)), "detail": detail})
            for pattern, refs in (
                (_BUFFER_REF_RE, vulkan_buffer_refs),
                (_QUEUE_REF_RE, vulkan_queue_refs),
                (_TEXTURE_REF_RE, vulkan_texture_refs),
                (_SAMPLER_REF_RE, vulkan_sampler_refs),
                (_DEPTH_STENCIL_REF_RE, vulkan_depth_stencil_refs),
                (_FUNCTION_REF_RE, vulkan_function_refs),
                (_IOSURFACE_TEXTURE_REF_RE, vulkan_iosurface_texture_refs),
            ):
                ref_match = pattern.search(detail)
                if ref_match:
                    refs.append(int(ref_match.group(1)))
            if _REPLACE_REGION_OK_RE.search(detail):
                vulkan_replace_region_count += 1
            if _GET_BYTES_OK_RE.search(detail):
                vulkan_get_bytes_count += 1

    dump_files: list[dict] = []
    serializer_op_counts: dict[str, int] = {}
    if dump_dir is not None and Path(dump_dir).is_dir():
        for path in sorted(Path(dump_dir).iterdir()):
            if not path.is_file():
                continue
            raw_bytes = path.read_bytes()
            item: dict = {
                "name": path.name,
                "size": len(raw_bytes),
                "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                "magic_hex": raw_bytes[:8].hex(),
                "is_mtlb": raw_bytes[:4] == b"MTLB",
            }
            if "command" in path.name and len(raw_bytes) >= 8:
                op, total_size = struct.unpack_from("<2I", raw_bytes, 0)
                item["serializer_op"] = op
                item["serializer_total_size"] = total_size
                op_key = str(op)
                serializer_op_counts[op_key] = serializer_op_counts.get(op_key, 0) + 1
            dump_files.append(item)

    vulkan_submit_completed_count = sum(
        1 for r in vulkan_submit_results if r["status"] == 4 and r["error"] == 0
    )
    vulkan_iosurface_writeback_nonzero_count = sum(
        1 for item in vulkan_iosurface_writebacks if item["nz"] > 0
    )

    return {
        "ready": ready_line is not None,
        "ready_line": ready_line,
        "peers": peers,
        "total_messages": len(messages),
        "message_type_counts": message_type_counts,
        "keys_by_message_type": keys_by_message_type,
        "messages": [messages[k] for k in sorted(messages)],
        "shmems": shmems,
        "blobs": blobs,
        "replies": replies,
        "deletes": deletes,
        "vulkan_buffer_refs": vulkan_buffer_refs,
        "vulkan_queue_refs": vulkan_queue_refs,
        "vulkan_texture_refs": vulkan_texture_refs,
        "vulkan_sampler_refs": vulkan_sampler_refs,
        "vulkan_depth_stencil_refs": vulkan_depth_stencil_refs,
        "vulkan_function_refs": vulkan_function_refs,
        "vulkan_render_pipeline_refs": vulkan_render_pipeline_refs,
        "vulkan_texture_view_refs": vulkan_texture_view_refs,
        "vulkan_iosurface_texture_refs": vulkan_iosurface_texture_refs,
        "vulkan_iosurface_writebacks": vulkan_iosurface_writebacks,
        "vulkan_iosurface_writeback_nonzero_count": vulkan_iosurface_writeback_nonzero_count,
        "vulkan_submit_results": vulkan_submit_results,
        "vulkan_submit_completed_count": vulkan_submit_completed_count,
        "vulkan_replace_region_count": vulkan_replace_region_count,
        "vulkan_get_bytes_count": vulkan_get_bytes_count,
        "peer_null_events": peer_null_events,
        "submit_command_buffer_count": submit_command_buffer_count,
        "serializer_op_counts": serializer_op_counts,
        "dump_files": dump_files,
    }


def translate_function_ir_blobs(
    dump_dir: Path,
    m2v_cli: Path = DEFAULT_M2V_CLI,
    m2v_profile: Path | None = DEFAULT_M2V_PROFILE,
) -> list[dict]:
    """Run read-only offline metal2vulkan CLI checks on any captured MTLB functionIR dumps."""
    dump_dir = Path(dump_dir)
    m2v_cli = Path(m2v_cli)
    if not dump_dir.is_dir() or not m2v_cli.exists():
        return []
    results: list[dict] = []
    cached: dict[str, dict] = {}
    for path in sorted(dump_dir.iterdir()):
        if not path.is_file():
            continue
        raw = path.read_bytes()
        header = raw[:4]
        if header != b"MTLB" and "functionIR" not in path.name:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        if digest in cached:
            results.append({**cached[digest], "file": path.name})
            continue
        with tempfile.TemporaryDirectory() as tmp:
            out_spv = str(Path(tmp) / f"{path.stem}.spv")
            cmd = [str(m2v_cli)]
            if m2v_profile is not None and Path(m2v_profile).exists():
                cmd.extend(["--profile", str(m2v_profile)])
            cmd.extend([str(path), out_spv])
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "VK_ICD_FILENAMES": "/usr/share/vulkan/icd.d/lvp_icd.json",
                    "LP_NUM_THREADS": "1",
                },
            )
        if proc.returncode == 0:
            status = "pass"
        elif (
            "0 kernel or vertex functions" in proc.stderr
            or "is a fragment function" in proc.stderr
        ):
            status = "fragment_only"
        else:
            status = "error"
        entry = {
            "file": path.name,
            "is_mtlb": header == b"MTLB",
            "status": status,
            "exit_code": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
        }
        cached[digest] = entry
        results.append(entry)
    return results


def _copy_if_exists(src: Path, dst: Path) -> bool:
    try:
        if not src.exists():
            return False
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return True
    except PermissionError:
        return False


def _copy_via_container(container: str, src: Path, dst: Path, *, allow_empty: bool = False) -> bool:
    proc = subprocess.run(
        ["docker", "exec", "--user", "root", container, "cat", str(src)],
        capture_output=True,
    )
    if proc.returncode != 0 or (not allow_empty and not proc.stdout):
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(proc.stdout)
    return True


def _map_dir_to_container_path(host_dir: Path) -> str:
    resolved = Path(host_dir).resolve()
    if resolved.is_relative_to(_REPO_ROOT):
        rel = resolved.relative_to(_REPO_ROOT)
        return "/workspace" if str(rel) == "." else f"/workspace/{rel.as_posix()}"
    if resolved.is_relative_to(CACHE_BASE):
        return str(resolved)
    logical = Path(os.path.abspath(host_dir))
    evidence_link = _REPO_ROOT / ".cache/evidence"
    if evidence_link.is_symlink() and logical.is_relative_to(evidence_link):
        rel = logical.relative_to(_REPO_ROOT)
        return f"/workspace/{rel.as_posix()}"
    return ""


def _run_container_scan_script(
    container: str,
    script: str,
    target_dir: Path,
    max_copy_bytes: int,
    inventory: dict,
    *,
    extra_args: list[str] | tuple[str, ...] = (),
) -> dict | None:
    try:
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-c",
                script,
                str(target_dir),
                str(max_copy_bytes),
                *extra_args,
            ],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        inventory["error"] = repr(exc)
        return None

    if proc.returncode != 0 or not proc.stdout.strip():
        stderr_tail = (proc.stderr or "").strip()[:400]
        inventory["error"] = f"docker exec rc={proc.returncode}: {stderr_tail}"
        return None

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        inventory["error"] = f"invalid inventory JSON: {exc}"
        return None


def _populate_icons_cache_inventory(
    container: str,
    cache_dir: Path,
    icons_dir: Path,
    inventory: dict,
) -> None:
    payload = _run_container_scan_script(
        container, _ICONS_CACHE_SCAN_SCRIPT, cache_dir, _MAX_ISDATA_COPY_BYTES, inventory
    )
    if payload is None:
        return

    inventory["exists"] = bool(payload.get("exists", False))
    inventory["cache_dir"] = str(payload.get("cache_dir", str(cache_dir)))
    clean_files: list[dict] = []
    copied_count = 0
    icons_root_resolved = icons_dir.resolve()
    for item in payload.get("files") or []:
        rel_path = str(item["rel_path"])
        size = int(item["size"])
        entry = {
            "rel_path": rel_path,
            "size": size,
            "sha256": str(item["sha256"]),
            "copied": False,
        }
        b64_data = item.get("content_b64")
        if (
            b64_data is not None
            and rel_path.endswith(".isdata")
            and size <= _MAX_ISDATA_COPY_BYTES
        ):
            rel_obj = Path(rel_path)
            if not rel_obj.is_absolute() and ".." not in rel_obj.parts and rel_path != ".":
                raw_bytes = base64.b64decode(b64_data)
                dst = icons_dir / rel_obj
                if dst.resolve().is_relative_to(icons_root_resolved):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(raw_bytes)
                    entry["copied"] = True
                    entry["copied_path"] = str(Path("icons-cache") / rel_obj)
                    copied_count += 1
        clean_files.append(entry)
    inventory["files"] = clean_files
    inventory["copied_count"] = copied_count


def capture_icons_cache_inventory(container: str, tree: Path, evidence_dir: Path) -> dict:
    """Capture root-owned com.apple.IconsCache inventory and <= 4 MiB .isdata files."""
    tree = Path(tree)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = tree / _ICONS_CACHE_REL
    icons_dir = evidence_dir / "icons-cache"
    if icons_dir.exists():
        shutil.rmtree(icons_dir)

    inventory: dict = {
        "exists": False,
        "cache_dir": str(cache_dir),
        "files": [],
        "copied_count": 0,
    }
    _populate_icons_cache_inventory(container, cache_dir, icons_dir, inventory)
    (evidence_dir / "icons-cache-inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n"
    )
    return inventory


def capture_lsd_store_snapshot(container: str, tree: Path, evidence_dir: Path) -> dict:
    """Capture root-owned LaunchServices .csstore* snapshot and inventory."""
    tree = Path(tree)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    store_dir = tree / _LSD_STORE_REL
    out_dir = evidence_dir / "lsd-store"
    if out_dir.exists():
        shutil.rmtree(out_dir)

    inventory: dict = {
        "exists": False,
        "store_dir": str(store_dir),
        "files": [],
        "copied_count": 0,
    }
    container_out_dir = _map_dir_to_container_path(out_dir)
    if container_out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    extra_args = (
        (container_out_dir, str(os.getuid()), str(os.getgid()))
        if container_out_dir
        else ()
    )
    payload = _run_container_scan_script(
        container,
        _LSD_STORE_SCAN_SCRIPT,
        store_dir,
        _MAX_LSD_STORE_COPY_BYTES,
        inventory,
        extra_args=extra_args,
    )
    if payload is not None:
        inventory["exists"] = bool(payload.get("exists", False))
        inventory["store_dir"] = str(payload.get("store_dir", str(store_dir)))
        clean_files: list[dict] = []
        copied_count = 0
        out_root_resolved = out_dir.resolve()
        for item in payload.get("files") or []:
            name = Path(str(item["name"])).name
            size = int(item["size"])
            entry = {
                "name": name,
                "size": size,
                "sha256": str(item["sha256"]),
                "copied": False,
            }
            if (
                item.get("direct_copied")
                and name not in ("", ".", "..")
                and size <= _MAX_LSD_STORE_COPY_BYTES
            ):
                dst = out_dir / name
                if dst.resolve().is_relative_to(out_root_resolved) and dst.is_file():
                    entry["copied"] = True
                    entry["copied_path"] = str(Path("lsd-store") / name)
                    entry["direct_copied"] = True
                    copied_count += 1
            b64_data = item.get("content_b64")
            if (
                not entry["copied"]
                and b64_data is not None
                and name not in ("", ".", "..")
                and size <= _MAX_LSD_STORE_COPY_BYTES
            ):
                dst = out_dir / name
                if dst.resolve().is_relative_to(out_root_resolved):
                    raw_bytes = base64.b64decode(b64_data)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(raw_bytes)
                    entry["copied"] = True
                    entry["copied_path"] = str(Path("lsd-store") / name)
                    copied_count += 1
            clean_files.append(entry)
        inventory["files"] = clean_files
        inventory["copied_count"] = copied_count
    if out_dir.is_dir() and not any(out_dir.iterdir()):
        out_dir.rmdir()

    (evidence_dir / "lsd-store-inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n"
    )
    return inventory


_MAX_POSTER_STORE_COPY_BYTES = 64 * 1024 * 1024


def capture_poster_store_snapshot(container: str, tree: Path, evidence_dir: Path) -> dict:
    """Capture warm PRBPosterExtensionDataStore/61 snapshot and inventory."""
    tree = Path(tree)
    evidence_dir = Path(evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    store_dir = tree / "device" / _POSTER_STORE_SUFFIX
    out_dir = evidence_dir / "poster-store"
    if out_dir.exists():
        shutil.rmtree(out_dir)

    inventory: dict = {
        "exists": False,
        "store_dir": str(store_dir),
        "files": [],
        "copied_count": 0,
    }
    container_out_dir = _map_dir_to_container_path(out_dir)
    if container_out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    extra_args = (
        (container_out_dir, str(os.getuid()), str(os.getgid()))
        if container_out_dir
        else ()
    )
    payload = _run_container_scan_script(
        container,
        _POSTER_STORE_SCAN_SCRIPT,
        store_dir,
        _MAX_POSTER_STORE_COPY_BYTES,
        inventory,
        extra_args=extra_args,
    )
    if payload is not None:
        inventory["exists"] = bool(payload.get("exists", False))
        inventory["store_dir"] = str(payload.get("store_dir", str(store_dir)))
        clean_files: list[dict] = []
        copied_count = 0
        out_root_resolved = out_dir.resolve()
        for item in payload.get("files") or []:
            rel_path = str(item.get("rel_path", ""))
            size = int(item["size"])
            entry = {
                "rel_path": rel_path,
                "size": size,
                "sha256": str(item["sha256"]),
                "copied": False,
            }
            rel_obj = Path(rel_path)
            safe_rel = bool(rel_path) and not rel_obj.is_absolute() and ".." not in rel_obj.parts and rel_path != "."
            if item.get("direct_copied") and safe_rel:
                dst = out_dir / rel_obj
                if dst.resolve().is_relative_to(out_root_resolved) and dst.is_file():
                    entry["copied"] = True
                    entry["copied_path"] = str(Path("poster-store") / rel_obj)
                    entry["direct_copied"] = True
                    copied_count += 1
            b64_data = item.get("content_b64")
            if not entry["copied"] and b64_data is not None and safe_rel:
                dst = out_dir / rel_obj
                if dst.resolve().is_relative_to(out_root_resolved):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(base64.b64decode(b64_data))
                    os.chmod(dst, 0o644)
                    entry["copied"] = True
                    entry["copied_path"] = str(Path("poster-store") / rel_obj)
                    copied_count += 1
            clean_files.append(entry)
        inventory["files"] = clean_files
        inventory["copied_count"] = copied_count
    if out_dir.is_dir() and not any(out_dir.iterdir()):
        out_dir.rmdir()

    (evidence_dir / "poster-store-inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n"
    )
    return inventory


def _collect_phase2_evidence(
    tree: Path,
    evidence_dir: Path,
    container: str = DEFAULT_CONTAINER,
) -> dict:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "metal-sim-server.log",
        "metal-vulkan-host.log",
        "mdns-bridge.log",
        "iosurface-remote-server.log",
        "sfb-listener.log",
        "installed-report.json",
        "managed-ready.json",
        "managed-cleanup.json",
        "closing-audit.stdout",
        "entry.stdout",
        "candidate-installed.stdout",
        "import-ui.stdout",
        "import-ui.stderr",
        "passive-lifecycle.json",
        "passive-progress.json",
        "launchd-live.log",
        "metal-monitor-stop.json",
    ):
        _copy_if_exists(tree / name, evidence_dir / name)

    launchd_src = (
        tree
        / "prefix/private/var/tmp"
        / "org.xsim.device.43b7326b-fa62-45de-8bdf-7836e1d245ca.launchd_sim"
        / "launchd.log"
    )
    launchd_dst = evidence_dir / "launchd.log"
    if _copy_if_exists(launchd_src, launchd_dst) or _copy_via_container(container, launchd_src, launchd_dst):
        lines = launchd_dst.read_text(errors="replace").splitlines()
        filtered_icon = [
            line
            for line in lines
            if any(k in line for k in ("iconservices", "metal.simulator", "Metal host bridge"))
        ]
        (evidence_dir / "launchd-iconservices.log").write_text(
            "\n".join(filtered_icon) + ("\n" if filtered_icon else "")
        )
        filtered_metal = [
            line
            for line in lines
            if any(
                k in line
                for k in (
                    "iconservices",
                    "backboardd",
                    "metal.simulator",
                    "Metal host bridge",
                    "CAMetal",
                    "MTLCompiler",
                )
            )
        ]
        (evidence_dir / "launchd-metal.log").write_text(
            "\n".join(filtered_metal) + ("\n" if filtered_metal else "")
        )

    for log_dir_name in ("logs", "ui-logs"):
        src_dir = tree / log_dir_name
        if not src_dir.is_dir():
            continue
        for item in sorted(src_dir.iterdir()):
            if not item.is_file():
                continue
            if any(k in item.name for k in STEP6_LOG_TOKENS):
                if not _copy_if_exists(item, evidence_dir / log_dir_name / item.name):
                    _copy_via_container(container, item, evidence_dir / log_dir_name / item.name)

    for extra_name in (
        "interactive-settings.json",
        "viewer-command.json",
        "viewer-report.json",
        "bridge.jsonl",
        "retired-server-jobs.json",
        "candidate/final.json",
    ):
        _copy_if_exists(tree / extra_name, evidence_dir / extra_name)
    dserver_src = tree / "prefix/private/var/log/dserver.log"
    dserver_dst = evidence_dir / "dserver.log"
    try:
        dserver_present = dserver_src.exists()
    except PermissionError:
        dserver_present = True
    if dserver_present:
        if not _copy_if_exists(dserver_src, dserver_dst):
            _copy_via_container(container, dserver_src, dserver_dst, allow_empty=True)
    stats_src = tree / "dserver-call-stats.json"
    stats_dst = evidence_dir / "dserver-call-stats.json"
    try:
        stats_present = stats_src.exists()
    except PermissionError:
        stats_present = True
    if stats_present:
        if not _copy_if_exists(stats_src, stats_dst):
            _copy_via_container(container, stats_src, stats_dst, allow_empty=True)
    for input_png in sorted(tree.glob("input-*.png")):
        if input_png.is_file():
            _copy_if_exists(input_png, evidence_dir / input_png.name)

    dumps_src = tree / "metal-dumps"
    dumps_dst = evidence_dir / "metal-dumps"
    if dumps_dst.exists():
        shutil.rmtree(dumps_dst)
    if dumps_src.is_dir():
        shutil.copytree(dumps_src, dumps_dst)

    diag_src = tree / "diag-logs"
    diag_dst = evidence_dir / "diag-logs"
    if diag_dst.exists():
        shutil.rmtree(diag_dst)
    diag_logs: list[dict] = []
    try:
        has_diag_src = diag_src.is_dir()
    except PermissionError:
        has_diag_src = False
    if has_diag_src:
        diag_dst.mkdir(parents=True, exist_ok=True)
        try:
            diag_entries = sorted(diag_src.iterdir())
        except PermissionError:
            diag_entries = []
        for item in diag_entries:
            if item.is_symlink() or not item.is_file():
                continue
            dst_item = diag_dst / item.name
            copied = _copy_if_exists(item, dst_item)
            if not copied:
                copied = _copy_via_container(container, item, dst_item, allow_empty=True)
            if copied and dst_item.is_file():
                diag_logs.append({"name": dst_item.name, "size": dst_item.stat().st_size})

    frames_src = tree / "frames"
    if frames_src.is_dir():
        for meta_name in ("capture-result.json", "manifest.jsonl", "relay-trace.jsonl"):
            _copy_if_exists(frames_src / meta_name, evidence_dir / "frames" / meta_name)
        frame_limit = 25 if (tree / "interactive-settings.json").is_file() else 10
        pngs = sorted(p for p in frames_src.glob("*.png") if p.is_file())[-frame_limit:]
        settings_report = tree / "interactive-settings.json"
        if settings_report.is_file():
            try:
                settings_data = json.loads(settings_report.read_text())
            except Exception:
                settings_data = {}
            seen_names = {item.name for item in pngs}
            for key in ("home_frame", "settings_frame"):
                raw_frame = settings_data.get(key)
                if raw_frame:
                    frame_path = Path(raw_frame)
                    if frame_path.parent == frames_src and frame_path.is_file() and frame_path.name not in seen_names:
                        pngs.insert(0, frame_path)
                        seen_names.add(frame_path.name)
        if pngs:
            frames_dst = evidence_dir / "frames"
            frames_dst.mkdir(parents=True, exist_ok=True)
            for item in pngs:
                _copy_if_exists(item, frames_dst / item.name)

    server_log = (
        (evidence_dir / "metal-sim-server.log").read_text(errors="replace")
        if (evidence_dir / "metal-sim-server.log").exists()
        else ""
    )
    summary = summarize_metal_server_log(server_log, dumps_dst if dumps_dst.is_dir() else None)
    summary["function_ir_translations"] = translate_function_ir_blobs(dumps_dst)

    # Record dynamic stdout mentions of Metal host bridge from container logs if captured.
    bridge_lines: list[str] = []
    scan_candidates: list[Path] = []
    for sub in ("logs", "ui-logs"):
        sub_dir = evidence_dir / sub
        if sub_dir.is_dir():
            scan_candidates.extend(sorted(sub_dir.glob("*")))
    if (evidence_dir / "launchd-metal.log").is_file():
        scan_candidates.append(evidence_dir / "launchd-metal.log")
    for candidate in scan_candidates:
        if candidate.is_file():
            for line in candidate.read_text(errors="replace").splitlines():
                if "Metal host bridge" in line:
                    bridge_lines.append(f"{candidate.name}: {line}")
    summary["bridge_log_lines"] = bridge_lines

    backboardd_metal_lines: list[str] = []
    for bb_name in (
        "com.apple.backboardd.stdout.log",
        "com.apple.backboardd.stderr.log",
    ):
        bb_path = evidence_dir / "ui-logs" / bb_name
        if not bb_path.is_file():
            continue
        for line in bb_path.read_text(errors="replace").splitlines():
            if any(
                tok in line
                for tok in (
                    "Metal host bridge",
                    "Runtime host initializer",
                    "CAMetal",
                    "MTL",
                    "metal",
                    "SWContext",
                    "XSIM_CA_SOFTWARE_RENDERER",
                    "XSIM_RUNTIME_HOST_INIT",
                    "CA::OGL",
                    "software",
                )
            ):
                backboardd_metal_lines.append(f"{bb_name}: {line}")
                if len(backboardd_metal_lines) >= 200:
                    break
        if len(backboardd_metal_lines) >= 200:
            break
    summary["backboardd_metal_lines"] = backboardd_metal_lines
    summary["dserver_log_archived"] = dserver_dst.is_file()
    summary["dserver_call_stats_archived"] = stats_dst.is_file()
    summary["diag_logs"] = diag_logs
    (evidence_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def _import_controller_modules(controller: Path):
    """Load run_display_* and measure_display_* strictly from the frozen Build C controller."""
    controller = controller.resolve()
    tools_dir = str(controller / "tools")
    if str(controller) not in sys.path:
        sys.path.insert(0, str(controller))
    import tools as tools_pkg

    if tools_dir not in tools_pkg.__path__:
        tools_pkg.__path__.insert(0, tools_dir)

    from tools import measure_display_mapdb, measure_display_render_present, run_display_host_services, run_display_minutetimer

    for mod in (
        run_display_minutetimer,
        measure_display_render_present,
        measure_display_mapdb,
        run_display_host_services,
    ):
        mod_path = Path(mod.__file__).resolve()
        if not mod_path.is_relative_to(controller):
            raise RuntimeError(f"Expected controller module under {controller}, got {mod_path}")
    return run_display_minutetimer, run_display_host_services


_ACTIVE_INTERACTIVE_PHASES = frozenset(
    {
        "waiting_home",
        "tapping_settings",
        "waiting_settings",
        "tapping_general",
        "waiting_general",
    }
)


def _interactive_phase_active(tree: Path) -> bool:
    state_path = Path(tree) / "interactive-settings.json"
    try:
        data = json.loads(state_path.read_text())
    except (OSError, json.JSONDecodeError):
        return True
    return data.get("phase") in _ACTIVE_INTERACTIVE_PHASES


def _monitor_metal_server(
    tree: Path,
    stop_event: threading.Event,
    settle_seconds: float,
    max_seconds: float,
    wait_for_interactive: bool = False,
) -> None:
    log_path = tree / "metal-sim-server.log"
    started = time.monotonic()
    last_size = 0
    last_activity: float | None = None
    peer_seen = False
    reason = None

    while not stop_event.wait(1.0):
        now = time.monotonic()
        if (tree / "finish").exists():
            reason = "external-finish-marker"
            break
        if log_path.exists():
            text = log_path.read_text(errors="replace")
            size = len(text.encode("utf-8", errors="replace"))
            has_peer = "metal-sim-server peer_connected " in text
            if has_peer and not peer_seen:
                peer_seen = True
                last_activity = now
                print(f"[metal-boot-trace] peer_connected observed at +{now - started:.1f}s", flush=True)
            if size != last_size:
                last_size = size
                if peer_seen:
                    last_activity = now
            if (
                peer_seen
                and last_activity is not None
                and (now - last_activity) >= settle_seconds
                and not (wait_for_interactive and _interactive_phase_active(tree))
            ):
                reason = f"metal-trace-settled-{int(settle_seconds)}s"
                break
        if (now - started) >= max_seconds:
            reason = f"metal-trace-timeout-{int(max_seconds)}s"
            break

    (tree / "metal-monitor-stop.json").write_text(
        json.dumps(
            {
                "reason": reason,
                "peer_seen": peer_seen,
                "log_bytes": last_size,
                "elapsed_seconds": time.monotonic() - started,
                "unix": time.time(),
            },
            indent=2,
        )
        + "\n"
    )
    if not (tree / "finish").exists():
        (tree / "finish").touch()


def _validate_private_display(display: str) -> str:
    """Validate that display refers to an owned private Xvfb screen and never :1."""
    if not display.startswith(":") or not display[1:].isdigit() or int(display[1:]) == 1:
        raise ValueError(
            f"Interactive tap requires an owned private Xvfb display, never :1 (got {display!r})"
        )
    return display


def _inspect_home_frame(frame_path: Path) -> tuple[int, bool]:
    """Decode a Home frame once and return (color_pixels, faded_in)."""
    from PIL import Image
    import numpy as np

    with Image.open(frame_path) as raw:
        arr = np.asarray(raw.convert("RGB"), dtype=np.int16)
    height = arr.shape[0]
    y0 = min(650, height)
    y1 = min(2480, height)
    color_px = 0
    if y1 > y0:
        band = arr[y0:y1, :]
        chroma = band.max(axis=2) - band.min(axis=2)
        color_px = int((chroma >= 40).sum())
    faded_in = int((arr.max(axis=2) >= 210).sum()) >= 1000
    return color_px, faded_in


def count_home_icon_color_pixels(frame_path: Path) -> int:
    """Count saturated pixels (max-min >= 40) in the Home Screen icon/dock vertical band."""
    return _inspect_home_frame(frame_path)[0]


def is_home_frame_faded_in(frame_path: Path) -> bool:
    """Return True once the Home Screen has faded in (not dimmed mid-transition)."""
    return _inspect_home_frame(frame_path)[1]


def check_home_visuals_ready(frame_path: Path) -> dict[str, object]:
    """Check whether Home Screen wallpaper is non-black and Calendar widget has rendered content."""
    from PIL import Image
    import numpy as np

    with Image.open(frame_path) as raw:
        arr = np.asarray(raw.convert("RGB"))
    h, w = arr.shape[:2]
    wy0, wy1 = int(h * 2110 / 2532), int(h * 2170 / 2532)
    lx0, lx1 = int(w * 60 / 1170), int(w * 460 / 1170)
    rx0, rx1 = int(w * 710 / 1170), int(w * 1110 / 1170)
    if wy1 > wy0 and lx1 > lx0 and rx1 > rx0:
        wp_samples = np.concatenate(
            [arr[wy0:wy1, lx0:lx1].reshape(-1, 3), arr[wy0:wy1, rx0:rx1].reshape(-1, 3)]
        )
        wp_mean_lum = float(wp_samples.mean())
    else:
        wp_mean_lum = 0.0
    wallpaper_ready = wp_mean_lum >= 20.0

    cx0, cx1 = int(w * 680 / 1170), int(w * 1020 / 1170)
    cy0, cy1 = int(h * 260 / 2532), int(h * 600 / 2532)
    if cy1 > cy0 and cx1 > cx0:
        cal_roi = arr[cy0:cy1:2, cx0:cx1:2]
        cal_unique = int(len(np.unique(cal_roi.reshape(-1, 3), axis=0)))
        cal_dark_px = int((cal_roi.min(axis=2) <= 180).sum())
    else:
        cal_unique = 0
        cal_dark_px = 0
    calendar_ready = cal_unique >= 15 and cal_dark_px >= 20
    return {
        "wallpaper_ready": wallpaper_ready,
        "wallpaper_mean_lum": round(wp_mean_lum, 2),
        "calendar_ready": calendar_ready,
        "calendar_unique_colors": cal_unique,
        "calendar_dark_pixels": cal_dark_px,
        "ready": wallpaper_ready and calendar_ready,
    }


_OCR_TSV_CACHE_VAR: contextvars.ContextVar[
    dict[tuple[str, str, bool, tuple[float, float] | None], list[dict[str, str]]] | None
] = contextvars.ContextVar("xsim_ocr_tsv_cache", default=None)


def _ocr_tsv_rows(
    frame_path: Path,
    *,
    white_text_mask: bool = False,
    crop_y_frac: tuple[float, float] | None = None,
) -> list[dict[str, str]]:
    """Run tesseract TSV OCR on a frame image, reusing per-worker cache when active."""
    frame_path = Path(frame_path)
    crop_key = (
        (round(float(crop_y_frac[0]), 4), round(float(crop_y_frac[1]), 4))
        if crop_y_frac is not None
        else None
    )
    cache = _OCR_TSV_CACHE_VAR.get()
    cache_key: tuple[str, str, bool, tuple[float, float] | None] | None = None
    if cache is not None:
        try:
            cache_key = (str(frame_path), sha256_file(frame_path), bool(white_text_mask), crop_key)
        except OSError:
            cache_key = None
    if cache is not None and cache_key is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return [dict(row) for row in cached]

    ocr_input = frame_path
    scale_x = 1.0
    scale_y = 1.0
    y_offset = 0
    tmp_path: Path | None = None
    try:
        from PIL import Image

        with Image.open(frame_path) as raw:
            im_w, im_h = raw.size
            prepared = raw
            needs_temp = False
            if crop_y_frac is not None:
                frac0, frac1 = crop_y_frac
                crop_y0 = max(0, min(im_h - 1, int(im_h * float(frac0))))
                crop_y1 = max(crop_y0 + 1, min(im_h, int(im_h * float(frac1))))
                if crop_y0 > 0 or crop_y1 < im_h:
                    prepared = raw.crop((0, crop_y0, im_w, crop_y1))
                    y_offset = crop_y0
                    needs_temp = True
            cur_w, cur_h = prepared.size
            if white_text_mask:
                import numpy as np

                # Binarize bright white icon labels over colorful wallpaper to black text on white.
                arr = np.asarray(prepared.convert("RGB"))
                mask = np.where(
                    (arr[:, :, 0] >= 185) & (arr[:, :, 1] >= 185) & (arr[:, :, 2] >= 185),
                    0,
                    255,
                ).astype(np.uint8)
                prepared = Image.fromarray(mask, mode="L")
                needs_temp = True
            if cur_w > 800:
                scaled_w = max(1, cur_w // 2)
                scaled_h = max(1, cur_h // 2)
                resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
                prepared = prepared.resize((scaled_w, scaled_h), resample=resample)
                scale_x = cur_w / scaled_w
                scale_y = cur_h / scaled_h
                needs_temp = True
            if needs_temp:
                with tempfile.NamedTemporaryFile(suffix=".bmp", delete=False) as tmp:
                    tmp_path = Path(tmp.name)
                prepared.save(tmp_path, format="BMP")
                ocr_input = tmp_path
    except Exception:
        ocr_input = frame_path
        scale_x = 1.0
        scale_y = 1.0
        y_offset = 0

    psm = "11" if white_text_mask else "6"
    try:
        res = subprocess.run(
            ["tesseract", str(ocr_input), "stdout", "--oem", "1", "--psm", psm, "tsv"],
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)

    rows = list(csv.DictReader(io.StringIO(res.stdout), delimiter="\t", quoting=csv.QUOTE_NONE))
    if scale_x != 1.0 or scale_y != 1.0 or y_offset != 0:
        for row in rows:
            for key, factor in (("left", scale_x), ("top", scale_y), ("width", scale_x), ("height", scale_y)):
                val = row.get(key)
                if val is None:
                    continue
                try:
                    mapped = round(int(val) * factor)
                    if key == "top":
                        mapped += y_offset
                    row[key] = str(mapped)
                except (TypeError, ValueError):
                    pass
    if cache is not None and cache_key is not None:
        if len(cache) >= 16:
            cache.pop(next(iter(cache)))
        cache[cache_key] = [dict(row) for row in rows]
    return rows


def _ocr_frame_words(
    frame_path: Path,
    *,
    crop_y_frac: tuple[float, float] | None = None,
) -> list[str]:
    """Return all non-empty OCR tokens found in frame_path."""
    return [
        text
        for row in _ocr_tsv_rows(frame_path, crop_y_frac=crop_y_frac)
        if (text := (row.get("text") or "").strip())
    ]


def _match_ocr_label_rows(
    rows: list[dict[str, str]],
    label: str,
    *,
    mode: str,
) -> list[dict[str, str]]:
    """Filter OCR TSV rows matching label, ignoring status-bar hits in text mode."""
    want = label.strip().lower()
    hits = []
    for row in rows:
        text = (row.get("text") or "").strip().lower()
        if text != want:
            continue
        if mode == "text" and int(row["top"]) < 150:
            continue
        hits.append(row)
    return hits


def find_tap_target_point(
    frame_path: Path,
    label: str,
    *,
    mode: str = "icon",
    width: int = 480,
    height: int = 800,
    prefer_white_mask: bool = False,
    crop_y_frac: tuple[float, float] | None = None,
) -> dict | None:
    """Locate a unique OCR label and map either its icon or row center to Qt window coordinates."""
    from PIL import Image

    if mode not in ("icon", "text"):
        raise ValueError(f"Unsupported tap target mode: {mode!r}")

    frame_path = Path(frame_path)
    masks = ((True, False) if prefer_white_mask else (False, True)) if mode == "icon" else (False,)
    crops = (crop_y_frac, None) if crop_y_frac is not None else (None,)
    hits: list[dict[str, str]] = []
    for crop in crops:
        for w_mask in masks:
            ocr_kwargs: dict[str, object] = {}
            if w_mask:
                ocr_kwargs["white_text_mask"] = True
            if crop is not None:
                ocr_kwargs["crop_y_frac"] = crop
            hits = _match_ocr_label_rows(_ocr_tsv_rows(frame_path, **ocr_kwargs), label, mode=mode)
            if hits:
                break
        if hits:
            break
    if len(hits) != 1:
        return None

    row = hits[0]
    left = int(row["left"])
    top = int(row["top"])
    bw = int(row["width"])
    bh = int(row["height"])

    with Image.open(frame_path) as raw:
        im = raw.convert("RGB") if mode == "icon" else raw
        im_w, im_h = im.size
        if mode == "icon":
            x = min(max(0, left + bw // 2), im_w - 1)
            ys = []
            for y in range(min(im_h - 1, top - 1), max(0, top - int(im_w * 0.25)) - 1, -1):
                if max(im.getpixel((x, y))) > 25:
                    ys.append(y)
                elif ys:
                    break
            if len(ys) < im_w * 0.08:
                return None
            x_src = float(left + bw // 2)
            y_src = (min(ys) + max(ys)) / 2.0
        else:
            x_src = left + bw / 2.0
            y_src = top + bh / 2.0

    fitted_h = min(height, int(width * im_h / im_w))
    fitted_w = min(width, int(height * im_w / im_h))
    offset = [(width - fitted_w) // 2, (height - fitted_h) // 2]
    px = round(offset[0] + x_src / im_w * fitted_w)
    py = round(offset[1] + y_src / im_h * fitted_h)
    return {
        "label": label,
        "mode": mode,
        "frame": str(frame_path),
        "frame_sha256": sha256_file(frame_path),
        "source_size": [im_w, im_h],
        "source_point": [x_src, y_src],
        "label_box": dict(row),
        "window_size": [width, height],
        "fitted_size": [fitted_w, fitted_h],
        "offset": offset,
        "point": [px, py],
        "normalized": [(px - offset[0]) / fitted_w, (py - offset[1]) / fitted_h],
    }


def _send_qt_tap(tree: Path, display: str, target: dict, step_name: str) -> dict:
    """Send an XTEST tap via xdotool to the owned Qt window on a private Xvfb display."""
    env = dict(os.environ, DISPLAY=_validate_private_display(display))
    search = subprocess.run(
        ["xdotool", "search", "--name", "^iOS runtime display"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    ids = search.stdout.split()
    if len(ids) != 1:
        raise RuntimeError(f"Expected 1 Qt viewer window on {display}, found {ids!r}")
    wid = ids[0]
    geom = subprocess.run(
        [
            "xdotool",
            "windowsize",
            wid,
            "480",
            "800",
            "windowmove",
            wid,
            "0",
            "0",
            "getwindowgeometry",
            "--shell",
            wid,
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    before_png = tree / f"input-before-{step_name}.png"
    subprocess.run(["import", "-window", wid, "-quality", "10", str(before_png)], env=env, check=True)
    (tree / "input-frame-trigger").write_text(step_name)
    px, py = map(str, target["point"])
    down_unix = time.time()
    try:
        subprocess.run(
            ["xdotool", "mousemove", "--window", wid, px, py, "mousedown", "1"],
            env=env,
            check=True,
        )
        time.sleep(0.05)
    finally:
        subprocess.run(["xdotool", "mouseup", "1"], env=env, check=True)
    up_unix = time.time()
    return {
        "step": step_name,
        "display": display,
        "window_id": wid,
        "window_geometry": geom.stdout.strip(),
        "before_png": str(before_png),
        "target": target,
        "down_unix": down_unix,
        "up_unix": up_unix,
    }


def _read_manifest_frames(tree: Path) -> list[dict]:
    manifest_path = tree / "frames/manifest.jsonl"
    if not manifest_path.is_file():
        return []
    rows = []
    for line in manifest_path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _manifest_stat_key(manifest_path: Path) -> tuple[int, int] | None:
    try:
        st = manifest_path.stat()
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _wait_for_manifest_change(
    manifest_path: Path,
    seen_stat: tuple[int, int] | None,
    stop_event: threading.Event,
    *,
    timeout: float = 3.0,
    poll_interval: float = 0.05,
) -> bool:
    deadline = time.monotonic() + timeout
    while not stop_event.is_set():
        if _manifest_stat_key(manifest_path) != seen_stat:
            return False
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return stop_event.is_set()
        if stop_event.wait(min(poll_interval, remaining)):
            return True
    return True


def _poll_manifest_predicate(
    tree: Path,
    manifest_path: Path,
    stop_event: threading.Event,
    *,
    since_unix: float,
    timeout: float,
    trigger_prefix: str,
    predicate,
    poll_trigger_interval: float = 0.5,
):
    """Poll manifest frames saved >= since_unix until predicate returns truthy or timeout."""
    deadline = time.monotonic() + timeout
    poll_idx = 0
    last_trigger = 0.0
    seen_files: set[str] = set()
    seen_shas: set[str] = set()
    while not stop_event.is_set() and time.monotonic() < deadline:
        manifest_stat = _manifest_stat_key(manifest_path)
        now = time.monotonic()
        if (now - last_trigger) >= poll_trigger_interval:
            poll_idx += 1
            (tree / "input-frame-trigger").write_text(f"{trigger_prefix}-{poll_idx}")
            last_trigger = now
        for row in reversed(_read_manifest_frames(tree)):
            fname = row.get("file")
            if not fname or fname in seen_files:
                continue
            saved_unix = float(row.get("saved_unix", 0.0) or 0.0)
            if saved_unix < since_unix:
                seen_files.add(fname)
                continue
            fpath = tree / "frames" / fname
            if not fpath.is_file():
                continue
            seen_files.add(fname)
            p_sha = row.get("payload_sha256")
            if isinstance(p_sha, str) and p_sha and p_sha in seen_shas:
                continue
            if isinstance(p_sha, str) and p_sha:
                seen_shas.add(p_sha)
            match = predicate(fpath)
            if match:
                return fpath, saved_unix, match
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if _wait_for_manifest_change(
            manifest_path,
            manifest_stat,
            stop_event,
            timeout=min(poll_trigger_interval, remaining),
            poll_interval=0.05,
        ):
            break
    return None, None, None


def _interactive_settings_worker(
    tree: Path,
    stop_event: threading.Event,
    *,
    home_timeout: float = 480.0,
    settings_timeout: float = 120.0,
    general_wait: float = 75.0,
    pre_tap_wait: float = 5.0,
    adaptive_general: bool = False,
    home_stabilize_seconds: float = 12.0,
    wait_home_visuals: float = 0.0,
    settings_hold_seconds: float = 0.0,
    general_hold_seconds: float = 0.0,
    return_to_home: bool = False,
    back_hold_seconds: float = 2.0,
    home_end_hold_seconds: float = 2.5,
    on_before_finish=None,
    on_stop_video=None,
) -> None:
    """Wait for full-color Home Screen, tap Settings, wait for Settings list, tap General."""
    state_path = tree / "interactive-settings.json"
    manifest_path = tree / "frames/manifest.jsonl"
    state: dict = {
        "phase": "waiting_home",
        "started_unix": time.time(),
        "display": None,
        "home_frame": None,
        "home_color_pixels": 0,
        "home_visuals_ready": None,
        "settings_frame": None,
        "general_frames": [],
        "general_ocr_words": [],
        "taps": [],
        "error": None,
        "passed": False,
    }

    def flush() -> None:
        state["updated_unix"] = time.time()
        tmp = state_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, indent=2) + "\n")
        tmp.replace(state_path)

    flush()
    started = time.monotonic()
    last_checked_file: str | None = None
    seen_home_frames: set[tuple[object, str]] = set()
    seen_home_shas: set[str] = set()
    best_home_target: dict | None = None
    best_home_frame: Path | None = None
    best_home_color_px = 0
    best_home_visuals: dict[str, object] | None = None
    first_home_seen_at: float | None = None
    first_visual_wait_at: float | None = None
    ocr_cache_token = _OCR_TSV_CACHE_VAR.set({})
    try:
        # Stage 1: wait for viewer DISPLAY + full-color Home Screen frame with Settings icon.
        home_target: dict | None = None
        display: str | None = None
        while not stop_event.is_set() and (time.monotonic() - started) < home_timeout:
            manifest_stat = _manifest_stat_key(manifest_path)
            vc_path = tree / "viewer-command.json"
            if vc_path.is_file():
                try:
                    display = json.loads(vc_path.read_text()).get("DISPLAY")
                except json.JSONDecodeError:
                    display = None
            frames = _read_manifest_frames(tree)
            if display and frames:
                for row in reversed(frames):
                    fname = row.get("file")
                    frame_key = (row.get("sequence"), fname)
                    if not fname or frame_key in seen_home_frames:
                        continue
                    fpath = tree / "frames" / fname
                    if not fpath.is_file():
                        continue
                    seen_home_frames.add(frame_key)
                    last_checked_file = fname
                    p_sha = row.get("payload_sha256")
                    if isinstance(p_sha, str) and p_sha and p_sha in seen_home_shas:
                        continue
                    color_px, faded_in = _inspect_home_frame(fpath)
                    if color_px > state["home_color_pixels"]:
                        state["home_color_pixels"] = color_px
                    if isinstance(p_sha, str) and p_sha:
                        seen_home_shas.add(p_sha)
                    if color_px < 10000:
                        continue
                    if not faded_in:
                        continue
                    use_white_mask = color_px < 300_000
                    cand = find_tap_target_point(
                        fpath,
                        "Settings",
                        mode="icon",
                        prefer_white_mask=use_white_mask,
                        crop_y_frac=(0.28, 0.88) if use_white_mask else (0.40, 0.62),
                    )
                    if cand is None:
                        continue
                    if first_home_seen_at is None:
                        first_home_seen_at = time.monotonic()
                    vis = check_home_visuals_ready(fpath) if wait_home_visuals > 0.0 else None
                    if color_px >= best_home_color_px or (vis is not None and vis["ready"]):
                        best_home_target = cand
                        best_home_frame = fpath
                        best_home_color_px = max(best_home_color_px, color_px)
                        best_home_visuals = vis
                        state["display"] = display
                        state["home_frame"] = str(fpath)
                        state["home_color_pixels"] = color_px
                        state["home_visuals_ready"] = vis
                    if color_px >= 30000:
                        if wait_home_visuals <= 0.0:
                            home_target = cand
                            state["display"] = display
                            state["home_frame"] = str(fpath)
                            state["home_color_pixels"] = color_px
                            state["phase"] = "tapping_settings"
                            flush()
                        else:
                            if first_visual_wait_at is None:
                                first_visual_wait_at = time.monotonic()
                            if vis is not None and (
                                vis["ready"] or (time.monotonic() - first_visual_wait_at) >= wait_home_visuals
                            ):
                                home_target = cand
                                state["display"] = display
                                state["home_frame"] = str(fpath)
                                state["home_color_pixels"] = color_px
                                state["home_visuals_ready"] = vis
                                state["phase"] = "tapping_settings"
                                flush()
                    break
                if home_target is not None:
                    break
            if (
                wait_home_visuals > 0.0
                and best_home_target is not None
                and best_home_frame is not None
                and first_visual_wait_at is not None
                and (time.monotonic() - first_visual_wait_at) >= wait_home_visuals
            ):
                home_target = best_home_target
                state["display"] = display
                state["home_frame"] = str(best_home_frame)
                state["home_color_pixels"] = best_home_color_px
                state["home_visuals_ready"] = best_home_visuals
                state["phase"] = "tapping_settings"
                flush()
                break
            if (
                wait_home_visuals <= 0.0
                and best_home_target is not None
                and best_home_frame is not None
                and first_home_seen_at is not None
                and (time.monotonic() - first_home_seen_at) >= home_stabilize_seconds
            ):
                home_target = best_home_target
                state["display"] = display
                state["home_frame"] = str(best_home_frame)
                state["home_color_pixels"] = best_home_color_px
                state["phase"] = "tapping_settings"
                flush()
                break
            wait_cap = 3.0
            if first_visual_wait_at is not None and wait_home_visuals > 0.0:
                wait_cap = min(
                    wait_cap,
                    max(0.05, wait_home_visuals - (time.monotonic() - first_visual_wait_at)),
                )
            elif first_home_seen_at is not None:
                wait_cap = min(
                    wait_cap,
                    max(0.05, home_stabilize_seconds - (time.monotonic() - first_home_seen_at)),
                )
            if _wait_for_manifest_change(
                manifest_path,
                manifest_stat,
                stop_event,
                timeout=wait_cap,
                poll_interval=0.05,
            ):
                break

        if home_target is None and best_home_target is not None and best_home_frame is not None and display:
            home_target = best_home_target
            state["display"] = display
            state["home_frame"] = str(best_home_frame)
            state["home_color_pixels"] = best_home_color_px
            state["phase"] = "tapping_settings"
            flush()

        if home_target is None or not display:
            state["phase"] = "failed_home_timeout"
            state["error"] = "Full-color Home Screen with Settings icon did not appear before timeout"
            flush()
            return

        if pre_tap_wait > 0 and stop_event.wait(pre_tap_wait):
            return
        tap1 = _send_qt_tap(tree, display, home_target, "Settings")
        state["taps"].append(tap1)
        state["phase"] = "waiting_settings"
        flush()

        # Stage 2: poll newly saved frames after Settings tap until "General" row appears.
        settings_target: dict | None = None
        settings_deadline = time.monotonic() + settings_timeout
        poll_idx = 0
        last_poll_trigger = 0.0
        seen_after_tap = {Path(state["home_frame"]).name} if state["home_frame"] else set()
        seen_settings_shas: set[str] = set()
        while not stop_event.is_set() and time.monotonic() < settings_deadline:
            manifest_stat = _manifest_stat_key(manifest_path)
            now = time.monotonic()
            if (now - last_poll_trigger) >= 0.75:
                poll_idx += 1
                (tree / "input-frame-trigger").write_text(f"Settings-poll-{poll_idx}")
                last_poll_trigger = now
            for row in reversed(_read_manifest_frames(tree)):
                fname = row.get("file")
                if not fname or fname in seen_after_tap:
                    continue
                if row.get("saved_unix", 0.0) < tap1["up_unix"]:
                    seen_after_tap.add(fname)
                    continue
                fpath = tree / "frames" / fname
                if not fpath.is_file():
                    continue
                seen_after_tap.add(fname)
                p_sha = row.get("payload_sha256")
                if isinstance(p_sha, str) and p_sha and p_sha in seen_settings_shas:
                    continue
                if isinstance(p_sha, str) and p_sha:
                    seen_settings_shas.add(p_sha)
                cand = find_tap_target_point(
                    fpath, "General", mode="text", crop_y_frac=(0.25, 0.60)
                )
                if cand is not None:
                    settings_target = cand
                    state["settings_frame"] = str(fpath)
                    state["phase"] = "tapping_general"
                    flush()
                    break
            if settings_target is not None:
                break
            wait_cap = max(
                0.05,
                min(
                    1.0,
                    settings_deadline - time.monotonic(),
                    0.75 - (time.monotonic() - last_poll_trigger),
                ),
            )
            if _wait_for_manifest_change(
                manifest_path,
                manifest_stat,
                stop_event,
                timeout=wait_cap,
                poll_interval=0.05,
            ):
                break

        if settings_target is None:
            state["phase"] = "failed_settings_timeout"
            state["error"] = "Settings screen containing General row did not appear after Settings tap"
            flush()
            return

        if settings_hold_seconds > 0 and stop_event.wait(settings_hold_seconds):
            return

        tap2 = _send_qt_tap(tree, display, settings_target, "General")
        state["taps"].append(tap2)
        state["phase"] = "waiting_general"
        flush()

        # Stage 3: wait and collect post-General frames to confirm continued rendering + OCR "About".
        general_deadline = time.monotonic() + general_wait
        g_poll = 0
        last_g_trigger = 0.0
        g_trigger_interval = 0.5 if adaptive_general else 10.0
        seen_general: set[str] = set()
        seen_general_shas: set[str] = set()
        about_found_at: float | None = None
        about_found_frame: Path | None = None
        while not stop_event.is_set() and time.monotonic() < general_deadline:
            manifest_stat = _manifest_stat_key(manifest_path)
            now = time.monotonic()
            if (now - last_g_trigger) >= g_trigger_interval:
                g_poll += 1
                (tree / "input-frame-trigger").write_text(f"General-poll-{g_poll}")
                last_g_trigger = now
            if adaptive_general:
                cur_post = [
                    row
                    for row in _read_manifest_frames(tree)
                    if row.get("saved_unix", 0.0) >= tap2["up_unix"]
                    and row.get("file")
                    and (tree / "frames" / row["file"]).is_file()
                ]
                if about_found_at is None:
                    for row in reversed(cur_post):
                        fname = row["file"]
                        if fname in seen_general:
                            continue
                        seen_general.add(fname)
                        p_sha = row.get("payload_sha256")
                        if isinstance(p_sha, str) and p_sha and p_sha in seen_general_shas:
                            continue
                        if isinstance(p_sha, str) and p_sha:
                            seen_general_shas.add(p_sha)
                        fpath = tree / "frames" / fname
                        if (
                            find_tap_target_point(
                                fpath,
                                "About",
                                mode="text",
                                crop_y_frac=(0.25, 0.85),
                            )
                            is not None
                        ):
                            about_found_at = time.monotonic()
                            about_found_frame = fpath
                            break
                if about_found_at is not None and (
                    len(cur_post) >= 2 or (time.monotonic() - about_found_at) >= 1.0
                ):
                    break
            remaining = general_deadline - time.monotonic()
            if remaining <= 0:
                break
            wait_cap = min(1.0, remaining)
            if adaptive_general and about_found_at is not None:
                wait_cap = min(wait_cap, max(0.05, 1.0 - (time.monotonic() - about_found_at)))
            if _wait_for_manifest_change(
                manifest_path,
                manifest_stat,
                stop_event,
                timeout=wait_cap,
                poll_interval=0.05,
            ):
                break

        post_frames = [
            row
            for row in _read_manifest_frames(tree)
            if row.get("saved_unix", 0.0) >= tap2["up_unix"]
            and row.get("file")
            and (tree / "frames" / row["file"]).is_file()
        ]
        state["general_frames"] = [
            {
                "file": row["file"],
                "sequence": row.get("sequence"),
                "payload_sha256": row.get("payload_sha256"),
                "saved_unix": row.get("saved_unix"),
            }
            for row in post_frames
        ]
        if post_frames:
            latest_gen = tree / "frames" / post_frames[-1]["file"]
            words = (
                _ocr_frame_words(about_found_frame, crop_y_frac=(0.25, 0.85))
                if about_found_frame is not None
                else _ocr_frame_words(latest_gen)
            )
            state["general_ocr_words"] = words
            words_lower = {w.lower() for w in words}
            settings_payload = None
            for row in _read_manifest_frames(tree):
                if state["settings_frame"] and row.get("file") == Path(state["settings_frame"]).name:
                    settings_payload = row.get("payload_sha256")
                    break
            distinct_payloads = {
                row.get("payload_sha256")
                for row in post_frames
                if row.get("payload_sha256")
            }
            changed_from_settings = any(
                p != settings_payload for p in distinct_payloads
            )
            state["passed"] = bool(
                ("about" in words_lower) or (changed_from_settings and bool(distinct_payloads))
            )
            state["phase"] = "passed" if state["passed"] else "failed_general_verification"
        else:
            state["phase"] = "failed_no_general_frames"
            state["error"] = "No post-General frames captured"

        if state["passed"] and general_hold_seconds > 0 and stop_event.wait(general_hold_seconds):
            return

        if state["passed"] and return_to_home and not stop_event.is_set():
            from tools import record_step6_video

            # Stage 4: return to Settings root (left-edge swipe first, then top-left tap fallback).
            state["phase"] = "returning_settings"
            flush()

            def _is_settings_root(fpath: Path) -> bool:
                root_words = {
                    w.strip().lower()
                    for w in _ocr_frame_words(fpath, crop_y_frac=(0.25, 0.78))
                }
                return bool(root_words & {"accessibility", "standby", "camera"})

            back_frame: Path | None = None
            back_unix: float | None = None
            back_method: str | None = None
            swipe_back = record_step6_video.send_qt_swipe(
                tree,
                display,
                (0.015, 0.50),
                (0.78, 0.50),
                "Back-to-Settings-swipe",
                steps=14,
                duration_s=0.24,
            )
            state["taps"].append(swipe_back)
            back_frame, back_unix, _ = _poll_manifest_predicate(
                tree,
                manifest_path,
                stop_event,
                since_unix=swipe_back["up_unix"],
                timeout=6.0,
                trigger_prefix="BackSettings-swipe",
                predicate=_is_settings_root,
            )
            if back_frame is not None:
                back_method = "edge_swipe"
            elif not stop_event.is_set():
                tap_back = _send_qt_tap(
                    tree,
                    display,
                    record_step6_video.norm_to_qt_point(0.085, 0.083),
                    "Back-to-Settings-tap",
                )
                state["taps"].append(tap_back)
                back_frame, back_unix, _ = _poll_manifest_predicate(
                    tree,
                    manifest_path,
                    stop_event,
                    since_unix=tap_back["up_unix"],
                    timeout=3.5,
                    trigger_prefix="BackSettings-tap",
                    predicate=_is_settings_root,
                )
                if back_frame is not None:
                    back_method = "tap"

            state["back_to_settings"] = {
                "passed": bool(back_frame),
                "method": back_method,
                "frame": str(back_frame) if back_frame else None,
                "matched_unix": back_unix,
            }
            if back_frame is None:
                state["passed"] = False
                state["phase"] = "failed_back_to_settings"
                state["error"] = "Settings root did not reappear after Back from General"
            else:
                if back_hold_seconds > 0:
                    stop_event.wait(back_hold_seconds)

                if not stop_event.is_set():
                    # Stage 5: press Hardware Home button first, with bottom-edge swipe fallback.
                    state["phase"] = "returning_home"
                    flush()

                    def _check_returned_home(fpath: Path) -> int | None:
                        color_px, faded_in = _inspect_home_frame(fpath)
                        if color_px < 500_000 or not faded_in:
                            return None
                        if (
                            find_tap_target_point(
                                fpath,
                                "Settings",
                                mode="icon",
                                crop_y_frac=(0.40, 0.62),
                            )
                            is None
                        ):
                            return None
                        return color_px

                    home_frame: Path | None = None
                    home_unix: float | None = None
                    home_px: int | None = None
                    home_method: str | None = None

                    home_btn = record_step6_video.send_qt_key_combo(
                        tree,
                        display,
                        [],
                        "Home",
                        "Back-to-Home-home-button",
                    )
                    state["taps"].append(home_btn)
                    home_frame, home_unix, home_px = _poll_manifest_predicate(
                        tree,
                        manifest_path,
                        stop_event,
                        since_unix=home_btn["up_unix"],
                        timeout=6.0,
                        trigger_prefix="Back-to-Home-home-button",
                        predicate=_check_returned_home,
                    )
                    if home_frame is not None:
                        home_method = "home_button"
                    elif not stop_event.is_set():
                        swipe_home = record_step6_video.send_qt_swipe(
                            tree,
                            display,
                            (0.50, 0.996),
                            (0.50, 0.35),
                            "Back-to-Home-swipe",
                            steps=22,
                            duration_s=0.38,
                        )
                        state["taps"].append(swipe_home)
                        home_frame, home_unix, home_px = _poll_manifest_predicate(
                            tree,
                            manifest_path,
                            stop_event,
                            since_unix=swipe_home["up_unix"],
                            timeout=3.5,
                            trigger_prefix="Back-to-Home-swipe",
                            predicate=_check_returned_home,
                        )
                        if home_frame is not None:
                            home_method = "Back-to-Home-swipe"

                    state["back_to_home"] = {
                        "passed": bool(home_frame),
                        "method": home_method,
                        "frame": str(home_frame) if home_frame else None,
                        "home_color_pixels": home_px,
                        "matched_unix": home_unix,
                    }
                    if home_frame is None:
                        state["passed"] = False
                        state["phase"] = "failed_back_to_home"
                        state["error"] = "Home Screen did not reappear after Home button / swipe from Settings"
                    else:
                        if home_end_hold_seconds > 0:
                            stop_event.wait(home_end_hold_seconds)
                        state["phase"] = "passed"

        if state["passed"] and on_before_finish is not None:
            on_before_finish(state)
        if on_stop_video is not None and (state["passed"] or return_to_home):
            on_stop_video()
        flush()
        if (state["passed"] or return_to_home) and not (tree / "finish").exists():
            (tree / "finish").touch()
    except BaseException as exc:
        state["phase"] = "error"
        state["error"] = repr(exc)
        if on_stop_video is not None:
            on_stop_video()
        flush()
        if not (tree / "finish").exists():
            (tree / "finish").touch()
    finally:
        if on_stop_video is not None:
            on_stop_video()
        _OCR_TSV_CACHE_VAR.reset(ocr_cache_token)


def _start_vulkan_host(
    vulkan_host_bin: Path,
    sock_path: Path,
    cache_dir: Path,
    log_path: Path,
    vk_icd: str = DEFAULT_VK_ICD,
    lp_threads: int | None = None,
    quiet: bool = False,
    frame_trace: bool = False,
) -> tuple[subprocess.Popen, object]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    if sock_path.exists():
        sock_path.unlink()
    log_file = log_path.open("w", encoding="utf-8")
    env = build_vulkan_host_env(vk_icd=vk_icd, lp_threads=lp_threads)
    if frame_trace:
        env["XSIM_FRAME_TRACE"] = "1"
    cmd = [
        str(vulkan_host_bin),
        "--socket",
        str(sock_path),
        "--cache-dir",
        str(cache_dir),
    ]
    if quiet:
        cmd.append("--quiet")
    if frame_trace:
        cmd.append("--frame-trace")
    proc = subprocess.Popen(
        cmd,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=env,
    )
    return proc, log_file


def _wait_vulkan_host_ready(
    proc: subprocess.Popen,
    log_path: Path,
    timeout_seconds: float = 20.0,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            tail = log_path.read_text(errors="replace")[-2000:] if log_path.exists() else ""
            raise RuntimeError(
                f"metal-vulkan-host exited early with code {proc.returncode}: {tail}"
            )
        if log_path.exists() and "metal-vulkan-host ready " in log_path.read_text(errors="replace"):
            return
        time.sleep(0.1)
    tail = log_path.read_text(errors="replace")[-2000:] if log_path.exists() else ""
    raise TimeoutError(f"Timed out after {timeout_seconds:.0f}s waiting for metal-vulkan-host ready: {tail}")


def _start_mdns_bridge(
    bridge_bin: Path,
    sock_path: Path,
    log_path: Path,
    *,
    container: str = DEFAULT_CONTAINER,
) -> subprocess.Popen:
    sock_path.parent.mkdir(parents=True, exist_ok=True)
    if sock_path.exists() or sock_path.is_symlink():
        try:
            sock_path.unlink()
        except PermissionError:
            subprocess.run(
                ["docker", "exec", "--user", "root", container, "rm", "-f", str(sock_path)],
                check=True,
            )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("", encoding="utf-8")
    return subprocess.Popen(
        [
            str(bridge_bin),
            "--socket",
            str(sock_path),
            "--log",
            str(log_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )


def _wait_mdns_bridge_ready(
    proc: subprocess.Popen,
    log_path: Path,
    sock_path: Path,
    timeout_seconds: float = 10.0,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            err_text = proc.stderr.read() if proc.stderr is not None else ""
            tail = log_path.read_text(errors="replace")[-2000:] if log_path.exists() else ""
            raise RuntimeError(
                f"xsim_mdns_bridge exited early with code {proc.returncode}: {err_text} {tail}".strip()
            )
        if (
            log_path.exists()
            and "xsim-mdns-bridge ready " in log_path.read_text(errors="replace")
            and sock_path.is_socket()
        ):
            return
        time.sleep(0.05)
    tail = log_path.read_text(errors="replace")[-2000:] if log_path.exists() else ""
    raise TimeoutError(f"Timed out after {timeout_seconds:.0f}s waiting for xsim_mdns_bridge ready: {tail}")


_CONTAINER_VALIDATE_COMPOSITION_SCRIPT = """
import hashlib, json, plistlib, sys
from pathlib import Path

cfg = json.loads(sys.argv[1])
root = Path(cfg["root"])
runtime_job_dirs = tuple(cfg["runtime_job_dirs"])
original_labels = set(cfg["original_labels"])
adapter_labels = set(cfg.get("adapter_labels") or ())
quiet_os_log = bool(cfg.get("quiet_os_log", False))

def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def resolve_job(runtime_root, label):
    filename = label + ".plist"
    for rel_dir in runtime_job_dirs:
        candidate = Path(runtime_root) / rel_dir / filename
        if candidate.exists() or candidate.is_symlink():
            return candidate
    return Path(runtime_root) / runtime_job_dirs[0] / filename

for subdir, labels in (("configuration", cfg["service_labels"]), ("ui-configuration", cfg["ui_labels"])):
    config = root / subdir
    assert {p.stem for p in (config / "jobs").glob("*.plist")} == set(labels), (subdir, labels)
    manifest = json.loads((config / "manifest.json").read_text())
    for name, digest in manifest["generated_files"].items():
        assert sha(config / name) == digest, name
    for p in config.rglob("*"):
        if p.is_file():
            assert b"OS_ACTIVITY_DT_MODE" not in p.read_bytes(), str(p)
    for label in labels:
        if label in original_labels:
            path = config / "jobs" / (label + ".plist")
            original = resolve_job(manifest["runtime_root"], label)
            assert path.is_symlink() and not path.readlink().is_absolute(), str(path)
            assert path.resolve() == original.resolve(), (path, original)
            assert sha(path) == sha(original), str(path)
            continue
        if label in adapter_labels:
            path = config / "jobs" / (label + ".plist")
            assert path.is_file() and not path.is_symlink(), str(path)
            data = plistlib.loads(path.read_bytes())
            assert data.get("Label") == label, (path, data.get("Label"))
            assert data.get("RootedSimulatorPath") is True, str(path)
            continue
        env = plistlib.loads((config / "jobs" / (label + ".plist")).read_bytes())["EnvironmentVariables"]
        if not quiet_os_log:
            assert env["ACTIVITY_LOG_STDERR"] == "1"
        assert env["DYLD_INSERT_LIBRARIES"]
        assert env["XSIM_RUNTIME_HOST_INIT"] == ("0" if config.name == "configuration" else "1")
""".strip()


def resolve_trace_targeting(
    target_prog: str | None = None,
    enable_backboardd_metal: bool = False,
    service_name: str | None = None,
    *,
    tap_settings: bool = False,
    stage_widgets: bool = False,
    stage_wallpaper: bool = False,
) -> tuple[str, str]:
    base_target = (
        target_prog
        if target_prog is not None
        else (
            "backboardd,iconservicesagent,SpringBoard"
            if enable_backboardd_metal
            else "iconservicesagent"
        )
    )
    resolved_service = (
        service_name
        if service_name
        else ("com.apple.metal.simulator" if enable_backboardd_metal else METAL_SERVICE_NAME)
    )
    if base_target == "":
        return "", resolved_service
    tokens = [tok.strip() for tok in base_target.split(",") if tok.strip()]
    extra_groups: list[tuple[str, ...]] = []
    if tap_settings:
        extra_groups.append(("Preferences",))
    if stage_widgets:
        extra_groups.append(WIDGET_TARGET_PROGS)
    if stage_wallpaper:
        extra_groups.append(WALLPAPER_TARGET_PROGS)
    for group in extra_groups:
        for prog in group:
            if prog not in tokens:
                tokens.append(prog)
    return ",".join(tokens), resolved_service


_CONTAINER_BOOT_PROFILER_SCRIPT = r"""
import json, os, select, sys, time

INTERVAL = float(os.environ.get("XSIM_PROFILE_INTERVAL", "0.25"))
MAX_SECONDS = float(os.environ.get("XSIM_PROFILE_MAX_SECONDS", "900"))
START_MONO = time.monotonic()
SELF_PID = os.getpid()
CLK_TCK = os.sysconf("SC_CLK_TCK")


def _should_stop(wait_s):
    if time.monotonic() - START_MONO >= MAX_SECONDS:
        return True
    wait_s = max(0.0, float(wait_s))
    try:
        readable, _, _ = select.select([0], [], [], wait_s)
    except (OSError, ValueError):
        if wait_s > 0:
            time.sleep(wait_s)
        return False
    if readable:
        try:
            chunk = os.read(0, 64)
        except OSError:
            return True
        if not chunk or b"stop" in chunk:
            return True
    return False


def sample():
    procs = []
    now = time.time()
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        pid = int(name)
        if pid == SELF_PID:
            continue
        try:
            with open(f"/proc/{name}/stat", "r", errors="replace") as fh:
                stat_raw = fh.read()
            lp = stat_raw.find("(")
            rp = stat_raw.rfind(")")
            if lp < 0 or rp < 0:
                continue
            comm = stat_raw[lp + 1 : rp]
            fields = stat_raw[rp + 2 :].split()
            if len(fields) <= 19:
                continue
            state = fields[0]
            ppid = int(fields[1])
            utime = int(fields[11])
            stime = int(fields[12])
            starttime = int(fields[19])
            with open(f"/proc/{name}/cmdline", "rb") as fh:
                cmd_raw = fh.read(256)
            cmd = cmd_raw.replace(b"\x00", b" ").decode("utf-8", "replace").strip()[:160]
        except OSError:
            continue
        rchar = None
        syscr = None
        try:
            with open(f"/proc/{name}/io", "r", errors="replace") as fh:
                for line in fh:
                    if line.startswith("rchar:"):
                        rchar = int(line.split(":", 1)[1].strip())
                    elif line.startswith("syscr:"):
                        syscr = int(line.split(":", 1)[1].strip())
        except OSError:
            pass
        procs.append(
            {
                "pid": pid,
                "ppid": ppid,
                "start": starttime,
                "comm": comm,
                "cmd": cmd,
                "state": state,
                "utime": utime,
                "stime": stime,
                "rchar": rchar,
                "syscr": syscr,
            }
        )
    return {"t_unix": now, "clk_tck": CLK_TCK, "procs": procs}


while True:
    if _should_stop(0.0):
        break
    t0 = time.monotonic()
    try:
        print(json.dumps(sample(), separators=(",", ":")), flush=True)
    except BrokenPipeError:
        break
    dt = INTERVAL - (time.monotonic() - t0)
    if _should_stop(dt):
        break
""".strip()


def _start_container_boot_profiler(
    container: str,
    evidence_dir: Path,
    *,
    interval_seconds: float = 0.25,
) -> tuple[subprocess.Popen, object, Path]:
    """Start one background container /proc sampler streaming JSON lines into evidence_dir."""
    evidence_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = evidence_dir / "boot-profile.jsonl"
    out_fh = jsonl_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            "docker",
            "exec",
            "-i",
            "--user",
            "root",
            "-e",
            f"XSIM_PROFILE_INTERVAL={interval_seconds}",
            container,
            "python3",
            "-B",
            "-u",
            "-c",
            _CONTAINER_BOOT_PROFILER_SCRIPT,
        ],
        stdin=subprocess.PIPE,
        stdout=out_fh,
        stderr=subprocess.PIPE,
    )
    return proc, out_fh, jsonl_path


def _stop_container_boot_profiler(
    proc: subprocess.Popen | None,
    out_fh: object | None,
) -> None:
    """Terminate the background /proc sampler cleanly and close its output file."""
    if proc is not None:
        if proc.stdin is not None:
            try:
                proc.stdin.write(b"stop\n")
                proc.stdin.flush()
            except (BrokenPipeError, OSError):
                pass
            try:
                proc.stdin.close()
            except OSError:
                pass
        if proc.poll() is None:
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        if proc.stderr is not None:
            proc.stderr.close()
    if out_fh is not None:
        out_fh.flush()
        out_fh.close()


def summarize_boot_profile(
    jsonl_path: Path,
    summary_path: Path | None = None,
    *,
    phases: list[tuple[str, float, float]] | None = None,
    evidence_dir: Path | None = None,
) -> dict:
    """Aggregate boot-profile.jsonl samples into CPU, I/O, xpcproxy_sim, and per-phase summaries."""
    jsonl_path = Path(jsonl_path)
    samples: list[dict] = []
    if jsonl_path.is_file():
        for raw_line in jsonl_path.read_text(errors="replace").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(rec, dict) and isinstance(rec.get("procs"), list):
                samples.append(rec)

    if not samples:
        empty = {
            "sample_count": 0,
            "t_start": None,
            "t_end": None,
            "duration_seconds": 0.0,
            "top_by_cpu": [],
            "top_by_rchar": [],
            "top_by_wall": [],
            "xpcproxy_sim": {
                "spawn_count": 0,
                "total_cpu_seconds": 0.0,
                "total_wall_seconds": 0.0,
                "max_wall_seconds": 0.0,
                "avg_wall_seconds": 0.0,
            },
            "phases": [],
        }
        if summary_path is not None:
            summary_path.write_text(json.dumps(empty, indent=2) + "\n")
        return empty

    t_start = float(samples[0]["t_unix"])
    t_end = float(samples[-1]["t_unix"])
    clk_tck = int(samples[0].get("clk_tck") or 100)
    sample_interval = (
        max(0.05, (t_end - t_start) / max(1, len(samples) - 1))
        if len(samples) > 1
        else 0.25
    )

    proc_stats: dict[tuple[int, int], dict] = {}
    first_launchd_sim_t: float | None = None
    for s_idx, s in enumerate(samples):
        t_u = float(s["t_unix"])
        s_clk = int(s.get("clk_tck") or clk_tck)
        for p in s["procs"]:
            key = (int(p["pid"]), int(p["start"]))
            comm = str(p.get("comm") or "")
            cmd = str(p.get("cmd") or "")
            ticks = int(p.get("utime") or 0) + int(p.get("stime") or 0)
            rchar = p.get("rchar")
            syscr = p.get("syscr")
            if first_launchd_sim_t is None and ("launchd_sim" in comm or "launchd_sim" in cmd):
                first_launchd_sim_t = t_u
            entry = proc_stats.get(key)
            if entry is None:
                entry = {
                    "pid": key[0],
                    "ppid": int(p.get("ppid") or 0),
                    "start": key[1],
                    "comm": comm,
                    "cmd": cmd,
                    "clk_tck": s_clk,
                    "first_sample_idx": s_idx,
                    "first_seen": t_u,
                    "last_seen": t_u,
                    "samples": 1,
                    "first_ticks": ticks,
                    "last_ticks": ticks,
                    "max_rchar": int(rchar) if rchar is not None else 0,
                    "max_syscr": int(syscr) if syscr is not None else 0,
                    "timeline": [(t_u, ticks)],
                }
                proc_stats[key] = entry
            else:
                if not entry["cmd"] and cmd:
                    entry["cmd"] = cmd
                entry["last_seen"] = t_u
                entry["samples"] += 1
                entry["last_ticks"] = ticks
                if rchar is not None and int(rchar) > entry["max_rchar"]:
                    entry["max_rchar"] = int(rchar)
                if syscr is not None and int(syscr) > entry["max_syscr"]:
                    entry["max_syscr"] = int(syscr)
                entry["timeline"].append((t_u, ticks))

    records: list[dict] = []
    xpc_entries: list[dict] = []
    for entry in proc_stats.values():
        ct = max(1, int(entry["clk_tck"]))
        # Processes spawned after sample 0 include CPU accumulated before first sample.
        cpu_ticks = (
            entry["last_ticks"]
            if entry["first_sample_idx"] > 0
            else max(0, entry["last_ticks"] - entry["first_ticks"])
        )
        cpu_s = round(cpu_ticks / ct, 3)
        cum_cpu_s = round(entry["last_ticks"] / ct, 3)
        wall_s = round(max(sample_interval, entry["last_seen"] - entry["first_seen"]), 3)
        item = {
            "pid": entry["pid"],
            "ppid": entry["ppid"],
            "comm": entry["comm"],
            "cmd": entry["cmd"],
            "cpu_seconds": cpu_s,
            "cumulative_cpu_seconds": cum_cpu_s,
            "wall_seconds": wall_s,
            "samples": entry["samples"],
            "spawned_during_run": entry["first_sample_idx"] > 0,
            "first_seen_offset_s": round(entry["first_seen"] - t_start, 3),
            "last_seen_offset_s": round(entry["last_seen"] - t_start, 3),
            "max_rchar": entry["max_rchar"],
            "max_syscr": entry["max_syscr"],
        }
        records.append(item)
        if entry["comm"] == "xpcproxy_sim" or "xpcproxy_sim" in entry["cmd"]:
            xpc_entries.append(item)

    if phases is None:
        inferred: list[tuple[str, float, float]] = []
        p_start = t_start
        p_end = t_end
        tap_settings_t: float | None = None
        tap_general_t: float | None = None
        if evidence_dir is not None:
            pl_path = evidence_dir / "passive-lifecycle.json"
            if pl_path.is_file():
                try:
                    pl = json.loads(pl_path.read_text())
                    if pl.get("started_unix"):
                        p_start = float(pl["started_unix"])
                    if pl.get("finished_unix"):
                        p_end = float(pl["finished_unix"])
                except (OSError, json.JSONDecodeError, ValueError):
                    pass
            is_path = evidence_dir / "interactive-settings.json"
            if is_path.is_file():
                try:
                    iset = json.loads(is_path.read_text())
                    for tap in iset.get("taps") or ():
                        step = tap.get("step")
                        ts = tap.get("down_unix") or tap.get("up_unix")
                        if step == "Settings" and ts:
                            tap_settings_t = float(ts)
                        elif step == "General" and ts:
                            tap_general_t = float(ts)
                except (OSError, json.JSONDecodeError, ValueError):
                    pass
        t_ld = first_launchd_sim_t or p_start
        t_home = tap_settings_t or p_end
        t_set = tap_general_t or p_end
        if t_ld > p_start:
            inferred.append(("0->launchd_sim", p_start, t_ld))
        if t_home > t_ld:
            inferred.append(("launchd_sim->Home ready", t_ld, t_home))
        if tap_settings_t is not None and t_set > t_home:
            inferred.append(("Settings tap->Settings ready", t_home, t_set))
        if tap_general_t is not None and p_end > t_set:
            inferred.append(("General tap->General ready", t_set, p_end))
        if not inferred:
            inferred.append(("full_run", t_start, t_end))
        phases = inferred

    phase_summaries: list[dict] = []
    for p_name, w0, w1 in phases:
        active: list[dict] = []
        for entry in proc_stats.values():
            tl = entry["timeline"]
            if entry["last_seen"] < w0 or entry["first_seen"] > w1:
                continue
            in_win = [pt for pt in tl if w0 <= pt[0] <= w1]
            if not in_win:
                continue
            before = [pt[1] for pt in tl if pt[0] < w0]
            base_ticks = before[-1] if before else (0 if entry["first_sample_idx"] > 0 else in_win[0][1])
            gained_ticks = max(0, in_win[-1][1] - base_ticks)
            active.append(
                {
                    "pid": entry["pid"],
                    "comm": entry["comm"],
                    "cmd": entry["cmd"],
                    "cpu_seconds": round(gained_ticks / max(1, int(entry["clk_tck"])), 3),
                    "samples_in_phase": len(in_win),
                }
            )
        active.sort(key=lambda r: (-r["cpu_seconds"], -r["samples_in_phase"], r["pid"]))
        phase_summaries.append(
            {
                "name": p_name,
                "duration_seconds": round(max(0.0, w1 - w0), 3),
                "top_processes": active[:10],
            }
        )

    spawned_only = [r for r in records if r["spawned_during_run"]]
    top_wall_pool = spawned_only if spawned_only else records
    xpc_count = len(xpc_entries)
    xpc_total_cpu = round(sum(x["cpu_seconds"] for x in xpc_entries), 3)
    xpc_total_wall = round(sum(x["wall_seconds"] for x in xpc_entries), 3)
    xpc_max_wall = round(max((x["wall_seconds"] for x in xpc_entries), default=0.0), 3)
    summary = {
        "sample_count": len(samples),
        "t_start": t_start,
        "t_end": t_end,
        "duration_seconds": round(max(0.0, t_end - t_start), 3),
        "unique_processes": len(records),
        "spawned_processes": len(spawned_only),
        "top_by_cpu": sorted(records, key=lambda r: (-r["cpu_seconds"], -r["wall_seconds"]))[:20],
        "top_by_rchar": sorted(records, key=lambda r: (-r["max_rchar"], -r["max_syscr"]))[:15],
        "top_by_wall": sorted(top_wall_pool, key=lambda r: (-r["wall_seconds"], -r["cpu_seconds"]))[:15],
        "xpcproxy_sim": {
            "spawn_count": xpc_count,
            "total_cpu_seconds": xpc_total_cpu,
            "total_wall_seconds": xpc_total_wall,
            "max_wall_seconds": xpc_max_wall,
            "avg_wall_seconds": round(xpc_total_wall / xpc_count, 3) if xpc_count else 0.0,
        },
        "phases": phase_summaries,
    }
    if summary_path is not None:
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def run_boot_trace(
    tree: Path = DEFAULT_TREE,
    build: Path = DEFAULT_BUILD,
    step2_build: Path = DEFAULT_STEP2_BUILD,
    evidence_dir: Path = DEFAULT_EVIDENCE,
    container: str = DEFAULT_CONTAINER,
    target_prog: str | None = None,
    settle_seconds: float = 45.0,
    max_seconds: float = 600.0,
    clean: bool = False,
    enable_vulkan_host: bool = False,
    vulkan_host_bin: Path = DEFAULT_VULKAN_HOST_BIN,
    m2v_cache_dir: Path = DEFAULT_M2V_CACHE_DIR,
    metal_version: int = 3,
    enable_backboardd_metal: bool = False,
    service_name: str | None = None,
    vk_icd: str = DEFAULT_VK_ICD,
    lp_threads: int | None = None,
    enable_dumps: bool = True,
    tap_settings: bool = False,
    stage_widgets: bool = False,
    stage_wallpaper: bool = False,
    stage_dasd: bool = False,
    extra_original_jobs: str | None = None,
    enable_networking_l2: bool = False,
    networking_l2_snapshot: Path = DEFAULT_NETWORKING_L2_SNAPSHOT,
    metal_fast: bool = False,
    vulkan_verbose: bool = False,
    frame_trace: bool = False,
    seed_icons_cache: Path | None = None,
    diag_stderr_progs: str = "",
    quiet_os_log: bool = False,
    os_activity_debug: bool = False,
    adaptive_general: bool = False,
    pre_tap_wait: float | None = None,
    general_wait: float | None = None,
    reseed_lsd: bool = False,
    seed_lsd_store: Path | None = None,
    seed_poster_store: Path | None = None,
    seed_sample_content: Path | None = None,
    dyld_shared_cache_dir: Path | None = None,
    reuse_tree: bool = False,
    wait_home_visuals: float = 0.0,
    profile_boot: bool = False,
    settings_hold_seconds: float = 0.0,
    general_hold_seconds: float = 0.0,
    return_to_home: bool = False,
    back_hold_seconds: float = 2.0,
    home_end_hold_seconds: float = 2.5,
    record_video: Path | None = None,
    host_kit: Path | None = None,
    custom_interactive_worker: Callable[
        [Path, threading.Event, Callable[[dict], None] | None], None
    ] | None = None,
) -> dict:
    tree = Path(tree)
    build = Path(build)
    controller = build / "controller"
    step2_build = Path(step2_build)
    evidence_dir = Path(evidence_dir)
    vulkan_host_bin = Path(vulkan_host_bin)
    m2v_cache_dir = Path(m2v_cache_dir)
    resolved_host_kit: Path | None = None
    if host_kit is not None:
        resolved_host_kit = Path(host_kit).resolve()
        if not (resolved_host_kit / "snapshot.json").is_file():
            raise FileNotFoundError(f"Missing host-kit snapshot.json: {resolved_host_kit}")
    if clean and reuse_tree:
        raise ValueError("Cannot combine --clean and --reuse-tree")
    if reseed_lsd and seed_lsd_store is not None:
        raise ValueError("Cannot combine --reseed-lsd and --seed-lsd-store")
    if seed_poster_store is not None:
        _validate_seed_poster_store_dir(seed_poster_store)
    if seed_sample_content is not None:
        _validate_seed_sample_content_dir(seed_sample_content)
    if dyld_shared_cache_dir is not None:
        _validate_dyld_shared_cache_dir(dyld_shared_cache_dir)
    trim_self = bool(metal_fast and dyld_shared_cache_dir is not None)
    resolved_pre_tap_wait = (
        pre_tap_wait
        if pre_tap_wait is not None
        else (0.05 if (metal_fast and adaptive_general) else (0.25 if adaptive_general else 5.0))
    )
    resolved_general_wait = general_wait if general_wait is not None else 75.0
    diag_progs = _normalize_diag_progs(diag_stderr_progs)
    diag_dylib = step2_build / "XsimDiagStderrSim.dylib"
    if diag_progs and not diag_dylib.is_file():
        raise FileNotFoundError(f"Missing diagnostic stderr dylib: {diag_dylib}")
    step6_labels = collect_step6_original_jobs(
        stage_widgets=stage_widgets,
        stage_wallpaper=stage_wallpaper,
        stage_dasd=stage_dasd,
        extra_original_jobs=extra_original_jobs,
    )
    networking_l2_snapshot = Path(networking_l2_snapshot)
    adapter_labels: list[str] = []
    verified_l2_snapshot: dict | None = None
    mdns_sock_path: Path | None = None
    if enable_networking_l2:
        verified_l2_snapshot = verify_networking_l2_snapshot(networking_l2_snapshot)
        for lbl in NETWORKING_L2_ORIGINAL_JOBS:
            if lbl not in step6_labels:
                step6_labels.append(lbl)
        adapter_labels.append(CONFIGD_HOST_ADAPTER_LABEL)
        mdns_sock_path = tree / "mdns.sock"
        mdns_sock_bytes = len(os.fsencode(mdns_sock_path.resolve()))
        if mdns_sock_bytes > 103:
            raise ValueError(
                f"mDNSResponder socket path is {mdns_sock_bytes} bytes; "
                f"max AF_UNIX sun_path is 103 bytes: {mdns_sock_path}"
            )
    resolved_target, resolved_service = resolve_trace_targeting(
        target_prog=target_prog,
        enable_backboardd_metal=enable_backboardd_metal,
        service_name=service_name,
        tap_settings=tap_settings,
        stage_widgets=stage_widgets,
        stage_wallpaper=stage_wallpaper,
    )

    sock_path: Path | None = None
    guest_sock: str | None = None
    if enable_vulkan_host:
        if not vulkan_host_bin.is_file():
            raise FileNotFoundError(f"Missing metal-vulkan-host binary: {vulkan_host_bin}")
        sock_path = tree / "mvh.sock"
        guest_sock = validate_guest_socket_path(sock_path)

    subprocess.run(
        [sys.executable, str(Path(__file__).resolve().parent / "disk_floor.py")],
        check=True,
    )

    ps = subprocess.run(
        ["docker", "exec", container, "ps", "-eo", "pid,uid,stat,args"],
        capture_output=True,
        text=True,
        check=True,
    )
    live_conflicts = [
        line
        for line in ps.stdout.splitlines()
        if any(tok in line for tok in (" darlingserver ", " /sbin/launchd", " launchd_sim", " metal-sim-server"))
        and " Z " not in f" {line} "
        and "<defunct>" not in line
    ]
    if live_conflicts:
        raise RuntimeError(f"Container {container} still has live Darling processes: {live_conflicts}")

    reuse_info: dict | None = None
    if reuse_tree:
        reuse_info = prepare_reused_boot_tree(
            tree,
            build,
            container=container,
            quiet_os_log=quiet_os_log,
            os_activity_debug=os_activity_debug,
            step6_labels=step6_labels,
            enable_networking_l2=enable_networking_l2,
            dyld_shared_cache_dir=dyld_shared_cache_dir,
            trim_self_inserts=trim_self,
        )
        prep_stdout = json.dumps(reuse_info)
    else:
        if tree.exists():
            if not clean:
                raise ValueError(f"Tree {tree} already exists; pass --clean to replace it")
            subprocess.run(["docker", "exec", "--user", "root", container, "rm", "-rf", str(tree)], check=True)

        prep_cmd = [
            "docker",
            "exec",
            "--user",
            "root",
            "-e",
            f"XSIM_DISPLAY_CONTAINER={container}",
        ]
        if quiet_os_log:
            prep_cmd.extend(["-e", "XSIM_QUIET_OS_LOG=1"])
        prep_cmd.extend(
            [
                "--workdir",
                str(controller),
                container,
                "python3",
                "-B",
                "-m",
                "tools.prepare_clean_boot",
                str(build),
                str(tree),
            ]
        )
        prep = subprocess.run(prep_cmd, capture_output=True, text=True)
        if prep.returncode:
            if prep.stdout:
                print(prep.stdout, file=sys.stderr, flush=True)
            if prep.stderr:
                print(prep.stderr, file=sys.stderr, flush=True)
            prep.check_returncode()
        prep_stdout = prep.stdout

    reseed_lsd_removed = reseed_lsd_in_tree(tree, container=container) if reseed_lsd else []
    seed_lsd_info = (
        seed_lsd_store_dir(tree, seed_lsd_store, container=container)
        if seed_lsd_store is not None
        else None
    )
    seed_poster_info = (
        seed_poster_store_dir(tree, seed_poster_store, container=container)
        if seed_poster_store is not None
        else None
    )
    seed_sample_info = (
        seed_sample_content_dir(tree, seed_sample_content, container=container)
        if seed_sample_content is not None and not reuse_tree
        else None
    )
    step6_info = stage_original_jobs_in_tree(tree, step6_labels) if step6_labels else None
    configd_host_info = (
        stage_configd_host_adapter_in_tree(tree, networking_l2_snapshot)
        if enable_networking_l2
        else None
    )
    seed_info = (
        seed_icons_cache_dir(tree, seed_icons_cache, container=container)
        if seed_icons_cache is not None
        else None
    )
    iokitd_info = (
        reuse_info["iokitd_suppressed"]
        if reuse_info is not None and seed_icons_cache is None
        else suppress_iokitd_override(tree, container=container)
    )

    metal_dylib = step2_build / "XsimMetalHostSim.dylib"
    shmem_candidate = step2_build / "XsimXPCShmemSim.dylib"
    xpc_shmem_dylib = shmem_candidate if shmem_candidate.is_file() else None
    host_init_candidate = step2_build / "XsimRuntimeHostInitSim.dylib"
    runtime_host_init_dylib = host_init_candidate if host_init_candidate.is_file() else None
    iosurface_host_candidate = step2_build / "XsimIOSurfaceHostSim.dylib"
    iosurface_host_dylib = iosurface_host_candidate if iosurface_host_candidate.is_file() else None
    patch_info = patch_boot_config_for_metal(
        tree,
        metal_dylib,
        target_prog=resolved_target,
        enable_backboardd_metal=enable_backboardd_metal,
        diag_stderr_dylib=diag_dylib if diag_progs else None,
        diag_stderr_progs=diag_progs,
        xpc_shmem_dylib=xpc_shmem_dylib,
        runtime_host_init_dylib=runtime_host_init_dylib,
        iosurface_host_dylib=iosurface_host_dylib,
        dyld_shared_cache_dir=dyld_shared_cache_dir,
        os_activity_debug=os_activity_debug,
        quiet_os_log=quiet_os_log,
        trim_self_inserts=trim_self,
    )
    # prepare_clean_boot chowns tree to 1000:1000; match after editing plist/manifest.
    chown_post_prepare_paths(
        tree,
        container=container,
        seed_icons_targets=(seed_info or {}).get("targets", ()),
        seed_lsd_targets=(seed_lsd_info or {}).get("targets", ()),
        seed_poster_targets=(seed_poster_info or {}).get("targets", ()),
    )
    icons_own_info = (
        reuse_info["icons_cache_ownership"]
        if reuse_info is not None and seed_icons_cache is None
        else ensure_icons_cache_ownership(tree, container=container)
    )
    if enable_networking_l2:
        net_dirs = ensure_networking_writable_dirs(tree, container=container)
        if isinstance(icons_own_info, dict) and net_dirs:
            existing_net = list(icons_own_info.get("networking_dirs_created") or ())
            for d in net_dirs:
                if d not in existing_net:
                    existing_net.append(d)
            icons_own_info["networking_dirs_created"] = existing_net
        if mdns_sock_path is not None:
            mdns_links = ensure_mdns_socket_symlinks(
                tree,
                mdns_sock_path,
                container=container,
            )
            if isinstance(icons_own_info, dict) and mdns_links:
                icons_own_info["mdns_socket_symlinks"] = mdns_links

    display_provider = (
        step2_build / "display-provider"
        if (step2_build / "display-provider" / "snapshot.json").is_file()
        else build / "display"
    )

    os.environ.update(
        {
            "XSIM_DISPLAY_CONTAINER": container,
            "XSIM_BUILD_OUTPUT": str(build),
            "XSIM_DISPLAY_HOST_PROVIDER": str(display_provider),
            "XSIM_METAL_ENABLE": "0",
            "XSIM_RENDER_OUTPUT": str(tree),
            "XSIM_RENDER_PREFIX": str(tree / "prefix"),
            "XSIM_DISPLAY_KEEP_SERVING": "1",
            "XSIM_DISPLAY_SYSTEMSTATUS": "1",
            "XSIM_DISPLAY_FRAME_CAPTURE": "1",
            "XSIM_DISPLAY_DATA_SNAPSHOTS": "0" if (reuse_tree or metal_fast) else "1",
        }
    )
    prev_host_kit_env = os.environ.get("XSIM_DISPLAY_HOST_KIT")
    prev_frame_trace_env = os.environ.get("XSIM_FRAME_TRACE")
    if frame_trace:
        os.environ["XSIM_FRAME_TRACE"] = "1"
    else:
        os.environ.pop("XSIM_FRAME_TRACE", None)
    if resolved_host_kit is not None:
        os.environ["XSIM_DISPLAY_HOST_KIT"] = str(resolved_host_kit)
    else:
        os.environ.pop("XSIM_DISPLAY_HOST_KIT", None)
    if quiet_os_log:
        os.environ["XSIM_QUIET_OS_LOG"] = "1"
    else:
        os.environ.pop("XSIM_QUIET_OS_LOG", None)
    if metal_fast:
        os.environ["XSIM_IOSURFACE_QUIET"] = "1"
        os.environ["XSIM_SKIP_WINDOW_CAPTURE"] = "1"
    else:
        os.environ.pop("XSIM_IOSURFACE_QUIET", None)
        os.environ.pop("XSIM_SKIP_WINDOW_CAPTURE", None)
    use_interactive = bool(tap_settings or custom_interactive_worker is not None)
    if use_interactive:
        os.environ.setdefault("XSIM_FRAME_INTERVAL", "10" if metal_fast else "15")
    if use_interactive and metal_fast:
        os.environ["XSIM_CAPTURE_ON_FRAME_CHANGE"] = "1"
    else:
        os.environ.pop("XSIM_CAPTURE_ON_FRAME_CHANGE", None)

    video_recorder = None
    video_start_info: dict | None = None
    video_stop_info: dict | None = None
    video_capture_info: dict | None = None
    raw_video_path = evidence_dir / "raw-recording.mp4"
    if record_video is not None:
        from tools import record_step6_video

        evidence_dir.mkdir(parents=True, exist_ok=True)
        Path(record_video).parent.mkdir(parents=True, exist_ok=True)
        video_recorder = record_step6_video.X11VideoRecorder(tree, raw_video_path)

    def _stop_video_recorder() -> dict | None:
        nonlocal video_stop_info
        if video_recorder is None:
            return None
        info = video_recorder.stop()
        video_stop_info = info
        return info

    minutetimer, host_services = _import_controller_modules(controller)
    orig_start = host_services.Services.start
    orig_kit = getattr(host_services, "KIT", None)
    orig_receiver_record = getattr(host_services.Services, "_receiver_record", None)
    orig_host_arguments = getattr(host_services, "host_arguments", None)
    hs_subprocess = getattr(host_services, "subprocess", None)
    orig_hs_popen = getattr(hs_subprocess, "Popen", None)
    if frame_trace:
        if callable(orig_host_arguments):
            def _wrapped_host_arguments(name, arguments, environment):
                args_out, env_out = orig_host_arguments(name, arguments, environment)
                if name == "sfb-listener":
                    env_out["XSIM_FRAME_TRACE"] = "1"
                return args_out, env_out

            host_services.host_arguments = _wrapped_host_arguments

        if hs_subprocess is not None and callable(orig_hs_popen):
            repo_capture_script = str(_REPO_ROOT / "tools/capture_display_frames.py")

            def _wrapped_hs_popen(cmd_arg, *pargs, **pkwargs):
                if (
                    isinstance(cmd_arg, (list, tuple))
                    and len(cmd_arg) >= 2
                    and str(cmd_arg[1]).endswith("/tools/capture_display_frames.py")
                ):
                    cmd_arg = [cmd_arg[0], repo_capture_script, *cmd_arg[2:]]
                return orig_hs_popen(cmd_arg, *pargs, **pkwargs)

            hs_subprocess.Popen = _wrapped_hs_popen
    if resolved_host_kit is not None:
        host_services.KIT = resolved_host_kit

        def _override_receiver_record(svc, service_name, metal_snapshot=None):
            env_cmd = [
                "docker",
                "exec",
                "--user",
                "root",
                "--env",
                "PYTHONPATH=" + str(controller),
            ]
            if metal_snapshot is not None:
                env_cmd.extend(
                    [
                        "--env",
                        "XSIM_METAL_ENABLE=1",
                        "--env",
                        "XSIM_METAL_HOST_SNAPSHOT=" + str(metal_snapshot),
                    ]
                )
            if os.environ.get("XSIM_DISPLAY_HOST_PROVIDER"):
                env_cmd.extend(
                    [
                        "--env",
                        "XSIM_DISPLAY_HOST_PROVIDER="
                        + os.environ["XSIM_DISPLAY_HOST_PROVIDER"],
                    ]
                )
            env_cmd.extend(
                [
                    "--env",
                    "XSIM_DISPLAY_HOST_KIT=" + str(resolved_host_kit),
                ]
            )
            if os.environ.get("XSIM_BUILD_OUTPUT"):
                env_cmd.extend(
                    [
                        "--env",
                        "XSIM_BUILD_OUTPUT=" + os.environ["XSIM_BUILD_OUTPUT"],
                    ]
                )
            py_snippet = (
                "import json; from pathlib import Path; "
                "from tools import run_display_host_services as hs; "
                f"hs.KIT = Path({str(resolved_host_kit)!r}); "
                "print(json.dumps(hs.receiver_inventory(), indent=2))"
            )
            env_cmd.extend([container, "python3", "-B", "-c", py_snippet])
            host_services.owner.record("receiver-" + service_name, env_cmd)

        host_services.Services._receiver_record = _override_receiver_record

    def wrapped_start(self):
        if resolved_host_kit is not None:
            host_services.KIT = resolved_host_kit
            self.kit = resolved_host_kit / "bridge"

        def _link_live_mdns() -> None:
            if enable_networking_l2 and mdns_sock_path is not None:
                self.command("link-mdns-responder", _mdns_live_link_command(mdns_sock_path))

        if METAL_SERVICE_LABEL in self.jobs:
            orig_start(self)
            _link_live_mdns()
            return
        log = Path(self.out) / "metal-sim-server.log"
        guest = host_services.guest
        metal_env = [
            "XSIM_HOST_BOOTSTRAP_CONTEXT=inherited",
            "DYLD_FORCE_FLAT_NAMESPACE=1",
            "XSIM_HOST_XPC_STRING_WIRE=1",
            "XSIM_HOST_XPC_SHMEM_WIRE=1",
            "DYLD_LIBRARY_PATH=" + guest(display_provider),
            "DYLD_FRAMEWORK_PATH=" + guest(display_provider),
            "DYLD_INSERT_LIBRARIES="
            + ":".join(
                [
                    guest(self.kit / "XsimUlock.dylib"),
                    guest(self.kit / "XsimXPCStringWire.dylib"),
                    guest(step2_build / "XsimXPCShmemWire.dylib"),
                ]
            ),
        ]
        if metal_fast:
            metal_env.append("XSIM_METAL_SERVER_FAST=1")
        if frame_trace:
            metal_env.append("XSIM_FRAME_TRACE=1")
        metal_args = [
            guest(step2_build / "metal-sim-server"),
            "--service",
            resolved_service,
        ]
        if metal_fast:
            metal_args.append("--fast")
        if frame_trace:
            metal_args.append("--frame-trace")
        if enable_dumps:
            dumps_dir = Path(self.out) / "metal-dumps"
            dumps_dir.mkdir(parents=True, exist_ok=True)
            metal_args.extend(["--dump-dir", guest(dumps_dir)])
        if enable_vulkan_host and guest_sock is not None:
            metal_args.extend(["--vulkan-socket", guest_sock, "--version", str(metal_version)])
        elif metal_version != 3:
            metal_args.extend(["--version", str(metal_version)])
        cmd = self.d + [
            guest(self.kit / "launchctl-context"),
            "submit",
            "-l",
            METAL_SERVICE_LABEL,
            "-o",
            guest(log),
            "-e",
            guest(log),
            "--",
            "/usr/bin/env",
            *metal_env,
            *metal_args,
        ]

        def _launch_metal_service() -> None:
            lock = getattr(self, "_lock", None)
            if lock is not None:
                with lock:
                    if METAL_SERVICE_LABEL in self.jobs:
                        return
                    self.jobs.append(METAL_SERVICE_LABEL)
            else:
                if METAL_SERVICE_LABEL in self.jobs:
                    return
                self.jobs.append(METAL_SERVICE_LABEL)
            self.command("submit-metal-sim-server", cmd[len(self.d) :])
            self.wait(log, f"metal-sim-server ready service={resolved_service}")

        extra_tasks = getattr(self, "extra_service_tasks", None)
        if isinstance(extra_tasks, list):
            extra_tasks.append(("metal-sim-server", _launch_metal_service))
        orig_start(self)
        if METAL_SERVICE_LABEL not in self.jobs:
            _launch_metal_service()
            (self.out / "managed-ready.json").write_text(
                json.dumps(
                    {
                        "jobs": self.jobs,
                        "prefix": str(self.prefix),
                        "readiness_errors": self.readiness_errors,
                        "passed": not self.readiness_errors,
                    }
                )
            )
        _link_live_mdns()
        nonlocal video_start_info
        if video_recorder is not None and video_start_info is None:
            video_start_info = video_recorder.start()

    icons_inventory: dict | None = None
    lsd_store_inventory: dict | None = None
    poster_store_inventory: dict | None = None
    capture_lock = threading.Lock()

    def _capture_runtime_caches() -> None:
        nonlocal icons_inventory, lsd_store_inventory, poster_store_inventory
        with capture_lock:
            tasks: dict[str, concurrent.futures.Future] = {}
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                if icons_inventory is None:
                    tasks["icons"] = pool.submit(
                        capture_icons_cache_inventory, container, tree, evidence_dir
                    )
                if lsd_store_inventory is None:
                    tasks["lsd"] = pool.submit(
                        capture_lsd_store_snapshot, container, tree, evidence_dir
                    )
                if poster_store_inventory is None:
                    tasks["poster"] = pool.submit(
                        capture_poster_store_snapshot, container, tree, evidence_dir
                    )
            if "icons" in tasks:
                icons_inventory = tasks["icons"].result()
            if "lsd" in tasks:
                lsd_store_inventory = tasks["lsd"].result()
            if "poster" in tasks:
                poster_store_inventory = tasks["poster"].result()

    def _before_finish(state: dict) -> None:
        if metal_fast and not reuse_tree:
            state["iconservicesagent_quiesce"] = _quiesce_and_stop_iconservicesagent(
                container, tree
            )
        _stop_video_recorder()

    host_services.Services.start = wrapped_start
    stop_event = threading.Event()
    monitor = threading.Thread(
        target=_monitor_metal_server,
        args=(tree, stop_event, settle_seconds, max_seconds),
        kwargs={"wait_for_interactive": use_interactive},
        daemon=True,
    )
    if custom_interactive_worker is not None:
        interactive_thread: threading.Thread | None = threading.Thread(
            target=custom_interactive_worker,
            args=(tree, stop_event, _before_finish),
            daemon=True,
        )
    elif tap_settings:
        interactive_thread = threading.Thread(
            target=_interactive_settings_worker,
            args=(tree, stop_event),
            kwargs={
                "general_wait": resolved_general_wait,
                "pre_tap_wait": resolved_pre_tap_wait,
                "adaptive_general": adaptive_general,
                "wait_home_visuals": wait_home_visuals,
                "settings_hold_seconds": settings_hold_seconds,
                "general_hold_seconds": general_hold_seconds,
                "return_to_home": return_to_home,
                "back_hold_seconds": back_hold_seconds,
                "home_end_hold_seconds": home_end_hold_seconds,
                "on_before_finish": _before_finish,
                "on_stop_video": _stop_video_recorder if video_recorder is not None else None,
            },
            daemon=True,
        )
    else:
        interactive_thread = None
    lifecycle = minutetimer.display.lifecycle
    orig_service_labels = getattr(lifecycle, "SERVICE_LABELS", None)
    orig_original_labels = getattr(lifecycle, "ORIGINAL_SERVICE_LABELS", None)
    orig_select_composition = getattr(minutetimer, "select_composition", None)
    orig_select_lifecycle = getattr(minutetimer.display, "select_lifecycle", None)
    orig_execute_passive = getattr(minutetimer.display, "execute_passive", None)
    orig_validate_composition = getattr(lifecycle, "validate_composition", None)

    def _append_step6_lifecycle_labels() -> None:
        if not step6_labels and not adapter_labels:
            return
        cur_svc = list(getattr(lifecycle, "SERVICE_LABELS", ()))
        cur_orig = list(getattr(lifecycle, "ORIGINAL_SERVICE_LABELS", ()))
        for lbl in step6_labels:
            if lbl not in cur_svc:
                cur_svc.append(lbl)
            if lbl not in cur_orig:
                cur_orig.append(lbl)
        for lbl in adapter_labels:
            if lbl not in cur_svc:
                cur_svc.append(lbl)
        lifecycle.SERVICE_LABELS = tuple(cur_svc)
        lifecycle.ORIGINAL_SERVICE_LABELS = tuple(cur_orig)

    def _validate_step6_in_container() -> None:
        payload = {
            "root": str(tree),
            "service_labels": list(lifecycle.SERVICE_LABELS),
            "ui_labels": list(lifecycle.UI_LABELS),
            "original_labels": list(lifecycle.ORIGINAL_SERVICE_LABELS),
            "adapter_labels": list(adapter_labels),
            "runtime_job_dirs": list(RUNTIME_JOB_DIRS),
            "quiet_os_log": bool(quiet_os_log),
        }
        subprocess.run(
            [
                "docker",
                "exec",
                "--user",
                "root",
                container,
                "python3",
                "-B",
                "-c",
                _CONTAINER_VALIDATE_COMPOSITION_SCRIPT,
                json.dumps(payload),
            ],
            check=True,
        )

    if step6_labels or adapter_labels:
        _append_step6_lifecycle_labels()
        lifecycle.validate_composition = _validate_step6_in_container
        if callable(orig_select_lifecycle):
            def _wrapped_select_lifecycle():
                orig_select_lifecycle()
                _append_step6_lifecycle_labels()

            minutetimer.display.select_lifecycle = _wrapped_select_lifecycle
        if callable(orig_select_composition):
            def _wrapped_select_composition():
                orig_select_composition()
                after_comp_select = minutetimer.display.select_lifecycle

                def _wrapped_after_comp_select():
                    after_comp_select()
                    _append_step6_lifecycle_labels()

                minutetimer.display.select_lifecycle = _wrapped_after_comp_select

            minutetimer.select_composition = _wrapped_select_composition
        if callable(orig_execute_passive):
            def _wrapped_execute_passive():
                lifecycle.validate_composition = _validate_step6_in_container
                return orig_execute_passive()

            minutetimer.display.execute_passive = _wrapped_execute_passive

    started = time.time()
    exec_error = None
    vulkan_proc = None
    vulkan_log_file = None
    mdns_proc = None
    profiler_proc = None
    profiler_fh = None
    profiler_jsonl: Path | None = None
    boot_profile_summary: dict | None = None
    monitor_started = False
    interactive_started = False
    prev_fast_shutdown = os.environ.get("XSIM_FAST_SHUTDOWN")
    try:
        if metal_fast:
            os.environ["XSIM_FAST_SHUTDOWN"] = "1"
        if enable_vulkan_host and sock_path is not None:
            vulkan_log_path = tree / "metal-vulkan-host.log"
            vulkan_proc, vulkan_log_file = _start_vulkan_host(
                vulkan_host_bin,
                sock_path,
                m2v_cache_dir,
                vulkan_log_path,
                vk_icd=vk_icd,
                lp_threads=lp_threads,
                quiet=bool(metal_fast and not vulkan_verbose),
                frame_trace=frame_trace,
            )
            _wait_vulkan_host_ready(vulkan_proc, vulkan_log_path, timeout_seconds=20.0)
        if enable_networking_l2 and mdns_sock_path is not None and verified_l2_snapshot is not None:
            mdns_bin = Path(verified_l2_snapshot["snapshot_dir"]) / "xsim_mdns_bridge"
            mdns_log_path = tree / "mdns-bridge.log"
            mdns_proc = _start_mdns_bridge(
                mdns_bin,
                mdns_sock_path,
                mdns_log_path,
                container=container,
            )
            _wait_mdns_bridge_ready(mdns_proc, mdns_log_path, mdns_sock_path, timeout_seconds=10.0)
        if tree.is_dir():
            stats_cfg_path = tree / "dserver-call-stats-path"
            stats_out_path = tree / "dserver-call-stats.json"
            if profile_boot:
                stats_out_path.unlink(missing_ok=True)
                stats_cfg_path.write_text(str(stats_out_path) + "\n")
            else:
                stats_cfg_path.unlink(missing_ok=True)
                stats_out_path.unlink(missing_ok=True)
        if profile_boot:
            profiler_proc, profiler_fh, profiler_jsonl = _start_container_boot_profiler(
                container, evidence_dir
            )
        monitor.start()
        monitor_started = True
        if interactive_thread is not None:
            interactive_thread.start()
            interactive_started = True
        minutetimer.execute()
    except BaseException as exc:
        exec_error = repr(exc)
        raise
    finally:
        if step6_labels or adapter_labels:
            if orig_service_labels is not None:
                lifecycle.SERVICE_LABELS = orig_service_labels
            if orig_original_labels is not None:
                lifecycle.ORIGINAL_SERVICE_LABELS = orig_original_labels
            if orig_select_composition is not None:
                minutetimer.select_composition = orig_select_composition
            if orig_select_lifecycle is not None:
                minutetimer.display.select_lifecycle = orig_select_lifecycle
            if orig_execute_passive is not None:
                minutetimer.display.execute_passive = orig_execute_passive
            if orig_validate_composition is not None:
                lifecycle.validate_composition = orig_validate_composition
        host_services.Services.start = orig_start
        if frame_trace:
            if orig_host_arguments is not None:
                host_services.host_arguments = orig_host_arguments
            if hs_subprocess is not None and orig_hs_popen is not None:
                hs_subprocess.Popen = orig_hs_popen
        if prev_frame_trace_env is None:
            os.environ.pop("XSIM_FRAME_TRACE", None)
        else:
            os.environ["XSIM_FRAME_TRACE"] = prev_frame_trace_env
        if resolved_host_kit is not None:
            if orig_receiver_record is not None:
                host_services.Services._receiver_record = orig_receiver_record
            if orig_kit is not None:
                host_services.KIT = orig_kit
        if prev_host_kit_env is None:
            os.environ.pop("XSIM_DISPLAY_HOST_KIT", None)
        else:
            os.environ["XSIM_DISPLAY_HOST_KIT"] = prev_host_kit_env
        if prev_fast_shutdown is None:
            os.environ.pop("XSIM_FAST_SHUTDOWN", None)
        else:
            os.environ["XSIM_FAST_SHUTDOWN"] = prev_fast_shutdown
        stop_event.set()
        if interactive_started and interactive_thread is not None:
            interactive_thread.join(timeout=15)
        if monitor_started:
            monitor.join(timeout=15)
        _stop_video_recorder()
        _stop_container_boot_profiler(profiler_proc, profiler_fh)
        if vulkan_proc is not None:
            if vulkan_proc.poll() is None:
                vulkan_proc.terminate()
                try:
                    vulkan_proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    vulkan_proc.kill()
                    vulkan_proc.wait(timeout=5)
        if vulkan_log_file is not None:
            vulkan_log_file.close()
        if mdns_proc is not None:
            if mdns_proc.poll() is None:
                mdns_proc.terminate()
                try:
                    mdns_proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    mdns_proc.kill()
                    mdns_proc.wait(timeout=5)
            if mdns_proc.stderr is not None:
                mdns_proc.stderr.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as post_pool:
            cache_future = post_pool.submit(_capture_runtime_caches)
            summary_future = post_pool.submit(
                _collect_phase2_evidence, tree, evidence_dir, container=container
            )
            cache_future.result()
            summary = summary_future.result()
        if (
            record_video is not None
            and video_start_info is not None
            and raw_video_path.is_file()
            and raw_video_path.stat().st_size > 0
        ):
            from tools import record_step6_video

            stop_data = video_stop_info or _stop_video_recorder() or {}
            raw_probe = record_step6_video.probe_video(raw_video_path)
            manifest_for_trim = evidence_dir / "frames/manifest.jsonl"
            if not manifest_for_trim.is_file():
                manifest_for_trim = tree / "frames/manifest.jsonl"
            trim_start = record_step6_video.compute_trim_start(
                manifest_for_trim,
                float(video_start_info["started_unix"]),
                raw_duration_seconds=raw_probe.get("duration_seconds"),
            )
            trim_info = record_step6_video.trim_video_to_apple_logo(
                raw_video_path,
                Path(record_video),
                trim_start,
            )
            video_capture_info = {
                **video_start_info,
                **stop_data,
                "raw_probe": raw_probe,
                "trim_start_seconds": trim_start,
                **trim_info,
            }
            (evidence_dir / "video-capture.json").write_text(
                json.dumps(video_capture_info, indent=2) + "\n"
            )
        if profile_boot and profiler_jsonl is not None:
            boot_profile_summary = summarize_boot_profile(
                profiler_jsonl,
                evidence_dir / "boot-profile-summary.json",
                evidence_dir=evidence_dir,
            )
        meta = {
            "container": container,
            "tree": str(tree),
            "build": str(build),
            "step2_build": str(step2_build),
            "target_prog": resolved_target,
            "service_name": resolved_service,
            "enable_backboardd_metal": enable_backboardd_metal,
            "enable_vulkan_host": enable_vulkan_host,
            "vulkan_host_bin": str(vulkan_host_bin) if enable_vulkan_host else None,
            "vk_icd": vk_icd,
            "lp_threads": lp_threads,
            "enable_dumps": enable_dumps,
            "tap_settings": tap_settings,
            "stage_widgets": stage_widgets,
            "stage_wallpaper": stage_wallpaper,
            "stage_dasd": stage_dasd,
            "extra_original_jobs": step6_labels,
            "enable_networking_l2": bool(enable_networking_l2),
            "networking_l2_snapshot": (
                verified_l2_snapshot["snapshot_dir"] if verified_l2_snapshot is not None else None
            ),
            "networking_l2_snapshot_sha256": (
                verified_l2_snapshot["snapshot_sha256"] if verified_l2_snapshot is not None else None
            ),
            "configd_host_staging": configd_host_info,
            "metal_fast": metal_fast,
            "quiet_os_log": bool(quiet_os_log),
            "os_activity_debug": bool(os_activity_debug and not quiet_os_log),
            "adaptive_general": bool(adaptive_general),
            "pre_tap_wait": resolved_pre_tap_wait,
            "general_wait": resolved_general_wait,
            "wait_home_visuals": float(wait_home_visuals),
            "settings_hold_seconds": float(settings_hold_seconds),
            "general_hold_seconds": float(general_hold_seconds),
            "return_to_home": bool(return_to_home),
            "back_hold_seconds": float(back_hold_seconds),
            "home_end_hold_seconds": float(home_end_hold_seconds),
            "host_kit": str(resolved_host_kit) if resolved_host_kit is not None else None,
            "video_capture": video_capture_info,
            "reseed_lsd": bool(reseed_lsd),
            "reseed_lsd_removed": reseed_lsd_removed,
            "seed_lsd_store": seed_lsd_info,
            "seed_poster_store": seed_poster_info,
            "seed_sample_content": seed_sample_info,
            "seed_icons_cache": seed_info,
            "icons_cache_ownership": icons_own_info,
            "dyld_shared_cache_dir": (
                str(Path(dyld_shared_cache_dir).resolve())
                if dyld_shared_cache_dir is not None
                else None
            ),
            "reuse_tree": bool(reuse_tree),
            "reuse_tree_info": reuse_info,
            "profile_boot": bool(profile_boot),
            "boot_profile_summary": boot_profile_summary,
            "diag_stderr_progs": diag_progs,
            "diag_logs": summary.get("diag_logs", []),
            "iokitd_suppressed": iokitd_info,
            "step6_staging": step6_info,
            "guest_vulkan_socket": guest_sock,
            "metal_version": metal_version,
            "prepare_stdout": prep_stdout,
            "patch": patch_info,
            "elapsed_seconds": time.time() - started,
            "exec_error": exec_error,
            "icons_cache": icons_inventory,
            "lsd_store": lsd_store_inventory,
            "poster_store": poster_store_inventory,
            "summary": summary,
        }
        (evidence_dir / "run-meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    parser.add_argument("--step2-build", type=Path, default=DEFAULT_STEP2_BUILD)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--container", default=DEFAULT_CONTAINER)
    parser.add_argument("--target-prog", default=None)
    parser.add_argument("--service-name", default=None)
    parser.add_argument("--enable-backboardd-metal", action="store_true")
    parser.add_argument("--settle-seconds", type=float, default=45.0)
    parser.add_argument("--max-seconds", type=float, default=600.0)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--reuse-tree", action="store_true")
    parser.add_argument("--enable-vulkan-host", action="store_true")
    parser.add_argument("--vulkan-host-bin", type=Path, default=DEFAULT_VULKAN_HOST_BIN)
    parser.add_argument("--vk-icd", default=DEFAULT_VK_ICD)
    parser.add_argument("--lp-threads", type=int, default=None)
    parser.add_argument("--no-dumps", action="store_false", dest="enable_dumps")
    parser.add_argument("--tap-settings", action="store_true")
    parser.add_argument("--stage-widgets", action="store_true")
    parser.add_argument("--stage-wallpaper", action="store_true")
    parser.add_argument("--stage-dasd", action="store_true")
    parser.add_argument("--extra-original-jobs", default=None)
    parser.add_argument("--enable-networking-l2", action="store_true")
    parser.add_argument(
        "--networking-l2-snapshot", type=Path, default=DEFAULT_NETWORKING_L2_SNAPSHOT
    )
    parser.add_argument("--metal-fast", action="store_true")
    parser.add_argument("--quiet-os-log", action="store_true")
    parser.add_argument("--os-activity-debug", action="store_true")
    parser.add_argument("--frame-trace", action="store_true")
    parser.add_argument("--adaptive-general", action="store_true")
    parser.add_argument("--pre-tap-wait", type=float, default=None)
    parser.add_argument("--general-wait", type=float, default=None)
    parser.add_argument("--wait-home-visuals", type=float, default=0.0)
    parser.add_argument("--settings-hold", type=float, default=0.0)
    parser.add_argument("--general-hold", type=float, default=0.0)
    parser.add_argument("--return-to-home", action="store_true")
    parser.add_argument("--back-hold", type=float, default=2.0)
    parser.add_argument("--home-end-hold", type=float, default=2.5)
    parser.add_argument("--record-video", type=Path, default=None)
    parser.add_argument("--host-kit", type=Path, default=None)
    parser.add_argument("--reseed-lsd", action="store_true")
    parser.add_argument("--seed-lsd-store", type=Path, default=None)
    parser.add_argument("--seed-poster-store", type=Path, default=None)
    parser.add_argument("--seed-sample-content", type=Path, default=None)
    parser.add_argument("--seed-icons-cache", type=Path, default=None)
    parser.add_argument("--dyld-shared-cache-dir", type=Path, default=None)
    parser.add_argument("--profile-boot", action="store_true")
    parser.add_argument("--diag-stderr-progs", default="")
    parser.add_argument("--metal-version", type=int, default=3)
    args = parser.parse_args()

    summary = run_boot_trace(
        tree=args.tree,
        build=args.build,
        step2_build=args.step2_build,
        evidence_dir=args.evidence_dir,
        container=args.container,
        target_prog=args.target_prog,
        settle_seconds=args.settle_seconds,
        max_seconds=args.max_seconds,
        clean=args.clean,
        enable_vulkan_host=args.enable_vulkan_host,
        vulkan_host_bin=args.vulkan_host_bin,
        metal_version=args.metal_version,
        enable_backboardd_metal=args.enable_backboardd_metal,
        service_name=args.service_name,
        vk_icd=args.vk_icd,
        lp_threads=args.lp_threads,
        enable_dumps=args.enable_dumps,
        tap_settings=args.tap_settings,
        stage_widgets=args.stage_widgets,
        stage_wallpaper=args.stage_wallpaper,
        stage_dasd=args.stage_dasd,
        extra_original_jobs=args.extra_original_jobs,
        enable_networking_l2=args.enable_networking_l2,
        networking_l2_snapshot=args.networking_l2_snapshot,
        metal_fast=args.metal_fast,
        frame_trace=args.frame_trace,
        seed_icons_cache=args.seed_icons_cache,
        diag_stderr_progs=args.diag_stderr_progs,
        quiet_os_log=args.quiet_os_log,
        os_activity_debug=args.os_activity_debug,
        adaptive_general=args.adaptive_general,
        pre_tap_wait=args.pre_tap_wait,
        general_wait=args.general_wait,
        reseed_lsd=args.reseed_lsd,
        seed_lsd_store=args.seed_lsd_store,
        seed_poster_store=args.seed_poster_store,
        seed_sample_content=args.seed_sample_content,
        dyld_shared_cache_dir=args.dyld_shared_cache_dir,
        reuse_tree=args.reuse_tree,
        wait_home_visuals=args.wait_home_visuals,
        settings_hold_seconds=args.settings_hold,
        general_hold_seconds=args.general_hold,
        return_to_home=args.return_to_home,
        back_hold_seconds=args.back_hold,
        home_end_hold_seconds=args.home_end_hold,
        record_video=args.record_video,
        host_kit=args.host_kit,
        profile_boot=args.profile_boot,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
