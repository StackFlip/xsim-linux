#!/usr/bin/env python3
"""Boot an isolated clean display tree on xsim-metal-step2 and trace iconservicesagent Metal traffic."""
from __future__ import annotations

import argparse
import base64
import hashlib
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

CACHE_BASE = Path("/mnt/DATA/xsim-linux-cache")
DEFAULT_BUILD = CACHE_BASE / "v1b-compare-claude/b-C"
DEFAULT_CONTROLLER = DEFAULT_BUILD / "controller"
DEFAULT_STEP2_BUILD = CACHE_BASE / "metal-step2-build"
DEFAULT_TREE = CACHE_BASE / "metal-boot-r1"
DEFAULT_CONTAINER = "xsim-clean-metal-step2"
DEFAULT_M2V_CLI = CACHE_BASE / "m2v-target/debug/metal2vulkan"
DEFAULT_M2V_PROFILE = Path(
    "/home/sal/repo/steelbrain/metal2vulkan/crates/metal2vulkan-validation/profiles/lavapipe.json"
)
DEFAULT_VULKAN_HOST_BIN = CACHE_BASE / "m2v-target/debug/metal-vulkan-host"
DEFAULT_M2V_CACHE_DIR = CACHE_BASE / "m2v-pipeline-cache"
DEFAULT_VK_ICD = "/usr/share/vulkan/icd.d/lvp_icd.json"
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
    r"vulkan_rc=(-?\d+) status=(\d+) error=(\d+) sent_100_101=(-?\d+)\s*$"
)
_PEER_NULL_EVENT_RE = re.compile(r"^metal-sim-server peer_event .*type=0x0\b")
_SUBMIT_COMMAND_BUFFER_RE = re.compile(r"^metal-sim-server recv .*messageType=6\b")
_REPLACE_REGION_OK_RE = re.compile(r"\bop=2\s+replaceRegion=ok\b")
_GET_BYTES_OK_RE = re.compile(r"\bop=5\s+getBytes=ok\b")

