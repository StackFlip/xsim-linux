#!/usr/bin/env python3
"""Build the isolated Step 6 Wave 4 darlingserver binary with XSIM_CATALOG_V2 and op=7/16 entitlements."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import time

from tools import build_dserver_perf_phase1 as p1

DEFAULT_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave4")
DEFAULT_BASE_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave3")
DEFAULT_DARLING_SRC = p1.DEFAULT_DARLING_SRC
DEFAULT_BASE = p1.DEFAULT_BASE
DEFAULT_CATALOG = Path("/mnt/DATA/xsim-linux-cache/v1s/catalog-v2/server.v2.tsv")
DEFAULT_ENTITLEMENTS = Path("/mnt/DATA/xsim-linux-cache/v1s/catalog-v2/entitlements.bin")
DEFAULT_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave4")
DEFAULT_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave4.patch"
WAVE6_6B_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_6b")
WAVE6_7_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_7")
WAVE6_7_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_7")
WAVE6_7_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_7.patch"
WAVE6_8_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_8")
WAVE6_8_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_8")
WAVE6_8_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_8.patch"
WAVE6_9_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_9")
WAVE6_9_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_9")
WAVE6_9_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_9.patch"
WAVE6_11_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_11")
WAVE6_11_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_11")
WAVE6_11_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_11.patch"
WAVE6_12_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_12")
WAVE6_12_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_12")
WAVE6_12_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_12.patch"
WAVE6_13_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_13")
WAVE6_13_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_13")
WAVE6_13_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_13.patch"
WAVE6_14_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_14")
WAVE6_14_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_14")
WAVE6_14_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_14.patch"
WAVE6_15_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_15")
WAVE6_15_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_15")
WAVE6_15_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_15.patch"
DEFAULT_WAVE6_15_SRC_DIR = WAVE6_15_SOURCE
DEFAULT_WAVE6_15_OUT_DIR = WAVE6_15_OUT_ROOT
WAVE6_16_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_16")
WAVE6_16_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_16")
WAVE6_16_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_16.patch"
DEFAULT_WAVE6_16_SRC_DIR = WAVE6_16_SOURCE
DEFAULT_WAVE6_16_OUT_DIR = WAVE6_16_OUT_ROOT
WAVE6_18_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_18")
WAVE6_18_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_18")
WAVE6_18_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_18.patch"
DEFAULT_WAVE6_18_SRC_DIR = WAVE6_18_SOURCE
DEFAULT_WAVE6_18_OUT_DIR = WAVE6_18_OUT_ROOT
WAVE6_19_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_19")
WAVE6_19_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_19")
WAVE6_19_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_19.patch"
DEFAULT_WAVE6_19_SRC_DIR = WAVE6_19_SOURCE
DEFAULT_WAVE6_19_OUT_DIR = WAVE6_19_OUT_ROOT
WAVE6_22_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_22")
WAVE6_22_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_22")
WAVE6_22_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_22.patch"
DEFAULT_WAVE6_22_SRC_DIR = WAVE6_22_SOURCE
DEFAULT_WAVE6_22_OUT_DIR = WAVE6_22_OUT_ROOT
WAVE6_24_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_24")
WAVE6_24_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_24")
WAVE6_24_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_24.patch"
DEFAULT_WAVE6_24_SRC_DIR = WAVE6_24_SOURCE
DEFAULT_WAVE6_24_OUT_DIR = WAVE6_24_OUT_ROOT
WAVE6_25_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_25")
WAVE6_25_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_25")
WAVE6_25_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_25.patch"
DEFAULT_WAVE6_25_SRC_DIR = WAVE6_25_SOURCE
DEFAULT_WAVE6_25_OUT_DIR = WAVE6_25_OUT_ROOT
WAVE6_26_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_26")
WAVE6_26_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_26")
WAVE6_26_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_26.patch"
DEFAULT_WAVE6_26_SRC_DIR = WAVE6_26_SOURCE
DEFAULT_WAVE6_26_OUT_DIR = WAVE6_26_OUT_ROOT
WAVE6_27C_SOURCE = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_27c")
WAVE6_27C_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_27c")
WAVE6_27C_PATCH = Path(__file__).resolve().parent.parent / "native/patches/darlingserver-step6-wave6_27c.patch"
DEFAULT_WAVE6_27C_SRC_DIR = WAVE6_27C_SOURCE
DEFAULT_WAVE6_27C_OUT_DIR = WAVE6_27C_OUT_ROOT
_DUCT_TAPE_ALL_PREFIX = "src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/"
_LIBSIMPLE_ALL_PREFIX = "src/libsimple-linux/CMakeFiles/libsimple_darlingserver.dir/"
CODESIGN_SOURCE = Path(__file__).resolve().parent.parent / "native/codesign.c"
DEFAULT_BUILDER_IMAGE = p1.DEFAULT_BUILDER_IMAGE
EXPECTED_RPC_CALLNUMS = tuple(range(0x58530001, 0x5853000A))
EXPECTED_WAVE6_11_RPC_CALLNUMS = EXPECTED_RPC_CALLNUMS + (0x5853000A,)
EXPECTED_WAVE6_26_RPC_CALLNUMS = EXPECTED_WAVE6_11_RPC_CALLNUMS + (0x5853000B,)


def _validate_sha256_hex(digest: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"Expected 64-char lowercase hex SHA-256, got {digest!r}")
    return digest


def build_wave4_compile_args(
    row: dict,
    *,
    catalog: Path,
    catalog_sha: str,
    entitlements: Path,
    entitlements_sha: str,
    startup_loader_sha256: str | None = None,
) -> tuple[str, list[str]]:
    """Build container-form compiler argv for one Wave 4 darlingserver or duct-tape unit."""
    args = p1.ensure_opt_level(shlex.split(row["command"]), "-O2")
    if startup_loader_sha256 is not None:
        _validate_sha256_hex(startup_loader_sha256)
        args = [tok.replace("/build/xsim-loader-hash.h", "/out/xsim-loader-hash.h") for tok in args]
    rel = row["output"].split("src/external/darlingserver/", 1)[1]
    args[args.index("-o") + 1] = "/out/" + rel
    args.extend(
        [
            f'-DXSIM_CATALOG_PATH="{catalog}"',
            f'-DXSIM_CATALOG_SHA="{catalog_sha}"',
            f'-DXSIM_ENTITLEMENTS_PATH="{entitlements}"',
            f'-DXSIM_ENTITLEMENTS_SHA="{entitlements_sha}"',
            "-DXSIM_CATALOG_PUBLISH_ALL=1",
            "-DXSIM_ENTITLEMENT_SIM_SECTION_POLICY=1",
        ]
    )
    if "/duct-tape/" not in "/" + rel:
        args.append("-DXSIM_TOKEN_PUBLISH=1")
    return rel, args


def _verify_wave4_source(source: Path) -> None:
    if not source.is_dir():
        raise FileNotFoundError(f"Isolated Wave 4 server source not found: {source}")
    catalog_hdr = source / "xsim/signature_catalog.hpp"
    process_cpp = source / "src/process.cpp"
    logging_cpp = source / "src/logging.cpp"
    if not catalog_hdr.is_file():
        raise FileNotFoundError(f"Missing header: {catalog_hdr}")
    hdr_text = catalog_hdr.read_text(encoding="utf-8")
    for token in (
        "XSIM_CATALOG_PUBLISH_ALL",
        "XSIM_CATALOG_V2",
        "XSIM_ENTITLEMENTS_PATH",
        "selectEntitlementSpan",
        "entitlementBlobBytes",
    ):
        if token not in hdr_text:
            raise RuntimeError(f"Source header missing {token}: {catalog_hdr}")
    if not process_cpp.is_file():
        raise FileNotFoundError(f"Missing process.cpp: {process_cpp}")
    proc_text = process_cpp.read_text(encoding="utf-8")
    for token in (
        "catalogMatchesApproved",
        "XSIM_CSOPS_ENTITLEMENTS",
        "selectEntitlementSpan",
        "entitlementBlobBytes",
        "XSIM_ENTITLEMENT_SIM_SECTION_POLICY",
    ):
        if token not in proc_text:
            raise RuntimeError(f"Source process.cpp missing {token}: {process_cpp}")
    if not logging_cpp.is_file() or "XSIM_DSERVER_FATAL" not in logging_cpp.read_text(encoding="utf-8"):
        raise RuntimeError(f"Source logging.cpp missing Wave 3 crash logger: {logging_cpp}")


def _verify_wave6_7_source(source: Path) -> None:
    """Verify Wave 4 invariants plus Wave 6.7 quiet-logging guards."""
    _verify_wave4_source(source)
    sandbox_text = (source / "src/sandbox.cpp").read_text(encoding="utf-8")
    for required in (
        'tokenLog.debug()<<"XSIM_TOKEN_WIRE call=5',
        'tokenLog.debug()<<"XSIM_TOKEN_WIRE call=6',
        'tokenLog.debug()<<"XSIM_TOKEN_WIRE call=7',
        "if(result!=0 || authorityBit==0) logToken(tokenLog.warning());",
        "else logToken(tokenLog.debug());",
    ):
        if required not in sandbox_text:
            raise RuntimeError(f"Source src/sandbox.cpp missing Wave 6.7 quiet logging token {required!r}")
    if 'tokenLog.warning()<<"XSIM_TOKEN_WIRE' in sandbox_text:
        raise RuntimeError("Source src/sandbox.cpp still logs XSIM_TOKEN_WIRE at warning level")

    proc_text = (source / "src/process.cpp").read_text(encoding="utf-8")
    if 'processLog.debug() << "XSIM_CATALOG_BIND pid="' not in proc_text:
        raise RuntimeError("Source src/process.cpp missing Wave 6.7 debug XSIM_CATALOG_BIND")
    if 'processLog.warning() << "XSIM_CATALOG_BIND pid="' in proc_text:
        raise RuntimeError("Source src/process.cpp still logs XSIM_CATALOG_BIND at warning level")
    for keep_warn in (
        'processLog.warning() << "XSIM_SPRINGBOARD_LOAD_VALID pid="',
        'processLog.warning() << "XSIM_INSTALLD_LOAD_VALID pid="',
        'processLog.warning() << "XSIM_LSD_LOAD_VALID pid="',
    ):
        if keep_warn not in proc_text:
            raise RuntimeError(f"Source src/process.cpp lost warning load-valid log {keep_warn!r}")

    thread_text = (source / "duct-tape/src/thread.c").read_text(encoding="utf-8")
    for required in (
        'dtape_log_warning("stub: thread_guard_violation fatal=1',
        'dtape_log_debug("stub: thread_guard_violation fatal=0',
    ):
        if required not in thread_text:
            raise RuntimeError(f"Source duct-tape/src/thread.c missing {required!r}")

    psynch_text = (source / "duct-tape/src/psynch.c").read_text(encoding="utf-8")
    for required in (
        "#include <darlingserver/duct-tape/log.h>",
        'dtape_log_debug("stub: shim___pthread_testcancel")',
        'dtape_log_debug("stub: shim_uthread_is_cancelled")',
    ):
        if required not in psynch_text:
            raise RuntimeError(f"Source duct-tape/src/psynch.c missing {required!r}")


def _verify_catalog_pair(catalog: Path, entitlements: Path) -> tuple[str, str]:
    if not catalog.is_file():
        raise FileNotFoundError(f"Catalog file not found: {catalog}")
    if not entitlements.is_file():
        raise FileNotFoundError(f"Entitlements pack not found: {entitlements}")
    with catalog.open("r", encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n")
    parts = header.split("\t")
    if len(parts) != 3 or parts[0] != "XSIM_CATALOG_V2":
        raise RuntimeError(f"Expected XSIM_CATALOG_V2 header in {catalog}, got {header!r}")
    entitlements_sha = p1.sha256_file(entitlements)
    if parts[2] != entitlements_sha:
        raise RuntimeError(
            f"Catalog {catalog} header entitlement sha {parts[2]} != {entitlements} sha {entitlements_sha}"
        )
    catalog_sha = p1.sha256_file(catalog)
    return catalog_sha, entitlements_sha


def verify_rpc_callnums(
    binary: Path,
    *,
    expected: tuple[int, ...] = EXPECTED_RPC_CALLNUMS,
) -> list[str]:
    """Verify expected xsim RPC call numbers appear in binary."""
    blob = binary.read_bytes()
    missing = [hex(num) for num in expected if struct.pack("<I", num) not in blob]
    if missing:
        raise RuntimeError(f"Missing expected RPC callnums in {binary}: {missing}")
    return [hex(num) for num in expected]


def prepare_wave4_source(
    *,
    base_source: Path = DEFAULT_BASE_SOURCE,
    source: Path = DEFAULT_SOURCE,
    patch_path: Path = DEFAULT_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 4 server source deterministically from Wave 3 + Wave 4 patch."""
    if not base_source.is_dir():
        raise FileNotFoundError(f"Base Wave 3 server source not found: {base_source}")
    if not patch_path.is_file():
        raise FileNotFoundError(f"Wave 4 patch file not found: {patch_path}")
    if source.exists():
        if not force:
            raise FileExistsError(f"Wave 4 source already exists: {source}; pass --force to recreate")
        shutil.rmtree(source)
    shutil.copytree(base_source, source, symlinks=True)
    subprocess.run(["git", "-C", str(source), "apply", "--check", str(patch_path)], check=True)
    subprocess.run(["git", "-C", str(source), "apply", str(patch_path)], check=True)
    _verify_wave4_source(source)
    return source