_ICONS_CACHE_REL = Path(
    "device/data/Containers/Shared/SystemGroup/"
    "systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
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


def validate_guest_socket_path(sock_path: Path) -> str:
    """Validate that the guest /Volumes/SystemRoot AF_UNIX path fits in Darling sun_path (104B)."""
    guest = "/Volumes/SystemRoot" + str(Path(sock_path))
    byte_len = len(guest.encode("utf-8"))
    if byte_len >= 104:
        raise ValueError(
            f"Guest AF_UNIX socket path must be < 104 UTF-8 bytes (got {byte_len}): {guest}"
        )
    return guest


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _append_colon_path(existing_raw: str, guest_item: str) -> str:
    items = [item for item in existing_raw.split(":") if item]
    if guest_item not in items:
        items.append(guest_item)
    return ":".join(items)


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
    env["DYLD_INSERT_LIBRARIES"] = _append_colon_path(
        env.get("DYLD_INSERT_LIBRARIES", ""), guest_dylib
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


def _refresh_manifest_hashes(config_dir: Path) -> str:
    manifest_path = config_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text())
    manifest["generated_files"] = {
        name: sha256_file(config_dir / name)
        for name in manifest["generated_files"]
        if (config_dir / name).exists()
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return sha256_file(manifest_path)


def patch_boot_config_for_metal(
    root: Path,
    metal_dylib_path: Path,
    target_prog: str = "iconservicesagent",
    enable_backboardd_metal: bool = False,
) -> dict:
    """Inject XsimMetalHostSim.dylib into boot launchd configs (and backboardd if requested)."""
    root = Path(root)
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
    plist_data = plistlib.loads(bp_path.read_bytes())
    child_env = plist_data["Bootstrap"]["Child"]
    child_env["DYLD_INSERT_LIBRARIES"] = _append_colon_path(
        child_env.get("DYLD_INSERT_LIBRARIES", ""), guest_dylib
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
        ui_child_env["DYLD_INSERT_LIBRARIES"] = _append_colon_path(
            ui_child_env.get("DYLD_INSERT_LIBRARIES", ""), guest_dylib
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
            vulkan_submit_results.append(
                {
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
            )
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


def _copy_via_container(container: str, src: Path, dst: Path) -> bool:
    proc = subprocess.run(
        ["docker", "exec", "--user", "root", container, "cat", str(src)],
        capture_output=True,
    )
    if proc.returncode != 0 or not proc.stdout:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(proc.stdout)
    return True


def _populate_icons_cache_inventory(
    container: str,
    cache_dir: Path,
    icons_dir: Path,
    inventory: dict,
) -> None:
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
                _ICONS_CACHE_SCAN_SCRIPT,
                str(cache_dir),
                str(_MAX_ISDATA_COPY_BYTES),
            ],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        inventory["error"] = repr(exc)
        return

    if proc.returncode != 0 or not proc.stdout.strip():
        stderr_tail = (proc.stderr or "").strip()[:400]
        inventory["error"] = f"docker exec rc={proc.returncode}: {stderr_tail}"
        return

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        inventory["error"] = f"invalid inventory JSON: {exc}"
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


def _collect_phase2_evidence(
    tree: Path,
    evidence_dir: Path,
    container: str = DEFAULT_CONTAINER,
) -> dict:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    for name in (
        "metal-sim-server.log",
        "metal-vulkan-host.log",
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
            if any(
                k in item.name
                for k in ("iconservices", "SpringBoard", "lsd", "runningboard", "backboard")
            ):
                _copy_if_exists(item, evidence_dir / log_dir_name / item.name)

    dumps_src = tree / "metal-dumps"
    dumps_dst = evidence_dir / "metal-dumps"
    if dumps_dst.exists():
        shutil.rmtree(dumps_dst)
    if dumps_src.is_dir():
        shutil.copytree(dumps_src, dumps_dst)

    frames_src = tree / "frames"
    if frames_src.is_dir():
        pngs = sorted(p for p in frames_src.glob("*.png") if p.is_file())[-10:]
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


def _monitor_metal_server(
    tree: Path,
    stop_event: threading.Event,
    settle_seconds: float,
    max_seconds: float,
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
            if peer_seen and last_activity is not None and (now - last_activity) >= settle_seconds:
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


def build_vulkan_host_env(
    vk_icd: str = DEFAULT_VK_ICD,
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


def _start_vulkan_host(
    vulkan_host_bin: Path,
    sock_path: Path,
    cache_dir: Path,
    log_path: Path,
    vk_icd: str = DEFAULT_VK_ICD,
    lp_threads: int | None = None,
) -> tuple[subprocess.Popen, object]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    if sock_path.exists():
        sock_path.unlink()
    log_file = log_path.open("w", encoding="utf-8")
    env = build_vulkan_host_env(vk_icd=vk_icd, lp_threads=lp_threads)
    proc = subprocess.Popen(
        [
            str(vulkan_host_bin),
            "--socket",
            str(sock_path),
            "--cache-dir",
            str(cache_dir),
        ],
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


def resolve_trace_targeting(
    target_prog: str | None = None,
    enable_backboardd_metal: bool = False,
    service_name: str | None = None,
) -> tuple[str, str]:
    resolved_target = (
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
    return resolved_target, resolved_service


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
) -> dict:
    tree = Path(tree)
    build = Path(build)
    controller = build / "controller"
    step2_build = Path(step2_build)
    evidence_dir = Path(evidence_dir)
    vulkan_host_bin = Path(vulkan_host_bin)
    m2v_cache_dir = Path(m2v_cache_dir)
    resolved_target, resolved_service = resolve_trace_targeting(
        target_prog=target_prog,
        enable_backboardd_metal=enable_backboardd_metal,
        service_name=service_name,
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
    prep = subprocess.run(prep_cmd, capture_output=True, text=True)
    if prep.returncode:
        if prep.stdout:
            print(prep.stdout, file=sys.stderr, flush=True)
        if prep.stderr:
            print(prep.stderr, file=sys.stderr, flush=True)
        prep.check_returncode()

    metal_dylib = step2_build / "XsimMetalHostSim.dylib"
    patch_info = patch_boot_config_for_metal(
        tree,
        metal_dylib,
        target_prog=resolved_target,
        enable_backboardd_metal=enable_backboardd_metal,
    )
    # prepare_clean_boot chowns tree to 1000:1000; match after editing plist/manifest.
    subprocess.run(["docker", "exec", "--user", "root", container, "chown", "-R", "1000:1000", str(tree)], check=True)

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
            "XSIM_RENDER_OUTPUT": str(tree),
            "XSIM_RENDER_PREFIX": str(tree / "prefix"),
            "XSIM_DISPLAY_KEEP_SERVING": "1",
            "XSIM_DISPLAY_SYSTEMSTATUS": "1",
            "XSIM_DISPLAY_FRAME_CAPTURE": "1",
            "XSIM_DISPLAY_DATA_SNAPSHOTS": "1",
        }
    )

    minutetimer, host_services = _import_controller_modules(controller)
    orig_start = host_services.Services.start

    def wrapped_start(self):
        orig_start(self)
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
        metal_args = [
            guest(step2_build / "metal-sim-server"),
            "--service",
            resolved_service,
        ]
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
        self.jobs.append(METAL_SERVICE_LABEL)
        self.command("submit-metal-sim-server", cmd[len(self.d) :])
        self.wait(log, f"metal-sim-server ready service={resolved_service}")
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

    orig_close = host_services.Services.close
    icons_inventory: dict | None = None

    def wrapped_close(self):
        nonlocal icons_inventory
        if icons_inventory is None:
            icons_inventory = capture_icons_cache_inventory(container, tree, evidence_dir)
        return orig_close(self)

    host_services.Services.start = wrapped_start
    host_services.Services.close = wrapped_close
    stop_event = threading.Event()
    monitor = threading.Thread(
        target=_monitor_metal_server,
        args=(tree, stop_event, settle_seconds, max_seconds),
        daemon=True,
    )
    started = time.time()
    exec_error = None
    vulkan_proc = None
    vulkan_log_file = None
    monitor_started = False
    try:
        if enable_vulkan_host and sock_path is not None:
            vulkan_log_path = tree / "metal-vulkan-host.log"
            vulkan_proc, vulkan_log_file = _start_vulkan_host(
                vulkan_host_bin,
                sock_path,
                m2v_cache_dir,
                vulkan_log_path,
                vk_icd=vk_icd,
                lp_threads=lp_threads,
            )
            _wait_vulkan_host_ready(vulkan_proc, vulkan_log_path, timeout_seconds=20.0)
        monitor.start()
        monitor_started = True
        minutetimer.execute()
    except BaseException as exc:
        exec_error = repr(exc)
        raise
    finally:
        host_services.Services.start = orig_start
        host_services.Services.close = orig_close
        stop_event.set()
        if monitor_started:
            monitor.join(timeout=15)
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
        if icons_inventory is None:
            icons_inventory = capture_icons_cache_inventory(container, tree, evidence_dir)
        summary = _collect_phase2_evidence(tree, evidence_dir, container=container)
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
            "guest_vulkan_socket": guest_sock,
            "metal_version": metal_version,
            "prepare_stdout": prep.stdout,
            "patch": patch_info,
            "elapsed_seconds": time.time() - started,
            "exec_error": exec_error,
            "icons_cache": icons_inventory,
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
    parser.add_argument("--enable-vulkan-host", action="store_true")
    parser.add_argument("--vulkan-host-bin", type=Path, default=DEFAULT_VULKAN_HOST_BIN)
    parser.add_argument("--vk-icd", default=DEFAULT_VK_ICD)
    parser.add_argument("--lp-threads", type=int, default=None)
    parser.add_argument("--no-dumps", action="store_false", dest="enable_dumps")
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
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