def prepare_wave6_7_source(
    *,
    base_source: Path = WAVE6_6B_SOURCE,
    source: Path = WAVE6_7_SOURCE,
    patch_path: Path = WAVE6_7_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.7 server source deterministically from Wave 6.6b + Wave 6.7 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_7_source(source)
    return source


def _verify_wave6_8_source(source: Path) -> None:
    """Verify Wave 6.7 invariants plus Wave 6.8 performance and sync-IPC fixes."""
    _verify_wave6_7_source(source)
    locks_text = (source / "duct-tape/src/locks.c").read_text(encoding="utf-8")
    for suppressed in (
        'dtape_log_warning("Trying to lock mutex without an active thread!")',
        'dtape_log_warning("Trying to unlock mutex without an active thread!")',
    ):
        if suppressed in locks_text:
            raise RuntimeError(f"Source duct-tape/src/locks.c still logs warning: {suppressed}")

    msg_hpp = (source / "internal-include/darlingserver/message.hpp").read_text(encoding="utf-8")
    msg_cpp = (source / "src/message.cpp").read_text(encoding="utf-8")
    if "_recvScratch" not in msg_hpp or "_recvScratch" not in msg_cpp:
        raise RuntimeError("Wave 6.8 source missing _recvScratch in message.{hpp,cpp}")

    sync_ipc_cpp = (source / "src/sync-ipc-linux.cpp").read_text(encoding="utf-8")
    for required in ("donor->isDead()", "SCHED_RR", "SCHED_FIFO", "xsim_workloop_nice_error"):
        if required not in sync_ipc_cpp:
            raise RuntimeError(f"Source src/sync-ipc-linux.cpp missing {required!r}")


def prepare_wave6_8_source(
    *,
    base_source: Path = WAVE6_7_SOURCE,
    source: Path = WAVE6_8_SOURCE,
    patch_path: Path = WAVE6_8_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.8 server source deterministically from Wave 6.7 + Wave 6.8 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_8_source(source)
    return source


def _verify_wave6_9_source(source: Path) -> None:
    """Verify Wave 6.8 invariants plus Wave 6.9 kqchan callback synchronization and crash caller capture."""
    _verify_wave6_8_source(source)
    kq_hdr = (source / "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h").read_text(encoding="utf-8")
    if "callback_lock" not in kq_hdr:
        raise RuntimeError(f"Wave 6.9 header missing callback_lock: {kq_hdr}")
    kq_c = (source / "duct-tape/src/kqchan.c").read_text(encoding="utf-8")
    for required in ("kqchan_callback_lock", "kqchan_invoke_callback"):
        if required not in kq_c:
            raise RuntimeError(f"Wave 6.9 duct-tape/src/kqchan.c missing {required!r}")
    logging_cpp = (source / "src/logging.cpp").read_text(encoding="utf-8")
    if "caller_at_rsp=0x" not in logging_cpp:
        raise RuntimeError("Wave 6.9 src/logging.cpp missing caller_at_rsp=0x crash diagnostic")


def prepare_wave6_9_source(
    *,
    base_source: Path = WAVE6_8_SOURCE,
    source: Path = WAVE6_9_SOURCE,
    patch_path: Path = WAVE6_9_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.9 server source deterministically from Wave 6.8 + Wave 6.9 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_9_source(source)
    return source


def _verify_wave6_11_source(source: Path) -> None:
    """Verify Wave 6.9 invariants plus Wave 6.11 cached F_ADDFILESIGS RPC handler."""
    _verify_wave6_9_source(source)
    call_cpp = (source / "src/call.cpp").read_text(encoding="utf-8")
    for required in (
        "XSIM_DSERVER_CALLNUM_ADDFILESIGS",
        "handleAddFileSigsCall",
        "g_fileSigCache",
        "xsim_validate_file_signature",
    ):
        if required not in call_cpp:
            raise RuntimeError(f"Wave 6.11 src/call.cpp missing {required!r}")


def prepare_wave6_11_source(
    *,
    base_source: Path = WAVE6_9_SOURCE,
    source: Path = WAVE6_11_SOURCE,
    patch_path: Path = WAVE6_11_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.11 server source deterministically from Wave 6.9 + Wave 6.11 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_11_source(source)
    return source


def _verify_wave6_12_source(source: Path) -> None:
    """Verify Wave 6.11 invariants plus Wave 6.12 server fastpaths and RPC stats."""
    _verify_wave6_11_source(source)

    thread_cpp = (source / "src/thread.cpp").read_text(encoding="utf-8")
    for required in ("lookupEntryByID", "std::strtol", "if (_tid != -1)"):
        if required not in thread_cpp:
            raise RuntimeError(f"Wave 6.12 src/thread.cpp missing {required!r}")

    server_hpp = (source / "internal-include/darlingserver/server.hpp").read_text(encoding="utf-8")
    for required in ("_wakeupArmed", "_wakeupFired"):
        if required not in server_hpp:
            raise RuntimeError(f"Wave 6.12 server.hpp missing {required!r}")
    if "_wakeupPending" in server_hpp:
        raise RuntimeError("Wave 6.12 server.hpp must not define _wakeupPending")

    server_cpp = (source / "src/server.cpp").read_text(encoding="utf-8")
    for required in ("_wakeupArmed", "_wakeupFired"):
        if required not in server_cpp:
            raise RuntimeError(f"Wave 6.12 src/server.cpp missing {required!r}")
    if "EPOLLIN | EPOLLONESHOT" in server_cpp:
        raise RuntimeError("Wave 6.12 src/server.cpp still uses EPOLLONESHOT on _wakeupFD")

    message_cpp = (source / "src/message.cpp").read_text(encoding="utf-8")
    if "wasEmpty" not in message_cpp:
        raise RuntimeError("Wave 6.12 src/message.cpp missing wasEmpty wakeup guard")

    process_cpp = (source / "src/process.cpp").read_text(encoding="utf-8")
    if "parseMapsLine" not in process_cpp:
        raise RuntimeError("Wave 6.12 src/process.cpp missing parseMapsLine")
    for forbidden in ("<regex>", "std::regex_search"):
        if forbidden in process_cpp:
            raise RuntimeError(f"Wave 6.12 src/process.cpp still contains {forbidden!r}")

    call_cpp = (source / "src/call.cpp").read_text(encoding="utf-8")
    for required in ("XSIM_DSERVER_CALL_STATS", "recordCallStat", "dumpCallStats"):
        if required not in call_cpp:
            raise RuntimeError(f"Wave 6.12 src/call.cpp missing {required!r}")


def prepare_wave6_12_source(
    *,
    base_source: Path = WAVE6_11_SOURCE,
    source: Path = WAVE6_12_SOURCE,
    patch_path: Path = WAVE6_12_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.12 server source deterministically from Wave 6.11 + Wave 6.12 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_12_source(source)
    return source


def _verify_wave6_13_source(source: Path) -> None:
    """Verify Wave 6.12 invariants plus Wave 6.13 fibers, 1024-stack pool, shared registry lookup, and direct reply."""
    _verify_wave6_12_source(source)

    thread_hpp = (source / "internal-include/darlingserver/thread.hpp").read_text(encoding="utf-8")
    for required in ("XsimFiberContext", "xsim_fiber_save", "xsim_fiber_jump"):
        if required not in thread_hpp:
            raise RuntimeError(f"Wave 6.13 thread.hpp missing {required!r}")

    thread_cpp = (source / "src/thread.cpp").read_text(encoding="utf-8")
    for required in ("IDLE_THREAD_STACK_COUNT 1024", "xsim_fiber_make", "xsimCurrentThreadVar", "xsimBackToThreadTopContext"):
        if required not in thread_cpp:
            raise RuntimeError(f"Wave 6.13 src/thread.cpp missing {required!r}")

    stack_cpp = (source / "src/stack-pool.cpp").read_text(encoding="utf-8")
    for required in ("_stacks.reserve(_idleStackCount)", "initialCount"):
        if required not in stack_cpp:
            raise RuntimeError(f"Wave 6.13 src/stack-pool.cpp missing {required!r}")

    registry_hpp = (source / "internal-include/darlingserver/registry.hpp").read_text(encoding="utf-8")
    if "sharedLock" not in registry_hpp:
        raise RuntimeError("Wave 6.13 registry.hpp missing shared_lock fastpath")

    message_hpp = (source / "internal-include/darlingserver/message.hpp").read_text(encoding="utf-8")
    for required in ("hasQueuedFast", "trySendDirect", "_hasQueued"):
        if required not in message_hpp:
            raise RuntimeError(f"Wave 6.13 message.hpp missing {required!r}")

    message_cpp = (source / "src/message.cpp").read_text(encoding="utf-8")
    for required in ("trySendDirect", "kBatchSize = 64"):
        if required not in message_cpp:
            raise RuntimeError(f"Wave 6.13 src/message.cpp missing {required!r}")

    server_cpp = (source / "src/server.cpp").read_text(encoding="utf-8")
    if "trySendDirect(_listenerSocket" not in server_cpp:
        raise RuntimeError("Wave 6.13 src/server.cpp missing trySendDirect in sendMessage")


def prepare_wave6_13_source(
    *,
    base_source: Path = WAVE6_12_SOURCE,
    source: Path = WAVE6_13_SOURCE,
    patch_path: Path = WAVE6_13_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.13 server source deterministically from Wave 6.12 + Wave 6.13 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_13_source(source)
    return source


def collect_wave6_14_all_rows(compile_commands_path: Path) -> tuple[list[dict], list[dict], list[dict]]:
    """Return all server (17), duct-tape (106), and libsimple (1) compile_commands rows."""
    commands = json.loads(compile_commands_path.read_text(encoding="utf-8"))
    server_rows = [
        row for row in commands if row.get("output", "").startswith(p1._SERVER_OBJ_PREFIX)
    ]
    dt_rows = [
        row for row in commands if row.get("output", "").startswith(_DUCT_TAPE_ALL_PREFIX)
    ]
    ls_rows = [
        row for row in commands if row.get("output", "").startswith(_LIBSIMPLE_ALL_PREFIX)
    ]
    if len(server_rows) != 17 or len(dt_rows) != 106 or len(ls_rows) != 1:
        raise RuntimeError(
            f"Unexpected Wave 6.14 compile row counts: server={len(server_rows)} duct_tape={len(dt_rows)} libsimple={len(ls_rows)}"
        )
    return server_rows, dt_rows, ls_rows


def _verify_wave6_14_source(source: Path) -> None:
    """Verify Wave 6.13 invariants plus Wave 6.14 dtape -O2/log/TLS/queue/reply optimizations."""
    _verify_wave6_13_source(source)

    checks = (
        ("duct-tape/src/misc.c", ("dtape_min_log_level", "(int)level < dtape_min_log_level")),
        ("duct-tape/xnu/osfmk/kern/waitq.c", ("extern int dtape_min_log_level;",)),
        ("duct-tape/src/psynch.c", ("pthread_debug_tracing = 0",)),
        ("duct-tape/src/locks.c", ("mutex->dtape_owner == (uintptr_t)xthread",)),
        ("duct-tape/src/sync-ipc-backend.c", ("!loop->notes && !loop->queue.kqwl_owner",)),
        ("internal-include/darlingserver/thread.hpp", ("_runningWaiters", "currentDtapeThread", "currentDtapeTask", "refreshCurrentDtapeCache")),
        ("src/thread.cpp", ("_syncDtapeCurrentCache", "RunningWaiterGuard", "descriptorCount()")),
        ("src/server.cpp", ("dtape_min_log_level", "if (_canWrite && _outbox.hasQueuedFast())")),
        ("src/sandbox.cpp", ("memchr(buf,0,want)",)),
        ("src/process.cpp", ("if (length == 0)", "processMemoryAccessLog.isEnabled", "refreshCurrentDtapeCache")),
        ("internal-include/darlingserver/message.hpp", ("descriptorCount()",)),
        ("src/message.cpp", ("message.descriptorCount() == 0",)),
        ("internal-include/darlingserver/workers.hpp", ("_threadsAvailable > 0",)),
        ("src/kqchan.cpp", ("_outbox.setMessageArrivalNotificationCallback([this]()",)),
    )
    for rel, needles in checks:
        text = (source / rel).read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                raise RuntimeError(f"Wave 6.14 {rel} missing {needle!r}")


def prepare_wave6_14_source(
    *,
    base_source: Path = WAVE6_13_SOURCE,
    source: Path = WAVE6_14_SOURCE,
    patch_path: Path = WAVE6_14_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.14 server source deterministically from Wave 6.13 + Wave 6.14 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_14_source(source)
    return source


def _verify_wave6_15_source(source: Path) -> None:
    """Verify Wave 6.14 invariants plus Wave 6.15 inline RPC/control/log/batching fast paths."""
    _verify_wave6_14_source(source)

    checks = (
        ("src/call.cpp", ("xsimTranslateFilesystemErrno", "dserver_callnum_filesystem_identity", "requestMessage.descriptorCount() == 1")),
        ("internal-include/darlingserver/message.hpp", ("_inlineControl[64]", "_controlInline", "drainTo(")),
        ("src/message.cpp", ("_controlInline", "drainTo(", "mmsgs[i].msg_hdr.msg_control = nullptr")),
        ("internal-include/darlingserver/saved_reply_ring.hpp", ("message.descriptorCount()",)),
        ("internal-include/darlingserver/logging.hpp", ("_cachedMinLevel", "_flushEnabled()")),
        ("src/logging.cpp", ("Log::Stream::_flushEnabled()", "_cachedMinLevel.store")),
        ("internal-include/darlingserver/workers.hpp", ("pushMany(", "localBatch", "--_threadsAvailable;")),
        ("src/server.cpp", ("_inbox.drainTo(inboxBatch)", "_workQueue.pushMany(workBatch)")),
        ("src/thread.cpp", ("isInlineSafeCall", "inlineCallActive", "Attempt to suspend during inline call")),
    )
    for rel, needles in checks:
        text = (source / rel).read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                raise RuntimeError(f"Wave 6.15 {rel} missing {needle!r}")


def prepare_wave6_15_source(
    *,
    base_source: Path = WAVE6_14_SOURCE,
    source: Path = WAVE6_15_SOURCE,
    patch_path: Path = WAVE6_15_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.15 server source deterministically from Wave 6.14 + Wave 6.15 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_15_source(source)
    return source


def _verify_wave6_16_source(source: Path) -> None:
    """Verify Wave 6.15 invariants plus Wave 6.16 kprintf gate and expanded inline-safe calls."""
    _verify_wave6_15_source(source)

    checks = (
        ("src/call.cpp", ("if (!kprintfLog.isEnabled(Log::Type::Info))",)),
        (
            "src/thread.cpp",
            (
                "case Number::PsynchMutexdrop:",
                "case Number::PsynchCvsignal:",
                "case Number::PsynchCvbroad:",
                "case Number::Kprintf:",
                "case Number::ThreadGetSpecialReplyPort:",
                "case Number::CsopsStatus:",
                "case Number::MachPortRequestNotification:",
                "case Number::MachPortType:",
                "case Number::MachPortAllocate:",
                "case Number::MachPortInsertRight:",
                "case Number::MkTimerCreate:",
                "case Number::MkTimerArmLeeway:",
            ),
        ),
    )
    for rel, needles in checks:
        text = (source / rel).read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                raise RuntimeError(f"Wave 6.16 {rel} missing {needle!r}")


def prepare_wave6_16_source(
    *,
    base_source: Path = WAVE6_15_SOURCE,
    source: Path = WAVE6_16_SOURCE,
    patch_path: Path = WAVE6_16_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.16 server source deterministically from Wave 6.15 + Wave 6.16 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_16_source(source)
    return source


def _verify_wave6_18_source(source: Path) -> None:
    """Verify Wave 6.16 invariants plus Wave 6.18 zero-alloc POSIX procfs path in proc-short-bsd.cpp."""
    _verify_wave6_16_source(source)

    proc_bsd = (source / "src/proc-short-bsd.cpp").read_text(encoding="utf-8")
    for required in ("read_proc_fd", "parse_stat_buf", "read_stat_fd", "openat(", "opendir("):
        if required not in proc_bsd:
            raise RuntimeError(f"Wave 6.18 src/proc-short-bsd.cpp missing {required!r}")
    for forbidden in ("<fstream>", "<sstream>", "<filesystem>", "std::ifstream", "std::istringstream"):
        if forbidden in proc_bsd:
            raise RuntimeError(f"Wave 6.18 src/proc-short-bsd.cpp still contains {forbidden!r}")


def prepare_wave6_18_source(
    *,
    base_source: Path = WAVE6_16_SOURCE,
    source: Path = WAVE6_18_SOURCE,
    patch_path: Path = WAVE6_18_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.18 server source deterministically from Wave 6.16 + Wave 6.18 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_18_source(source)
    return source


def _verify_wave6_19_source(source: Path) -> None:
    """Verify Wave 6.18 invariants plus Wave 6.19 UPDATE_INHERITOR support in sync-ipc-backend.c."""
    _verify_wave6_18_source(source)

    backend_c = (source / "duct-tape/src/sync-ipc-backend.c").read_text(encoding="utf-8")
    for required in ("UPDATE_INHERITOR=9", "if(op==UPDATE_INHERITOR)"):
        if required not in backend_c:
            raise RuntimeError(f"Wave 6.19 duct-tape/src/sync-ipc-backend.c missing {required!r}")


def prepare_wave6_19_source(
    *,
    base_source: Path = WAVE6_18_SOURCE,
    source: Path = WAVE6_19_SOURCE,
    patch_path: Path = WAVE6_19_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.19 server source deterministically from Wave 6.18 + Wave 6.19 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_19_source(source)
    return source


def _verify_wave6_22_source(source: Path) -> None:
    """Verify Wave 6.19 invariants plus Wave 6.22 _SANDBOX_EXTENSION_NO_REPORT (0x10) token flag."""
    _verify_wave6_19_source(source)

    tokens_hpp = (source / "xsim/sandbox_tokens.hpp").read_text(encoding="utf-8")
    if "0x30053ULL" not in tokens_hpp:
        raise RuntimeError("Wave 6.22 xsim/sandbox_tokens.hpp missing '0x30053ULL'")


def prepare_wave6_22_source(
    *,
    base_source: Path = WAVE6_19_SOURCE,
    source: Path = WAVE6_22_SOURCE,
    patch_path: Path = WAVE6_22_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.22 server source deterministically from Wave 6.19 + Wave 6.22 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_22_source(source)
    return source


def _verify_wave6_24_source(source: Path) -> None:
    """Verify Wave 6.22 invariants plus Wave 6.24 sandbox_check peer/unconfined-ops allowlist & telemetry."""
    _verify_wave6_22_source(source)

    sandbox_cpp = (source / "src/sandbox.cpp").read_text(encoding="utf-8")
    for marker in (
        "isAllowedUnconfinedOp",
        "(header.flags&~0x1fu)",
        "XSIM_SANDBOX_CHECK_FAIL",
        "subjectProcess",
    ):
        if marker not in sandbox_cpp:
            raise RuntimeError(f"Wave 6.24 src/sandbox.cpp missing {marker!r}")


def prepare_wave6_24_source(
    *,
    base_source: Path = WAVE6_22_SOURCE,
    source: Path = WAVE6_24_SOURCE,
    patch_path: Path = WAVE6_24_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.24 server source deterministically from Wave 6.22 + Wave 6.24 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_24_source(source)
    return source


def _verify_wave6_25_source(source: Path) -> None:
    """Verify Wave 6.24 invariants plus Wave 6.25 missing-leaf write tokens and syscall-unix/network-outbound checks."""
    _verify_wave6_24_source(source)

    token_path_hpp = (source / "xsim/sandbox_token_path.hpp").read_text(encoding="utf-8")
    if "bool missingLeaf=false;" not in token_path_hpp:
        raise RuntimeError("Wave 6.25 xsim/sandbox_token_path.hpp missing 'bool missingLeaf=false;'")

    sandbox_cpp = (source / "src/sandbox.cpp").read_text(encoding="utf-8")
    for marker in (
        '"file-write-mode"',
        '"network-outbound"',
        '"syscall-unix"',
        "header.filter==0x13",
        "header.filter==65",
        "header.filter==0xf0",
    ):
        if marker not in sandbox_cpp:
            raise RuntimeError(f"Wave 6.25 src/sandbox.cpp missing {marker!r}")


def prepare_wave6_25_source(
    *,
    base_source: Path = WAVE6_24_SOURCE,
    source: Path = WAVE6_25_SOURCE,
    patch_path: Path = WAVE6_25_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.25 server source deterministically from Wave 6.24 + Wave 6.25 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_25_source(source)
    return source


def _verify_wave6_26_source(source: Path) -> None:
    """Verify Wave 6.25 invariants plus Wave 6.26 tokens, -ESRCH sandbox_check, 0x5853000B RPC, semaphore cancel guard, and EXCEPTION_IDENTITY_PROTECTED."""
    _verify_wave6_25_source(source)

    tokens_hpp = (source / "xsim/sandbox_tokens.hpp").read_text(encoding="utf-8")
    for marker in ("tbits!=0x10000ULL", "isTccServiceClass"):
        if marker not in tokens_hpp:
            raise RuntimeError(f"Wave 6.26 xsim/sandbox_tokens.hpp missing {marker!r}")

    sandbox_cpp = (source / "src/sandbox.cpp").read_text(encoding="utf-8")
    for marker in (
        "bool auditTargeted=(tbits==0x30000ULL);",
        "bool genericTcc=(tccClass && w.type==3);",
        '<<" control=0x"<<control<<std::dec',
        "if(!subjectProcess)code=-3;",
    ):
        if marker not in sandbox_cpp:
            raise RuntimeError(f"Wave 6.26 src/sandbox.cpp missing {marker!r}")

    process_hpp = (source / "internal-include/darlingserver/process.hpp").read_text(encoding="utf-8")
    if "verifyExtendedId(" not in process_hpp:
        raise RuntimeError("Wave 6.26 internal-include/darlingserver/process.hpp missing 'verifyExtendedId('")

    process_cpp = (source / "src/process.cpp").read_text(encoding="utf-8")
    if "Process::verifyExtendedId(" not in process_cpp:
        raise RuntimeError("Wave 6.26 src/process.cpp missing 'Process::verifyExtendedId('")

    call_cpp = (source / "src/call.cpp").read_text(encoding="utf-8")
    for marker in ("XSIM_DSERVER_CALLNUM_PROC_VERIFY_ID", "handleProcVerifyIdCall"):
        if marker not in call_cpp:
            raise RuntimeError(f"Wave 6.26 src/call.cpp missing {marker!r}")

    semaphore_c = (source / "duct-tape/src/semaphore.c").read_text(encoding="utf-8")
    if "result != KERN_TERMINATED || !cancelled" not in semaphore_c:
        raise RuntimeError("Wave 6.26 duct-tape/src/semaphore.c missing dead-task KERN_TERMINATED guard")

    exc_types_h = (source / "duct-tape/xnu/osfmk/mach/exception_types.h").read_text(encoding="utf-8")
    if "EXCEPTION_IDENTITY_PROTECTED" not in exc_types_h:
        raise RuntimeError("Wave 6.26 exception_types.h missing EXCEPTION_IDENTITY_PROTECTED")

    ipc_tt_c = (source / "duct-tape/xnu/osfmk/kern/ipc_tt.c").read_text(encoding="utf-8")
    if ipc_tt_c.count("case EXCEPTION_IDENTITY_PROTECTED:") < 4:
        raise RuntimeError("Wave 6.26 ipc_tt.c missing EXCEPTION_IDENTITY_PROTECTED in all 4 set/swap functions")

    ipc_host_c = (source / "duct-tape/xnu/osfmk/kern/ipc_host.c").read_text(encoding="utf-8")
    if ipc_host_c.count("case EXCEPTION_IDENTITY_PROTECTED:") < 2:
        raise RuntimeError("Wave 6.26 ipc_host.c missing EXCEPTION_IDENTITY_PROTECTED in both host set/swap functions")

    exception_c = (source / "duct-tape/xnu/osfmk/kern/exception.c").read_text(encoding="utf-8")
    for marker in ("xsim_mach_exception_raise_identity_protected", "case EXCEPTION_IDENTITY_PROTECTED:"):
        if marker not in exception_c:
            raise RuntimeError(f"Wave 6.26 duct-tape/xnu/osfmk/kern/exception.c missing {marker!r}")


def prepare_wave6_26_source(
    *,
    base_source: Path = WAVE6_25_SOURCE,
    source: Path = WAVE6_26_SOURCE,
    patch_path: Path = WAVE6_26_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.26 server source deterministically from Wave 6.25 + Wave 6.26 patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_26_source(source)
    return source


def _verify_wave6_27c_source(source: Path) -> None:
    """Verify Wave 6.26 invariants plus 512 MiB main_image_join cap, WebKit Mach/IOKit tokens, and JIT/mach-register ops."""
    _verify_wave6_26_source(source)

    join_hpp = (source / "xsim/main_image_join.hpp").read_text(encoding="utf-8")
    if "32 * 1024 * 1024" in join_hpp or join_hpp.count("512 * 1024 * 1024") < 2:
        raise RuntimeError("Wave 6.27c xsim/main_image_join.hpp did not raise both 32 MiB caps to 512 MiB")

    tokens_hpp = (source / "xsim/sandbox_tokens.hpp").read_text(encoding="utf-8")
    for marker in (
        '"com.apple.webkit.extension.mach"',
        "isIokitClass",
        '"com.apple.webkit.extension.iokit"',
    ):
        if marker not in tokens_hpp:
            raise RuntimeError(f"Wave 6.27c xsim/sandbox_tokens.hpp missing {marker!r}")

    sandbox_cpp = (source / "src/sandbox.cpp").read_text(encoding="utf-8")
    for marker in (
        "bool iokitClass=isIokitClass(klass);",
        ": iokitClass ? (w.type==2)",
        "} else if(machClass || iokitClass) {",
        '"dynamic-code-generation"',
        '"mach-register"',
        '"network-inbound"',
    ):
        if marker not in sandbox_cpp:
            raise RuntimeError(f"Wave 6.27c src/sandbox.cpp missing {marker!r}")

    thread_cpp = (source / "src/thread.cpp").read_text(encoding="utf-8")
    if "const std::string& filename = entry.path().filename().native();" in thread_cpp:
        raise RuntimeError("Wave 6.27c src/thread.cpp still binds dangling reference to entry.path().filename().native()")
    if "const std::string filename = entry.path().filename().native();" not in thread_cpp:
        raise RuntimeError("Wave 6.27c src/thread.cpp missing by-value filename copy in Thread::Thread")

    memory_c = (source / "duct-tape/src/memory.c").read_text(encoding="utf-8")
    ownership_block = (
        "kern_return_t mach_memory_entry_ownership(ipc_port_t entry_port, task_t owner, int ledger_tag, int ledger_flags) {\n"
        "\treturn KERN_NOT_SUPPORTED;\n"
        "};"
    )
    if ownership_block not in memory_c:
        raise RuntimeError("Wave 6.27c duct-tape/src/memory.c must return KERN_NOT_SUPPORTED from mach_memory_entry_ownership")


def prepare_wave6_27c_source(
    *,
    base_source: Path = WAVE6_26_SOURCE,
    source: Path = WAVE6_27C_SOURCE,
    patch_path: Path = WAVE6_27C_PATCH,
    force: bool = False,
) -> Path:
    """Create isolated Wave 6.27c server source deterministically from Wave 6.26 + Wave 6.27c patch."""
    prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_27c_source(source)
    return source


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


def build_wave4_dserver(
    *,
    source: Path = DEFAULT_SOURCE,
    base_source: Path = DEFAULT_BASE_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = DEFAULT_OUT_ROOT,
    patch_path: Path = DEFAULT_PATCH,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
    extra_c_sources: tuple[tuple[str, Path], ...] = (),
    expected_rpc_callnums: tuple[int, ...] = EXPECTED_RPC_CALLNUMS,
) -> dict:
    """Compile darlingserver from the Wave 4 source repo and write binary + receipt."""
    if startup_loader_sha256 is not None:
        _validate_sha256_hex(startup_loader_sha256)
    if prepare_source or not source.exists():
        prepare_wave4_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave4_source(source)
    if not patch_path.is_file():
        raise FileNotFoundError(f"Patch file not found: {patch_path}")
    catalog_sha, entitlements_sha = _verify_catalog_pair(catalog, entitlements)

    build_dir = base / "darling/build"
    rows = p1.collect_compile_rows(build_dir / "compile_commands.json")
    dt_override_names = sorted(
        row["file"].rsplit("/", 1)[-1]
        for row in rows
        if row.get("output", "").startswith(p1._DUCT_TAPE_SRC_PREFIX)
    )

    out_dir = out_root / "objects-wave4"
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
    if startup_loader_sha256 is not None:
        (out_dir / "xsim-loader-hash.h").write_text(
            f'#define XSIM_STARTUP_LOADER_SHA256 "{startup_loader_sha256}"\n',
            encoding="utf-8",
        )

    patch_sha = p1.sha256_file(patch_path)
    started = time.time()
    builder_mode = "host-clang-18" if use_host_clang else "docker"
    compiler_version = (
        subprocess.check_output(["/usr/bin/clang++-18", "--version"], text=True).splitlines()[0]
        if use_host_clang
        else builder_image
    )

    for idx, row in enumerate(rows):
        rel, args = build_wave4_compile_args(
            row,
            catalog=catalog,
            catalog_sha=catalog_sha,
            entitlements=entitlements,
            entitlements_sha=entitlements_sha,
            startup_loader_sha256=startup_loader_sha256,
        )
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
                name=f"xsim-dserver-wave4-{idx}",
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
    for obj_name, src_path in extra_c_sources:
        if not src_path.is_file():
            raise FileNotFoundError(f"Extra C source file not found: {src_path}")
        if use_host_clang:
            p1.run_host(
                cwd=out_dir,
                argv=[
                    "/usr/bin/clang-18",
                    "-O2",
                    "-std=c11",
                    "-Wall",
                    "-Wextra",
                    "-c",
                    f"-I{src_path.parent}",
                    str(src_path),
                    "-o",
                    str(out_dir / obj_name),
                ],
            )
        else:
            extra_src_dir = out_dir / "extra-c-src"
            extra_src_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, extra_src_dir / src_path.name)
            sibling_hdr = src_path.with_suffix(".h")
            if sibling_hdr.is_file():
                shutil.copy2(sibling_hdr, extra_src_dir / sibling_hdr.name)
            p1.run_docker(
                image=builder_image,
                name=f"xsim-dserver-extra-{Path(obj_name).stem}",
                darling_src=darling_src,
                server_src=source,
                build_dir=build_dir,
                out_dir=out_dir,
                cwd="/out",
                argv=[
                    "/usr/bin/clang",
                    "-O2",
                    "-std=c11",
                    "-Wall",
                    "-Wextra",
                    "-c",
                    "-I/out/extra-c-src",
                    f"/out/extra-c-src/{src_path.name}",
                    "-o",
                    f"/out/{obj_name}",
                ],
            )
        extra_objs.append(f"/out/{obj_name}")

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
            name="xsim-dserver-wave4-link",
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
    if startup_loader_sha256 is not None:
        if startup_loader_sha256.encode("ascii") not in out_binary.read_bytes():
            raise RuntimeError(
                f"Compiled darlingserver missing expected XSIM_STARTUP_LOADER_SHA256 {startup_loader_sha256}"
            )
    rpc_callnums = verify_rpc_callnums(out_binary, expected=expected_rpc_callnums)

    compile_flags = [
        "-O2",
        f'-DXSIM_CATALOG_PATH="{catalog}"',
        f'-DXSIM_CATALOG_SHA="{catalog_sha}"',
        f'-DXSIM_ENTITLEMENTS_PATH="{entitlements}"',
        f'-DXSIM_ENTITLEMENTS_SHA="{entitlements_sha}"',
        "-DXSIM_CATALOG_PUBLISH_ALL=1",
        "-DXSIM_TOKEN_PUBLISH=1",
        "-DXSIM_ENTITLEMENT_SIM_SECTION_POLICY=1",
    ]
    receipt = {
        "darlingserver": str(out_binary),
        "darlingserver_sha256": dserver_sha,
        "source": str(source),
        "source_head": _git_head(source),
        "base_source": str(base_source),
        "catalog": str(catalog),
        "catalog_sha256": catalog_sha,
        "entitlements": str(entitlements),
        "entitlements_sha256": entitlements_sha,
        "patch": str(patch_path),
        "patch_sha256": patch_sha,
        "opt_level": "-O2",
        "publish_all": True,
        "token_publish": True,
        "sim_section_policy": True,
        "publish_image": None,
        "compile_flags": compile_flags,
        "compile_units": len(rows),
        "duct_tape_overrides": dt_override_names,
        "rpc_callnums": rpc_callnums,
        "builder_mode": builder_mode,
        "compiler_version": compiler_version,
        "elapsed_seconds": time.time() - started,
    }
    if startup_loader_sha256 is not None:
        receipt["startup_loader_sha256"] = startup_loader_sha256
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def build_wave6_7_dserver(
    *,
    source: Path = WAVE6_7_SOURCE,
    base_source: Path = WAVE6_6B_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_7_OUT_ROOT,
    patch_path: Path = WAVE6_7_PATCH,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile darlingserver from the Wave 6.7 source repo and verify Wave 6.7 quiet-logging guards."""
    if prepare_source or not source.exists():
        prepare_wave6_7_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_7_source(source)
    return build_wave4_dserver(
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=False,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


def build_wave6_8_dserver(
    *,
    source: Path = WAVE6_8_SOURCE,
    base_source: Path = WAVE6_7_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_8_OUT_ROOT,
    patch_path: Path = WAVE6_8_PATCH,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile darlingserver from the Wave 6.8 source repo and verify Wave 6.8 invariants."""
    if prepare_source or not source.exists():
        prepare_wave6_8_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_8_source(source)
    return build_wave4_dserver(
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=False,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


def build_wave6_9_dserver(
    *,
    source: Path = WAVE6_9_SOURCE,
    base_source: Path = WAVE6_8_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_9_OUT_ROOT,
    patch_path: Path = WAVE6_9_PATCH,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile darlingserver from the Wave 6.9 source repo and verify Wave 6.9 invariants."""
    if prepare_source or not source.exists():
        prepare_wave6_9_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_9_source(source)
    return build_wave4_dserver(
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=False,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


def build_wave6_11_dserver(
    *,
    source: Path = WAVE6_11_SOURCE,
    base_source: Path = WAVE6_9_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_11_OUT_ROOT,
    patch_path: Path = WAVE6_11_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile darlingserver from Wave 6.11 source with cached xsim_codesign.o RPC 0x5853000A."""
    if prepare_source or not source.exists():
        prepare_wave6_11_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_11_source(source)
    return build_wave4_dserver(
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=False,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
        extra_c_sources=(("xsim_codesign.o", codesign_source),),
        expected_rpc_callnums=EXPECTED_WAVE6_11_RPC_CALLNUMS,
    )


def build_wave6_12_dserver(
    *,
    source: Path = WAVE6_12_SOURCE,
    base_source: Path = WAVE6_11_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_12_OUT_ROOT,
    patch_path: Path = WAVE6_12_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile darlingserver from Wave 6.12 source with /proc, wakeup, maps, and RPC stats optimizations."""
    if prepare_source or not source.exists():
        prepare_wave6_12_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_12_source(source)
    return build_wave4_dserver(
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=False,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
        extra_c_sources=(("xsim_codesign.o", codesign_source),),
        expected_rpc_callnums=EXPECTED_WAVE6_11_RPC_CALLNUMS,
    )


def build_wave6_13_dserver(
    *,
    source: Path = WAVE6_13_SOURCE,
    base_source: Path = WAVE6_12_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_13_OUT_ROOT,
    patch_path: Path = WAVE6_13_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile darlingserver from Wave 6.13 source with fiber switches, 1024-stack pool, and direct replies."""
    if prepare_source or not source.exists():
        prepare_wave6_13_source(base_source=base_source, source=source, patch_path=patch_path, force=force)
    _verify_wave6_13_source(source)
    return build_wave4_dserver(
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=False,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
        extra_c_sources=(("xsim_codesign.o", codesign_source),),
        expected_rpc_callnums=EXPECTED_WAVE6_11_RPC_CALLNUMS,
    )


def _build_wave6_all_o2_dserver(
    *,
    wave_tag: str,
    prepare_fn,
    verify_fn,
    source: Path,
    base_source: Path,
    darling_src: Path,
    base: Path,
    catalog: Path,
    entitlements: Path,
    out_root: Path,
    patch_path: Path,
    codesign_source: Path,
    builder_image: str,
    use_host_clang: bool,
    prepare_source: bool,
    force: bool,
    startup_loader_sha256: str | None,
    expected_rpc_callnums: tuple[int, ...] = EXPECTED_WAVE6_11_RPC_CALLNUMS,
) -> dict:
    """Compile a Wave 6.14+ darlingserver binary with all 106 duct-tape TUs and libsimple at -O2."""
    if startup_loader_sha256 is not None:
        _validate_sha256_hex(startup_loader_sha256)
    if prepare_source or not source.exists():
        prepare_fn(base_source=base_source, source=source, patch_path=patch_path, force=force)
    verify_fn(source)
    if not patch_path.is_file():
        raise FileNotFoundError(f"Patch file not found: {patch_path}")
    if not codesign_source.is_file():
        raise FileNotFoundError(f"Codesign source file not found: {codesign_source}")
    catalog_sha, entitlements_sha = _verify_catalog_pair(catalog, entitlements)

    build_dir = base / "darling/build"
    server_rows, dt_rows, ls_rows = collect_wave6_14_all_rows(build_dir / "compile_commands.json")

    out_dir = out_root / f"objects-{wave_tag}"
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
    if startup_loader_sha256 is not None:
        (out_dir / "xsim-loader-hash.h").write_text(
            f'#define XSIM_STARTUP_LOADER_SHA256 "{startup_loader_sha256}"\n',
            encoding="utf-8",
        )

    patch_sha = p1.sha256_file(patch_path)
    started = time.time()
    builder_mode = "host-clang-18" if use_host_clang else "docker"
    compiler_version = (
        subprocess.check_output(["/usr/bin/clang++-18", "--version"], text=True).splitlines()[0]
        if use_host_clang
        else builder_image
    )

    tasks: list[tuple[int, str, str, list[str]]] = []
    dt_rel_objs: list[str] = []
    ls_rel_objs: list[str] = []

    for row in server_rows + dt_rows:
        is_dt = row.get("output", "").startswith(_DUCT_TAPE_ALL_PREFIX)
        rel, args = build_wave4_compile_args(
            row,
            catalog=catalog,
            catalog_sha=catalog_sha,
            entitlements=entitlements,
            entitlements_sha=entitlements_sha,
            startup_loader_sha256=startup_loader_sha256,
        )
        if is_dt:
            args.append("-fno-strict-aliasing")
            dt_rel_objs.append(rel)
        (out_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        tasks.append((len(tasks), row["directory"], rel, args))

    for row in ls_rows:
        args = p1.ensure_opt_level(shlex.split(row["command"]), "-O2") + ["-fno-strict-aliasing"]
        rel = "libsimple/" + row["output"].rsplit("/", 1)[-1]
        args[args.index("-o") + 1] = "/out/" + rel
        ls_rel_objs.append(rel)
        (out_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        tasks.append((len(tasks), row["directory"], rel, args))

    if use_host_clang:
        def _compile_host(task: tuple[int, str, str, list[str]]) -> None:
            _idx, _cwd, _rel, argv = task
            host_args = p1.rewrite_args_for_host(
                argv,
                source=source,
                darling_src=darling_src,
                build_dir=build_dir,
                out_dir=out_dir,
            )
            p1.run_host(cwd=out_dir, argv=host_args)

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(_compile_host, tasks))

        p1.run_host(
            cwd=out_dir,
            argv=[
                "/usr/bin/clang-18",
                "-O2",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-c",
                f"-I{codesign_source.parent}",
                str(codesign_source),
                "-o",
                str(out_dir / "xsim_codesign.o"),
            ],
        )
    else:
        for idx, cwd, _rel, argv in tasks:
            p1.run_docker(
                image=builder_image,
                name=f"xsim-dserver-{wave_tag}-{idx}",
                darling_src=darling_src,
                server_src=source,
                build_dir=build_dir,
                out_dir=out_dir,
                cwd=cwd,
                argv=argv,
            )
        extra_src_dir = out_dir / "extra-c-src"
        extra_src_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(codesign_source, extra_src_dir / codesign_source.name)
        sibling_hdr = codesign_source.with_suffix(".h")
        if sibling_hdr.is_file():
            shutil.copy2(sibling_hdr, extra_src_dir / sibling_hdr.name)
        p1.run_docker(
            image=builder_image,
            name=f"xsim-dserver-{wave_tag}-codesign",
            darling_src=darling_src,
            server_src=source,
            build_dir=build_dir,
            out_dir=out_dir,
            cwd="/out",
            argv=[
                "/usr/bin/clang",
                "-O2",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-c",
                "-I/out/extra-c-src",
                f"/out/extra-c-src/{codesign_source.name}",
                "-o",
                "/out/xsim_codesign.o",
            ],
        )

    dt_archive = out_dir / "libdarlingserver_duct_tape_o2.a"
    ls_archive = out_dir / "liblibsimple_darlingserver_o2.a"
    dt_archive.unlink(missing_ok=True)
    ls_archive.unlink(missing_ok=True)
    subprocess.run(["ar", "rcs", str(dt_archive), *dt_rel_objs], cwd=out_dir, check=True)
    subprocess.run(["ar", "rcs", str(ls_archive), *ls_rel_objs], cwd=out_dir, check=True)

    link_args = shlex.split(
        (build_dir / "src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt").read_text(encoding="utf-8")
    )
    dt_idx = next(i for i, a in enumerate(link_args) if a.endswith("duct-tape/libdarlingserver_duct_tape.a"))
    link_args[dt_idx] = "/out/" + dt_archive.name
    ls_idx = next(i for i, a in enumerate(link_args) if a.endswith("liblibsimple_darlingserver.a"))
    link_args[ls_idx] = "/out/" + ls_archive.name
    link_args = link_args[:dt_idx] + ["/out/xsim_codesign.o"] + link_args[dt_idx:]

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
            name=f"xsim-dserver-{wave_tag}-link",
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
    if startup_loader_sha256 is not None:
        if startup_loader_sha256.encode("ascii") not in out_binary.read_bytes():
            raise RuntimeError(
                f"Compiled darlingserver missing expected XSIM_STARTUP_LOADER_SHA256 {startup_loader_sha256}"
            )
    rpc_callnums = verify_rpc_callnums(out_binary, expected=expected_rpc_callnums)

    compile_flags = [
        "-O2",
        "-fno-strict-aliasing",
        f'-DXSIM_CATALOG_PATH="{catalog}"',
        f'-DXSIM_CATALOG_SHA="{catalog_sha}"',
        f'-DXSIM_ENTITLEMENTS_PATH="{entitlements}"',
        f'-DXSIM_ENTITLEMENTS_SHA="{entitlements_sha}"',
        "-DXSIM_CATALOG_PUBLISH_ALL=1",
        "-DXSIM_TOKEN_PUBLISH=1",
        "-DXSIM_ENTITLEMENT_SIM_SECTION_POLICY=1",
    ]
    receipt = {
        "darlingserver": str(out_binary),
        "darlingserver_sha256": dserver_sha,
        "source": str(source),
        "source_head": _git_head(source),
        "base_source": str(base_source),
        "catalog": str(catalog),
        "catalog_sha256": catalog_sha,
        "entitlements": str(entitlements),
        "entitlements_sha256": entitlements_sha,
        "patch": str(patch_path),
        "patch_sha256": patch_sha,
        "opt_level": "-O2",
        "all_duct_tape_o2": True,
        "duct_tape_compile_units": len(dt_rows),
        "libsimple_compile_units": len(ls_rows),
        "publish_all": True,
        "token_publish": True,
        "sim_section_policy": True,
        "publish_image": None,
        "compile_flags": compile_flags,
        "compile_units": len(server_rows) + len(dt_rows) + len(ls_rows),
        "duct_tape_overrides": sorted(Path(p).name.removesuffix(".o") for p in dt_rel_objs),
        "rpc_callnums": rpc_callnums,
        "builder_mode": builder_mode,
        "compiler_version": compiler_version,
        "elapsed_seconds": time.time() - started,
    }
    if startup_loader_sha256 is not None:
        receipt["startup_loader_sha256"] = startup_loader_sha256
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def build_wave6_14_dserver(
    *,
    source: Path = WAVE6_14_SOURCE,
    base_source: Path = WAVE6_13_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_14_OUT_ROOT,
    patch_path: Path = WAVE6_14_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.14 darlingserver with all 106 duct-tape TUs and libsimple at -O2."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_14",
        prepare_fn=prepare_wave6_14_source,
        verify_fn=_verify_wave6_14_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


def build_wave6_15_dserver(
    *,
    source: Path = WAVE6_15_SOURCE,
    base_source: Path = WAVE6_14_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_15_OUT_ROOT,
    patch_path: Path = WAVE6_15_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.15 darlingserver with inline RPC/control/logging/batching fast paths."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_15",
        prepare_fn=prepare_wave6_15_source,
        verify_fn=_verify_wave6_15_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


build_step6_wave6_15_dserver = build_wave6_15_dserver


def build_wave6_16_dserver(
    *,
    source: Path = WAVE6_16_SOURCE,
    base_source: Path = WAVE6_15_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_16_OUT_ROOT,
    patch_path: Path = WAVE6_16_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.16 darlingserver with gated Kprintf and expanded inline RPC fast paths."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_16",
        prepare_fn=prepare_wave6_16_source,
        verify_fn=_verify_wave6_16_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


build_step6_wave6_16_dserver = build_wave6_16_dserver


def build_wave6_18_dserver(
    *,
    source: Path = WAVE6_18_SOURCE,
    base_source: Path = WAVE6_16_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_18_OUT_ROOT,
    patch_path: Path = WAVE6_18_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.18 darlingserver with zero-allocation POSIX procfs reads in proc-short-bsd."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_18",
        prepare_fn=prepare_wave6_18_source,
        verify_fn=_verify_wave6_18_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


build_step6_wave6_18_dserver = build_wave6_18_dserver


def build_wave6_19_dserver(
    *,
    source: Path = WAVE6_19_SOURCE,
    base_source: Path = WAVE6_18_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_19_OUT_ROOT,
    patch_path: Path = WAVE6_19_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.19 darlingserver with external-owner UPDATE_INHERITOR=9 sync-IPC backend."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_19",
        prepare_fn=prepare_wave6_19_source,
        verify_fn=_verify_wave6_19_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


build_step6_wave6_19_dserver = build_wave6_19_dserver


def build_wave6_22_dserver(
    *,
    source: Path = WAVE6_22_SOURCE,
    base_source: Path = WAVE6_19_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_22_OUT_ROOT,
    patch_path: Path = WAVE6_22_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.22 darlingserver with _SANDBOX_EXTENSION_NO_REPORT (0x10) token support."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_22",
        prepare_fn=prepare_wave6_22_source,
        verify_fn=_verify_wave6_22_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


build_step6_wave6_22_dserver = build_wave6_22_dserver


def build_wave6_24_dserver(
    *,
    source: Path = WAVE6_24_SOURCE,
    base_source: Path = WAVE6_22_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_24_OUT_ROOT,
    patch_path: Path = WAVE6_24_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.24 darlingserver with peer-PID/audit sandbox_check allowlist and fail telemetry."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_24",
        prepare_fn=prepare_wave6_24_source,
        verify_fn=_verify_wave6_24_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


build_step6_wave6_24_dserver = build_wave6_24_dserver


def build_wave6_25_dserver(
    *,
    source: Path = WAVE6_25_SOURCE,
    base_source: Path = WAVE6_24_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_25_OUT_ROOT,
    patch_path: Path = WAVE6_25_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.25 darlingserver with missing-leaf write token support and syscall-unix/network-outbound checks."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_25",
        prepare_fn=prepare_wave6_25_source,
        verify_fn=_verify_wave6_25_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
    )


build_step6_wave6_25_dserver = build_wave6_25_dserver


def build_wave6_26_dserver(
    *,
    source: Path = WAVE6_26_SOURCE,
    base_source: Path = WAVE6_25_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_26_OUT_ROOT,
    patch_path: Path = WAVE6_26_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.26 darlingserver with 0x10000 tokens, -ESRCH sandbox_check, and 0x5853000B PROC_VERIFY_ID."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_26",
        prepare_fn=prepare_wave6_26_source,
        verify_fn=_verify_wave6_26_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
        expected_rpc_callnums=EXPECTED_WAVE6_26_RPC_CALLNUMS,
    )


build_step6_wave6_26_dserver = build_wave6_26_dserver


def build_wave6_27c_dserver(
    *,
    source: Path = WAVE6_27C_SOURCE,
    base_source: Path = WAVE6_26_SOURCE,
    darling_src: Path = DEFAULT_DARLING_SRC,
    base: Path = DEFAULT_BASE,
    catalog: Path = DEFAULT_CATALOG,
    entitlements: Path = DEFAULT_ENTITLEMENTS,
    out_root: Path = WAVE6_27C_OUT_ROOT,
    patch_path: Path = WAVE6_27C_PATCH,
    codesign_source: Path = CODESIGN_SOURCE,
    builder_image: str = DEFAULT_BUILDER_IMAGE,
    use_host_clang: bool = True,
    prepare_source: bool = False,
    force: bool = False,
    startup_loader_sha256: str | None = None,
) -> dict:
    """Compile Wave 6.27c darlingserver with 512 MiB main-image hash cap and WebKit Mach/IOKit sandbox tokens."""
    return _build_wave6_all_o2_dserver(
        wave_tag="wave6_27c",
        prepare_fn=prepare_wave6_27c_source,
        verify_fn=_verify_wave6_27c_source,
        source=source,
        base_source=base_source,
        darling_src=darling_src,
        base=base,
        catalog=catalog,
        entitlements=entitlements,
        out_root=out_root,
        patch_path=patch_path,
        codesign_source=codesign_source,
        builder_image=builder_image,
        use_host_clang=use_host_clang,
        prepare_source=prepare_source,
        force=force,
        startup_loader_sha256=startup_loader_sha256,
        expected_rpc_callnums=EXPECTED_WAVE6_26_RPC_CALLNUMS,
    )


build_step6_wave6_27c_dserver = build_wave6_27c_dserver


def _resolve_container_loader_sha256(container: str) -> str:
    out = subprocess.check_output(
        [
            "docker",
            "exec",
            container,
            "sha256sum",
            "/usr/libexec/darling/usr/libexec/darling/mldr",
        ],
        text=True,
    )
    return _validate_sha256_hex(out.split()[0])


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--base-source", type=Path, default=DEFAULT_BASE_SOURCE)
    parser.add_argument("--darling-src", type=Path, default=DEFAULT_DARLING_SRC)
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--entitlements", type=Path, default=DEFAULT_ENTITLEMENTS)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--patch", type=Path, default=DEFAULT_PATCH)
    parser.add_argument("--container")
    parser.add_argument("--startup-loader-sha256")
    parser.add_argument("--use-docker", action="store_true")
    parser.add_argument("--prepare-source", action="store_true")
    parser.add_argument("--wave6-7", action="store_true")
    parser.add_argument("--wave6-8", action="store_true")
    parser.add_argument("--wave6-9", action="store_true")
    parser.add_argument("--wave6-11", action="store_true")
    parser.add_argument("--wave6-12", action="store_true")
    parser.add_argument("--wave6-13", action="store_true")
    parser.add_argument("--wave6-14", action="store_true")
    parser.add_argument("--wave6-15", action="store_true")
    parser.add_argument("--wave6-16", action="store_true")
    parser.add_argument("--wave6-18", action="store_true")
    parser.add_argument("--wave6-19", action="store_true")
    parser.add_argument("--wave6-22", action="store_true")
    parser.add_argument("--wave6-24", action="store_true")
    parser.add_argument("--wave6-25", action="store_true")
    parser.add_argument("--wave6-26", action="store_true")
    parser.add_argument("--wave6-27c", action="store_true")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if sum(1 for flag in (args.wave6_7, args.wave6_8, args.wave6_9, args.wave6_11, args.wave6_12, args.wave6_13, args.wave6_14, args.wave6_15, args.wave6_16, args.wave6_18, args.wave6_19, args.wave6_22, args.wave6_24, args.wave6_25, args.wave6_26, args.wave6_27c) if flag) > 1:
        raise ValueError("Cannot specify more than one of --wave6-7, --wave6-8, --wave6-9, --wave6-11, --wave6-12, --wave6-13, --wave6-14, --wave6-15, --wave6-16, --wave6-18, --wave6-19, --wave6-22, --wave6-24, --wave6-25, --wave6-26, and --wave6-27c")
    startup_loader_sha256 = args.startup_loader_sha256
    if startup_loader_sha256 is None and args.container:
        startup_loader_sha256 = _resolve_container_loader_sha256(args.container)
    if args.wave6_27c:
        receipt = build_wave6_27c_dserver(
            source=WAVE6_27C_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_26_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_27C_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_27C_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_26:
        receipt = build_wave6_26_dserver(
            source=WAVE6_26_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_25_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_26_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_26_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_25:
        receipt = build_wave6_25_dserver(
            source=WAVE6_25_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_24_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_25_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_25_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_24:
        receipt = build_wave6_24_dserver(
            source=WAVE6_24_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_22_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_24_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_24_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_22:
        receipt = build_wave6_22_dserver(
            source=WAVE6_22_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_19_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_22_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_22_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_19:
        receipt = build_wave6_19_dserver(
            source=WAVE6_19_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_18_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_19_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_19_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_18:
        receipt = build_wave6_18_dserver(
            source=WAVE6_18_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_16_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_18_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_18_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_16:
        receipt = build_wave6_16_dserver(
            source=WAVE6_16_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_15_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_16_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_16_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_15:
        receipt = build_wave6_15_dserver(
            source=WAVE6_15_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_14_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_15_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_15_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_14:
        receipt = build_wave6_14_dserver(
            source=WAVE6_14_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_13_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_14_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_14_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=startup_loader_sha256,
        )
    elif args.wave6_13:
        receipt = build_wave6_13_dserver(
            source=WAVE6_13_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_12_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_13_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_13_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=args.startup_loader_sha256,
        )
    elif args.wave6_12:
        receipt = build_wave6_12_dserver(
            source=WAVE6_12_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_11_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_12_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_12_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=args.startup_loader_sha256,
        )
    elif args.wave6_11:
        receipt = build_wave6_11_dserver(
            source=WAVE6_11_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_9_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_11_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_11_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=args.startup_loader_sha256,
        )
    elif args.wave6_9:
        receipt = build_wave6_9_dserver(
            source=WAVE6_9_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_8_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_9_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_9_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=args.startup_loader_sha256,
        )
    elif args.wave6_8:
        receipt = build_wave6_8_dserver(
            source=WAVE6_8_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_7_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_8_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_8_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=args.startup_loader_sha256,
        )
    elif args.wave6_7:
        receipt = build_wave6_7_dserver(
            source=WAVE6_7_SOURCE if args.source == DEFAULT_SOURCE else args.source,
            base_source=WAVE6_6B_SOURCE if args.base_source == DEFAULT_BASE_SOURCE else args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=WAVE6_7_OUT_ROOT if args.out_root == DEFAULT_OUT_ROOT else args.out_root,
            patch_path=WAVE6_7_PATCH if args.patch == DEFAULT_PATCH else args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=args.startup_loader_sha256,
        )
    else:
        receipt = build_wave4_dserver(
            source=args.source,
            base_source=args.base_source,
            darling_src=args.darling_src,
            base=args.base,
            catalog=args.catalog,
            entitlements=args.entitlements,
            out_root=args.out_root,
            patch_path=args.patch,
            use_host_clang=not args.use_docker,
            prepare_source=args.prepare_source,
            force=args.force,
            startup_loader_sha256=args.startup_loader_sha256,
        )
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
