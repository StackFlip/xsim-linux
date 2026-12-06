"""Offline build and Mach-O verification tests for Metal Step 2 artifacts."""

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.build_metal_sim_step2 import (
    DEFAULT_DISPLAY_BASE,
    DEFAULT_SYSROOT,
    DEFAULT_VULKAN_HOST_BIN as BUILD_DEFAULT_VULKAN_HOST_BIN,
    freeze_metal_host_snapshot,
    sha256,
)
from tools.metal_host_config import (
    DEFAULT_METAL_SERVICE,
    DEFAULT_METAL_TARGET_PROG,
    DEFAULT_VK_ICD_LAVAPIPE,
    DEFAULT_VK_ICD_NVIDIA,
    select_vk_icd,
    verify_metal_snapshot,
)
from tools.run_metal_boot_trace import (
    DEFAULT_BUILD,
    DEFAULT_VK_ICD,
    DEFAULT_VULKAN_HOST_BIN,
    WALLPAPER_TARGET_PROGS,
    WIDGET_TARGET_PROGS,
    _CONTAINER_VALIDATE_COMPOSITION_SCRIPT,
    _ENSURE_ICONS_ACCOUNTS_SCRIPT,
    _ICONS_CACHE_OWNERSHIP_SCRIPT,
    _ICONS_CACHE_SUFFIX,
    _POSTER_STORE_SUFFIX,
    _RESEED_LSD_SCRIPT,
    _collect_phase2_evidence,
    _copy_if_exists,
    _interactive_settings_worker,
    _map_dir_to_container_path,
    _monitor_metal_server,
    _ocr_tsv_rows,
    _reconcile_dyld_shared_cache_in_config_dir,
    _replace_colon_basename,
    _replace_dylib_in_config_dir,
    _start_vulkan_host,
    build_vulkan_host_env,
    capture_icons_cache_inventory,
    capture_lsd_store_snapshot,
    chown_post_prepare_paths,
    collect_step6_original_jobs,
    count_home_icon_color_pixels,
    ensure_icons_cache_ownership,
    find_tap_target_point,
    patch_boot_config_for_metal,
    prepare_reused_boot_tree,
    reseed_lsd_in_tree,
    resolve_trace_targeting,
    run_boot_trace,
    seed_icons_cache_dir,
    seed_lsd_store_dir,
    seed_poster_store_dir,
    stage_original_jobs_in_tree,
    summarize_boot_profile,
    summarize_metal_server_log,
    suppress_iokitd_override,
    translate_function_ir_blobs,
    validate_guest_socket_path,
)
from xsim.macho import MachO


def load_build_versions(image: MachO) -> list[tuple[int, int, int]]:
    versions = []
    for kind, at, size in image.commands:
        if kind == 0x32 and size >= 24:  # LC_BUILD_VERSION
            platform, minos, sdk, _ = struct.unpack_from("<4I", image.data, at + 8)
            versions.append((platform, minos, sdk))
    return versions


def load_dylibs(image: MachO) -> list[str]:
    dylibs = []
    for kind, at, size in image.commands:
        if kind == 0x0C and size >= 24:  # LC_LOAD_DYLIB
            name_offset = struct.unpack_from("<I", image.data, at + 8)[0]
            raw = image.data[at + name_offset:at + size]
            dylibs.append(raw.split(b"\0", 1)[0].decode("utf-8"))
    return dylibs


def load_sections(image: MachO) -> list[tuple[str, str]]:
    sections = []
    for kind, at, size in image.commands:
        if kind == 0x19 and size >= 72:  # LC_SEGMENT_64
            nsects = struct.unpack_from("<I", image.data, at + 64)[0]
            for idx in range(nsects):
                sec_at = at + 72 + idx * 80
                sectname = image.data[sec_at:sec_at + 16].split(b"\0", 1)[0].decode("ascii")
                segname = image.data[sec_at + 16:sec_at + 32].split(b"\0", 1)[0].decode("ascii")
                sections.append((segname, sectname))
    return sections


class MetalSimStep2BuildTests(unittest.TestCase):
    def test_offline_build_produces_valid_x86_64_macho_artifacts(self):
        if not (DEFAULT_SYSROOT / "usr/lib/libSystem.B.dylib").exists():
            self.skipTest(f"macOS display sysroot unavailable at {DEFAULT_SYSROOT}")
        if not (DEFAULT_DISPLAY_BASE / "sfb-listener").exists():
            self.skipTest(f"display provider base unavailable at {DEFAULT_DISPLAY_BASE}")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "metal-step2"
            res = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/build_metal_sim_step2.py"),
                    "--output",
                    str(out),
                    "--runtime",
                    str(Path(tmp) / "absent-runtime"),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            summary = json.loads(res.stdout)
            self.assertTrue(summary["built"])
            self.assertFalse(summary["installed"])

            manifest_path = out / "manifest.json"
            self.assertTrue(manifest_path.is_file())
            manifest = json.loads(manifest_path.read_text())

            server_path = out / "metal-sim-server"
            shmem_wire_path = out / "XsimXPCShmemWire.dylib"
            probe_path = out / "metal-sim-probe-sim"
            bridge_path = out / "XsimMetalHostSim.dylib"
            self.assertTrue(server_path.is_file())
            self.assertTrue(shmem_wire_path.is_file())
            self.assertTrue(probe_path.is_file())
            self.assertTrue(bridge_path.is_file())
            self.assertEqual(
                sha256(server_path), manifest["artifacts"]["metal-sim-server"]["sha256"]
            )
            self.assertEqual(
                sha256(shmem_wire_path), manifest["artifacts"]["XsimXPCShmemWire.dylib"]["sha256"]
            )
            self.assertEqual(
                sha256(probe_path), manifest["artifacts"]["metal-sim-probe-sim"]["sha256"]
            )
            self.assertEqual(
                sha256(bridge_path), manifest["artifacts"]["XsimMetalHostSim.dylib"]["sha256"]
            )

            server_macho = MachO.open(server_path)
            self.assertEqual(struct.unpack_from("<I", server_macho.data, 12)[0], 2)  # MH_EXECUTE
            server_vers = load_build_versions(server_macho)
            self.assertTrue(server_vers)
            self.assertEqual(server_vers[0][0], 1)  # PLATFORM_MACOS
            server_libs = load_dylibs(server_macho)
            self.assertIn("/usr/lib/libSystem.B.dylib", server_libs)
            self.assertIn("/usr/lib/system/libxpc.dylib", server_libs)
            self.assertIn("@rpath/XsimIOSurface.dylib", server_libs)

            dp_dir = out / "display-provider"
            dp_snap = json.loads((dp_dir / "snapshot.json").read_text())
            self.assertEqual(
                sha256(dp_dir / "snapshot.json"),
                manifest["display_provider"]["snapshot_sha256"],
            )
            for rel in (
                "addon.json",
                "host-mode-configuration.json",
                "sfb-listener",
                "iosurface-remote-server",
                "XsimIOSurface.dylib",
                "IOSurface.framework/IOSurface",
                "IOSurface.framework/Versions/A/IOSurface",
            ):
                p = dp_dir / rel
                self.assertEqual(sha256(p), dp_snap["files"][rel])
                self.assertEqual(p.stat().st_mode & 0o222, 0)

            shmem_wire_macho = MachO.open(shmem_wire_path)
            self.assertEqual(struct.unpack_from("<I", shmem_wire_macho.data, 12)[0], 6)  # MH_DYLIB
            shmem_wire_vers = load_build_versions(shmem_wire_macho)
            self.assertTrue(shmem_wire_vers)
            self.assertEqual(shmem_wire_vers[0][0], 1)  # PLATFORM_MACOS
            for symbol in ("_xpc_shmem_map", "_xpc_shmem_get_length", "__xpc_shmem_get_mach_port"):
                self.assertIn(symbol, shmem_wire_macho.symbols)
            shmem_wire_libs = load_dylibs(shmem_wire_macho)
            self.assertIn("/usr/lib/libSystem.B.dylib", shmem_wire_libs)
            self.assertIn("/usr/lib/libobjc.A.dylib", shmem_wire_libs)
            self.assertIn("/usr/lib/system/libxpc.dylib", shmem_wire_libs)

            probe_macho = MachO.open(probe_path)
            self.assertEqual(struct.unpack_from("<I", probe_macho.data, 12)[0], 2)  # MH_EXECUTE
            probe_vers = load_build_versions(probe_macho)
            self.assertTrue(probe_vers)
            self.assertEqual(probe_vers[0][0], 7)  # PLATFORM_IOSSIMULATOR
            self.assertEqual(probe_vers[0][1], (26 << 16) | (5 << 8))  # 26.5
            probe_libs = load_dylibs(probe_macho)
            self.assertIn("/usr/lib/libSystem.B.dylib", probe_libs)
            self.assertIn("/usr/lib/libobjc.A.dylib", probe_libs)
            self.assertIn(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",
                probe_libs,
            )
            self.assertIn("/System/Library/Frameworks/Metal.framework/Metal", probe_libs)

            bridge_macho = MachO.open(bridge_path)
            self.assertEqual(struct.unpack_from("<I", bridge_macho.data, 12)[0], 6)  # MH_DYLIB
            bridge_vers = load_build_versions(bridge_macho)
            self.assertTrue(bridge_vers)
            self.assertEqual(bridge_vers[0][0], 7)  # PLATFORM_IOSSIMULATOR
            self.assertEqual(bridge_vers[0][1], (26 << 16) | (5 << 8))  # 26.5
            self.assertIn(("__DATA", "__interpose"), load_sections(bridge_macho))
            self.assertIn("_xsim_metal_host_use_parent_port", bridge_macho.symbols)
            self.assertIn("native/display/metal_host_trampoline.S", manifest["sources"])
            self.assertIn("native/display/metal_vulkan_ipc.h", manifest["sources"])
            self.assertEqual(
                sha256(ROOT / "native/display/metal_vulkan_ipc.h"),
                manifest["sources"]["native/display/metal_vulkan_ipc.h"],
            )
            disasm = subprocess.run(
                ["llvm-objdump", "-d", str(bridge_path)],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            for sym in (
                "_xsim_metal_tramp_lookup",
                "_xsim_metal_tramp_create",
                "_xsim_metal_tramp_enable",
            ):
                header = f"<{sym}>:"
                self.assertIn(header, disasm)
                block = disasm.split(header, 1)[1].split("\n\n", 1)[0]
                self.assertRegex(block, r"\bjmpq\s+\*")
                self.assertNotRegex(block, r"\bcallq\s+\*")
            bridge_libs = load_dylibs(bridge_macho)
            self.assertIn("/usr/lib/libSystem.B.dylib", bridge_libs)
            self.assertIn("/usr/lib/system/libxpc.dylib", bridge_libs)

            diag_path = out / "XsimDiagStderrSim.dylib"
            self.assertTrue(diag_path.is_file())
            self.assertEqual(
                sha256(diag_path),
                manifest["artifacts"]["XsimDiagStderrSim.dylib"]["sha256"],
            )
            self.assertEqual(
                sha256(ROOT / "native/display/xsim_diag_stderr.c"),
                manifest["sources"]["native/display/xsim_diag_stderr.c"],
            )
            diag_macho = MachO.open(diag_path)
            self.assertEqual(struct.unpack_from("<I", diag_macho.data, 12)[0], 6)  # MH_DYLIB
            diag_vers = load_build_versions(diag_macho)
            self.assertTrue(diag_vers)
            self.assertEqual(diag_vers[0][0], 7)  # PLATFORM_IOSSIMULATOR
            self.assertEqual(diag_vers[0][1], (26 << 16) | (5 << 8))  # 26.5
            self.assertIn("/usr/lib/libSystem.B.dylib", load_dylibs(diag_macho))
            diag_secs = load_sections(diag_macho)
            self.assertTrue(
                ("__TEXT", "__init_offsets") in diag_secs
                or ("__DATA", "__mod_init_func") in diag_secs
            )

            for dylib_name, expected_sym in (
                ("XsimRuntimeHostInitSim.dylib", "_xsim_runtime_host_check_xpc_lookup_gate"),
                ("XsimIOSurfaceHostSim.dylib", "_xsim_iosurface_host_check_xpc_image"),
            ):
                extra_path = out / dylib_name
                self.assertTrue(extra_path.is_file(), dylib_name)
                self.assertEqual(sha256(extra_path), manifest["artifacts"][dylib_name]["sha256"])
                extra_macho = MachO.open(extra_path)
                self.assertEqual(struct.unpack_from("<I", extra_macho.data, 12)[0], 6)
                extra_vers = load_build_versions(extra_macho)
                self.assertTrue(extra_vers)
                self.assertEqual(extra_vers[0][0], 7)
                self.assertEqual(extra_vers[0][1], (26 << 16) | (5 << 8))
                self.assertIn(expected_sym, extra_macho.symbols)
                self.assertIn("/usr/lib/libSystem.B.dylib", load_dylibs(extra_macho))


class MetalBootTraceHelpersTests(unittest.TestCase):
    def test_patch_boot_config_updates_bootstrap_and_manifest_preserving_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "metal-boot-test"
            config = root / "configuration"
            jobs = config / "jobs"
            jobs.mkdir(parents=True)

            apple_plist = Path(tmp) / "AppleIconServices.plist"
            apple_plist.write_bytes(b"apple-original-plist")
            icon_job = jobs / "com.apple.iconservices.iconservicesagent.plist"
            icon_job.symlink_to(os.path.relpath(apple_plist, jobs))

            bp_path = config / "launchd_bootstrap.plist"
            bp_data = {
                "Bootstrap": {
                    "Self": {"XPC_SIMULATOR_LAUNCHD_NAME": "org.test"},
                    "Child": {
                        "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimXPCShmemSim.dylib",
                        "XSIM_IOSURFACE_HOST_BRIDGE": "1",
                    },
                }
            }
            bp_path.write_bytes(plistlib.dumps(bp_data, sort_keys=False))

            env_path = config / "environment.json"
            env_path.write_text("{}\n")

            manifest_path = config / "manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "generated_files": {
                            "launchd_bootstrap.plist": "stale",
                            "environment.json": "stale",
                        }
                    }
                )
            )

            dylib = Path("/mnt/DATA/xsim-linux-cache/metal-step2-build/XsimMetalHostSim.dylib")
            result = patch_boot_config_for_metal(root, dylib, target_prog="iconservicesagent")
            patch_second = patch_boot_config_for_metal(root, dylib, target_prog="iconservicesagent")
            self.assertEqual(result["launchd_bootstrap_sha256"], patch_second["launchd_bootstrap_sha256"])

            self.assertTrue(icon_job.is_symlink())
            updated = plistlib.loads(bp_path.read_bytes())["Bootstrap"]["Child"]
            self.assertEqual(
                updated["DYLD_INSERT_LIBRARIES"],
                "/Volumes/SystemRoot/a/XsimXPCShmemSim.dylib:/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/metal-step2-build/XsimMetalHostSim.dylib",
            )
            self.assertEqual(updated["XSIM_METAL_HOST_BRIDGE"], "1")
            self.assertEqual(updated["XSIM_METAL_HOST_TARGET_PROG"], "iconservicesagent")

            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(
                manifest["generated_files"]["launchd_bootstrap.plist"],
                hashlib.sha256(bp_path.read_bytes()).hexdigest(),
            )
            self.assertEqual(
                manifest["generated_files"]["environment.json"],
                hashlib.sha256(env_path.read_bytes()).hexdigest(),
            )

    def test_summarize_metal_server_log_parses_messages_shmem_and_mtlb_dumps(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump_dir = Path(tmp) / "dumps"
            dump_dir.mkdir()
            (dump_dir / "msg-000002-t15-functionIR.bin").write_bytes(b"MTLB\x01\x00\x00\x00rest")
            (dump_dir / "msg-000003-t12-command.bin").write_bytes(
                struct.pack("<2I", 14, 64) + b"\x00" * 56
            )

            log = "\n".join(
                [
                    "metal-sim-server ready service=com.apple.metal.simulator.iconservicesagent",
                    "metal-sim-server peer_connected peer=1 client_pid=42",
                    "metal-sim-server recv seq=1 peer=1 client_pid=42 has_messageType=1 messageType=0 connectionType=0 in_processRef=0 in_version=1",
                    "metal-sim-server field seq=1 key=messageType type=uint64 val=0 (0x0)",
                    "metal-sim-server recv seq=2 peer=1 client_pid=42 has_messageType=1 messageType=15 connectionType=0 in_processRef=0 in_version=0",
                    "metal-sim-server field seq=2 key=functionIR type=data len=12",
                    "metal-sim-server blob seq=2 messageType=15 tag=functionIR bytes=12 head=4d544c42...",
                    "metal-sim-server shmem seq=2 key=sharedMem port=999 declared_len=4096 mapped_bytes=4096 addr=0x1000 errno=0 head=deadbeef",
                    "metal-sim-server reply seq=2 messageType=15 unsupported_error_set=1",
                ]
            )
            summary = summarize_metal_server_log(log, dump_dir)
            self.assertTrue(summary["ready"])
            self.assertEqual(len(summary["peers"]), 1)
            self.assertEqual(summary["total_messages"], 2)
            self.assertEqual(summary["message_type_counts"], {"0": 1, "15": 1})
            self.assertEqual(summary["shmems"][0]["mapped_bytes"], 4096)
            self.assertEqual(len(summary["dump_files"]), 2)
            mtlb = next(d for d in summary["dump_files"] if d["is_mtlb"])
            self.assertEqual(mtlb["name"], "msg-000002-t15-functionIR.bin")
            cmd = next(d for d in summary["dump_files"] if "command" in d["name"])
            self.assertEqual(cmd["serializer_op"], 14)
            self.assertEqual(cmd["serializer_total_size"], 64)
            self.assertEqual(summary["serializer_op_counts"], {"14": 1})
            self.assertEqual(summary["deletes"], [])
            self.assertEqual(summary["vulkan_buffer_refs"], [])
            self.assertEqual(summary["vulkan_queue_refs"], [])
            self.assertEqual(summary["vulkan_texture_refs"], [])
            self.assertEqual(summary["vulkan_sampler_refs"], [])
            self.assertEqual(summary["vulkan_depth_stencil_refs"], [])
            self.assertEqual(summary["vulkan_function_refs"], [])
            self.assertEqual(summary["vulkan_render_pipeline_refs"], [])
            self.assertEqual(summary["vulkan_replace_region_count"], 0)
            self.assertEqual(summary["vulkan_get_bytes_count"], 0)
            self.assertEqual(summary["peer_null_events"], 0)
            self.assertEqual(summary["submit_command_buffer_count"], 0)

    def test_validate_guest_socket_path_enforces_darwin_sun_path_limit(self):
        prefix = "/Volumes/SystemRoot"
        max_ok_host = "/" + "a" * (103 - len(prefix) - 1)
        exact_103 = validate_guest_socket_path(Path(max_ok_host))
        self.assertEqual(len(exact_103.encode("utf-8")), 103)
        self.assertEqual(
            validate_guest_socket_path(Path("/mnt/DATA/xsim-linux-cache/metal-boot-r1/mvh.sock")),
            "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/metal-boot-r1/mvh.sock",
        )

        exact_104_host = "/" + "a" * (104 - len(prefix) - 1)
        with self.assertRaises(ValueError):
            validate_guest_socket_path(Path(exact_104_host))

        utf8_over_host = "/" + "é" * 50
        with self.assertRaises(ValueError):
            validate_guest_socket_path(Path(utf8_over_host))

    def test_summarize_metal_server_log_parses_vulkan_replies_deletes_and_op_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            dump_dir = Path(tmp) / "dumps"
            dump_dir.mkdir()
            (dump_dir / "msg-000004-t12-command.bin").write_bytes(
                struct.pack("<2I", 37, 12) + b"\x00" * 4
            )
            (dump_dir / "msg-000008-t12-command.bin").write_bytes(
                struct.pack("<2I", 14, 32) + b"\x00" * 24
            )
            (dump_dir / "msg-000009-t12-command.bin").write_bytes(
                struct.pack("<2I", 14, 48) + b"\x00" * 40
            )
            (dump_dir / "msg-000010-t14-command.bin").write_bytes(
                struct.pack("<3I", 1000, 12, 11)
            )

            log = "\n".join(
                [
                    "metal-sim-server vulkan_connected socket=/Volumes/SystemRoot/tmp/mvh.sock",
                    "metal-sim-server ready service=com.apple.metal.simulator.iconservicesagent",
                    "metal-sim-server peer_connected peer=1 client_pid=42",
                    "metal-sim-server recv seq=1 peer=1 client_pid=42 has_messageType=1 messageType=0 connectionType=0 in_processRef=0 in_version=1",
                    "metal-sim-server reply seq=1 handshake connType=0 processRef=1 version=3 registryID=0x100000001 hostFeatureProfile=0",
                    "metal-sim-server recv seq=2 peer=1 client_pid=42 has_messageType=1 messageType=1 connectionType=0 in_processRef=0 in_version=0",
                    "metal-sim-server shmem seq=2 key=sharedMem port=999 declared_len=4096 mapped_bytes=4096 addr=0x1000 errno=0 head=deadbeef",
                    "metal-sim-server map_files seq=2 path=/Volumes/SystemRoot/proc/self/map_files/1000-2000 fd=5 errno=0",
                    "metal-sim-server reply seq=2 messageType=1 bufferRef=11 shmem_mode=map_files_fd",
                    "metal-sim-server recv seq=3 peer=1 client_pid=42 has_messageType=1 messageType=1 connectionType=0 in_processRef=0 in_version=0",
                    "metal-sim-server reply seq=3 messageType=1 bufferRef=12 shmem_mode=inline",
                    "metal-sim-server recv seq=4 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                    "metal-sim-server reply seq=4 messageType=12 op=37 replyData=32",
                    "metal-sim-server recv seq=5 peer=1 client_pid=42 has_messageType=1 messageType=7 connectionType=0 in_processRef=0 in_version=0",
                    "metal-sim-server reply seq=5 messageType=7 commandQueueRef=21",
                    "metal-sim-server recv seq=6 peer=1 client_pid=42 has_messageType=1 messageType=14 connectionType=0 in_processRef=0 in_version=0",
                    "metal-sim-server delete seq=6 peer=1 processRef=1 op=1000 total_size=12 ref=11",
                    "metal-sim-server delete seq=7 op=1008 ref=21",
                ]
            )
            summary = summarize_metal_server_log(log, dump_dir)
            self.assertTrue(summary["ready"])
            self.assertEqual(summary["total_messages"], 6)
            self.assertEqual(summary["vulkan_buffer_refs"], [11, 12])
            self.assertEqual(summary["vulkan_queue_refs"], [21])
            self.assertEqual(
                summary["deletes"],
                [
                    {
                        "seq": 6,
                        "op": 1000,
                        "ref": 11,
                        "peer": 1,
                        "processRef": 1,
                        "total_size": 12,
                    },
                    {"seq": 7, "op": 1008, "ref": 21},
                ],
            )
            self.assertEqual(
                summary["serializer_op_counts"],
                {"37": 1, "14": 2, "1000": 1},
            )

    def test_summarize_metal_server_log_parses_step3b_resources_transfers_and_deletes(self):
        log = "\n".join(
            [
                "metal-sim-server vulkan_connected socket=/Volumes/SystemRoot/tmp/mvh.sock",
                "metal-sim-server ready service=com.apple.metal.simulator.iconservicesagent",
                "metal-sim-server peer_connected peer=1 client_pid=42",
                "metal-sim-server recv seq=1 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=1 messageType=12 op=1 textureRef=101",
                "metal-sim-server recv seq=2 peer=1 client_pid=42 has_messageType=1 messageType=8 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=2 messageType=8 op=1 textureRef=102",
                "metal-sim-server recv seq=3 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=3 messageType=12 op=3 samplerRef=201",
                "metal-sim-server recv seq=4 peer=1 client_pid=42 has_messageType=1 messageType=8 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=4 messageType=8 op=4 depthStencilRef=301",
                "metal-sim-server recv seq=5 peer=1 client_pid=42 has_messageType=1 messageType=15 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=5 messageType=15 op=15 functionRef=401",
                "metal-sim-server recv seq=6 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=6 messageType=12 op=2 replaceRegion=ok bytes=64",
                "metal-sim-server recv seq=7 peer=1 client_pid=42 has_messageType=1 messageType=9 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=7 messageType=9 op=2 replaceRegion=ok bytes=128",
                "metal-sim-server recv seq=8 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=8 messageType=12 op=2 error=\"out of bounds\" rc=0 status=1",
                "metal-sim-server recv seq=9 peer=1 client_pid=42 has_messageType=1 messageType=10 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=9 messageType=10 op=5 getBytes=ok bytes=64",
                "metal-sim-server recv seq=10 peer=1 client_pid=42 has_messageType=1 messageType=10 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=10 messageType=10 op=5 error=\"missing texture\" rc=0 status=1",
                "metal-sim-server recv seq=11 peer=1 client_pid=42 has_messageType=1 messageType=14 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server delete seq=11 peer=1 processRef=1 op=1001 total_size=12 ref=101",
                "metal-sim-server recv seq=12 peer=1 client_pid=42 has_messageType=1 messageType=14 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server delete seq=12 peer=1 processRef=1 op=1002 total_size=12 ref=201",
                "metal-sim-server recv seq=13 peer=1 client_pid=42 has_messageType=1 messageType=14 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server delete seq=13 peer=1 processRef=1 op=1003 total_size=12 ref=301",
                "metal-sim-server recv seq=14 peer=1 client_pid=42 has_messageType=1 messageType=14 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server delete seq=14 peer=1 processRef=1 op=1005 total_size=12 ref=401",
            ]
        )
        summary = summarize_metal_server_log(log)
        self.assertTrue(summary["ready"])
        self.assertEqual(summary["total_messages"], 14)
        self.assertEqual(summary["vulkan_texture_refs"], [101, 102])
        self.assertEqual(summary["vulkan_sampler_refs"], [201])
        self.assertEqual(summary["vulkan_depth_stencil_refs"], [301])
        self.assertEqual(summary["vulkan_function_refs"], [401])
        self.assertEqual(summary["vulkan_render_pipeline_refs"], [])
        self.assertEqual(summary["vulkan_replace_region_count"], 2)
        self.assertEqual(summary["vulkan_get_bytes_count"], 1)
        self.assertEqual(summary["peer_null_events"], 0)
        self.assertEqual(summary["submit_command_buffer_count"], 0)
        self.assertEqual(
            summary["deletes"],
            [
                {"seq": 11, "op": 1001, "ref": 101, "peer": 1, "processRef": 1, "total_size": 12},
                {"seq": 12, "op": 1002, "ref": 201, "peer": 1, "processRef": 1, "total_size": 12},
                {"seq": 13, "op": 1003, "ref": 301, "peer": 1, "processRef": 1, "total_size": 12},
                {"seq": 14, "op": 1005, "ref": 401, "peer": 1, "processRef": 1, "total_size": 12},
            ],
        )

    def test_summarize_metal_server_log_parses_render_pipelines_null_events_and_submits(self):
        log = "\n".join(
            [
                "metal-sim-server ready service=com.apple.metal.simulator.iconservicesagent",
                "metal-sim-server peer_connected peer=1 client_pid=42",
                "metal-sim-server peer_event seq=1 peer=1 type=0x0 desc=<null>",
                "metal-sim-server peer_event seq=2 peer=1 type=0x1000 desc=<error>",
                "metal-sim-server peer_event seq=3 peer=1 type=0x0 desc=<null>",
                "metal-sim-server recv seq=4 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=4 messageType=12 op=14 renderPipelineRef=501",
                "metal-sim-server recv seq=5 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=5 messageType=12 op=14 error=\"invalid\" rc=-1 status=1",
                "metal-sim-server recv seq=6 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=6 messageType=12 op=14 renderPipelineRef=502",
                "metal-sim-server recv seq=7 peer=1 client_pid=42 has_messageType=1 messageType=6 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server recv seq=8 peer=1 client_pid=42 has_messageType=1 messageType=60 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server recv seq=9 peer=1 client_pid=42 has_messageType=1 messageType=6 connectionType=0 in_processRef=0 in_version=0",
            ]
        )
        summary = summarize_metal_server_log(log)
        self.assertEqual(summary["vulkan_render_pipeline_refs"], [501, 502])
        self.assertEqual(summary["peer_null_events"], 2)
        self.assertEqual(summary["submit_command_buffer_count"], 2)
        self.assertEqual(summary["message_type_counts"], {"12": 3, "6": 2, "60": 1})

    def test_translate_function_ir_blobs_passes_profile_keeps_dump_dir_clean_and_classifies(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dump_dir = tmp_path / "dumps"
            dump_dir.mkdir()
            pass_blob = dump_dir / "msg-000001-t15-functionIR.bin"
            frag_blob_0 = dump_dir / "msg-000002-t15-functionIR.bin"
            frag_blob_1 = dump_dir / "msg-000003-t15-functionIR.bin"
            err_blob = dump_dir / "msg-000004-t15-functionIR.bin"
            ignored_blob = dump_dir / "msg-000005-t12-command.bin"
            dup_pass_blob = dump_dir / "msg-000006-t15-functionIR.bin"

            pass_blob.write_bytes(b"MTLBpass")
            frag_blob_0.write_bytes(b"MTLBfrag0")
            frag_blob_1.write_bytes(b"MTLBfrag1")
            err_blob.write_bytes(b"MTLBerr")
            ignored_blob.write_bytes(b"\x0e\x00\x00\x00rest")
            dup_pass_blob.write_bytes(b"MTLBpass")

            profile_path = tmp_path / "lavapipe.json"
            profile_path.write_text("{}\n")
            invocations_log = tmp_path / "invocations.jsonl"
            fake_cli = tmp_path / "fake-metal2vulkan"
            fake_cli.write_text(
                f"#!{sys.executable}\n"
                "import json, pathlib, sys\n"
                f"log_path = pathlib.Path({str(invocations_log)!r})\n"
                "args = sys.argv[1:]\n"
                "with log_path.open('a') as f:\n"
                "    f.write(json.dumps(args) + '\\n')\n"
                "in_path = pathlib.Path(args[args.index('--profile') + 2])\n"
                "out_path = pathlib.Path(args[args.index('--profile') + 3])\n"
                "out_path.write_bytes(b'SPV')\n"
                "data = in_path.read_bytes()\n"
                "if b'pass' in data:\n"
                "    print('ok')\n"
                "    sys.exit(0)\n"
                "if b'frag0' in data:\n"
                "    sys.stderr.write('error: 0 kernel or vertex functions found\\n')\n"
                "    sys.exit(1)\n"
                "if b'frag1' in data:\n"
                "    sys.stderr.write('error: main0 is a fragment function\\n')\n"
                "    sys.exit(1)\n"
                "sys.stderr.write('error: bad metallib\\n')\n"
                "sys.exit(2)\n"
            )
            fake_cli.chmod(0o755)

            before_files = sorted(p.name for p in dump_dir.iterdir())
            results = translate_function_ir_blobs(
                dump_dir, m2v_cli=fake_cli, m2v_profile=profile_path
            )
            after_files = sorted(p.name for p in dump_dir.iterdir())

            self.assertEqual(before_files, after_files)
            self.assertEqual(
                [(r["file"], r["is_mtlb"], r["status"], r["exit_code"]) for r in results],
                [
                    ("msg-000001-t15-functionIR.bin", True, "pass", 0),
                    ("msg-000002-t15-functionIR.bin", True, "fragment_only", 1),
                    ("msg-000003-t15-functionIR.bin", True, "fragment_only", 1),
                    ("msg-000004-t15-functionIR.bin", True, "error", 2),
                    ("msg-000006-t15-functionIR.bin", True, "pass", 0),
                ],
            )
            recorded = [json.loads(line) for line in invocations_log.read_text().splitlines()]
            self.assertEqual(len(recorded), 4)
            for argv in recorded:
                self.assertEqual(argv[:2], ["--profile", str(profile_path)])
                out_path = Path(argv[3])
                self.assertEqual(out_path.suffix, ".spv")
                self.assertNotEqual(out_path.parent.resolve(), dump_dir.resolve())

    def test_copy_if_exists_handles_permission_error_and_falls_back_to_container(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            locked_dir = (
                tree
                / "prefix/private/var/tmp"
                / "org.xsim.device.43b7326b-fa62-45de-8bdf-7836e1d245ca.launchd_sim"
            )
            locked_dir.mkdir(parents=True)
            launchd_log = locked_dir / "launchd.log"
            fake_log = (
                b"notice other line\n"
                b"Metal host bridge connect lookup: pid=99 prog=iconservicesagent service=com.apple.metal.simulator result=0 port=123\n"
            )
            launchd_log.write_bytes(fake_log)
            locked_dir.chmod(0o000)
            try:
                evidence = Path(tmp) / "evidence"
                self.assertFalse(_copy_if_exists(launchd_log, evidence / "direct.log"))
                with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                    mock_run.return_value = mock.Mock(returncode=0, stdout=fake_log)
                    summary = _collect_phase2_evidence(tree, evidence, container="test-container")
                    mock_run.assert_called_once()
                self.assertTrue((evidence / "launchd.log").is_file())
                filtered = (evidence / "launchd-iconservices.log").read_text()
                self.assertIn("Metal host bridge connect lookup", filtered)
                self.assertEqual(len(summary["bridge_log_lines"]), 1)
            finally:
                locked_dir.chmod(0o755)

    def test_summarize_metal_server_log_parses_texture_views_submit_results_and_get_bytes(self):
        log = "\n".join(
            [
                "metal-sim-server ready service=com.apple.metal.simulator.iconservicesagent",
                "metal-sim-server peer_connected peer=1 client_pid=42",
                "metal-sim-server recv seq=1 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=1 messageType=12 op=7 textureViewRef=88 baseRef=76 pf=1",
                "metal-sim-server recv seq=2 peer=1 client_pid=42 has_messageType=1 messageType=12 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=2 messageType=12 op=7 error=\"missing base texture\" rc=0 status=1 baseRef=999 pf=1",
                "metal-sim-server recv seq=3 peer=1 client_pid=42 has_messageType=1 messageType=6 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server submit seq=3 commandBufferRef=1 commandQueue=2 segments=19 synced_bufs=4 vulkan_rc=0 status=4 error=0 sent_100_101=1",
                "metal-sim-server recv seq=4 peer=1 client_pid=42 has_messageType=1 messageType=6 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server submit seq=4 commandBufferRef=2 commandQueue=2 segments=4 synced_bufs=4 vulkan_rc=-1 status=5 error=1 sent_100_101=1",
                "metal-sim-server recv seq=5 peer=1 client_pid=42 has_messageType=1 messageType=10 connectionType=0 in_processRef=0 in_version=0",
                "metal-sim-server reply seq=5 messageType=10 op=5 getBytes=ok bytes=4096",
            ]
        )
        summary = summarize_metal_server_log(log)
        self.assertEqual(summary["vulkan_texture_view_refs"], [88])
        self.assertEqual(summary["vulkan_get_bytes_count"], 1)
        self.assertEqual(summary["submit_command_buffer_count"], 2)
        self.assertEqual(summary["vulkan_submit_completed_count"], 1)
        self.assertEqual(
            summary["vulkan_submit_results"],
            [
                {
                    "seq": 3,
                    "command_buffer_ref": 1,
                    "command_queue": 2,
                    "segments": 19,
                    "synced_bufs": 4,
                    "vulkan_rc": 0,
                    "status": 4,
                    "error": 0,
                    "sent_100_101": 1,
                },
                {
                    "seq": 4,
                    "command_buffer_ref": 2,
                    "command_queue": 2,
                    "segments": 4,
                    "synced_bufs": 4,
                    "vulkan_rc": -1,
                    "status": 5,
                    "error": 1,
                    "sent_100_101": 1,
                },
            ],
        )

    def test_capture_icons_cache_inventory_extracts_isdata_and_handles_missing_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tree = tmp_path / "tree"
            evidence = tmp_path / "evidence"
            small_isdata = b"ISDATA-BYTES-1234"
            nested_isdata = b"NESTED-ICON"
            db_bytes = b"sqlite-db"
            big_size = (4 * 1024 * 1024) + 1

            payload = {
                "exists": True,
                "cache_dir": str(
                    tree
                    / "device/data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
                ),
                "files": [
                    {
                        "rel_path": "com.apple.news.isdata",
                        "size": len(small_isdata),
                        "sha256": hashlib.sha256(small_isdata).hexdigest(),
                        "content_b64": base64.b64encode(small_isdata).decode("ascii"),
                    },
                    {
                        "rel_path": "nested/app.isdata",
                        "size": len(nested_isdata),
                        "sha256": hashlib.sha256(nested_isdata).hexdigest(),
                        "content_b64": base64.b64encode(nested_isdata).decode("ascii"),
                    },
                    {
                        "rel_path": "oversized.isdata",
                        "size": big_size,
                        "sha256": "0" * 64,
                    },
                    {
                        "rel_path": "index.db",
                        "size": len(db_bytes),
                        "sha256": hashlib.sha256(db_bytes).hexdigest(),
                    },
                ],
            }

            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(
                    returncode=0, stdout=json.dumps(payload), stderr=""
                )
                inv = capture_icons_cache_inventory("test-container", tree, evidence)
                mock_run.assert_called_once()
                cmd = mock_run.call_args[0][0]
                self.assertEqual(cmd[:5], ["docker", "exec", "--user", "root", "test-container"])

            self.assertTrue(inv["exists"])
            self.assertEqual(inv["copied_count"], 2)
            self.assertEqual(len(inv["files"]), 4)
            self.assertEqual((evidence / "icons-cache/com.apple.news.isdata").read_bytes(), small_isdata)
            self.assertEqual((evidence / "icons-cache/nested/app.isdata").read_bytes(), nested_isdata)
            self.assertFalse((evidence / "icons-cache/oversized.isdata").exists())
            self.assertFalse((evidence / "icons-cache/index.db").exists())

            written = json.loads((evidence / "icons-cache-inventory.json").read_text())
            self.assertEqual(written, inv)

            missing_evidence = tmp_path / "missing-evidence"
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(
                    returncode=0,
                    stdout=json.dumps({"exists": False, "cache_dir": "/absent", "files": []}),
                    stderr="",
                )
                missing_inv = capture_icons_cache_inventory("test-container", tree, missing_evidence)
            self.assertFalse(missing_inv["exists"])
            self.assertEqual(missing_inv["files"], [])
            self.assertEqual(missing_inv["copied_count"], 0)
            self.assertEqual(
                json.loads((missing_evidence / "icons-cache-inventory.json").read_text()),
                missing_inv,
            )

            err_evidence = tmp_path / "err-evidence"
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(returncode=1, stdout="", stderr="container stopped")
                err_inv = capture_icons_cache_inventory("test-container", tree, err_evidence)
            self.assertFalse(err_inv["exists"])
            self.assertEqual(err_inv["files"], [])
            self.assertIn("container stopped", err_inv["error"])
            self.assertTrue((err_evidence / "icons-cache-inventory.json").is_file())

    def test_summarize_metal_server_log_parses_iosurface_textures_and_writebacks(self):
        log = "\n".join(
            [
                "metal-sim-server ready service=com.apple.metal.simulator.iconservicesagent",
                "metal-sim-server reply seq=18 messageType=13 op=47 iosurfaceTextureRef=210 width=64 height=64 bpr=512 bpe=8 fmt=0x52476841 alloc=32768 rot=0",
                "metal-sim-server iosurface_writeback seq=25 tex=210 width=64 height=64 bpr=512 fmt=0x52476841 bytes=32768 nz=14200 first_nz=0 nz_head=003c003c",
                "metal-sim-server iosurface_writeback seq=26 tex=211 width=32 height=32 bpr=128 fmt=0x42475241 bytes=4096 nz=0 first_nz=4096",
            ]
        )
        summary = summarize_metal_server_log(log)
        self.assertEqual(summary["vulkan_iosurface_texture_refs"], [210])
        self.assertEqual(summary["vulkan_iosurface_writeback_nonzero_count"], 1)
        self.assertEqual(
            summary["vulkan_iosurface_writebacks"],
            [
                {
                    "seq": 25,
                    "tex": 210,
                    "width": 64,
                    "height": 64,
                    "bpr": 512,
                    "pixel_format": "52476841",
                    "bytes": 32768,
                    "nz": 14200,
                    "first_nz": 0,
                },
                {
                    "seq": 26,
                    "tex": 211,
                    "width": 32,
                    "height": 32,
                    "bpr": 128,
                    "pixel_format": "42475241",
                    "bytes": 4096,
                    "nz": 0,
                    "first_nz": 4096,
                },
            ],
        )

    def test_collect_phase2_evidence_copies_iosurface_log_and_latest_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            evidence = Path(tmp) / "evidence"
            (tree / "frames").mkdir(parents=True)
            (tree / "ui-logs").mkdir(parents=True)
            (tree / "iosurface-remote-server.log").write_text("IOSurface.Remote ready\n")
            (tree / "sfb-listener.log").write_text("sfb ready\n")
            (tree / "ui-logs/com.apple.backboardd.stderr.log").write_text(
                "other noise\n"
                "Metal host bridge connect lookup: pid=12 prog=backboardd service=com.apple.metal.simulator result=0 port=77\n"
                "CAMetalContextCreate succeeded\n"
            )
            for idx in range(12):
                (tree / "frames" / f"{idx:06d}.png").write_bytes(f"png-{idx}".encode("ascii"))
            summary = _collect_phase2_evidence(tree, evidence, container="unused")
            self.assertEqual(
                (evidence / "iosurface-remote-server.log").read_text(),
                "IOSurface.Remote ready\n",
            )
            self.assertEqual((evidence / "sfb-listener.log").read_text(), "sfb ready\n")
            copied_frames = sorted(p.name for p in (evidence / "frames").iterdir())
            self.assertEqual(
                copied_frames,
                [f"{idx:06d}.png" for idx in range(2, 12)],
            )
            self.assertEqual(len(summary["backboardd_metal_lines"]), 2)
            self.assertIn("CAMetalContextCreate succeeded", summary["backboardd_metal_lines"][1])

    def test_patch_boot_config_with_backboardd_metal_and_resolve_targeting(self):
        self.assertEqual(
            resolve_trace_targeting(None, False, None),
            ("iconservicesagent", "com.apple.metal.simulator.iconservicesagent"),
        )
        self.assertEqual(
            resolve_trace_targeting(None, True, None),
            ("backboardd,iconservicesagent,SpringBoard", "com.apple.metal.simulator"),
        )
        self.assertEqual(
            resolve_trace_targeting("", True, "com.apple.metal.simulator.custom"),
            ("", "com.apple.metal.simulator.custom"),
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "metal-boot-test"
            config = root / "configuration"
            jobs = config / "jobs"
            jobs.mkdir(parents=True)
            apple_plist = Path(tmp) / "AppleIconServices.plist"
            apple_plist.write_bytes(b"apple-original-plist")
            (jobs / "com.apple.iconservices.iconservicesagent.plist").symlink_to(
                os.path.relpath(apple_plist, jobs)
            )
            (config / "launchd_bootstrap.plist").write_bytes(
                plistlib.dumps(
                    {
                        "Bootstrap": {
                            "Self": {},
                            "Child": {
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimXPCShmemSim.dylib",
                                "XSIM_CA_SOFTWARE_RENDERER": "1",
                            },
                        }
                    },
                    sort_keys=False,
                )
            )
            (config / "manifest.json").write_text(
                json.dumps({"generated_files": {"launchd_bootstrap.plist": "stale"}})
            )

            ui_config = root / "ui-configuration"
            ui_jobs = ui_config / "jobs"
            ui_jobs.mkdir(parents=True)
            ui_bp_path = ui_config / "launchd_bootstrap.plist"
            ui_bp_path.write_bytes(
                plistlib.dumps(
                    {
                        "Bootstrap": {
                            "Self": {},
                            "Child": {
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimCASoftwareSim.dylib",
                                "XSIM_CA_SOFTWARE_RENDERER": "1",
                            },
                        }
                    },
                    sort_keys=False,
                )
            )
            bb_plist_path = ui_jobs / "com.apple.backboardd.plist"
            bb_plist_path.write_bytes(
                plistlib.dumps(
                    {
                        "Label": "com.apple.backboardd",
                        "EnvironmentVariables": {
                            "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimCASoftwareSim.dylib",
                            "XSIM_RUNTIME_HOST_INIT": "1",
                            "XSIM_IOSURFACE_HOST_BRIDGE": "1",
                            "XSIM_CA_SOFTWARE_RENDERER": "1",
                        },
                    },
                    sort_keys=False,
                )
            )
            sb_plist_path = ui_jobs / "com.apple.SpringBoard.plist"
            sb_original = plistlib.dumps(
                {
                    "Label": "com.apple.SpringBoard",
                    "EnvironmentVariables": {"XSIM_CA_SOFTWARE_RENDERER": "1"},
                },
                sort_keys=False,
            )
            sb_plist_path.write_bytes(sb_original)
            ui_manifest_path = ui_config / "manifest.json"
            ui_manifest_path.write_text(
                json.dumps(
                    {
                        "generated_files": {
                            "launchd_bootstrap.plist": "stale",
                            "jobs/com.apple.backboardd.plist": "stale",
                            "jobs/com.apple.SpringBoard.plist": "stale",
                        }
                    }
                )
            )

            dylib = Path("/mnt/DATA/xsim-linux-cache/metal-step2-build/XsimMetalHostSim.dylib")
            res1 = patch_boot_config_for_metal(
                root, dylib, target_prog="backboardd,iconservicesagent", enable_backboardd_metal=True
            )
            res2 = patch_boot_config_for_metal(
                root, dylib, target_prog="backboardd,iconservicesagent", enable_backboardd_metal=True
            )
            self.assertEqual(res1["backboardd_plist_sha256"], res2["backboardd_plist_sha256"])
            self.assertEqual(res1["backboardd_ca_software_renderer"], "0")

            cfg_child_env = plistlib.loads((config / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
            self.assertNotIn("XSIM_CA_SOFTWARE_RENDERER", cfg_child_env)
            ui_child_env = plistlib.loads(ui_bp_path.read_bytes())["Bootstrap"]["Child"]
            self.assertNotIn("XSIM_CA_SOFTWARE_RENDERER", ui_child_env)
            self.assertEqual(ui_child_env["XSIM_METAL_HOST_TARGET_PROG"], "backboardd,iconservicesagent")

            bb_env = plistlib.loads(bb_plist_path.read_bytes())["EnvironmentVariables"]
            self.assertEqual(bb_env["XSIM_RUNTIME_HOST_INIT"], "1")
            self.assertEqual(bb_env["XSIM_CA_SOFTWARE_RENDERER"], "0")
            self.assertEqual(bb_env["XSIM_METAL_HOST_BRIDGE"], "1")
            self.assertEqual(bb_env["XSIM_METAL_HOST_TARGET_PROG"], "backboardd,iconservicesagent")
            self.assertIn(
                "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/metal-step2-build/XsimMetalHostSim.dylib",
                bb_env["DYLD_INSERT_LIBRARIES"].split(":"),
            )
            self.assertEqual(sb_plist_path.read_bytes(), sb_original)
            self.assertNotIn("springboard_plist_sha256", res1)
            ui_manifest = json.loads(ui_manifest_path.read_text())
            self.assertEqual(
                ui_manifest["generated_files"]["jobs/com.apple.backboardd.plist"],
                hashlib.sha256(bb_plist_path.read_bytes()).hexdigest(),
            )

            res_sb = patch_boot_config_for_metal(
                root,
                dylib,
                target_prog="backboardd,iconservicesagent,SpringBoard",
                enable_backboardd_metal=True,
            )
            self.assertIn("springboard_plist_sha256", res_sb)
            sb_env = plistlib.loads(sb_plist_path.read_bytes())["EnvironmentVariables"]
            self.assertEqual(sb_env["XSIM_CA_SOFTWARE_RENDERER"], "1")
            self.assertEqual(sb_env["XSIM_METAL_HOST_BRIDGE"], "1")
            self.assertEqual(
                sb_env["XSIM_METAL_HOST_TARGET_PROG"],
                "backboardd,iconservicesagent,SpringBoard",
            )
            self.assertIn(
                "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/metal-step2-build/XsimMetalHostSim.dylib",
                sb_env["DYLD_INSERT_LIBRARIES"].split(":"),
            )
            ui_manifest_sb = json.loads(ui_manifest_path.read_text())
            self.assertEqual(
                ui_manifest_sb["generated_files"]["jobs/com.apple.SpringBoard.plist"],
                hashlib.sha256(sb_plist_path.read_bytes()).hexdigest(),
            )

    def test_build_vulkan_host_env_selects_icd_and_lp_threads(self):
        lvp_default = build_vulkan_host_env(base_env={"PATH": "/usr/bin"})
        self.assertEqual(lvp_default["VK_ICD_FILENAMES"], DEFAULT_VK_ICD)
        self.assertEqual(lvp_default["LP_NUM_THREADS"], "1")

        lvp_quad = build_vulkan_host_env(
            vk_icd=DEFAULT_VK_ICD, lp_threads=4, base_env={"PATH": "/usr/bin"}
        )
        self.assertEqual(lvp_quad["VK_ICD_FILENAMES"], DEFAULT_VK_ICD)
        self.assertEqual(lvp_quad["LP_NUM_THREADS"], "4")

        nvidia_env = build_vulkan_host_env(
            vk_icd="/usr/share/vulkan/icd.d/nvidia_icd.json",
            base_env={"PATH": "/usr/bin", "LP_NUM_THREADS": "1"},
        )
        self.assertEqual(
            nvidia_env["VK_ICD_FILENAMES"], "/usr/share/vulkan/icd.d/nvidia_icd.json"
        )
        self.assertNotIn("LP_NUM_THREADS", nvidia_env)

    def test_collect_phase2_evidence_without_dumps_clears_stale_dumps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            ev = root / "ev"
            (tree / "ui-logs").mkdir(parents=True)
            (ev / "metal-dumps").mkdir(parents=True)
            (ev / "metal-dumps" / "stale.bin").write_bytes(b"old")
            (tree / "metal-sim-server.log").write_text(
                "metal-sim-server ready service=com.apple.metal.simulator\n"
            )
            summary = _collect_phase2_evidence(tree, ev)
            self.assertEqual(summary["dump_files"], [])
            self.assertEqual(summary["function_ir_translations"], [])
            self.assertFalse((ev / "metal-dumps").exists())

    def test_find_tap_target_point_color_icon_and_text_mode(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            frame = Path(tmp) / "home.png"
            img = Image.new("RGB", (1170, 2532), (0, 0, 0))
            # Draw a full-color 192x192 icon above Settings label (left=919, top=1297, width=141)
            for y in range(1083, 1275):
                for x in range(900, 1080):
                    img.putpixel((x, y), (40, 140, 230))
            img.save(frame)
            self.assertGreater(count_home_icon_color_pixels(frame), 10000)

            # 1170x2532 frame is downscaled 2x (585x1266) for tesseract and TSV coords are scaled back x2.
            tsv_home = "\n".join(
                [
                    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
                    "5\t1\t1\t1\t1\t1\t459\t648\t71\t17\t96.0\tSettings",
                ]
            )
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(returncode=0, stdout=tsv_home, stderr="")
                target = find_tap_target_point(frame, "Settings", mode="icon")
                tess_cmd = mock_run.call_args[0][0]
                self.assertEqual(tess_cmd[0], "tesseract")
                self.assertNotEqual(tess_cmd[1], str(frame))
                self.assertEqual(tess_cmd[2:], ["stdout", "--oem", "1", "--psm", "6", "tsv"])
                self.assertFalse(Path(tess_cmd[1]).exists())
            self.assertIsNotNone(target)
            self.assertEqual(target["mode"], "icon")
            self.assertAlmostEqual(target["source_point"][0], 989.0)
            self.assertAlmostEqual(target["source_point"][1], 1178.5)
            # 1170x2532 aspect-fitted inside 480x800 -> fitted_w=369, offset_x=55, px ~= 55 + 989/1170*369 = 367
            self.assertEqual(target["fitted_size"], [369, 800])
            self.assertEqual(target["offset"], [55, 0])
            self.assertEqual(target["point"], [367, 372])

            # Text mode ignores status bar top < 150 and resolves the unique "General" row.
            tsv_settings = "\n".join(
                [
                    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
                    "5\t1\t1\t1\t1\t1\t50\t30\t40\t15\t90.0\tGeneral",
                    "5\t1\t2\t1\t1\t1\t100\t600\t80\t20\t96.0\tGeneral",
                ]
            )
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(returncode=0, stdout=tsv_settings, stderr="")
                text_target = find_tap_target_point(frame, "General", mode="text")
            self.assertIsNotNone(text_target)
            self.assertEqual(text_target["mode"], "text")
            self.assertEqual(text_target["source_point"], [280.0, 1220.0])
            self.assertEqual(text_target["point"], [143, 385])

    def test_ocr_tsv_rows_scaling_small_image_and_fallback(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Image width > 800 -> 2x downscale temp PNG + --oem 1 --psm 6 + rescale coords
            large = root / "large.png"
            Image.new("RGB", (1001, 2001), (10, 20, 30)).save(large)
            tsv_in = "\n".join(
                [
                    "level\tleft\ttop\twidth\theight\ttext",
                    "5\t100\t200\t50\t20\tHello",
                    "4\t\t\t\t\t",
                ]
            )
            observed_sizes: list[tuple[int, int]] = []
            observed_suffixes: list[str] = []

            def fake_large(cmd, **_kw):
                observed_suffixes.append(Path(cmd[1]).suffix)
                with Image.open(cmd[1]) as scaled_im:
                    observed_sizes.append(scaled_im.size)
                return mock.Mock(returncode=0, stdout=tsv_in, stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_large) as mock_run:
                rows = _ocr_tsv_rows(large)
            self.assertEqual(observed_sizes, [(500, 1000)])
            self.assertEqual(observed_suffixes, [".bmp"])
            self.assertEqual(mock_run.call_args.kwargs.get("env", {}).get("OMP_THREAD_LIMIT"), "1")
            self.assertFalse(Path(mock_run.call_args[0][0][1]).exists())
            self.assertEqual(rows[0]["left"], "200")
            self.assertEqual(rows[0]["top"], "400")
            self.assertEqual(rows[0]["width"], "100")
            self.assertEqual(rows[0]["height"], "40")
            self.assertEqual(rows[1]["left"], "")

            # 2. Image width <= 800 -> no downscale, exact path passed
            small = root / "small.png"
            Image.new("RGB", (800, 1200), (10, 20, 30)).save(small)
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(returncode=0, stdout=tsv_in, stderr="")
                small_rows = _ocr_tsv_rows(small)
            self.assertEqual(
                mock_run.call_args[0][0],
                ["tesseract", str(small), "stdout", "--oem", "1", "--psm", "6", "tsv"],
            )
            self.assertEqual(small_rows[0]["left"], "100")

            # 3. Unopenable dummy path -> direct fallback without scaling
            dummy = root / "missing.png"
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(returncode=0, stdout=tsv_in, stderr="")
                dummy_rows = _ocr_tsv_rows(dummy)
            self.assertEqual(
                mock_run.call_args[0][0],
                ["tesseract", str(dummy), "stdout", "--oem", "1", "--psm", "6", "tsv"],
            )
            self.assertEqual(dummy_rows[0]["left"], "100")

    def test_white_text_mask_ocr_fallback_for_wallpapered_icons(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame = root / "wallpaper_home.png"
            img = Image.new("RGB", (1170, 2532), (30, 140, 210))
            for y in range(1083, 1275):
                for x in range(900, 1080):
                    img.putpixel((x, y), (90, 120, 150))
            # Paint white text pixels inside label box (left=919..1060, top=1297..1331).
            for y in range(1300, 1320):
                for x in range(930, 1040):
                    img.putpixel((x, y), (245, 248, 250))
            img.save(frame)

            tsv_empty = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            tsv_settings = "\n".join(
                [
                    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
                    "5\t1\t1\t1\t1\t1\t460\t649\t70\t16\t95.0\tSettings",
                ]
            )
            seen_calls: list[tuple[list[str], str, tuple[int, int], tuple[int, int]]] = []

            def fake_run(cmd, **_kw):
                with Image.open(cmd[1]) as inp:
                    bg_px = inp.getpixel((10, 10))
                    fg_px = inp.getpixel((980 // 2, 1310 // 2))
                    seen_calls.append((list(cmd), inp.mode, (inp.width, inp.height), (bg_px if isinstance(bg_px, int) else bg_px[0], fg_px if isinstance(fg_px, int) else fg_px[0])))
                if "--psm" in cmd and cmd[cmd.index("--psm") + 1] == "11":
                    return mock.Mock(returncode=0, stdout=tsv_settings, stderr="")
                return mock.Mock(returncode=0, stdout=tsv_empty, stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_run):
                target = find_tap_target_point(frame, "Settings", mode="icon")
            self.assertIsNotNone(target)
            self.assertEqual(len(seen_calls), 2)
            self.assertEqual(seen_calls[0][0][2:], ["stdout", "--oem", "1", "--psm", "6", "tsv"])
            self.assertEqual(seen_calls[1][0][2:], ["stdout", "--oem", "1", "--psm", "11", "tsv"])
            self.assertEqual(seen_calls[1][1], "L")
            self.assertEqual(seen_calls[1][2], (585, 1266))
            # White text at (980, 1310) inverted to 0 (black), blue wallpaper to 255 (white).
            self.assertEqual(seen_calls[1][3], (255, 0))
            self.assertEqual(target["label_box"]["left"], "920")
            self.assertEqual(target["label_box"]["top"], "1298")

            # text mode must not trigger the white-text wallpaper mask fallback.
            seen_calls.clear()
            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_run):
                miss = find_tap_target_point(frame, "General", mode="text")
            self.assertIsNone(miss)
            self.assertEqual(len(seen_calls), 1)
            self.assertEqual(seen_calls[0][0][2:], ["stdout", "--oem", "1", "--psm", "6", "tsv"])

    def test_collect_phase2_evidence_preserves_interactive_settings_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            evidence = Path(tmp) / "evidence"
            (tree / "frames").mkdir(parents=True)
            (tree / "ui-logs").mkdir(parents=True)
            (tree / "interactive-settings.json").write_text(json.dumps({"passed": True}))
            (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
            (tree / "viewer-report.json").write_text(json.dumps({"received_frames": "10"}))
            (tree / "input-before-Settings.png").write_bytes(b"settings-win")
            (tree / "frames/capture-result.json").write_text("{}")
            (tree / "frames/manifest.jsonl").write_text("{}\n")
            (tree / "ui-logs/com.apple.Preferences.stderr.log").write_text("Preferences launched\n")
            for idx in range(30):
                (tree / "frames" / f"{idx:06d}.png").write_bytes(f"png-{idx}".encode("ascii"))

            _collect_phase2_evidence(tree, evidence, container="unused")
            self.assertTrue((evidence / "interactive-settings.json").is_file())
            self.assertTrue((evidence / "viewer-command.json").is_file())
            self.assertTrue((evidence / "viewer-report.json").is_file())
            self.assertEqual((evidence / "input-before-Settings.png").read_bytes(), b"settings-win")
            self.assertTrue((evidence / "frames/capture-result.json").is_file())
            self.assertTrue((evidence / "frames/manifest.jsonl").is_file())
            self.assertTrue((evidence / "ui-logs/com.apple.Preferences.stderr.log").is_file())
            copied_frames = sorted(p.name for p in (evidence / "frames").glob("*.png"))
            self.assertEqual(copied_frames, [f"{idx:06d}.png" for idx in range(5, 30)])

    def test_collect_phase2_evidence_preserves_failure_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            evidence = Path(tmp) / "evidence"
            (tree / "prefix/private/var/log").mkdir(parents=True)
            (tree / "candidate").mkdir(parents=True)
            (tree / "prefix/private/var/log/dserver.log").write_text("dserver log line\n")
            (tree / "candidate/final.json").write_text(json.dumps({"echild": True}))
            (tree / "bridge.jsonl").write_text('{"event":"ready"}\n')
            (tree / "retired-server-jobs.json").write_text(json.dumps({"reason": "owned server already exited"}))

            _collect_phase2_evidence(tree, evidence, container="unused")
            self.assertEqual((evidence / "dserver.log").read_text(), "dserver log line\n")
            self.assertEqual(json.loads((evidence / "candidate/final.json").read_text()), {"echild": True})
            self.assertEqual((evidence / "bridge.jsonl").read_text(), '{"event":"ready"}\n')
            self.assertEqual(
                json.loads((evidence / "retired-server-jobs.json").read_text()),
                {"reason": "owned server already exited"},
            )

    def test_collect_phase2_evidence_dserver_log_falls_back_to_container_on_permission_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            evidence = Path(tmp) / "evidence"
            log_dir = tree / "prefix/private/var/log"
            log_dir.mkdir(parents=True)
            dserver_log = log_dir / "dserver.log"
            dserver_log.write_bytes(b"container dserver log\n")
            log_dir.chmod(0o000)
            try:
                with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                    mock_run.return_value = mock.Mock(returncode=0, stdout=b"container dserver log\n")
                    _collect_phase2_evidence(tree, evidence, container="test-container")
                    self.assertIn(
                        mock.call(
                            ["docker", "exec", "--user", "root", "test-container", "cat", str(dserver_log)],
                            capture_output=True,
                        ),
                        mock_run.call_args_list,
                    )
                self.assertEqual((evidence / "dserver.log").read_bytes(), b"container dserver log\n")
            finally:
                log_dir.chmod(0o755)

    def test_run_metal_boot_trace_step5c_defaults(self):
        self.assertEqual(DEFAULT_BUILD, Path("/mnt/DATA/xsim-linux-cache/metal-dserver-runner-leak-fix-r2/b-fix"))
        self.assertEqual(DEFAULT_VULKAN_HOST_BIN, Path("/mnt/DATA/xsim-linux-cache/m2v-target/release/metal-vulkan-host"))
        self.assertEqual(BUILD_DEFAULT_VULKAN_HOST_BIN, Path("/mnt/DATA/xsim-linux-cache/m2v-target/release/metal-vulkan-host"))
        self.assertEqual(DEFAULT_VK_ICD, DEFAULT_VK_ICD_LAVAPIPE)

    def test_resolve_trace_targeting_with_stage_widgets_and_wallpaper(self):
        expected_widgets = ",".join(("backboardd,iconservicesagent,SpringBoard", *WIDGET_TARGET_PROGS))
        expected_wallpaper = ",".join(("backboardd,iconservicesagent,SpringBoard", *WALLPAPER_TARGET_PROGS))
        self.assertEqual(
            resolve_trace_targeting(None, True, None, stage_widgets=True),
            (expected_widgets, "com.apple.metal.simulator"),
        )
        self.assertEqual(
            resolve_trace_targeting(None, True, None, stage_wallpaper=True),
            (expected_wallpaper, "com.apple.metal.simulator"),
        )
        self.assertEqual(
            resolve_trace_targeting(None, True, None, tap_settings=True),
            ("backboardd,iconservicesagent,SpringBoard,Preferences", "com.apple.metal.simulator"),
        )
        expected_combo = ",".join(
            [
                "SpringBoard",
                "PosterBoard",
                "Preferences",
                *WIDGET_TARGET_PROGS,
                *[p for p in WALLPAPER_TARGET_PROGS if p != "PosterBoard"],
            ]
        )
        self.assertEqual(
            resolve_trace_targeting(
                "SpringBoard,PosterBoard",
                True,
                None,
                tap_settings=True,
                stage_widgets=True,
                stage_wallpaper=True,
            ),
            (expected_combo, "com.apple.metal.simulator"),
        )
        # Empty --target-prog "" means all-process mode and must stay "".
        self.assertEqual(
            resolve_trace_targeting("", True, None, tap_settings=True, stage_widgets=True, stage_wallpaper=True),
            ("", "com.apple.metal.simulator"),
        )

    def test_stage_original_jobs_and_manifest_hashes_across_launchdaemons_and_launchangels(self):
        self.assertEqual(
            collect_step6_original_jobs(
                stage_widgets=True,
                stage_wallpaper=True,
                stage_dasd=True,
                extra_original_jobs="com.apple.chronod,com.apple.InputUI",
            ),
            [
                "com.apple.chronod",
                "com.apple.pluginkit.pkd",
                "com.apple.FileCoordination",
                "com.apple.PosterBoard",
                "com.apple.dasd",
                "com.apple.InputUI",
            ],
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            angels = rt / "System/Library/LaunchAngels"
            daemons.mkdir(parents=True)
            angels.mkdir(parents=True)
            for lbl in (
                "com.apple.iconservices.iconservicesagent",
                "com.apple.chronod",
                "com.apple.pluginkit.pkd",
                "com.apple.FileCoordination",
                "com.apple.dasd",
            ):
                (daemons / f"{lbl}.plist").write_bytes(plistlib.dumps({"Label": lbl}))
            for lbl in ("com.apple.PosterBoard", "com.apple.InputUI"):
                (angels / f"{lbl}.plist").write_bytes(plistlib.dumps({"Label": lbl}))

            tree = root / "tree"
            cfg = tree / "configuration"
            jobs = cfg / "jobs"
            jobs.mkdir(parents=True)
            icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
            (jobs / "com.apple.iconservices.iconservicesagent.plist").symlink_to(os.path.relpath(icon_src, jobs))
            (cfg / "launchd_bootstrap.plist").write_bytes(
                plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/a.dylib"}}})
            )
            (cfg / "manifest.json").write_text(
                json.dumps(
                    {
                        "runtime_root": str(rt),
                        "generated_files": {
                            "launchd_bootstrap.plist": "stale",
                            "jobs/com.apple.iconservices.iconservicesagent.plist": sha256(icon_src),
                        },
                        "source_files": [],
                    }
                )
            )

            selected = collect_step6_original_jobs(
                stage_widgets=True, stage_wallpaper=True, stage_dasd=True, extra_original_jobs="com.apple.InputUI"
            )
            stage_res = stage_original_jobs_in_tree(tree, selected)
            self.assertEqual(stage_res["staged_labels"], selected)

            dylib = root / "XsimMetalHostSim.dylib"
            patch_boot_config_for_metal(tree, dylib, target_prog="backboardd,WidgetRenderer_Default,PosterBoard")
            manifest = json.loads((cfg / "manifest.json").read_text())
            for lbl, src_dir in (
                ("com.apple.chronod", daemons),
                ("com.apple.pluginkit.pkd", daemons),
                ("com.apple.FileCoordination", daemons),
                ("com.apple.dasd", daemons),
                ("com.apple.PosterBoard", angels),
                ("com.apple.InputUI", angels),
            ):
                p = jobs / f"{lbl}.plist"
                self.assertTrue(p.is_symlink())
                self.assertFalse(p.readlink().is_absolute())
                self.assertEqual(p.resolve(), (src_dir / f"{lbl}.plist").resolve())
                self.assertEqual(manifest["generated_files"][f"jobs/{lbl}.plist"], sha256(src_dir / f"{lbl}.plist"))

    def test_run_boot_trace_step6_flags_metal_fast_seed_cache_and_lifecycle_hooks(self):
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            angels = rt / "System/Library/LaunchAngels"
            daemons.mkdir(parents=True)
            angels.mkdir(parents=True)
            for lbl in (
                "com.apple.iconservices.iconservicesagent",
                "com.apple.chronod",
                "com.apple.pluginkit.pkd",
                "com.apple.FileCoordination",
                "com.apple.dasd",
            ):
                (daemons / f"{lbl}.plist").write_bytes(plistlib.dumps({"Label": lbl}))
            (angels / "com.apple.PosterBoard.plist").write_bytes(plistlib.dumps({"Label": "com.apple.PosterBoard"}))

            tree = root / "tree"
            step2_build = root / "step2"
            step2_build.mkdir()
            (step2_build / "metal-sim-server").write_bytes(b"srv")
            (step2_build / "XsimXPCShmemWire.dylib").write_bytes(b"wire")
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"metal")
            build = root / "build"
            (build / "display").mkdir(parents=True)
            (build / "controller").mkdir(parents=True)
            evidence = root / "evidence"

            seed_dir = root / "seed-cache"
            seed_dir.mkdir()
            (seed_dir / "store.index").write_bytes(b"idx")
            (seed_dir / "store-source-registry.map").write_bytes(b"reg")
            (seed_dir / "abcd.isdata").write_bytes(b"isdata-bytes")

            def fake_subproc(cmd, **kw):
                if "tools.prepare_clean_boot" in cmd:
                    (tree / "configuration/jobs").mkdir(parents=True)
                    (tree / "ui-configuration/jobs").mkdir(parents=True)
                    (tree / "device").mkdir(parents=True)
                    (tree / "ui-device").mkdir(parents=True)
                    icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                    (tree / "configuration/jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, tree / "configuration/jobs")
                    )
                    (tree / "configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib", "XSIM_CA_SOFTWARE_RENDERER": "1"}}})
                    )
                    (tree / "ui-configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib", "XSIM_CA_SOFTWARE_RENDERER": "1"}}})
                    )
                    (tree / "ui-configuration/jobs/com.apple.backboardd.plist").write_bytes(
                        plistlib.dumps({"Label": "com.apple.backboardd", "EnvironmentVariables": {}})
                    )
                    (tree / "configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"launchd_bootstrap.plist": "s"}, "source_files": []})
                    )
                    (tree / "ui-configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"jobs/com.apple.backboardd.plist": "s"}})
                    )
                return mock.Mock(returncode=0, stdout="", stderr="")

            observed = {}

            class FakeServices:
                def __init__(self, out, prefix=None):
                    self.out = out
                    self.prefix = prefix
                    self.kit = root / "kit"
                    self.d = ["docker", "exec", "test"]
                    self.jobs = []
                    self.readiness_errors = []

                def start(self):
                    pass

                def command(self, label, argv):
                    observed["metal_cmd"] = argv

                def wait(self, log, needle):
                    Path(log).write_text(needle + "\n")

                def close(self):
                    pass

            fake_host_services = SimpleNamespace(Services=FakeServices, guest=lambda p: "/Volumes/SystemRoot" + str(p))
            fake_lifecycle = SimpleNamespace(
                SERVICE_LABELS=("com.apple.lsd",),
                UI_LABELS=("com.apple.runningboardd", "com.apple.backboardd", "com.apple.SpringBoard"),
                ORIGINAL_SERVICE_LABELS=(),
                validate_composition=lambda: None,
            )

            def fake_base_select():
                fake_lifecycle.SERVICE_LABELS = ("com.apple.lsd", "com.apple.systemstatusd")
                fake_lifecycle.ORIGINAL_SERVICE_LABELS = ("com.apple.systemstatusd",)

            def fake_execute_passive():
                fake_display.select_lifecycle()
                observed["in_execute_service_labels"] = fake_lifecycle.SERVICE_LABELS
                observed["in_execute_orig_labels"] = fake_lifecycle.ORIGINAL_SERVICE_LABELS
                svc = FakeServices(tree)
                svc.start()
                fake_lifecycle.validate_composition()

            fake_display = SimpleNamespace(
                lifecycle=fake_lifecycle,
                select_lifecycle=fake_base_select,
                execute_passive=fake_execute_passive,
            )

            def fake_select_comp():
                orig = fake_display.select_lifecycle
                def sel():
                    orig()
                    fake_lifecycle.SERVICE_LABELS += ("com.apple.iconservices.iconservicesagent",)
                    fake_lifecycle.ORIGINAL_SERVICE_LABELS += ("com.apple.iconservices.iconservicesagent",)
                fake_display.select_lifecycle = sel

            def fake_exec():
                fake_minutetimer.select_composition()
                fake_lifecycle.validate_composition = lambda: (_ for _ in ()).throw(AssertionError("frozen validator should be bypassed"))
                fake_display.execute_passive()

            fake_minutetimer = SimpleNamespace(
                display=fake_display,
                select_composition=fake_select_comp,
                execute=fake_exec,
            )

            with (
                mock.patch.dict(os.environ, os.environ.copy(), clear=True),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc) as mock_run,
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host_services)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={"exists": True, "files": []}),
            ):
                run_boot_trace(
                    tree=tree,
                    build=build,
                    step2_build=step2_build,
                    evidence_dir=evidence,
                    container="xsim-clean-test-ctr",
                    clean=True,
                    enable_backboardd_metal=True,
                    stage_widgets=True,
                    stage_wallpaper=True,
                    stage_dasd=True,
                    metal_fast=True,
                    seed_icons_cache=seed_dir,
                    settle_seconds=0.1,
                    max_seconds=0.5,
                )

            self.assertIn("XSIM_METAL_SERVER_FAST=1", observed["metal_cmd"])
            self.assertIn("--fast", observed["metal_cmd"])
            for expected_lbl in (
                "com.apple.chronod",
                "com.apple.pluginkit.pkd",
                "com.apple.FileCoordination",
                "com.apple.PosterBoard",
                "com.apple.dasd",
            ):
                self.assertIn(expected_lbl, observed["in_execute_service_labels"])
                self.assertIn(expected_lbl, observed["in_execute_orig_labels"])
            # Validate script ran cleanly inside mocked docker exec
            validate_calls = [c.args[0] for c in mock_run.call_args_list if isinstance(c.args[0], list) and "-c" in c.args[0]]
            self.assertTrue(validate_calls)
            # Restored after run_boot_trace finishes
            self.assertEqual(fake_lifecycle.SERVICE_LABELS, ("com.apple.lsd",))
            self.assertEqual(fake_lifecycle.ORIGINAL_SERVICE_LABELS, ())
            # Seeded icons cache present in both device and ui-device before container launch
            for sub in ("device", "ui-device"):
                dst = tree / sub / "data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
                self.assertEqual((dst / "store.index").read_bytes(), b"idx")
                self.assertEqual((dst / "store-source-registry.map").read_bytes(), b"reg")
                self.assertEqual((dst / "abcd.isdata").read_bytes(), b"isdata-bytes")
            # Target prog includes expanded widget and wallpaper targets
            cfg_child = plistlib.loads((tree / "configuration/launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
            self.assertEqual(
                cfg_child["XSIM_METAL_HOST_TARGET_PROG"],
                ",".join(("backboardd,iconservicesagent,SpringBoard", *WIDGET_TARGET_PROGS, *WALLPAPER_TARGET_PROGS)),
            )
            meta = json.loads((evidence / "run-meta.json").read_text())
            self.assertTrue(meta["stage_widgets"])
            self.assertTrue(meta["stage_wallpaper"])
            self.assertTrue(meta["stage_dasd"])
            self.assertTrue(meta["metal_fast"])
            self.assertIsNotNone(meta["seed_icons_cache"])

    def test_collect_phase2_evidence_archives_step6_logs_and_empty_dserver_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            evidence = Path(tmp) / "evidence"
            (tree / "logs").mkdir(parents=True)
            (tree / "ui-logs").mkdir(parents=True)
            for fname in (
                "com.apple.chronod.stderr.log",
                "com.apple.pluginkit.pkd.stderr.log",
                "com.apple.dasd.stderr.log",
            ):
                (tree / "logs" / fname).write_text(f"{fname} ok\n")
            for fname in (
                "com.apple.PosterBoard.stderr.log",
                "WidgetRenderer_Default.stderr.log",
                "com.apple.Preferences.stderr.log",
            ):
                (tree / "ui-logs" / fname).write_text(f"{fname} ok\n")
            log_dir = tree / "prefix/private/var/log"
            log_dir.mkdir(parents=True)
            (log_dir / "dserver.log").write_bytes(b"")
            log_dir.chmod(0o000)
            try:
                with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                    mock_run.return_value = mock.Mock(returncode=0, stdout=b"")
                    summary = _collect_phase2_evidence(tree, evidence, container="test-container")
            finally:
                log_dir.chmod(0o755)

            self.assertTrue(summary["dserver_log_archived"])
            self.assertTrue((evidence / "dserver.log").is_file())
            self.assertTrue((evidence / "logs/com.apple.chronod.stderr.log").is_file())
            self.assertTrue((evidence / "logs/com.apple.pluginkit.pkd.stderr.log").is_file())
            self.assertTrue((evidence / "logs/com.apple.dasd.stderr.log").is_file())
            self.assertTrue((evidence / "ui-logs/com.apple.PosterBoard.stderr.log").is_file())
            self.assertTrue((evidence / "ui-logs/WidgetRenderer_Default.stderr.log").is_file())
            self.assertTrue((evidence / "ui-logs/com.apple.Preferences.stderr.log").is_file())

    def test_interactive_settings_worker_detects_new_home_frame_immediately(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            frames_dir = tree / "frames"
            frames_dir.mkdir(parents=True)
            img_path = frames_dir / "000001-1-milestone.png"
            img = Image.new("RGB", (1170, 2532), (0, 0, 0))
            for y in range(1083, 1275):
                for x in range(900, 1080):
                    img.putpixel((x, y), (30, 140, 230))
            img.save(img_path)

            stop_event = threading.Event()
            with (
                mock.patch("tools.run_metal_boot_trace.find_tap_target_point", return_value={"point": [100, 100]}) as mock_tap,
            ):
                worker = threading.Thread(
                    target=_interactive_settings_worker,
                    args=(tree, stop_event),
                    kwargs={"home_timeout": 5.0},
                    daemon=True,
                )
                worker.start()
                time.sleep(0.05)
                t0 = time.monotonic()
                (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
                (frames_dir / "manifest.jsonl").write_text(
                    json.dumps({"sequence": 1, "file": "000001-1-milestone.png"}) + "\n"
                )
                state_path = tree / "interactive-settings.json"
                deadline = t0 + 1.5
                found = False
                while time.monotonic() < deadline:
                    if state_path.is_file():
                        data = json.loads(state_path.read_text())
                        if data.get("phase") == "tapping_settings":
                            found = True
                            break
                    time.sleep(0.03)
                stop_event.set()
                worker.join(timeout=3.0)
            self.assertTrue(found, "Home frame should trigger immediate Settings icon detection without waiting 3s/15s")
            mock_tap.assert_called_once()

    def test_seed_icons_cache_dir_accepts_nested_store_uuid_subdir(self):
        from tools.run_metal_boot_trace import seed_icons_cache_dir

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed_dir = root / "seed/5D50DD04-7F58-3BB9-9DDD-A29B17A7252D"
            seed_dir.mkdir(parents=True)
            (seed_dir / "store.index").write_bytes(b"idx")
            (seed_dir / "store-source-registry.map").write_bytes(b"reg")
            (seed_dir / "BCEDF686.isdata").write_bytes(b"gear")
            tree = root / "tree"
            (tree / "device").mkdir(parents=True)
            (tree / "ui-device").mkdir(parents=True)

            info = seed_icons_cache_dir(tree, root / "seed")
            self.assertEqual(info["copied_files_total"], 6)
            for sub in ("device", "ui-device"):
                dst = (
                    tree
                    / sub
                    / "data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache/5D50DD04-7F58-3BB9-9DDD-A29B17A7252D"
                )
                self.assertEqual((dst / "store.index").read_bytes(), b"idx")
                self.assertEqual((dst / "store-source-registry.map").read_bytes(), b"reg")
                self.assertEqual((dst / "BCEDF686.isdata").read_bytes(), b"gear")


def make_synthetic_metal_build(root: Path) -> tuple[Path, Path]:
    """Create a synthetic build directory and metal-vulkan-host binary for snapshot tests."""
    build_dir = root / "build"
    dp_dir = build_dir / "display-provider"
    fw_a = dp_dir / "IOSurface.framework/Versions/A"
    fw_a.mkdir(parents=True)
    for name, content in (
        ("metal-sim-server", b"sim-server"),
        ("XsimXPCShmemWire.dylib", b"shmem-wire"),
        ("XsimMetalHostSim.dylib", b"metal-host-sim"),
    ):
        (build_dir / name).write_bytes(content)

    for name, content, mode in (
        ("addon.json", b"{}\n", 0o444),
        ("host-mode-configuration.json", b"{}\n", 0o444),
        ("sfb-listener", b"listener", 0o555),
        ("iosurface-remote-server", b"allocator", 0o555),
        ("XsimIOSurface.dylib", b"iosurface", 0o555),
    ):
        p = dp_dir / name
        p.write_bytes(content)
        p.chmod(mode)
    (fw_a / "IOSurface").symlink_to("../../../XsimIOSurface.dylib")
    (dp_dir / "IOSurface.framework/IOSurface").symlink_to("Versions/A/IOSurface")
    rels = (
        "addon.json",
        "host-mode-configuration.json",
        "sfb-listener",
        "iosurface-remote-server",
        "XsimIOSurface.dylib",
        "IOSurface.framework/IOSurface",
        "IOSurface.framework/Versions/A/IOSurface",
    )
    dp_snap = dp_dir / "snapshot.json"
    dp_snap.write_text(json.dumps({"files": {r: sha256(dp_dir / r) for r in rels}}, indent=2) + "\n")
    dp_snap.chmod(0o444)

    (build_dir / "manifest.json").write_text(
        json.dumps({"sources": {"native/display/metal_sim_server.c": "a" * 64}})
    )
    mvh_bin = root / "metal-vulkan-host"
    mvh_bin.write_bytes(b"vulkan-host")
    mvh_bin.chmod(0o755)
    return build_dir, mvh_bin


class MetalHostConfigAndSnapshotTests(unittest.TestCase):
    def test_constants_and_select_vk_icd(self):
        self.assertEqual(DEFAULT_METAL_TARGET_PROG, "backboardd,iconservicesagent,SpringBoard,Preferences")
        self.assertEqual(DEFAULT_METAL_SERVICE, "com.apple.metal.simulator")
        self.assertEqual(DEFAULT_VK_ICD_LAVAPIPE, "/usr/share/vulkan/icd.d/lvp_icd.json")
        self.assertEqual(DEFAULT_VK_ICD_NVIDIA, "/usr/share/vulkan/icd.d/nvidia_icd.json")

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(select_vk_icd(exists_fn=lambda _p: True), DEFAULT_VK_ICD_NVIDIA)
            self.assertEqual(select_vk_icd(exists_fn=lambda _p: False), DEFAULT_VK_ICD_LAVAPIPE)
        with mock.patch.dict(os.environ, {"XSIM_VK_ICD": "/custom/env.json"}, clear=True):
            self.assertEqual(select_vk_icd(exists_fn=lambda _p: True), "/custom/env.json")
            self.assertEqual(select_vk_icd("/explicit/icd.json", exists_fn=lambda _p: False), "/explicit/icd.json")

    def test_freeze_and_verify_metal_snapshot_preserves_symlinks_and_strips_write_bits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_dir, mvh_bin = make_synthetic_metal_build(root)
            snap_dir = root / "frozen-metal"

            returned = freeze_metal_host_snapshot(build_dir, snap_dir, mvh_bin)
            self.assertEqual(returned, snap_dir.resolve())
            manifest = verify_metal_snapshot(snap_dir)
            self.assertFalse(manifest["runtime_apple_files_modified"])
            self.assertEqual(
                manifest["sources"]["native/display/metal_sim_server.c"],
                "a" * 64,
            )
            self.assertIn("metal-vulkan-host", manifest["sources"])
            for rel in (
                "metal-sim-server",
                "XsimXPCShmemWire.dylib",
                "XsimMetalHostSim.dylib",
                "metal-vulkan-host",
                "display-provider/sfb-listener",
                "display-provider/IOSurface.framework/IOSurface",
                "display-provider/IOSurface.framework/Versions/A/IOSurface",
            ):
                self.assertIn(rel, manifest["files"])
            self.assertTrue((snap_dir / "display-provider/IOSurface.framework/IOSurface").is_symlink())
            self.assertFalse((snap_dir / "display-provider/IOSurface.framework/IOSurface").readlink().is_absolute())
            for entry in [snap_dir, *snap_dir.rglob("*")]:
                if not entry.is_symlink():
                    self.assertEqual(entry.stat().st_mode & 0o222, 0, f"writable: {entry}")

            # Refusing existing snapshot
            with self.assertRaises(FileExistsError):
                freeze_metal_host_snapshot(build_dir, snap_dir, mvh_bin)

            # Unfreeze for cleanup
            for entry in [snap_dir, *snap_dir.rglob("*")]:
                if not entry.is_symlink():
                    entry.chmod(0o755 if entry.is_dir() else 0o644)

    def test_freeze_rejects_writable_display_provider_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_dir, mvh_bin = make_synthetic_metal_build(root)
            (build_dir / "display-provider/addon.json").chmod(0o644)
            with self.assertRaisesRegex(RuntimeError, "Writable file in display-provider"):
                freeze_metal_host_snapshot(build_dir, root / "frozen", mvh_bin)

    def test_verify_metal_snapshot_rejects_tampering_writable_and_escaping_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_dir, mvh_bin = make_synthetic_metal_build(root)
            snap_dir = root / "frozen"
            freeze_metal_host_snapshot(build_dir, snap_dir, mvh_bin)
            try:
                # 1. Writable directory
                snap_dir.chmod(0o755)
                with self.assertRaisesRegex(RuntimeError, "writable"):
                    verify_metal_snapshot(snap_dir)
                snap_dir.chmod(0o555)

                # 2. Writable payload file
                srv = snap_dir / "metal-sim-server"
                snap_dir.chmod(0o755)
                srv.chmod(0o755)
                snap_dir.chmod(0o555)
                with self.assertRaisesRegex(RuntimeError, "Writable"):
                    verify_metal_snapshot(snap_dir)

                # 3. Hash mismatch
                srv.write_bytes(b"tampered")
                srv.chmod(0o555)
                with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                    verify_metal_snapshot(snap_dir)
                srv.chmod(0o755)
                srv.write_bytes(b"sim-server")
                srv.chmod(0o555)
                self.assertFalse(verify_metal_snapshot(snap_dir)["runtime_apple_files_modified"])

                # 4. runtime_apple_files_modified != False
                snap_json = snap_dir / "snapshot.json"
                data = json.loads(snap_json.read_text())
                snap_dir.chmod(0o755)
                snap_json.chmod(0o644)
                snap_json.write_text(json.dumps({**data, "runtime_apple_files_modified": True}))
                snap_json.chmod(0o444)
                snap_dir.chmod(0o555)
                with self.assertRaisesRegex(RuntimeError, "preserve runtime Apple files"):
                    verify_metal_snapshot(snap_dir)

                # 5. Escaping symlink inside display-provider
                snap_dir.chmod(0o755)
                snap_json.chmod(0o644)
                snap_json.write_text(json.dumps(data))
                snap_json.chmod(0o444)
                fw_dir = snap_dir / "display-provider/IOSurface.framework"
                fw_dir.chmod(0o755)
                outside = root / "outside.bin"
                outside.write_bytes(b"iosurface")
                outside.chmod(0o555)
                (fw_dir / "IOSurface").unlink()
                (fw_dir / "IOSurface").symlink_to("../../../../outside.bin")
                fw_dir.chmod(0o555)
                snap_dir.chmod(0o555)
                with self.assertRaisesRegex(RuntimeError, "Escaping symlink"):
                    verify_metal_snapshot(snap_dir)
            finally:
                for entry in [snap_dir, *snap_dir.rglob("*")]:
                    if not entry.is_symlink():
                        entry.chmod(0o755 if entry.is_dir() else 0o644)

    def test_build_cli_freeze_snapshot_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_dir, mvh_bin = make_synthetic_metal_build(root)
            snap_dir = root / "cli-frozen"
            fake_manifest = {
                "output": str(build_dir),
                "artifacts": {"metal-sim-server": {"sha256": sha256(build_dir / "metal-sim-server")}},
            }
            with mock.patch("tools.build_metal_sim_step2.build", return_value=fake_manifest) as mock_build:
                with mock.patch.object(
                    sys,
                    "argv",
                    [
                        "build_metal_sim_step2.py",
                        "--output",
                        str(build_dir),
                        "--freeze-snapshot",
                        str(snap_dir),
                        "--vulkan-host-bin",
                        str(mvh_bin),
                    ],
                ):
                    buf = io.StringIO()
                    with mock.patch("sys.stdout", buf):
                        from tools.build_metal_sim_step2 import main as step2_main
                        step2_main()
                    mock_build.assert_called_once()
                    out = json.loads(buf.getvalue())
                    self.assertEqual(out["snapshot"], str(snap_dir.resolve()))
                    self.assertEqual(out["snapshot_sha256"], sha256(snap_dir / "snapshot.json"))
                    verify_metal_snapshot(snap_dir)
            for entry in [snap_dir, *snap_dir.rglob("*")]:
                if not entry.is_symlink():
                    entry.chmod(0o755 if entry.is_dir() else 0o644)


class RunMetalBootTraceWave3Tests(unittest.TestCase):
    def test_suppress_iokitd_override_creates_and_preserves_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            info = suppress_iokitd_override(tree)
            overrides_path = Path(info["overrides_path"])
            self.assertEqual(
                overrides_path,
                tree / "prefix/private/var/db/launchd.db/com.apple.launchd/overrides.plist",
            )
            self.assertEqual(info["disabled_labels"], ["org.darlinghq.iokitd"])
            self.assertTrue(overrides_path.is_file())
            self.assertEqual(overrides_path.stat().st_mode & 0o777, 0o644)
            self.assertEqual(
                plistlib.loads(overrides_path.read_bytes()),
                {"org.darlinghq.iokitd": {"Disabled": True}},
            )

            overrides_path.write_bytes(
                plistlib.dumps(
                    {
                        "com.example.keep": {"Disabled": False},
                        "org.darlinghq.iokitd": {"Disabled": False},
                    }
                )
            )
            suppress_iokitd_override(tree)
            self.assertEqual(
                plistlib.loads(overrides_path.read_bytes()),
                {
                    "com.example.keep": {"Disabled": False},
                    "org.darlinghq.iokitd": {"Disabled": True},
                },
            )

    def test_interactive_settings_worker_stage2_wakes_on_settings_frame_and_default_timeout(self):
        import inspect
        from PIL import Image

        sig = inspect.signature(_interactive_settings_worker)
        self.assertEqual(sig.parameters["settings_timeout"].default, 120.0)
        self.assertEqual(sig.parameters["pre_tap_wait"].default, 5.0)

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            frames_dir = tree / "frames"
            frames_dir.mkdir(parents=True)
            img1_path = frames_dir / "000001-1-milestone.png"
            img1 = Image.new("RGB", (1170, 2532), (0, 0, 0))
            for y in range(1083, 1275):
                for x in range(900, 1080):
                    img1.putpixel((x, y), (30, 140, 230))
            img1.save(img1_path)
            img2_path = frames_dir / "000002-1-milestone.png"
            Image.new("RGB", (1170, 2532), (255, 255, 255)).save(img2_path)

            (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
            manifest_path = frames_dir / "manifest.jsonl"
            manifest_path.write_text(
                json.dumps({"sequence": 1, "file": "000001-1-milestone.png", "saved_unix": 10.0}) + "\n"
            )

            def fake_find(_path, label, mode="settings", **_kwargs):
                if label == "Settings":
                    return {"point": [990, 1180]}
                if label == "General":
                    return {"point": [500, 1200]}
                return None

            stop_event = threading.Event()
            with (
                mock.patch("tools.run_metal_boot_trace.find_tap_target_point", side_effect=fake_find),
                mock.patch(
                    "tools.run_metal_boot_trace._send_qt_tap",
                    side_effect=[{"up_unix": 100.0}, {"up_unix": 200.0}],
                ),
            ):
                worker = threading.Thread(
                    target=_interactive_settings_worker,
                    args=(tree, stop_event),
                    kwargs={"home_timeout": 5.0, "settings_timeout": 5.0, "general_wait": 5.0, "pre_tap_wait": 0.05},
                    daemon=True,
                )
                worker.start()

                state_path = tree / "interactive-settings.json"
                deadline = time.monotonic() + 2.0
                waiting_settings = False
                while time.monotonic() < deadline:
                    if state_path.is_file():
                        data = json.loads(state_path.read_text())
                        if data.get("phase") == "waiting_settings":
                            waiting_settings = True
                            break
                    time.sleep(0.03)
                self.assertTrue(waiting_settings)

                with manifest_path.open("a") as fh:
                    fh.write(json.dumps({"sequence": 2, "file": "000002-1-milestone.png", "saved_unix": 150.0}) + "\n")

                deadline2 = time.monotonic() + 1.5
                waiting_general = False
                while time.monotonic() < deadline2:
                    data = json.loads(state_path.read_text())
                    if data.get("phase") == "waiting_general":
                        waiting_general = True
                        break
                    time.sleep(0.03)
                stop_event.set()
                worker.join(timeout=1.5)

            self.assertTrue(waiting_general, "Settings frame should wake Stage 2 without waiting 5s")
            self.assertFalse(worker.is_alive())
            final_state = json.loads(state_path.read_text())
            self.assertEqual(final_state["settings_frame"], str(img2_path))

    def test_run_boot_trace_sets_frame_interval_for_metal_fast_and_records_iokitd_meta(self):
        from types import SimpleNamespace

        for metal_fast, expected_interval in ((True, "10"), (False, "15")):
            with self.subTest(metal_fast=metal_fast), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                rt = root / "rt"
                daemons = rt / "System/Library/LaunchDaemons"
                daemons.mkdir(parents=True)
                (daemons / "com.apple.iconservices.iconservicesagent.plist").write_bytes(
                    plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"})
                )
                tree = root / "tree"
                step2_build = root / "step2"
                step2_build.mkdir()
                (step2_build / "metal-sim-server").write_bytes(b"srv")
                (step2_build / "XsimXPCShmemWire.dylib").write_bytes(b"wire")
                (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"metal")
                build = root / "build"
                (build / "display").mkdir(parents=True)
                (build / "controller").mkdir(parents=True)
                evidence = root / "evidence"
                observed = {}

                def fake_subproc(cmd, **kw):
                    if "tools.prepare_clean_boot" in cmd:
                        (tree / "configuration/jobs").mkdir(parents=True)
                        (tree / "ui-configuration/jobs").mkdir(parents=True)
                        (tree / "device").mkdir(parents=True)
                        (tree / "ui-device").mkdir(parents=True)
                        icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                        (tree / "configuration/jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                            os.path.relpath(icon_src, tree / "configuration/jobs")
                        )
                        (tree / "configuration/launchd_bootstrap.plist").write_bytes(
                            plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                        )
                        (tree / "ui-configuration/launchd_bootstrap.plist").write_bytes(
                            plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                        )
                        (tree / "ui-configuration/jobs/com.apple.backboardd.plist").write_bytes(
                            plistlib.dumps({"Label": "com.apple.backboardd", "EnvironmentVariables": {}})
                        )
                        (tree / "configuration/manifest.json").write_text(
                            json.dumps({"runtime_root": str(rt), "generated_files": {"launchd_bootstrap.plist": "s"}, "source_files": []})
                        )
                        (tree / "ui-configuration/manifest.json").write_text(
                            json.dumps({"runtime_root": str(rt), "generated_files": {"jobs/com.apple.backboardd.plist": "s"}})
                        )
                    return mock.Mock(returncode=0, stdout="", stderr="")

                class FakeServices:
                    def __init__(self, out, prefix=None):
                        self.out = out
                        self.prefix = prefix
                        self.kit = root / "kit"
                        self.d = ["docker", "exec", "test"]
                        self.jobs = []
                        self.readiness_errors = []

                    def start(self):
                        pass

                    def command(self, label, argv):
                        pass

                    def wait(self, log, needle):
                        Path(log).write_text(needle + "\n")

                    def close(self):
                        pass

                fake_lifecycle = SimpleNamespace(
                    SERVICE_LABELS=("com.apple.lsd",),
                    UI_LABELS=("com.apple.runningboardd", "com.apple.backboardd", "com.apple.SpringBoard"),
                    ORIGINAL_SERVICE_LABELS=(),
                    validate_composition=lambda: None,
                )
                fake_display = SimpleNamespace(
                    lifecycle=fake_lifecycle,
                    select_lifecycle=lambda: None,
                    execute_passive=lambda: (
                        observed.setdefault("frame_interval", os.environ.get("XSIM_FRAME_INTERVAL")),
                        observed.setdefault(
                            "capture_on_change",
                            os.environ.get("XSIM_CAPTURE_ON_FRAME_CHANGE"),
                        ),
                    ),
                )
                fake_minutetimer = SimpleNamespace(
                    display=fake_display,
                    select_composition=lambda: None,
                    execute=fake_display.execute_passive,
                )
                fake_host_services = SimpleNamespace(
                    Services=FakeServices,
                    guest=lambda p: "/Volumes/SystemRoot" + str(p),
                )

                clean_env = {
                    k: v
                    for k, v in os.environ.items()
                    if k not in ("XSIM_FRAME_INTERVAL", "XSIM_CAPTURE_ON_FRAME_CHANGE")
                }
                with (
                    mock.patch.dict(os.environ, clean_env, clear=True),
                    mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc),
                    mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host_services)),
                    mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={"exists": False, "files": []}),
                    mock.patch("tools.run_metal_boot_trace._interactive_settings_worker", return_value=None),
                ):
                    run_boot_trace(
                        tree=tree,
                        build=build,
                        step2_build=step2_build,
                        evidence_dir=evidence,
                        container="xsim-clean-test-ctr",
                        clean=True,
                        tap_settings=True,
                        metal_fast=metal_fast,
                        settle_seconds=0.1,
                        max_seconds=0.5,
                    )

                self.assertEqual(observed["frame_interval"], expected_interval)
                self.assertEqual(
                    observed["capture_on_change"],
                    "1" if metal_fast else None,
                )
                meta = json.loads((evidence / "run-meta.json").read_text())
                self.assertEqual(meta["iokitd_suppressed"]["disabled_labels"], ["org.darlinghq.iokitd"])
                overrides_path = tree / "prefix/private/var/db/launchd.db/com.apple.launchd/overrides.plist"
                self.assertEqual(
                    plistlib.loads(overrides_path.read_bytes()),
                    {"org.darlinghq.iokitd": {"Disabled": True}},
                )


class XsimDiagStderrAndSeedCacheWave4Tests(unittest.TestCase):
    def test_xsim_diag_stderr_ld_preload_dormant_nonmatch_and_match(self):
        compiler = shutil.which("clang-19") or shutil.which("clang") or shutil.which("gcc")
        if not compiler:
            self.skipTest("No C compiler available to build Linux LD_PRELOAD test library")
        src = ROOT / "native/display/xsim_diag_stderr.c"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            so_path = root / "libxsim_diag_stderr.so"
            subprocess.run(
                [
                    compiler,
                    "-shared",
                    "-fPIC",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-D_GNU_SOURCE",
                    str(src),
                    "-o",
                    str(so_path),
                ],
                check=True,
            )

            helper_src = root / "emit_stderr.c"
            helper_src.write_text(
                "#include <stdio.h>\n"
                "#include <unistd.h>\n"
                "int main(void) {\n"
                "    printf(\"%d\\n\", (int)getpid());\n"
                "    fflush(stdout);\n"
                "    fprintf(stderr, \"hello-from-fprintf pid=%d\\n\", (int)getpid());\n"
                "    fflush(stderr);\n"
                "    if (write(STDERR_FILENO, \"hello-from-write\\n\", 17) < 0) return 2;\n"
                "    return 0;\n"
                "}\n"
            )
            bin_match = root / "WidgetRenderer_Default"
            subprocess.run([compiler, "-O2", str(helper_src), "-o", str(bin_match)], check=True)
            bin_sanitized = root / "my:weird prog"
            shutil.copy2(bin_match, bin_sanitized)
            bin_sanitized.chmod(0o755)

            diag_dir = root / "diag-logs"
            diag_dir.mkdir()
            base_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LD_PRELOAD": str(so_path)}

            # 1. Dormant when env vars unset (or empty).
            for extra_env in (
                {},
                {"XSIM_DIAG_STDERR_DIR": "", "XSIM_DIAG_STDERR_PROGS": "WidgetRenderer_Default"},
                {"XSIM_DIAG_STDERR_DIR": str(diag_dir), "XSIM_DIAG_STDERR_PROGS": ""},
            ):
                res_dormant = subprocess.run(
                    [str(bin_match)],
                    env={**base_env, **extra_env},
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertIn("hello-from-fprintf", res_dormant.stderr)
                self.assertIn("hello-from-write", res_dormant.stderr)
                self.assertEqual(list(diag_dir.iterdir()), [])

            # 2. Non-matching XSIM_DIAG_STDERR_PROGS does NOT redirect stderr (including prefix / whitespace).
            for nonmatch in ("Preferences,iconservicesagent", "WidgetRenderer", " , \t "):
                res_nonmatch = subprocess.run(
                    [str(bin_match)],
                    env={
                        **base_env,
                        "XSIM_DIAG_STDERR_DIR": str(diag_dir),
                        "XSIM_DIAG_STDERR_PROGS": nonmatch,
                    },
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertIn("hello-from-fprintf", res_nonmatch.stderr)
                self.assertNotIn("[xsim-diag-stderr]", res_nonmatch.stderr)
                self.assertEqual(list(diag_dir.iterdir()), [])

            # 3. Matching XSIM_DIAG_STDERR_PROGS redirects stderr with attached banner + stdio output.
            res_match = subprocess.run(
                [str(bin_match)],
                env={
                    **base_env,
                    "XSIM_DIAG_STDERR_DIR": str(diag_dir),
                    "XSIM_DIAG_STDERR_PROGS": " Preferences , \tWidgetRenderer_Default , iconservicesagent ",
                },
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(res_match.stderr, "")
            pid = int(res_match.stdout.strip())
            log_file = diag_dir / f"diag-WidgetRenderer_Default-{pid}.stderr.log"
            self.assertTrue(log_file.is_file())
            log_lines = log_file.read_text().splitlines()
            self.assertEqual(
                log_lines[0],
                f"[xsim-diag-stderr] attached prog=WidgetRenderer_Default pid={pid}",
            )
            self.assertIn(f"hello-from-fprintf pid={pid}", log_lines)
            self.assertIn("hello-from-write", log_lines)

            # 4. Wildcard "*" and sanitized basename (with trailing slash on dir).
            res_wild = subprocess.run(
                [str(bin_sanitized)],
                env={
                    **base_env,
                    "XSIM_DIAG_STDERR_DIR": str(diag_dir) + "/",
                    "XSIM_DIAG_STDERR_PROGS": "*",
                },
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(res_wild.stderr, "")
            wild_pid = int(res_wild.stdout.strip())
            wild_log = diag_dir / f"diag-my_weird_prog-{wild_pid}.stderr.log"
            self.assertTrue(wild_log.is_file())
            wild_text = wild_log.read_text()
            self.assertTrue(
                wild_text.startswith(f"[xsim-diag-stderr] attached prog=my_weird_prog pid={wild_pid}\n")
            )
            self.assertIn(f"hello-from-fprintf pid={wild_pid}", wild_text)

    def test_patch_boot_config_injects_diag_stderr_into_both_configs_without_os_activity_dt_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tree"
            cfg = root / "configuration"
            ui_cfg = root / "ui-configuration"
            (cfg / "jobs").mkdir(parents=True)
            (ui_cfg / "jobs").mkdir(parents=True)

            apple_icon = Path(tmp) / "com.apple.iconservices.iconservicesagent.plist"
            apple_bytes = plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"})
            apple_icon.write_bytes(apple_bytes)
            icon_link = cfg / "jobs/com.apple.iconservices.iconservicesagent.plist"
            icon_link.symlink_to(os.path.relpath(apple_icon, cfg / "jobs"))

            lsd_plist = cfg / "jobs/com.apple.lsd.plist"
            lsd_plist.write_bytes(
                plistlib.dumps(
                    {
                        "Label": "com.apple.lsd",
                        "EnvironmentVariables": {
                            "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimXPCShmemSim.dylib",
                            "ACTIVITY_LOG_STDERR": "1",
                            "XSIM_RUNTIME_HOST_INIT": "0",
                        },
                    },
                    sort_keys=False,
                )
            )
            (cfg / "launchd_bootstrap.plist").write_bytes(
                plistlib.dumps(
                    {
                        "Bootstrap": {
                            "Self": {"XPC_SIMULATOR_LAUNCHD_NAME": "org.test"},
                            "Child": {
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimXPCShmemSim.dylib",
                                "ACTIVITY_LOG_STDERR": "1",
                            },
                        }
                    },
                    sort_keys=False,
                )
            )
            (cfg / "environment.json").write_text(
                json.dumps(
                    {
                        "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimXPCShmemSim.dylib",
                        "ACTIVITY_LOG_STDERR": "1",
                    }
                )
            )
            (cfg / "manifest.json").write_text(
                json.dumps(
                    {
                        "generated_files": {
                            "launchd_bootstrap.plist": "stale",
                            "environment.json": "stale",
                            "jobs/com.apple.lsd.plist": "stale",
                            "jobs/com.apple.iconservices.iconservicesagent.plist": sha256(apple_icon),
                        }
                    }
                )
            )

            (ui_cfg / "launchd_bootstrap.plist").write_bytes(
                plistlib.dumps(
                    {
                        "Bootstrap": {
                            "Self": {},
                            "Child": {
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimCASoftwareSim.dylib",
                                "ACTIVITY_LOG_STDERR": "1",
                            },
                        }
                    },
                    sort_keys=False,
                )
            )
            (ui_cfg / "environment.json").write_text(
                json.dumps(
                    {
                        "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimCASoftwareSim.dylib",
                        "ACTIVITY_LOG_STDERR": "1",
                    }
                )
            )
            for lbl in ("com.apple.backboardd", "com.apple.SpringBoard"):
                (ui_cfg / "jobs" / f"{lbl}.plist").write_bytes(
                    plistlib.dumps(
                        {
                            "Label": lbl,
                            "EnvironmentVariables": {
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/a/XsimCASoftwareSim.dylib",
                                "ACTIVITY_LOG_STDERR": "1",
                                "XSIM_RUNTIME_HOST_INIT": "1",
                            },
                        },
                        sort_keys=False,
                    )
                )
            (ui_cfg / "manifest.json").write_text(
                json.dumps(
                    {
                        "generated_files": {
                            "launchd_bootstrap.plist": "stale",
                            "environment.json": "stale",
                            "jobs/com.apple.backboardd.plist": "stale",
                            "jobs/com.apple.SpringBoard.plist": "stale",
                        }
                    }
                )
            )

            metal_dylib = Path(tmp) / "step2/XsimMetalHostSim.dylib"
            diag_dylib = Path(tmp) / "step2/XsimDiagStderrSim.dylib"
            metal_dylib.parent.mkdir(parents=True)
            metal_dylib.write_bytes(b"metal")
            diag_dylib.write_bytes(b"diag")

            progs = " Preferences , iconservicesagent , WidgetRenderer_Default "
            res1 = patch_boot_config_for_metal(
                root,
                metal_dylib,
                target_prog="backboardd,iconservicesagent",
                enable_backboardd_metal=False,
                diag_stderr_dylib=diag_dylib,
                diag_stderr_progs=progs,
            )
            res2 = patch_boot_config_for_metal(
                root,
                metal_dylib,
                target_prog="backboardd,iconservicesagent",
                enable_backboardd_metal=False,
                diag_stderr_dylib=diag_dylib,
                diag_stderr_progs=progs,
            )
            self.assertEqual(res1, res2)

            diag_logs_dir = root / "diag-logs"
            self.assertTrue(diag_logs_dir.is_dir())
            self.assertEqual(diag_logs_dir.stat().st_mode & 0o777, 0o777)

            expected_dir = "/Volumes/SystemRoot" + str(diag_logs_dir.resolve())
            expected_dylib = "/Volumes/SystemRoot" + str(diag_dylib.resolve())
            expected_progs = "Preferences,iconservicesagent,WidgetRenderer_Default"
            self.assertEqual(res1["diag_stderr_dir"], expected_dir)
            self.assertEqual(res1["diag_stderr_progs"], expected_progs)

            # Verify symlink preserved untouched.
            self.assertTrue(icon_link.is_symlink())
            self.assertEqual(apple_icon.read_bytes(), apple_bytes)

            # Verify both configuration and ui-configuration Bootstrap.Child, jobs, env, and manifests.
            for cfg_dir in (cfg, ui_cfg):
                bp = plistlib.loads((cfg_dir / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
                self.assertEqual(bp["XSIM_DIAG_STDERR_DIR"], expected_dir)
                self.assertEqual(bp["XSIM_DIAG_STDERR_PROGS"], expected_progs)
                self.assertIn(expected_dylib, bp["DYLD_INSERT_LIBRARIES"].split(":"))
                self.assertEqual(bp["DYLD_INSERT_LIBRARIES"].split(":")[-1], expected_dylib)

                self_env = plistlib.loads((cfg_dir / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Self"]
                self.assertNotIn("XSIM_DIAG_STDERR_DIR", self_env)
                self.assertNotIn("XSIM_DIAG_STDERR_PROGS", self_env)

                env_json = json.loads((cfg_dir / "environment.json").read_text())
                self.assertEqual(env_json["XSIM_DIAG_STDERR_DIR"], expected_dir)
                self.assertEqual(env_json["XSIM_DIAG_STDERR_PROGS"], expected_progs)
                self.assertIn(expected_dylib, env_json["DYLD_INSERT_LIBRARIES"].split(":"))

                manifest = json.loads((cfg_dir / "manifest.json").read_text())
                for rel, digest in manifest["generated_files"].items():
                    self.assertEqual(sha256(cfg_dir / rel), digest, rel)

                for item in cfg_dir.rglob("*"):
                    if item.is_file():
                        self.assertNotIn(b"OS_ACTIVITY_DT_MODE", item.read_bytes(), str(item))

            for job_path in (
                lsd_plist,
                ui_cfg / "jobs/com.apple.backboardd.plist",
                ui_cfg / "jobs/com.apple.SpringBoard.plist",
            ):
                job_env = plistlib.loads(job_path.read_bytes())["EnvironmentVariables"]
                self.assertEqual(job_env["XSIM_DIAG_STDERR_DIR"], expected_dir)
                self.assertEqual(job_env["XSIM_DIAG_STDERR_PROGS"], expected_progs)
                self.assertIn(expected_dylib, job_env["DYLD_INSERT_LIBRARIES"].split(":"))

    def test_collect_phase2_evidence_archives_diag_logs_and_step6_tokens_before_tree_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            evidence = root / "evidence"
            (tree / "diag-logs").mkdir(parents=True)
            (tree / "logs").mkdir(parents=True)
            pref_log = tree / "diag-logs/diag-Preferences-311.stderr.log"
            icon_log = tree / "diag-logs/diag-iconservicesagent-42.stderr.log"
            pref_log.write_text("[xsim-diag-stderr] attached prog=Preferences pid=311\npref line\n")
            icon_log.write_text("[xsim-diag-stderr] attached prog=iconservicesagent pid=42\n")
            (tree / "logs/com.apple.containermanagerd.stderr.log").write_text("cmgr ok\n")
            (tree / "logs/com.apple.diagnosticd.stderr.log").write_text("diagd ok\n")

            summary = _collect_phase2_evidence(tree, evidence, container="unused")
            shutil.rmtree(tree)

            archived_pref = evidence / "diag-logs/diag-Preferences-311.stderr.log"
            archived_icon = evidence / "diag-logs/diag-iconservicesagent-42.stderr.log"
            self.assertTrue(archived_pref.is_file())
            self.assertTrue(archived_icon.is_file())
            self.assertIn("pref line", archived_pref.read_text())
            self.assertEqual(
                summary["diag_logs"],
                [
                    {
                        "name": "diag-Preferences-311.stderr.log",
                        "size": archived_pref.stat().st_size,
                    },
                    {
                        "name": "diag-iconservicesagent-42.stderr.log",
                        "size": archived_icon.stat().st_size,
                    },
                ],
            )
            written_summary = json.loads((evidence / "summary.json").read_text())
            self.assertEqual(written_summary["diag_logs"], summary["diag_logs"])
            self.assertEqual((evidence / "logs/com.apple.containermanagerd.stderr.log").read_text(), "cmgr ok\n")
            self.assertEqual((evidence / "logs/com.apple.diagnosticd.stderr.log").read_text(), "diagd ok\n")

    def test_run_boot_trace_and_cli_diag_stderr_progs_injection_and_archival(self):
        from types import SimpleNamespace
        from tools.run_metal_boot_trace import main as boot_trace_main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            (daemons / "com.apple.iconservices.iconservicesagent.plist").write_bytes(
                plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"})
            )
            tree = root / "tree"
            step2_build = root / "step2"
            step2_build.mkdir()
            (step2_build / "metal-sim-server").write_bytes(b"srv")
            (step2_build / "XsimXPCShmemWire.dylib").write_bytes(b"wire")
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"metal")
            (step2_build / "XsimDiagStderrSim.dylib").write_bytes(b"diag-dylib")
            build = root / "build"
            (build / "display").mkdir(parents=True)
            (build / "controller").mkdir(parents=True)
            evidence = root / "evidence"

            def fake_subproc(cmd, **kw):
                if "tools.prepare_clean_boot" in cmd:
                    (tree / "configuration/jobs").mkdir(parents=True)
                    (tree / "ui-configuration/jobs").mkdir(parents=True)
                    (tree / "device").mkdir(parents=True)
                    (tree / "ui-device").mkdir(parents=True)
                    icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                    (tree / "configuration/jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, tree / "configuration/jobs")
                    )
                    (tree / "configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                    )
                    (tree / "ui-configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                    )
                    (tree / "ui-configuration/jobs/com.apple.backboardd.plist").write_bytes(
                        plistlib.dumps({"Label": "com.apple.backboardd", "EnvironmentVariables": {}})
                    )
                    (tree / "configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"launchd_bootstrap.plist": "s"}, "source_files": []})
                    )
                    (tree / "ui-configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"jobs/com.apple.backboardd.plist": "s"}})
                    )
                return mock.Mock(returncode=0, stdout="", stderr="")

            class FakeServices:
                def __init__(self, out, prefix=None):
                    self.out = out
                    self.prefix = prefix
                    self.kit = root / "kit"
                    self.d = ["docker", "exec", "test"]
                    self.jobs = []
                    self.readiness_errors = []

                def start(self):
                    pass

                def command(self, label, argv):
                    pass

                def wait(self, log, needle):
                    Path(log).write_text(needle + "\n")

                def close(self):
                    pass

            def fake_exec():
                (tree / "diag-logs/diag-Preferences-77.stderr.log").write_text(
                    "[xsim-diag-stderr] attached prog=Preferences pid=77\nos_log line\n"
                )
                svc = FakeServices(tree)
                svc.start()

            fake_host_services = SimpleNamespace(Services=FakeServices, guest=lambda p: "/Volumes/SystemRoot" + str(p))
            fake_lifecycle = SimpleNamespace(
                SERVICE_LABELS=("com.apple.lsd",),
                UI_LABELS=("com.apple.runningboardd", "com.apple.backboardd", "com.apple.SpringBoard"),
                ORIGINAL_SERVICE_LABELS=(),
                validate_composition=lambda: None,
            )
            fake_display = SimpleNamespace(
                lifecycle=fake_lifecycle,
                select_lifecycle=lambda: None,
                execute_passive=lambda: None,
            )
            fake_minutetimer = SimpleNamespace(
                display=fake_display,
                select_composition=lambda: None,
                execute=fake_exec,
            )

            argv = [
                "run_metal_boot_trace.py",
                "--tree", str(tree),
                "--build", str(build),
                "--step2-build", str(step2_build),
                "--evidence-dir", str(evidence),
                "--container", "xsim-clean-test-ctr",
                "--clean",
                "--diag-stderr-progs", "Preferences,iconservicesagent",
                "--settle-seconds", "0.1",
                "--max-seconds", "0.5",
            ]
            with (
                mock.patch.dict(os.environ, os.environ.copy(), clear=True),
                mock.patch.object(sys, "argv", argv),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host_services)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={"exists": False, "files": []}),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                boot_trace_main()

            for cfg_name in ("configuration", "ui-configuration"):
                for item in (tree / cfg_name).rglob("*"):
                    if item.is_file():
                        self.assertNotIn(b"OS_ACTIVITY_DT_MODE", item.read_bytes(), str(item))

            meta = json.loads((evidence / "run-meta.json").read_text())
            self.assertEqual(meta["diag_stderr_progs"], "Preferences,iconservicesagent")
            self.assertEqual(
                meta["diag_logs"],
                [{"name": "diag-Preferences-77.stderr.log", "size": len("[xsim-diag-stderr] attached prog=Preferences pid=77\nos_log line\n")}],
            )
            self.assertTrue((evidence / "diag-logs/diag-Preferences-77.stderr.log").is_file())

    def test_seed_icons_cache_dir_supports_parent_uuid_direct_uuid_and_flat_layouts(self):
        uuid_a = "5D50DD04-7F58-3BB9-9DDD-A29B17A7252D"
        uuid_b = "11223344-5566-7788-99AA-BBCCDDEEFF00"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Parent com.apple.IconsCache/<UUID>/... layout
            parent_seed = root / "com.apple.IconsCache"
            (parent_seed / uuid_a / "nested").mkdir(parents=True)
            (parent_seed / uuid_a / "store.index").write_bytes(b"idx-a")
            (parent_seed / uuid_a / "store-source-registry.map").write_bytes(b"reg-a")
            (parent_seed / uuid_a / "nested/item.isdata").write_bytes(b"icon-a")

            tree1 = root / "tree1"
            (tree1 / "device").mkdir(parents=True)
            (tree1 / "ui-device").mkdir(parents=True)
            info1 = seed_icons_cache_dir(tree1, parent_seed)
            self.assertEqual(info1["copied_files_total"], 6)
            for sub in ("device", "ui-device"):
                dst = (
                    tree1
                    / sub
                    / "data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
                    / uuid_a
                )
                self.assertEqual((dst / "store.index").read_bytes(), b"idx-a")
                self.assertEqual((dst / "store-source-registry.map").read_bytes(), b"reg-a")
                self.assertEqual((dst / "nested/item.isdata").read_bytes(), b"icon-a")

            # 2. Direct <UUID>/... directory passed directly as seed_dir
            direct_seed = root / uuid_b
            (direct_seed / "sub").mkdir(parents=True)
            (direct_seed / "store.index").write_bytes(b"idx-b")
            (direct_seed / "store-source-registry.map").write_bytes(b"reg-b")
            (direct_seed / "sub/gear.isdata").write_bytes(b"icon-b")

            tree2 = root / "tree2"
            (tree2 / "device").mkdir(parents=True)
            (tree2 / "ui-device").mkdir(parents=True)
            info2 = seed_icons_cache_dir(tree2, direct_seed)
            self.assertEqual(info2["copied_files_total"], 6)
            self.assertEqual(
                sorted(info2["files"]),
                sorted(
                    [
                        f"{uuid_b}/store.index",
                        f"{uuid_b}/store-source-registry.map",
                        f"{uuid_b}/sub/gear.isdata",
                    ]
                ),
            )
            for sub in ("device", "ui-device"):
                cache_root = (
                    tree2
                    / sub
                    / "data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
                )
                self.assertFalse((cache_root / "store.index").exists())
                dst = cache_root / uuid_b
                self.assertEqual((dst / "store.index").read_bytes(), b"idx-b")
                self.assertEqual((dst / "store-source-registry.map").read_bytes(), b"reg-b")
                self.assertEqual((dst / "sub/gear.isdata").read_bytes(), b"icon-b")

            # 3. Flat non-UUID directory compatibility
            flat_seed = root / "flat-seed"
            flat_seed.mkdir()
            (flat_seed / "store.index").write_bytes(b"idx-f")
            (flat_seed / "store-source-registry.map").write_bytes(b"reg-f")
            (flat_seed / "flat.isdata").write_bytes(b"icon-f")
            tree3 = root / "tree3"
            (tree3 / "device").mkdir(parents=True)
            info3 = seed_icons_cache_dir(tree3, flat_seed)
            self.assertEqual(info3["copied_files_total"], 3)
            dst3 = tree3 / "device/data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
            self.assertEqual((dst3 / "store.index").read_bytes(), b"idx-f")
            self.assertEqual((dst3 / "store-source-registry.map").read_bytes(), b"reg-f")
            self.assertEqual((dst3 / "flat.isdata").read_bytes(), b"icon-f")

            # 4. Invalid seed directory (missing registry or .isdata) raises ValueError
            bad_seed = root / "bad-seed"
            bad_seed.mkdir()
            (bad_seed / "store.index").write_bytes(b"idx")
            with self.assertRaises(ValueError):
                seed_icons_cache_dir(tree3, bad_seed)


class Step6dBootSpeedupAndWave5Tests(unittest.TestCase):
    def test_prepare_clean_boot_simulator_root_shallow_mirror_and_quiet_os_log(self):
        from tools import prepare_clean_boot as pcb
        from tools.prepare_display_secondboot import FIXED_OVERLAY

        with tempfile.TemporaryDirectory() as tmp:
            root_tmp = Path(tmp)
            rt = root_tmp / "rt"
            (rt / "Applications/Test.app").mkdir(parents=True)
            (rt / "Applications/Test.app/Test").write_bytes(b"app")
            (rt / "Library/Preferences").mkdir(parents=True)
            (rt / "Library/Preferences/p.plist").write_bytes(b"pref")
            (rt / "bin").mkdir()
            (rt / "bin/sh").write_bytes(b"sh")
            (rt / "sbin").mkdir()
            (rt / "sbin/launchd_sim").write_bytes(b"launchd_sim")
            (rt / "sbin/launchd_sim_trampoline").write_bytes(b"trampoline")
            (rt / "var/db").mkdir(parents=True)
            (rt / "usr/bin").mkdir(parents=True)
            (rt / "usr/bin/env").write_bytes(b"env")
            (rt / "usr/lib/system/host").mkdir(parents=True)
            (rt / "usr/lib/dyld_sim").write_bytes(b"dyld_sim")
            (rt / "usr/lib/libSystem.B.dylib").write_bytes(b"sys")
            (rt / "usr/lib/system/host/liblaunch_sim.dylib").write_bytes(b"launch")
            (rt / "usr/lib/system/libsystem_sim_kernel.dylib").write_bytes(b"orig_sim_kern")

            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            labels = (
                "com.apple.notifyd",
                "com.apple.cfprefsd.xpc.daemon",
                "com.apple.cfprefsd.xpc.daemon.system",
                "com.apple.containermanagerd.system",
                "com.apple.containermanagerd",
                "com.apple.lsd",
                "com.apple.diagnosticd",
                "com.apple.mobile.installd",
                "com.apple.systemstatusd",
                "com.apple.iconservices.iconservicesagent",
                "com.apple.runningboardd",
                "com.apple.backboardd",
                "com.apple.SpringBoard",
            )
            for label in labels:
                (daemons / f"{label}.plist").write_bytes(
                    plistlib.dumps({"Label": label, "ProgramArguments": [f"/usr/libexec/{label}"]})
                )

            data = root_tmp / "data"
            (data / "device").mkdir(parents=True)
            (data / "ui-device").mkdir(parents=True)
            profile = root_tmp / "profile.plist"
            profile.write_bytes(
                plistlib.dumps(
                    {
                        "mainScreenWidth": 1170,
                        "mainScreenHeight": 2532,
                        "mainScreenScale": 3.0,
                        "modelIdentifier": "iPhone18,5",
                    }
                )
            )
            output = root_tmp / "output"
            (output / "provider").mkdir(parents=True)
            sim_kern_bytes = b"provider-sim-kernel"
            (output / "provider/libsystem_sim_kernel.dylib").write_bytes(sim_kern_bytes)
            (output / "provider/snapshot.json").write_text(
                json.dumps({"files": {"libsystem_sim_kernel.dylib": hashlib.sha256(sim_kern_bytes).hexdigest()}})
            )
            (output / "helpers").mkdir(parents=True)
            (output / "helpers/snapshot.json").write_text("{}")

            def fake_subproc(cmd, **kw):
                if cmd[:3] == ["cp", "-a", "--reflink=auto"]:
                    shutil.copytree(cmd[3], cmd[4])
                return None

            tree_quiet = root_tmp / "tq"
            tree_loud = root_tmp / "tl"
            for tree, env_dict in ((tree_quiet, {"XSIM_QUIET_OS_LOG": "1"}), (tree_loud, {})):
                with (
                    mock.patch.dict(os.environ, env_dict, clear=True),
                    mock.patch.object(pcb, "RT", rt),
                    mock.patch.object(pcb, "DATA", data),
                    mock.patch.object(pcb, "PROFILE", profile),
                    mock.patch.object(pcb, "CS", rt / "CS"),
                    mock.patch.object(pcb.subprocess, "run", side_effect=fake_subproc),
                    mock.patch("tools.clean_prefix_accounts.add_account", return_value={"uid": 501}),
                ):
                    pcb.prepare_tree(output, tree, enable_metal=False)

            # Shallow mirror verification
            ov = tree_quiet / "overlay"
            apps_dir = ov / "Applications"
            self.assertTrue(apps_dir.is_dir() and not apps_dir.is_symlink())
            self.assertEqual(list(apps_dir.iterdir()), [])
            for real_rel in ("usr", "usr/lib", "usr/lib/system"):
                p = ov / real_rel
                self.assertTrue(p.is_dir() and not p.is_symlink(), real_rel)
            for link_rel in (
                "System",
                "Library",
                "bin",
                "sbin",
                "var",
                "usr/bin",
                "usr/lib/dyld_sim",
                "usr/lib/libSystem.B.dylib",
                "usr/lib/system/host",
            ):
                p = ov / link_rel
                self.assertTrue(p.is_symlink(), link_rel)
                self.assertEqual(str(p.readlink()), "/Volumes/SystemRoot" + str(rt / link_rel))
            installed_sim_kern = ov / "usr/lib/system/libsystem_sim_kernel.dylib"
            self.assertFalse(installed_sim_kern.is_symlink())
            self.assertEqual(installed_sim_kern.read_bytes(), sim_kern_bytes)

            # resume=True succeeds with shallow mirror and already-copied provider file
            tree_resume = root_tmp / "tr"
            (tree_resume / "device").mkdir(parents=True)
            (tree_resume / "ui-device").mkdir(parents=True)
            (tree_resume / "overlay/usr/lib/system").mkdir(parents=True)
            (tree_resume / "overlay/usr/lib/system/libsystem_sim_kernel.dylib").write_bytes(sim_kern_bytes)
            with (
                mock.patch.dict(os.environ, {"XSIM_QUIET_OS_LOG": "1"}, clear=True),
                mock.patch.object(pcb, "RT", rt),
                mock.patch.object(pcb, "DATA", data),
                mock.patch.object(pcb, "PROFILE", profile),
                mock.patch.object(pcb, "CS", rt / "CS"),
                mock.patch.object(pcb.subprocess, "run", side_effect=fake_subproc),
                mock.patch("tools.clean_prefix_accounts.add_account", return_value={"uid": 501}),
            ):
                pcb.prepare_tree(output, tree_resume, resume=True, enable_metal=False)
            self.assertEqual((tree_resume / "overlay/usr/lib/system/libsystem_sim_kernel.dylib").read_bytes(), sim_kern_bytes)

            # SIMULATOR_ROOT alignment and absence of stale overlay path
            expected_fixed_root = "/Volumes/SystemRoot" + str(FIXED_OVERLAY)
            for cfg_name in ("configuration", "ui-configuration"):
                cfg_dir = tree_quiet / cfg_name
                env_json = json.loads((cfg_dir / "environment.json").read_text())
                self.assertEqual(env_json["SIMULATOR_ROOT"], expected_fixed_root)
                self.assertEqual(env_json["IPHONE_SIMULATOR_ROOT"], expected_fixed_root)
                bp = plistlib.loads((cfg_dir / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]
                self.assertEqual(bp["Self"]["SIMULATOR_ROOT"], expected_fixed_root)
                self.assertEqual(bp["Child"]["SIMULATOR_ROOT"], expected_fixed_root)
                self.assertEqual(bp["Self"]["IPHONE_SIMULATOR_ROOT"], expected_fixed_root)
                self.assertNotIn("ACTIVITY_LOG_STDERR", bp["Self"])
                self.assertNotIn("ACTIVITY_LOG_STDERR", bp["Child"])
                for f in cfg_dir.rglob("*"):
                    if f.is_file():
                        self.assertNotIn(b"display-springboard-systemstatus-20261108-r1", f.read_bytes())

            lsd_quiet = plistlib.loads((tree_quiet / "configuration/jobs/com.apple.lsd.plist").read_bytes())["EnvironmentVariables"]
            self.assertNotIn("ACTIVITY_LOG_STDERR", lsd_quiet)
            lsd_loud = plistlib.loads((tree_loud / "configuration/jobs/com.apple.lsd.plist").read_bytes())["EnvironmentVariables"]
            self.assertEqual(lsd_loud["ACTIVITY_LOG_STDERR"], "1")

    def test_interactive_settings_worker_adaptive_general_stops_early_after_about_and_two_frames(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            frames_dir = tree / "frames"
            frames_dir.mkdir(parents=True)
            img1 = frames_dir / "000001-1-milestone.png"
            im = Image.new("RGB", (1170, 2532), (0, 0, 0))
            for y in range(1083, 1275):
                for x in range(900, 1080):
                    im.putpixel((x, y), (30, 140, 230))
            im.save(img1)
            img2 = frames_dir / "000002-1-milestone.png"
            img3 = frames_dir / "000003-1-milestone.png"
            img4 = frames_dir / "000004-1-milestone.png"
            for p in (img2, img3, img4):
                Image.new("RGB", (1170, 2532), (245, 245, 245)).save(p)

            (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
            manifest_path = frames_dir / "manifest.jsonl"
            manifest_path.write_text(
                json.dumps({"sequence": 1, "file": img1.name, "saved_unix": 10.0, "payload_sha256": "s1"}) + "\n"
            )

            def fake_find(_path, label, mode="icon", **_kwargs):
                if label == "Settings":
                    return {"point": [990, 1180]}
                if label == "General":
                    return {"point": [500, 1200]}
                if label == "About":
                    return {"point": [500, 300]}
                return None

            stop_event = threading.Event()
            t0 = time.monotonic()
            with (
                mock.patch("tools.run_metal_boot_trace.find_tap_target_point", side_effect=fake_find),
                mock.patch(
                    "tools.run_metal_boot_trace._send_qt_tap",
                    side_effect=[{"up_unix": 100.0}, {"up_unix": 200.0}],
                ),
                mock.patch("tools.run_metal_boot_trace._ocr_frame_words", return_value=["General", "About", "Software"]),
            ):
                worker = threading.Thread(
                    target=_interactive_settings_worker,
                    args=(tree, stop_event),
                    kwargs={
                        "home_timeout": 5.0,
                        "settings_timeout": 5.0,
                        "general_wait": 30.0,
                        "pre_tap_wait": 0.02,
                        "adaptive_general": True,
                    },
                    daemon=True,
                )
                worker.start()

                state_path = tree / "interactive-settings.json"
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    if state_path.is_file() and json.loads(state_path.read_text()).get("phase") == "waiting_settings":
                        break
                    time.sleep(0.02)
                with manifest_path.open("a") as fh:
                    fh.write(json.dumps({"sequence": 2, "file": img2.name, "saved_unix": 150.0, "payload_sha256": "s2"}) + "\n")

                deadline2 = time.monotonic() + 2.0
                while time.monotonic() < deadline2:
                    if json.loads(state_path.read_text()).get("phase") == "waiting_general":
                        break
                    time.sleep(0.02)
                with manifest_path.open("a") as fh:
                    fh.write(json.dumps({"sequence": 3, "file": img3.name, "saved_unix": 210.0, "payload_sha256": "s3"}) + "\n")
                    fh.write(json.dumps({"sequence": 4, "file": img4.name, "saved_unix": 212.0, "payload_sha256": "s4"}) + "\n")

                worker.join(timeout=3.0)
            elapsed = time.monotonic() - t0
            self.assertFalse(worker.is_alive())
            self.assertLess(elapsed, 5.0, "Adaptive Stage 3 should finish early instead of waiting general_wait=30s")
            final_state = json.loads(state_path.read_text())
            self.assertTrue(final_state["passed"])
            self.assertEqual(final_state["phase"], "passed")
            self.assertEqual(final_state["general_ocr_words"], ["General", "About", "Software"])
            self.assertEqual(len(final_state["general_frames"]), 2)
            self.assertTrue((tree / "finish").exists())

    def test_reseed_lsd_script_and_run_boot_trace_wave5_flags(self):
        from types import SimpleNamespace
        from tools.run_metal_boot_trace import main as boot_trace_main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Verify _RESEED_LSD_SCRIPT offline against synthetic tree + external symlinked DATA file
            ext_data = root / "DATA/device/data/var/db/lsd"
            ext_data.mkdir(parents=True)
            ext_store = ext_data / "com.apple.LaunchServices-ext-v2.csstore"
            ext_store.write_bytes(b"keep-data")

            reseed_tree = root / "reseed-tree"
            for dev in ("device", "ui-device"):
                lsd = reseed_tree / dev / "data/var/db/lsd"
                lsd.mkdir(parents=True)
                (lsd / f"com.apple.LaunchServices-{dev}-v2.csstore").write_bytes(b"stale")
                (lsd / f"com.apple.LaunchServices-{dev}-v2.csstore-wal").write_bytes(b"wal")
                (lsd / f"SystemDataOnly-com.apple.LaunchServices-{dev}-v2.csstore").write_bytes(b"sys")
                (lsd / "com.apple.LaunchServicesAppProtectionStore.plist").write_bytes(b"plist")
            (reseed_tree / "device/data/var/db/lsd/com.apple.LaunchServices-ext-v2.csstore").symlink_to(ext_store)

            proc = subprocess.run(
                [sys.executable, "-c", _RESEED_LSD_SCRIPT, str(reseed_tree)],
                capture_output=True,
                text=True,
                check=True,
            )
            removed = json.loads(proc.stdout)["removed"]
            self.assertEqual(len(removed), 6)
            self.assertTrue(ext_store.is_file())
            self.assertTrue((reseed_tree / "device/data/var/db/lsd/com.apple.LaunchServices-ext-v2.csstore").is_symlink())
            for dev in ("device", "ui-device"):
                lsd = reseed_tree / dev / "data/var/db/lsd"
                self.assertFalse((lsd / f"com.apple.LaunchServices-{dev}-v2.csstore").exists())
                self.assertFalse((lsd / f"com.apple.LaunchServices-{dev}-v2.csstore-wal").exists())
                self.assertFalse((lsd / f"SystemDataOnly-com.apple.LaunchServices-{dev}-v2.csstore").exists())
                self.assertTrue((lsd / "com.apple.LaunchServicesAppProtectionStore.plist").is_file())

            # 2. Verify CLI flags --quiet-os-log, --adaptive-general, --reseed-lsd, and validator script
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            for lbl in ("com.apple.iconservices.iconservicesagent", "com.apple.dasd"):
                (daemons / f"{lbl}.plist").write_bytes(plistlib.dumps({"Label": lbl}))
            tree = root / "tree"
            step2_build = root / "step2"
            step2_build.mkdir()
            (step2_build / "metal-sim-server").write_bytes(b"srv")
            (step2_build / "XsimXPCShmemWire.dylib").write_bytes(b"wire")
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"metal")
            build = root / "build"
            (build / "display").mkdir(parents=True)
            (build / "controller").mkdir(parents=True)
            evidence = root / "evidence"

            call_order: list[str] = []
            observed: dict = {}
            real_subproc_run = subprocess.run

            def fake_subproc(cmd, **kw):
                if isinstance(cmd, list) and "tools.prepare_clean_boot" in cmd:
                    call_order.append("prepare_clean_boot")
                    observed["prep_cmd"] = list(cmd)
                    (tree / "configuration/jobs").mkdir(parents=True)
                    (tree / "ui-configuration/jobs").mkdir(parents=True)
                    for dev in ("device", "ui-device"):
                        (tree / dev / "data/var/db/lsd").mkdir(parents=True)
                    icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                    (tree / "configuration/jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, tree / "configuration/jobs")
                    )
                    (tree / "configuration/jobs/com.apple.lsd.plist").write_bytes(
                        plistlib.dumps(
                            {
                                "Label": "com.apple.lsd",
                                "EnvironmentVariables": {
                                    "DYLD_INSERT_LIBRARIES": "/base.dylib",
                                    "XSIM_RUNTIME_HOST_INIT": "0",
                                },
                            }
                        )
                    )
                    bb_plist = tree / "ui-configuration/jobs/com.apple.backboardd.plist"
                    bb_plist.write_bytes(
                        plistlib.dumps(
                            {
                                "Label": "com.apple.backboardd",
                                "EnvironmentVariables": {
                                    "DYLD_INSERT_LIBRARIES": "/base.dylib",
                                    "XSIM_RUNTIME_HOST_INIT": "1",
                                },
                            }
                        )
                    )
                    (tree / "configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                    )
                    (tree / "ui-configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                    )
                    (tree / "configuration/manifest.json").write_text(
                        json.dumps(
                            {
                                "runtime_root": str(rt),
                                "generated_files": {
                                    "launchd_bootstrap.plist": "s",
                                    "jobs/com.apple.lsd.plist": sha256(tree / "configuration/jobs/com.apple.lsd.plist"),
                                },
                                "source_files": [],
                            }
                        )
                    )
                    (tree / "ui-configuration/manifest.json").write_text(
                        json.dumps(
                            {
                                "runtime_root": str(rt),
                                "generated_files": {"jobs/com.apple.backboardd.plist": sha256(bb_plist)},
                            }
                        )
                    )
                    return mock.Mock(returncode=0, stdout="", stderr="")
                if isinstance(cmd, list) and _RESEED_LSD_SCRIPT in cmd:
                    call_order.append("reseed_lsd")
                    return mock.Mock(
                        returncode=0,
                        stdout=json.dumps({"removed": [str(tree / "device/data/var/db/lsd/com.apple.LaunchServices-1-v2.csstore")]}),
                        stderr="",
                    )
                if isinstance(cmd, list) and _CONTAINER_VALIDATE_COMPOSITION_SCRIPT in cmd:
                    observed["validate_payload"] = json.loads(cmd[-1])
                    # Actually execute the container validation script against our tree!
                    return real_subproc_run([sys.executable, "-c", _CONTAINER_VALIDATE_COMPOSITION_SCRIPT, cmd[-1]], check=True)
                return mock.Mock(returncode=0, stdout="", stderr="")

            class FakeServices:
                def __init__(self, out, prefix=None):
                    self.out = out
                    self.prefix = prefix
                    self.kit = root / "kit"
                    self.d = ["docker", "exec", "test"]
                    self.jobs = []
                    self.readiness_errors = []

                def start(self):
                    observed["metal_enable_in_start"] = os.environ.get("XSIM_METAL_ENABLE")
                    observed["quiet_env_in_start"] = os.environ.get("XSIM_QUIET_OS_LOG")

                def command(self, label, argv):
                    pass

                def wait(self, log, needle):
                    Path(log).write_text(needle + "\n")

                def close(self):
                    pass

            fake_lifecycle = SimpleNamespace(
                SERVICE_LABELS=("com.apple.lsd", "com.apple.iconservices.iconservicesagent"),
                UI_LABELS=("com.apple.backboardd",),
                ORIGINAL_SERVICE_LABELS=("com.apple.iconservices.iconservicesagent",),
                validate_composition=lambda: None,
            )

            def fake_execute():
                svc = FakeServices(tree)
                svc.start()
                fake_lifecycle.validate_composition()

            fake_display = SimpleNamespace(
                lifecycle=fake_lifecycle,
                select_lifecycle=lambda: None,
                execute_passive=fake_execute,
            )
            fake_minutetimer = SimpleNamespace(
                display=fake_display,
                select_composition=lambda: None,
                execute=fake_execute,
            )
            fake_host_services = SimpleNamespace(
                Services=FakeServices,
                guest=lambda p: "/Volumes/SystemRoot" + str(p),
            )

            worker_calls: list[dict] = []

            def fake_worker(t, stop_ev, **kw):
                worker_calls.append(dict(kw))

            orig_patch_metal = patch_boot_config_for_metal

            def wrapped_patch_metal(*a, **kw):
                call_order.append("patch_boot_config_for_metal")
                return orig_patch_metal(*a, **kw)

            argv = [
                "run_metal_boot_trace.py",
                "--tree", str(tree),
                "--build", str(build),
                "--step2-build", str(step2_build),
                "--evidence-dir", str(evidence),
                "--container", "xsim-clean-test-ctr",
                "--clean",
                "--tap-settings",
                "--stage-dasd",
                "--quiet-os-log",
                "--adaptive-general",
                "--reseed-lsd",
                "--settle-seconds", "0.1",
                "--max-seconds", "0.5",
            ]
            with (
                mock.patch.dict(os.environ, {"XSIM_METAL_ENABLE": "1"}, clear=False),
                mock.patch.object(sys, "argv", argv),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host_services)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={"exists": False, "files": []}),
                mock.patch("tools.run_metal_boot_trace._interactive_settings_worker", side_effect=fake_worker),
                mock.patch("tools.run_metal_boot_trace.patch_boot_config_for_metal", side_effect=wrapped_patch_metal),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                boot_trace_main()

            self.assertEqual(call_order, ["prepare_clean_boot", "reseed_lsd", "patch_boot_config_for_metal"])
            self.assertIn("XSIM_QUIET_OS_LOG=1", observed["prep_cmd"])
            self.assertTrue(observed["validate_payload"]["quiet_os_log"])
            self.assertEqual(observed["metal_enable_in_start"], "0")
            self.assertEqual(observed["quiet_env_in_start"], "1")
            self.assertEqual(len(worker_calls), 1)
            self.assertEqual(worker_calls[0]["general_wait"], 75.0)
            self.assertEqual(worker_calls[0]["pre_tap_wait"], 0.25)
            self.assertTrue(worker_calls[0]["adaptive_general"])
            self.assertTrue(callable(worker_calls[0]["on_before_finish"]))
            meta = json.loads((evidence / "run-meta.json").read_text())
            self.assertTrue(meta["quiet_os_log"])
            self.assertTrue(meta["adaptive_general"])
            self.assertEqual(meta["pre_tap_wait"], 0.25)
            self.assertEqual(meta["general_wait"], 75.0)
            self.assertTrue(meta["reseed_lsd"])
            self.assertEqual(
                meta["reseed_lsd_removed"],
                [str(tree / "device/data/var/db/lsd/com.apple.LaunchServices-1-v2.csstore")],
            )

    def test_replace_colon_basename_replaces_deduplicates_and_prepends(self):
        self.assertEqual(
            _replace_colon_basename(
                "/Volumes/SystemRoot/v1/XsimXPCShmemSim.dylib:/Volumes/SystemRoot/v1/XsimHIDHostSim.dylib",
                "XsimXPCShmemSim.dylib",
                "/Volumes/SystemRoot/step2/XsimXPCShmemSim.dylib",
            ),
            "/Volumes/SystemRoot/step2/XsimXPCShmemSim.dylib:/Volumes/SystemRoot/v1/XsimHIDHostSim.dylib",
        )
        self.assertEqual(
            _replace_colon_basename(
                "/a/XsimXPCShmemSim.dylib:/b/Foo.dylib:/c/XsimXPCShmemSim.dylib",
                "XsimXPCShmemSim.dylib",
                "/new/XsimXPCShmemSim.dylib",
            ),
            "/new/XsimXPCShmemSim.dylib:/b/Foo.dylib",
        )
        self.assertEqual(
            _replace_colon_basename(
                "/b/Foo.dylib:/c/Bar.dylib",
                "XsimXPCShmemSim.dylib",
                "/new/XsimXPCShmemSim.dylib",
            ),
            "/new/XsimXPCShmemSim.dylib:/b/Foo.dylib:/c/Bar.dylib",
        )
        self.assertEqual(
            _replace_colon_basename("", "XsimXPCShmemSim.dylib", "/new/XsimXPCShmemSim.dylib"),
            "/new/XsimXPCShmemSim.dylib",
        )

    def _assert_dual_config_dylib_override(self, *, override_kind: str):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tree"
            cfg = root / "configuration"
            ui_cfg = root / "ui-configuration"
            (cfg / "jobs").mkdir(parents=True)
            (ui_cfg / "jobs").mkdir(parents=True)

            apple_icon = Path(tmp) / "com.apple.iconservices.iconservicesagent.plist"
            apple_bytes = plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"})
            apple_icon.write_bytes(apple_bytes)
            icon_link = cfg / "jobs/com.apple.iconservices.iconservicesagent.plist"
            icon_link.symlink_to(os.path.relpath(apple_icon, cfg / "jobs"))

            old_shmem = "/Volumes/SystemRoot/old/v1/b1/host-kit/bridge/XsimXPCShmemSim.dylib"
            old_hid = "/Volumes/SystemRoot/old/v1/b1/host-kit/bridge/XsimHIDHostSim.dylib"
            old_host_init = "/Volumes/SystemRoot/old/v1/b1/host-kit/bridge/XsimRuntimeHostInitSim.dylib"
            initial_insert = f"{old_shmem}:{old_hid}:{old_host_init}"

            lsd_plist = cfg / "jobs/com.apple.lsd.plist"
            lsd_plist.write_bytes(
                plistlib.dumps(
                    {
                        "Label": "com.apple.lsd",
                        "EnvironmentVariables": {
                            "DYLD_INSERT_LIBRARIES": initial_insert,
                            "XSIM_RUNTIME_HOST_INIT": "0",
                        },
                    },
                    sort_keys=False,
                )
            )
            (cfg / "launchd_bootstrap.plist").write_bytes(
                plistlib.dumps(
                    {"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": initial_insert}}},
                    sort_keys=False,
                )
            )
            (cfg / "environment.json").write_text(json.dumps({"DYLD_INSERT_LIBRARIES": initial_insert}))
            (cfg / "manifest.json").write_text(
                json.dumps(
                    {
                        "generated_files": {
                            "launchd_bootstrap.plist": "stale",
                            "environment.json": "stale",
                            "jobs/com.apple.lsd.plist": "stale",
                            "jobs/com.apple.iconservices.iconservicesagent.plist": sha256(apple_icon),
                        }
                    }
                )
            )

            (ui_cfg / "launchd_bootstrap.plist").write_bytes(
                plistlib.dumps(
                    {"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": initial_insert}}},
                    sort_keys=False,
                )
            )
            (ui_cfg / "environment.json").write_text(json.dumps({"DYLD_INSERT_LIBRARIES": initial_insert}))
            for lbl in ("com.apple.backboardd", "com.apple.SpringBoard"):
                (ui_cfg / "jobs" / f"{lbl}.plist").write_bytes(
                    plistlib.dumps(
                        {
                            "Label": lbl,
                            "EnvironmentVariables": {
                                "DYLD_INSERT_LIBRARIES": initial_insert,
                                "XSIM_RUNTIME_HOST_INIT": "1",
                            },
                        },
                        sort_keys=False,
                    )
                )
            (ui_cfg / "manifest.json").write_text(
                json.dumps(
                    {
                        "generated_files": {
                            "launchd_bootstrap.plist": "stale",
                            "environment.json": "stale",
                            "jobs/com.apple.backboardd.plist": "stale",
                            "jobs/com.apple.SpringBoard.plist": "stale",
                        }
                    }
                )
            )

            step2_dir = Path(tmp) / "step2"
            step2_dir.mkdir(parents=True)
            metal_dylib = step2_dir / "XsimMetalHostSim.dylib"
            shmem_dylib = step2_dir / "XsimXPCShmemSim.dylib"
            host_init_dylib = step2_dir / "XsimRuntimeHostInitSim.dylib"
            metal_dylib.write_bytes(b"metal")
            shmem_dylib.write_bytes(b"shmem-v2")
            host_init_dylib.write_bytes(b"host-init-v2")

            kwargs = {}
            expected_old = old_shmem
            if override_kind == "xpc_shmem":
                kwargs["xpc_shmem_dylib"] = shmem_dylib
                expected_old = old_shmem
                key_name = "xpc_shmem_dylib"
                override_path = shmem_dylib
            elif override_kind == "runtime_host_init":
                kwargs["runtime_host_init_dylib"] = host_init_dylib
                expected_old = old_host_init
                key_name = "runtime_host_init_dylib"
                override_path = host_init_dylib
            else:
                raise ValueError(override_kind)

            res1 = patch_boot_config_for_metal(
                root,
                metal_dylib,
                target_prog="backboardd,iconservicesagent,SpringBoard,Preferences",
                enable_backboardd_metal=True,
                **kwargs,
            )
            res2 = patch_boot_config_for_metal(
                root,
                metal_dylib,
                target_prog="backboardd,iconservicesagent,SpringBoard,Preferences",
                enable_backboardd_metal=True,
                **kwargs,
            )
            self.assertEqual(res1, res2)

            expected_override = "/Volumes/SystemRoot" + str(override_path.resolve())
            expected_metal = "/Volumes/SystemRoot" + str(metal_dylib.resolve())
            self.assertEqual(res1[key_name], expected_override)
            self.assertEqual(res1[f"{key_name}_sha256"], sha256(override_path))
            expected_insert = (
                f"{expected_override}:{old_hid}:{old_host_init}:{expected_metal}"
                if override_kind == "xpc_shmem"
                else f"{old_shmem}:{old_hid}:{expected_override}:{expected_metal}"
            )
            self.assertEqual(res1["dyld_insert_libraries"], expected_insert)

            self.assertTrue(icon_link.is_symlink())
            self.assertEqual(apple_icon.read_bytes(), apple_bytes)

            for config_dir, job_names in (
                (cfg, ("com.apple.lsd",)),
                (ui_cfg, ("com.apple.backboardd", "com.apple.SpringBoard")),
            ):
                child = plistlib.loads((config_dir / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
                self.assertEqual(child["DYLD_INSERT_LIBRARIES"], expected_insert)
                env_json = json.loads((config_dir / "environment.json").read_text())
                self.assertIn(expected_override, env_json["DYLD_INSERT_LIBRARIES"].split(":"))
                self.assertNotIn(expected_old, env_json["DYLD_INSERT_LIBRARIES"])
                manifest = json.loads((config_dir / "manifest.json").read_text())["generated_files"]
                self.assertEqual(
                    manifest["launchd_bootstrap.plist"],
                    hashlib.sha256((config_dir / "launchd_bootstrap.plist").read_bytes()).hexdigest(),
                )
                self.assertEqual(
                    manifest["environment.json"],
                    hashlib.sha256((config_dir / "environment.json").read_bytes()).hexdigest(),
                )
                for lbl in job_names:
                    jp = config_dir / "jobs" / f"{lbl}.plist"
                    jenv = plistlib.loads(jp.read_bytes())["EnvironmentVariables"]
                    parts = jenv["DYLD_INSERT_LIBRARIES"].split(":")
                    self.assertIn(expected_override, parts)
                    self.assertNotIn(expected_old, jenv["DYLD_INSERT_LIBRARIES"])
                    self.assertEqual(manifest[f"jobs/{lbl}.plist"], hashlib.sha256(jp.read_bytes()).hexdigest())

    def test_patch_boot_config_replaces_xpc_shmem_in_both_configs_and_refreshes_manifests(self):
        self._assert_dual_config_dylib_override(override_kind="xpc_shmem")

    def test_patch_boot_config_replaces_runtime_host_init_in_both_configs_and_refreshes_manifests(self):
        self._assert_dual_config_dylib_override(override_kind="runtime_host_init")

    def test_chown_post_prepare_paths_skips_device_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            (tree / "configuration").mkdir(parents=True)
            (tree / "prefix/private/var/db/launchd.db").mkdir(parents=True)
            (tree / "device/data/var/mobile").mkdir(parents=True)
            (tree / "ui-device/data/var/mobile").mkdir(parents=True)
            # Optional ui-configuration and diag-logs omitted first.
            calls = []

            def fake_run(cmd, check=False, **kwargs):
                calls.append((cmd, check))
                return mock.Mock(returncode=0)

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_run):
                paths = chown_post_prepare_paths(tree, container="ctr")

            self.assertEqual(len(calls), 1)
            cmd, check = calls[0]
            self.assertTrue(check)
            self.assertEqual(cmd[:6], ["docker", "exec", "--user", "root", "ctr", "chown"])
            self.assertEqual(cmd[6:8], ["-Rh", "1000:1000"])
            expected_base = [
                str(tree / "configuration"),
                str(tree / "prefix/private/var/db/launchd.db"),
            ]
            self.assertEqual(paths, expected_base)
            self.assertEqual(cmd[8:], expected_base)
            self.assertNotIn(str(tree), cmd)
            self.assertNotIn(str(tree / "device"), cmd)
            self.assertNotIn(str(tree / "ui-device"), cmd)

            # Now add ui-configuration, diag-logs, and seeded IconsCache targets.
            (tree / "ui-configuration").mkdir(parents=True)
            (tree / "diag-logs").mkdir(parents=True)
            dev_icons = (
                tree
                / "device/data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
            )
            ui_icons = (
                tree
                / "ui-device/data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache/Library/Caches/com.apple.IconsCache"
            )
            dev_icons.mkdir(parents=True)
            ui_icons.mkdir(parents=True)
            calls.clear()

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_run):
                paths2 = chown_post_prepare_paths(
                    tree,
                    container="ctr",
                    seed_icons_targets=[str(dev_icons), str(ui_icons), str(tree / "device")],
                )

            self.assertEqual(len(calls), 1)
            expected_seeded = [
                str(tree / "configuration"),
                str(tree / "ui-configuration"),
                str(tree / "diag-logs"),
                str(tree / "prefix/private/var/db/launchd.db"),
                str(
                    tree
                    / "device/data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache"
                ),
                str(
                    tree
                    / "ui-device/data/Containers/Shared/SystemGroup/systemgroup.com.apple.lsd.iconscache"
                ),
            ]
            self.assertEqual(paths2, expected_seeded)
            self.assertEqual(calls[0][0][8:], expected_seeded)
            self.assertNotIn(str(tree), calls[0][0])
            self.assertNotIn(str(tree / "device"), calls[0][0])
            self.assertNotIn(str(tree / "ui-device"), calls[0][0])

            # Adding seed_lsd_targets includes data/var/db/lsd without exposing device root.
            dev_lsd = tree / "device/data/var/db/lsd"
            ui_lsd = tree / "ui-device/data/var/db/lsd"
            dev_lsd.mkdir(parents=True)
            ui_lsd.mkdir(parents=True)
            calls.clear()
            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_run):
                paths3 = chown_post_prepare_paths(
                    tree,
                    container="ctr",
                    seed_lsd_targets=[str(dev_lsd), str(ui_lsd), str(tree / "device")],
                )
            self.assertIn(str(dev_lsd), paths3)
            self.assertIn(str(ui_lsd), paths3)
            self.assertNotIn(str(tree / "device"), calls[0][0])

    def test_monitor_metal_server_interactive_settle_guard(self):
        class FastStopEvent:
            def __init__(self) -> None:
                self._ev = threading.Event()

            def wait(self, _timeout: float) -> bool:
                return self._ev.wait(0.02)

            def set(self) -> None:
                self._ev.set()

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            tree.mkdir()
            (tree / "metal-sim-server.log").write_text("metal-sim-server peer_connected peer=1 client_pid=10\n")
            (tree / "interactive-settings.json").write_text(json.dumps({"phase": "waiting_home"}))

            stop_ev = FastStopEvent()
            worker = threading.Thread(
                target=_monitor_metal_server,
                args=(tree, stop_ev, 0.05, 5.0),
                kwargs={"wait_for_interactive": True},
                daemon=True,
            )
            worker.start()
            # Give it well past settle_seconds=0.05s while waiting_home is active.
            time.sleep(0.18)
            self.assertTrue(worker.is_alive(), "Monitor must not settle early while phase=waiting_home")
            self.assertFalse((tree / "finish").exists())

            # Now transition phase to failed_home_timeout -> settle must complete.
            (tree / "interactive-settings.json").write_text(json.dumps({"phase": "failed_home_timeout"}))
            worker.join(timeout=2.0)
            self.assertFalse(worker.is_alive())
            stop_info = json.loads((tree / "metal-monitor-stop.json").read_text())
            self.assertTrue(stop_info["reason"].startswith("metal-trace-settled-"))
            self.assertTrue((tree / "finish").exists())

            # External finish marker still stops monitor even when phase=waiting_home.
            tree2 = Path(tmp) / "tree2"
            tree2.mkdir()
            (tree2 / "metal-sim-server.log").write_text("metal-sim-server peer_connected peer=1 client_pid=10\n")
            (tree2 / "interactive-settings.json").write_text(json.dumps({"phase": "waiting_home"}))
            stop_ev2 = FastStopEvent()
            worker2 = threading.Thread(
                target=_monitor_metal_server,
                args=(tree2, stop_ev2, 0.05, 5.0),
                kwargs={"wait_for_interactive": True},
                daemon=True,
            )
            worker2.start()
            time.sleep(0.08)
            self.assertTrue(worker2.is_alive())
            (tree2 / "finish").touch()
            worker2.join(timeout=2.0)
            self.assertFalse(worker2.is_alive())
            stop_info2 = json.loads((tree2 / "metal-monitor-stop.json").read_text())
            self.assertEqual(stop_info2["reason"], "external-finish-marker")

    def test_seed_lsd_store_dir_and_run_boot_trace_conflict_and_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed = root / "lsd-seed"
            seed.mkdir()
            (seed / "com.apple.LaunchServices-6039-v2.csstore").write_bytes(b"csstore-main")
            (seed / "SystemDataOnly-com.apple.LaunchServices-6039-v2.csstore").write_bytes(b"csstore-sys")
            (seed / "unrelated.txt").write_text("ignore")

            tree = root / "tree"
            for dev in ("device", "ui-device"):
                d = tree / dev / "data/var/db/lsd"
                d.mkdir(parents=True)
                (d / "com.apple.LaunchServices-old.csstore").write_bytes(b"stale")
                (d / "com.apple.LaunchServices-old.csstore-wal").write_bytes(b"stale-wal")
                (d / "keep.plist").write_bytes(b"keep")

            info = seed_lsd_store_dir(tree, seed)
            self.assertEqual(info["copied_files_total"], 4)
            self.assertEqual(
                sorted(info["files"]),
                [
                    "SystemDataOnly-com.apple.LaunchServices-6039-v2.csstore",
                    "com.apple.LaunchServices-6039-v2.csstore",
                ],
            )
            for dev in ("device", "ui-device"):
                d = tree / dev / "data/var/db/lsd"
                self.assertFalse((d / "com.apple.LaunchServices-old.csstore").exists())
                self.assertFalse((d / "com.apple.LaunchServices-old.csstore-wal").exists())
                self.assertEqual((d / "keep.plist").read_bytes(), b"keep")
                self.assertEqual((d / "com.apple.LaunchServices-6039-v2.csstore").read_bytes(), b"csstore-main")
                self.assertEqual((d / "SystemDataOnly-com.apple.LaunchServices-6039-v2.csstore").read_bytes(), b"csstore-sys")

            # Empty or missing .csstore raises ValueError
            bad_seed = root / "bad-lsd-seed"
            bad_seed.mkdir()
            (bad_seed / "com.apple.LaunchServices-6039-v2.csstore").write_bytes(b"")
            with self.assertRaises(ValueError):
                seed_lsd_store_dir(tree, bad_seed)

            # Mutual exclusion in run_boot_trace
            with self.assertRaisesRegex(ValueError, "Cannot combine --reseed-lsd and --seed-lsd-store"):
                run_boot_trace(
                    tree=tree,
                    reseed_lsd=True,
                    seed_lsd_store=seed,
                )

            # capture_lsd_store_snapshot extracts .csstore* cleanly
            evidence = root / "evidence"
            raw = b"CSSTORE-PAYLOAD"
            payload = {
                "exists": True,
                "store_dir": str(tree / "device/data/var/db/lsd"),
                "files": [
                    {
                        "name": "com.apple.LaunchServices-6039-v2.csstore",
                        "size": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "content_b64": base64.b64encode(raw).decode("ascii"),
                    }
                ],
            }
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(returncode=0, stdout=json.dumps(payload), stderr="")
                inv = capture_lsd_store_snapshot("test-container", tree, evidence)
            self.assertTrue(inv["exists"])
            self.assertEqual(inv["copied_count"], 1)
            self.assertEqual((evidence / "lsd-store/com.apple.LaunchServices-6039-v2.csstore").read_bytes(), raw)
            self.assertTrue((evidence / "lsd-store-inventory.json").is_file())


class ReuseTreeAndOptimizationsWave65Tests(unittest.TestCase):
    def test_patch_boot_config_idempotent_and_strips_diag_stderr_when_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
            icon_src.write_bytes(plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"}))

            tree = root / "tree"
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                (cfg / "jobs").mkdir(parents=True)
                if cfg_name == "configuration":
                    (cfg / "jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, cfg / "jobs")
                    )
                else:
                    (cfg / "jobs/com.apple.backboardd.plist").write_bytes(
                        plistlib.dumps({"Label": "com.apple.backboardd", "EnvironmentVariables": {"ACTIVITY_LOG_STDERR": "1"}})
                    )
                    (cfg / "jobs/com.apple.SpringBoard.plist").write_bytes(
                        plistlib.dumps({"Label": "com.apple.SpringBoard", "EnvironmentVariables": {"ACTIVITY_LOG_STDERR": "1"}})
                    )
                (cfg / "launchd_bootstrap.plist").write_bytes(
                    plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                )
                (cfg / "environment.json").write_text(json.dumps({"DYLD_INSERT_LIBRARIES": "/base.dylib"}) + "\n")
                (cfg / "manifest.json").write_text(
                    json.dumps(
                        {
                            "runtime_root": str(rt),
                            "generated_files": {
                                "launchd_bootstrap.plist": "s",
                                "environment.json": "s",
                                **(
                                    {"jobs/com.apple.iconservices.iconservicesagent.plist": sha256(icon_src)}
                                    if cfg_name == "configuration"
                                    else {"jobs/com.apple.backboardd.plist": "s", "jobs/com.apple.SpringBoard.plist": "s"}
                                ),
                            },
                        }
                    )
                )

            step2_a = root / "step2_a"
            step2_b = root / "step2_b"
            for d in (step2_a, step2_b):
                d.mkdir()
                (d / "XsimMetalHostSim.dylib").write_bytes(b"metal")
                (d / "XsimDiagStderrSim.dylib").write_bytes(b"diag")

            patch_boot_config_for_metal(
                tree,
                step2_a / "XsimMetalHostSim.dylib",
                target_prog="backboardd,Preferences",
                enable_backboardd_metal=True,
                diag_stderr_dylib=step2_a / "XsimDiagStderrSim.dylib",
                diag_stderr_progs="Preferences,PosterBoard",
            )
            res2 = patch_boot_config_for_metal(
                tree,
                step2_b / "XsimMetalHostSim.dylib",
                target_prog="backboardd,Preferences",
                enable_backboardd_metal=True,
                diag_stderr_progs="",
            )

            dyld_parts = res2["dyld_insert_libraries"].split(":")
            self.assertEqual(dyld_parts, ["/base.dylib", "/Volumes/SystemRoot" + str(step2_b / "XsimMetalHostSim.dylib")])
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                bp_child = plistlib.loads((cfg / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
                self.assertNotIn("XSIM_DIAG_STDERR_DIR", bp_child)
                self.assertNotIn("XSIM_DIAG_STDERR_PROGS", bp_child)
                self.assertNotIn("XsimDiagStderrSim.dylib", bp_child.get("DYLD_INSERT_LIBRARIES", ""))
                env_json = json.loads((cfg / "environment.json").read_text())
                self.assertNotIn("XSIM_DIAG_STDERR_DIR", env_json)
                self.assertNotIn("XsimDiagStderrSim.dylib", env_json.get("DYLD_INSERT_LIBRARIES", ""))
                manifest = json.loads((cfg / "manifest.json").read_text())
                for name, digest in manifest["generated_files"].items():
                    p = cfg / name
                    if not p.is_symlink():
                        self.assertEqual(sha256(p), digest, name)

    def test_prepare_reused_boot_tree_validation_pruning_reconciliation_and_run_boot_trace(self):
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            angels = rt / "System/Library/LaunchAngels"
            daemons.mkdir(parents=True)
            angels.mkdir(parents=True)
            for lbl in (
                "com.apple.lsd",
                "com.apple.iconservices.iconservicesagent",
                "com.apple.chronod",
                "com.apple.pluginkit.pkd",
                "com.apple.FileCoordination",
            ):
                (daemons / f"{lbl}.plist").write_bytes(plistlib.dumps({"Label": lbl}))
            for lbl in ("com.apple.PosterBoard",):
                (angels / f"{lbl}.plist").write_bytes(plistlib.dumps({"Label": lbl}))

            build = root / "build"
            (build / "provider").mkdir(parents=True)
            (build / "display").mkdir(parents=True)
            (build / "controller").mkdir(parents=True)
            (build / "provider/snapshot.json").write_text('{"files": []}\n')
            step2_build = root / "step2"
            step2_build.mkdir()
            (step2_build / "metal-sim-server").write_bytes(b"srv")
            (step2_build / "XsimXPCShmemWire.dylib").write_bytes(b"wire")
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"metal")

            tree = root / "tree"
            for sub in ("device", "ui-device", "overlay", "prefix/private/var/db/launchd.db/com.apple.launchd"):
                (tree / sub).mkdir(parents=True)
            for keep_file in (
                "installed-report.json",
                "composition.json",
                "host-account.json",
                "server-log-level",
            ):
                (tree / keep_file).write_text("{}\n")
            (tree / "receiving.json").write_text(json.dumps({"provider_sha256": "wrong-sha"}))

            with self.assertRaisesRegex(ValueError, "provider_sha256 mismatch"):
                prepare_reused_boot_tree(tree, build, container="ctr")

            with self.assertRaisesRegex(ValueError, "Cannot combine --clean and --reuse-tree"):
                run_boot_trace(tree=tree, build=build, step2_build=step2_build, clean=True, reuse_tree=True)

            # Fix provider_sha256 and populate transient files + prior Step 6 symlinks
            (tree / "receiving.json").write_text(
                json.dumps({"provider_sha256": sha256(build / "provider/snapshot.json")})
            )
            (tree / "frames").mkdir()
            (tree / "frames/000001.png").write_bytes(b"png")
            (tree / "finish").touch()
            (tree / "logs").mkdir()
            (tree / "logs/stale.log").write_text("old")
            (tree / "ui-logs").mkdir()
            (tree / "prefix/.init.pid").write_text("123")
            (tree / "prefix/.darlingserver.sock").write_text("")
            (tree / "prefix/private/var/log").mkdir(parents=True)
            (tree / "prefix/private/var/log/dserver.log").write_text("old")
            (tree / "prefix/private/var/tmp/org.xsim.device.UUID.launchd_sim").mkdir(parents=True)
            (tree / "prefix/private/var/tmp/org.xsim.device.UUID.launchd_sim/launchd.log").write_text("old")
            (tree / "prefix/private/tmp/launchd-42.xyz").mkdir(parents=True)
            (tree / "prefix/private/tmp/launchd-42.xyz/sock").write_text("")

            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                (cfg / "jobs").mkdir(parents=True)
                bp_env = {"DYLD_INSERT_LIBRARIES": "/base.dylib", "ACTIVITY_LOG_STDERR": "1"}
                (cfg / "launchd_bootstrap.plist").write_bytes(
                    plistlib.dumps({"Bootstrap": {"Self": dict(bp_env), "Child": dict(bp_env)}})
                )
                gen = {"launchd_bootstrap.plist": "s"}
                if cfg_name == "configuration":
                    lsd_plist = cfg / "jobs/com.apple.lsd.plist"
                    lsd_plist.write_bytes(
                        plistlib.dumps(
                            {
                                "Label": "com.apple.lsd",
                                "EnvironmentVariables": {
                                    "DYLD_INSERT_LIBRARIES": "/base.dylib",
                                    "ACTIVITY_LOG_STDERR": "1",
                                    "XSIM_RUNTIME_HOST_INIT": "0",
                                },
                            }
                        )
                    )
                    gen["jobs/com.apple.lsd.plist"] = sha256(lsd_plist)
                    icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                    (cfg / "jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, cfg / "jobs")
                    )
                    gen["jobs/com.apple.iconservices.iconservicesagent.plist"] = sha256(icon_src)
                    manifest_data = {
                        "runtime_root": str(rt),
                        "receiving_selection": {"labels": ["com.apple.lsd", "com.apple.iconservices.iconservicesagent"]},
                        "exception_logging": {"os_log_environment": {"ACTIVITY_LOG_STDERR": "1"}},
                        "generated_files": gen,
                        "source_files": [],
                    }
                else:
                    bb = cfg / "jobs/com.apple.backboardd.plist"
                    bb.write_bytes(
                        plistlib.dumps(
                            {
                                "Label": "com.apple.backboardd",
                                "EnvironmentVariables": {
                                    "DYLD_INSERT_LIBRARIES": "/base.dylib",
                                    "ACTIVITY_LOG_STDERR": "1",
                                    "XSIM_RUNTIME_HOST_INIT": "1",
                                },
                            }
                        )
                    )
                    gen["jobs/com.apple.backboardd.plist"] = sha256(bb)
                    manifest_data = {
                        "runtime_root": str(rt),
                        "exception_logging": {"os_log_environment": {"ACTIVITY_LOG_STDERR": "1"}},
                        "generated_files": gen,
                        "source_files": [],
                    }
                (cfg / "manifest.json").write_text(json.dumps(manifest_data))

            # Stage widgets + wallpaper first, then reuse WITHOUT them and with quiet_os_log=True
            stage_original_jobs_in_tree(
                tree,
                collect_step6_original_jobs(stage_widgets=True, stage_wallpaper=True),
            )
            self.assertTrue((tree / "configuration/jobs/com.apple.chronod.plist").is_symlink())
            self.assertTrue((tree / "configuration/jobs/com.apple.PosterBoard.plist").is_symlink())

            def fake_subproc(cmd, **kw):
                if isinstance(cmd, list) and "-c" in cmd:
                    script = cmd[cmd.index("-c") + 1]
                    args = cmd[cmd.index("-c") + 2 :]
                    if "removed_top" in script:
                        env_globals = {"__name__": "__main__"}
                        with (
                            mock.patch.object(sys, "argv", ["cleanup.py", *args]),
                            mock.patch("os.chown"),
                            mock.patch("sys.stdout", io.StringIO()) as cap,
                        ):
                            exec(script, env_globals)
                        return mock.Mock(returncode=0, stdout=cap.getvalue(), stderr="")
                    if "RuntimeJobDirs" in str(script) or "original_labels" in script:
                        exec_globals = {"__name__": "__main__"}
                        with mock.patch.object(sys, "argv", ["validate.py", *args]):
                            exec(script, exec_globals)
                        return mock.Mock(returncode=0, stdout="", stderr="")
                return mock.Mock(returncode=0, stdout="", stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc):
                info = prepare_reused_boot_tree(
                    tree,
                    build,
                    container="ctr",
                    quiet_os_log=True,
                    step6_labels=(),
                )

            self.assertFalse((tree / "frames").exists())
            self.assertFalse((tree / "finish").exists())
            self.assertTrue((tree / "logs").is_dir())
            self.assertFalse((tree / "logs/stale.log").exists())
            self.assertTrue((tree / "ui-logs").is_dir())
            self.assertFalse((tree / "prefix/.init.pid").exists())
            self.assertFalse((tree / "prefix/.darlingserver.sock").exists())
            self.assertFalse((tree / "prefix/private/var/log/dserver.log").exists())
            self.assertFalse((tree / "prefix/private/var/tmp/org.xsim.device.UUID.launchd_sim/launchd.log").exists())
            self.assertFalse((tree / "prefix/private/tmp/launchd-42.xyz").exists())
            self.assertTrue((tree / "device").is_dir())
            self.assertTrue((tree / "configuration/jobs/com.apple.iconservices.iconservicesagent.plist").is_symlink())
            self.assertFalse((tree / "configuration/jobs/com.apple.chronod.plist").exists())
            self.assertFalse((tree / "configuration/jobs/com.apple.PosterBoard.plist").exists())
            self.assertEqual(
                sorted(info["config_reconcile"]["removed_optional_jobs"]),
                [
                    "com.apple.FileCoordination",
                    "com.apple.PosterBoard",
                    "com.apple.chronod",
                    "com.apple.pluginkit.pkd",
                ],
            )
            lsd_env = plistlib.loads((tree / "configuration/jobs/com.apple.lsd.plist").read_bytes())["EnvironmentVariables"]
            self.assertNotIn("ACTIVITY_LOG_STDERR", lsd_env)
            self.assertEqual(lsd_env.get("OS_ACTIVITY_MODE"), "off")

            # Now test run_boot_trace with reuse_tree=True sets XSIM_DISPLAY_DATA_SNAPSHOTS=0 and does not call prepare_clean_boot
            observed = {}

            class FakeServices:
                def __init__(self, out, prefix=None):
                    self.out = out
                    self.prefix = prefix
                    self.kit = root / "kit"
                    self.d = ["docker", "exec", "test"]
                    self.jobs = []
                    self.readiness_errors = []

                def start(self):
                    pass

                def command(self, label, argv):
                    pass

                def wait(self, log, needle):
                    Path(log).write_text(needle + "\n")

                def close(self):
                    pass

            fake_lifecycle = SimpleNamespace(
                SERVICE_LABELS=("com.apple.lsd", "com.apple.iconservices.iconservicesagent"),
                UI_LABELS=("com.apple.backboardd",),
                ORIGINAL_SERVICE_LABELS=("com.apple.iconservices.iconservicesagent",),
                validate_composition=lambda: None,
            )

            def fake_exec():
                observed["snapshots_env"] = os.environ.get("XSIM_DISPLAY_DATA_SNAPSHOTS")
                FakeServices(tree).start()
                fake_lifecycle.validate_composition()

            fake_display = SimpleNamespace(lifecycle=fake_lifecycle, select_lifecycle=lambda: None, execute_passive=fake_exec)
            fake_minutetimer = SimpleNamespace(display=fake_display, select_composition=lambda: None, execute=fake_exec)
            fake_host = SimpleNamespace(Services=FakeServices, guest=lambda p: "/Volumes/SystemRoot" + str(p))
            evidence = root / "evidence-reuse"

            with (
                mock.patch.dict(os.environ, os.environ.copy(), clear=True),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc) as mock_run,
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={"exists": False, "files": []}),
            ):
                run_boot_trace(
                    tree=tree,
                    build=build,
                    step2_build=step2_build,
                    evidence_dir=evidence,
                    container="ctr",
                    enable_backboardd_metal=True,
                    stage_widgets=True,
                    quiet_os_log=False,
                    reuse_tree=True,
                    settle_seconds=0.1,
                    max_seconds=0.5,
                )

            self.assertEqual(observed["snapshots_env"], "0")
            self.assertFalse(any("tools.prepare_clean_boot" in str(c.args[0]) for c in mock_run.call_args_list))
            # quiet_os_log=False restored ACTIVITY_LOG_STDERR="1" and cleared OS_ACTIVITY_MODE
            lsd_env2 = plistlib.loads((tree / "configuration/jobs/com.apple.lsd.plist").read_bytes())["EnvironmentVariables"]
            self.assertEqual(lsd_env2.get("ACTIVITY_LOG_STDERR"), "1")
            self.assertNotIn("OS_ACTIVITY_MODE", lsd_env2)
            meta = json.loads((evidence / "run-meta.json").read_text())
            self.assertTrue(meta["reuse_tree"])

    def test_interactive_settings_worker_stage1_hold_ocr_dedup_and_before_finish(self):
        from PIL import Image

        def _make_frame(path: Path, colored_pixels: int) -> None:
            im = Image.new("RGB", (1170, 2532), (0, 0, 0))
            width = 180
            rows = colored_pixels // width
            rem = colored_pixels % width
            for y in range(rows):
                for x in range(width):
                    im.putpixel((900 + x, 1083 + y), (30, 140, 230))
            for x in range(rem):
                im.putpixel((900 + x, 1083 + rows), (30, 140, 230))
            im.save(path)

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            frames_dir = tree / "frames"
            frames_dir.mkdir(parents=True)
            img1 = frames_dir / "000001-1-milestone.png"
            _make_frame(img1, 12600)  # between 10000 and 30000 -> holds!
            img2 = frames_dir / "000002-1-periodic.png"
            img3 = frames_dir / "000003-2-periodic.png"
            img4 = frames_dir / "000004-1-milestone.png"
            img5 = frames_dir / "000005-2-milestone.png"
            for p in (img2, img3, img4, img5):
                Image.new("RGB", (1170, 2532), (245, 245, 245)).save(p)

            (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
            manifest_path = frames_dir / "manifest.jsonl"
            manifest_path.write_text(
                json.dumps({"sequence": 1, "file": img1.name, "saved_unix": 10.0, "payload_sha256": "home-sha-1"}) + "\n"
            )

            find_calls: list[tuple[str, str]] = []
            finish_existed_in_callback: list[bool] = []

            def fake_find(path, label, mode="icon", **_kwargs):
                find_calls.append((Path(path).name, label))
                if label == "Settings":
                    return {"point": [990, 1180]}
                if label == "General":
                    return {"point": [500, 1200]} if Path(path).name == img3.name else None
                if label == "About":
                    return {"point": [500, 300]}
                return None

            def before_finish_cb(_state):
                finish_existed_in_callback.append((tree / "finish").exists())

            stop_event = threading.Event()
            with (
                mock.patch("tools.run_metal_boot_trace.find_tap_target_point", side_effect=fake_find),
                mock.patch(
                    "tools.run_metal_boot_trace._send_qt_tap",
                    side_effect=[{"up_unix": 100.0}, {"up_unix": 200.0}],
                ),
                mock.patch("tools.run_metal_boot_trace._ocr_frame_words", return_value=["About"]),
            ):
                t0 = time.monotonic()
                worker = threading.Thread(
                    target=_interactive_settings_worker,
                    args=(tree, stop_event),
                    kwargs={
                        "home_timeout": 5.0,
                        "settings_timeout": 5.0,
                        "general_wait": 10.0,
                        "pre_tap_wait": 0.02,
                        "adaptive_general": True,
                        "home_stabilize_seconds": 0.30,
                        "on_before_finish": before_finish_cb,
                    },
                    daemon=True,
                )
                worker.start()

                time.sleep(0.12)
                state = json.loads((tree / "interactive-settings.json").read_text())
                self.assertEqual(state["phase"], "waiting_home", "12600 px frame must hold until stabilize window elapses")

                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    if json.loads((tree / "interactive-settings.json").read_text()).get("phase") == "waiting_settings":
                        break
                    time.sleep(0.02)
                self.assertGreaterEqual(time.monotonic() - t0, 0.25)

                # Two frames with identical payload_sha256="dup-sha" -> reversed checks newest, OCR called only once!
                with manifest_path.open("a") as fh:
                    fh.write(json.dumps({"sequence": 2, "file": img2.name, "saved_unix": 150.0, "payload_sha256": "dup-sha"}) + "\n")
                    fh.write(json.dumps({"sequence": 3, "file": img3.name, "saved_unix": 151.0, "payload_sha256": "dup-sha"}) + "\n")

                deadline2 = time.monotonic() + 2.0
                while time.monotonic() < deadline2:
                    if json.loads((tree / "interactive-settings.json").read_text()).get("phase") == "waiting_general":
                        break
                    time.sleep(0.02)

                # Two General frames with duplicate sha -> OCR for About runs only once!
                with manifest_path.open("a") as fh:
                    fh.write(json.dumps({"sequence": 4, "file": img4.name, "saved_unix": 210.0, "payload_sha256": "gen-dup"}) + "\n")
                    fh.write(json.dumps({"sequence": 5, "file": img5.name, "saved_unix": 211.0, "payload_sha256": "gen-dup"}) + "\n")

                worker.join(timeout=3.0)

            self.assertFalse(worker.is_alive())
            self.assertEqual(finish_existed_in_callback, [False])
            self.assertTrue((tree / "finish").exists())
            settings_ocr_calls = [c for c in find_calls if c[1] == "General"]
            about_ocr_calls = [c for c in find_calls if c[1] == "About"]
            self.assertEqual(len(settings_ocr_calls), 1)
            self.assertEqual(len(about_ocr_calls), 1)

    def test_capture_lsd_store_snapshot_direct_copy_and_path_mapping(self):
        self.assertEqual(
            _map_dir_to_container_path(ROOT / ".cache/evidence/demo/lsd-store"),
            "/workspace/.cache/evidence/demo/lsd-store",
        )
        self.assertEqual(
            _map_dir_to_container_path(Path("/mnt/DATA/xsim-linux-cache/demo/lsd-store")),
            "/mnt/DATA/xsim-linux-cache/demo/lsd-store",
        )
        self.assertEqual(_map_dir_to_container_path(Path("/tmp/some-dir")), "")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            evidence = root / "evidence"
            raw = b"DIRECT-CSSTORE-BYTES"
            expected_out = evidence / "lsd-store"

            def fake_scan(cmd, **_kw):
                expected_out.mkdir(parents=True, exist_ok=True)
                (expected_out / "com.apple.LaunchServices-6039-v2.csstore").write_bytes(raw)
                payload = {
                    "exists": True,
                    "store_dir": str(tree / "device/data/var/db/lsd"),
                    "files": [
                        {
                            "name": "com.apple.LaunchServices-6039-v2.csstore",
                            "size": len(raw),
                            "sha256": sha256(expected_out / "com.apple.LaunchServices-6039-v2.csstore"),
                            "direct_copied": True,
                        }
                    ],
                }
                return mock.Mock(returncode=0, stdout=json.dumps(payload), stderr="")

            with (
                mock.patch("tools.run_metal_boot_trace._map_dir_to_container_path", return_value=str(expected_out)),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_scan) as mock_run,
            ):
                inv = capture_lsd_store_snapshot("test-ctr", tree, evidence)

            self.assertTrue(inv["exists"])
            self.assertEqual(inv["copied_count"], 1)
            self.assertTrue(inv["files"][0]["direct_copied"])
            self.assertEqual((expected_out / "com.apple.LaunchServices-6039-v2.csstore").read_bytes(), raw)
            argv = mock_run.call_args_list[0].args[0]
            self.assertEqual(argv[-3], str(expected_out))

    def test_start_vulkan_host_quiet_flag_and_before_finish_no_sigkill(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sock = root / "mvh.sock"
            cache_dir = root / "cache"
            log_path = root / "mvh.log"
            bin_path = root / "metal-vulkan-host"
            popen_cmds: list[list[str]] = []

            def fake_popen(cmd, **_kw):
                popen_cmds.append(list(cmd))
                return mock.Mock(poll=lambda: None)

            with mock.patch("tools.run_metal_boot_trace.subprocess.Popen", side_effect=fake_popen):
                proc_plain, fh_plain = _start_vulkan_host(bin_path, sock, cache_dir, log_path)
                fh_plain.close()
                proc_quiet, fh_quiet = _start_vulkan_host(bin_path, sock, cache_dir, log_path, quiet=True)
                fh_quiet.close()

            self.assertIsNotNone(proc_plain)
            self.assertIsNotNone(proc_quiet)
            self.assertNotIn("--quiet", popen_cmds[0])
            self.assertIn("--quiet", popen_cmds[1])


class IconsOwnershipPosterCacheAndSpeedupTests(unittest.TestCase):
    def test_ensure_icons_cache_ownership_updates_accounts_and_runs_container_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            etc = tree / "prefix/private/etc"
            etc.mkdir(parents=True)
            for fname in ("passwd", "master.passwd", "group"):
                (etc / fname).write_text("root:*:0:0:root\n")

            ext_target = root / "outside-target.txt"
            ext_target.write_text("keep")
            ext_target.chmod(0o600)

            cache_dirs = []
            for dev in ("device", "ui-device"):
                cdir = tree / dev / _ICONS_CACHE_SUFFIX
                uuid_dir = cdir / "5D50DD04-7F58-3BB9-9DDD-A29B17A7252D"
                metal_dir = uuid_dir / "__METAL_CACHE__"
                metal_dir.mkdir(parents=True)
                cdir.chmod(0o700)
                uuid_dir.chmod(0o700)
                metal_dir.chmod(0o700)
                isdata = uuid_dir / "item.isdata"
                isdata.write_bytes(b"icon")
                isdata.chmod(0o600)
                (cdir / "link-out").symlink_to(ext_target)
                cache_dirs.append(cdir)

            chown_cmds: list[list[str]] = []
            setfacl_cmds: list[list[str]] = []
            script_calls: list[list[str]] = []

            def fake_host_subproc(cmd, **_kw):
                script_calls.append(list(cmd))
                if "-c" in cmd and _ICONS_CACHE_OWNERSHIP_SCRIPT in cmd:
                    args = cmd[cmd.index("-c") + 2 :]

                    def fake_inner_run(inner_cmd, **_ikw):
                        if inner_cmd[0] == "chown":
                            chown_cmds.append(list(inner_cmd))
                        elif "setfacl" in inner_cmd[0]:
                            setfacl_cmds.append(list(inner_cmd))
                        return mock.Mock(returncode=0, stdout="", stderr="")

                    env_globals = {"__name__": "__main__"}
                    with (
                        mock.patch.object(sys, "argv", ["icons_own.py", *args]),
                        mock.patch("subprocess.run", side_effect=fake_inner_run),
                        mock.patch("shutil.which", return_value="/usr/bin/setfacl"),
                        mock.patch("sys.stdout", io.StringIO()) as cap,
                    ):
                        exec(_ICONS_CACHE_OWNERSHIP_SCRIPT, env_globals)
                    return mock.Mock(returncode=0, stdout=cap.getvalue(), stderr="")
                return mock.Mock(returncode=0, stdout="", stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_host_subproc):
                info = ensure_icons_cache_ownership(tree, container="ctr")

            self.assertFalse(info["accounts_via_container"])
            self.assertEqual((etc / "passwd").read_text().count("_iconservices:*:240:"), 1)
            self.assertEqual((etc / "master.passwd").read_text().count("_iconservices:*:240:"), 1)
            self.assertEqual((etc / "group").read_text().count("_iconservices:*:240:"), 1)
            self.assertEqual(len(script_calls), 2)
            self.assertEqual(
                chown_cmds,
                [
                    ["chown", "-Rh", "240:1000", str(cache_dirs[0])],
                    ["chown", "-Rh", "240:1000", str(cache_dirs[1])],
                ],
            )
            self.assertEqual(
                setfacl_cmds,
                [
                    ["/usr/bin/setfacl", "-b", "-R", "-P", str(cache_dirs[0])],
                    ["/usr/bin/setfacl", "-b", "-R", "-P", str(cache_dirs[1])],
                ],
            )
            for cdir in cache_dirs:
                self.assertEqual(cdir.stat().st_mode & 0o777, 0o775)
                uuid_dir = cdir / "5D50DD04-7F58-3BB9-9DDD-A29B17A7252D"
                self.assertEqual(uuid_dir.stat().st_mode & 0o777, 0o775)
                self.assertEqual((uuid_dir / "__METAL_CACHE__").stat().st_mode & 0o777, 0o775)
                self.assertEqual((uuid_dir / "item.isdata").stat().st_mode & 0o777, 0o664)
                self.assertNotIn(str(tree), info["cache_dirs"])
                self.assertNotIn(str(tree / "device"), info["cache_dirs"])
                self.assertNotIn(str(tree / "ui-device"), info["cache_dirs"])
            self.assertEqual(ext_target.stat().st_mode & 0o777, 0o600)

            # PermissionError on host ensure_system_accounts falls back to container script.
            with (
                mock.patch("tools.run_metal_boot_trace.ensure_system_accounts", side_effect=PermissionError("ro")),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", return_value=mock.Mock(returncode=0, stdout=json.dumps({"updated": [str(etc / "passwd")]}), stderr="")) as mock_run,
            ):
                info_fb = ensure_icons_cache_ownership(tree, container="ctr")
            self.assertTrue(info_fb["accounts_via_container"])
            self.assertEqual(mock_run.call_args_list[0].args[0][-2], _ENSURE_ICONS_ACCOUNTS_SCRIPT)

    def test_seed_poster_store_dir_validation_host_copy_container_fallback_and_chown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = root / "missing"
            with self.assertRaises(FileNotFoundError):
                seed_poster_store_dir(root / "tree", missing)

            bad_seed = root / "bad-poster"
            bad_seed.mkdir()
            (bad_seed / "unrelated.txt").write_text("nope")
            with self.assertRaises(ValueError):
                seed_poster_store_dir(root / "tree", bad_seed)

            seed = root / "poster-seed"
            ext_uuid = seed / "Extensions/com.apple.PosterBoard/versions/1"
            ext_uuid.mkdir(parents=True)
            (seed / "PBFPosterExtensionDataStoreSQLiteDatabase.sqlite3").write_bytes(b"sqlite")
            (ext_uuid / "contents.plist").write_bytes(b"plist")
            (ext_uuid / "contents.plist").chmod(0o444)

            tree = root / "tree"
            for dev in ("device", "ui-device"):
                stale_dir = tree / dev / _POSTER_STORE_SUFFIX / "stale"
                stale_dir.mkdir(parents=True)
                (stale_dir / "old.txt").write_text("old")

            info = seed_poster_store_dir(tree, seed)
            self.assertEqual(info["copied_files_total"], 4)
            self.assertEqual(len(info["targets"]), 2)
            for dev in ("device", "ui-device"):
                dst = tree / dev / _POSTER_STORE_SUFFIX
                self.assertFalse((dst / "stale").exists())
                self.assertEqual((dst / "PBFPosterExtensionDataStoreSQLiteDatabase.sqlite3").read_bytes(), b"sqlite")
                copied_plist = dst / "Extensions/com.apple.PosterBoard/versions/1/contents.plist"
                self.assertEqual(copied_plist.read_bytes(), b"plist")
                self.assertEqual(copied_plist.stat().st_mode & 0o777, 0o644)

            # chown_post_prepare_paths includes seed_poster_targets without exposing device roots
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run:
                mock_run.return_value = mock.Mock(returncode=0)
                chowned = chown_post_prepare_paths(
                    tree,
                    container="ctr",
                    seed_poster_targets=info["targets"],
                )
            for target in info["targets"]:
                self.assertIn(target, chowned)
            self.assertNotIn(str(tree / "device"), chowned)
            self.assertNotIn(str(tree / "ui-device"), chowned)

            # Container fallback when seed_dir maps inside container vs outside (/tmp -> docker cp)
            with (
                mock.patch("tools.run_metal_boot_trace.shutil.copytree", side_effect=PermissionError("denied")),
                mock.patch("tools.run_metal_boot_trace._map_dir_to_container_path", return_value="/workspace/.cache/poster"),
                mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run,
            ):
                mock_run.return_value = mock.Mock(returncode=0, stdout=json.dumps({"copied_files": 2}), stderr="")
                fb_mapped = seed_poster_store_dir(tree, seed, container="ctr")
            self.assertEqual(fb_mapped["copied_files_total"], 4)
            self.assertEqual(mock_run.call_count, 2)
            self.assertIn("/workspace/.cache/poster", mock_run.call_args_list[0].args[0])

            with (
                mock.patch("tools.run_metal_boot_trace.shutil.copytree", side_effect=PermissionError("denied")),
                mock.patch("tools.run_metal_boot_trace._map_dir_to_container_path", return_value=""),
                mock.patch("tools.run_metal_boot_trace.subprocess.run") as mock_run,
            ):
                mock_run.return_value = mock.Mock(returncode=0, stdout=json.dumps({"copied_files": 2}), stderr="")
                fb_cp = seed_poster_store_dir(tree, seed, container="ctr")
            self.assertEqual(fb_cp["copied_files_total"], 4)
            cp_calls = [c.args[0] for c in mock_run.call_args_list if c.args[0][:2] == ["docker", "cp"]]
            self.assertEqual(len(cp_calls), 2)

    def test_patch_boot_config_and_reconcile_dyld_shared_cache_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
            icon_src.write_bytes(plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"}))

            tree = root / "tree"
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                (cfg / "jobs").mkdir(parents=True)
                if cfg_name == "configuration":
                    (cfg / "jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, cfg / "jobs")
                    )
                else:
                    (cfg / "jobs/com.apple.backboardd.plist").write_bytes(
                        plistlib.dumps({"Label": "com.apple.backboardd", "EnvironmentVariables": {"ACTIVITY_LOG_STDERR": "1"}})
                    )
                (cfg / "launchd_bootstrap.plist").write_bytes(
                    plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                )
                (cfg / "environment.json").write_text(json.dumps({"DYLD_INSERT_LIBRARIES": "/base.dylib"}) + "\n")
                (cfg / "manifest.json").write_text(
                    json.dumps(
                        {
                            "runtime_root": str(rt),
                            "generated_files": {
                                "launchd_bootstrap.plist": "s",
                                "environment.json": "s",
                                **(
                                    {"jobs/com.apple.iconservices.iconservicesagent.plist": sha256(icon_src)}
                                    if cfg_name == "configuration"
                                    else {"jobs/com.apple.backboardd.plist": "s"}
                                ),
                            },
                        }
                    )
                )

            step2 = root / "step2"
            step2.mkdir()
            metal_dylib = step2 / "XsimMetalHostSim.dylib"
            metal_dylib.write_bytes(b"metal")

            with self.assertRaises(FileNotFoundError):
                patch_boot_config_for_metal(tree, metal_dylib, dyld_shared_cache_dir=root / "missing-cache")

            bad_cache = root / "bad-cache"
            bad_cache.mkdir()
            with self.assertRaises(ValueError):
                patch_boot_config_for_metal(tree, metal_dylib, dyld_shared_cache_dir=bad_cache)

            cache_dir = root / "dyld-cache"
            cache_dir.mkdir()
            (cache_dir / "dyld_sim_shared_cache_x86_64").write_bytes(b"cache")
            expected_guest = "/Volumes/SystemRoot" + str(cache_dir.resolve())

            res_on = patch_boot_config_for_metal(
                tree,
                metal_dylib,
                target_prog="iconservicesagent",
                enable_backboardd_metal=False,
                dyld_shared_cache_dir=cache_dir,
            )
            self.assertEqual(res_on["dyld_shared_cache_dir"], expected_guest)
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                bp_child = plistlib.loads((cfg / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
                self.assertEqual(bp_child["DYLD_SHARED_CACHE_DIR"], expected_guest)
                env_json = json.loads((cfg / "environment.json").read_text())
                self.assertEqual(env_json["DYLD_SHARED_CACHE_DIR"], expected_guest)
                manifest = json.loads((cfg / "manifest.json").read_text())
                for name, digest in manifest["generated_files"].items():
                    p = cfg / name
                    if not p.is_symlink():
                        self.assertEqual(sha256(p), digest, name)

            # Passing dyld_shared_cache_dir=None strips stale DYLD_SHARED_CACHE_DIR and updates manifests.
            res_off = patch_boot_config_for_metal(
                tree,
                metal_dylib,
                target_prog="iconservicesagent",
                enable_backboardd_metal=False,
                dyld_shared_cache_dir=None,
            )
            self.assertIsNone(res_off["dyld_shared_cache_dir"])
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                bp_child = plistlib.loads((cfg / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
                self.assertNotIn("DYLD_SHARED_CACHE_DIR", bp_child)
                env_json = json.loads((cfg / "environment.json").read_text())
                self.assertNotIn("DYLD_SHARED_CACHE_DIR", env_json)
                manifest = json.loads((cfg / "manifest.json").read_text())
                for name, digest in manifest["generated_files"].items():
                    p = cfg / name
                    if not p.is_symlink():
                        self.assertEqual(sha256(p), digest, name)

    def test_run_boot_trace_wires_poster_dyld_cache_icons_ownership_and_before_finish_pkill(self):
        from types import SimpleNamespace
        from tools.run_metal_boot_trace import main as boot_trace_main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            (daemons / "com.apple.iconservices.iconservicesagent.plist").write_bytes(
                plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"})
            )
            tree = root / "tree"
            step2_build = root / "step2"
            step2_build.mkdir()
            (step2_build / "metal-sim-server").write_bytes(b"srv")
            (step2_build / "XsimXPCShmemWire.dylib").write_bytes(b"wire")
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"metal")
            build = root / "build"
            (build / "display").mkdir(parents=True)
            (build / "controller").mkdir(parents=True)
            evidence = root / "evidence"

            poster_seed = root / "poster-seed"
            (poster_seed / "Extensions/com.apple.Poster").mkdir(parents=True)
            (poster_seed / "PBFPosterExtensionDataStoreSQLiteDatabase.sqlite3").write_bytes(b"db")
            (poster_seed / "Extensions/com.apple.Poster/item.plist").write_bytes(b"p")

            icons_seed = root / "icons-seed"
            icons_seed.mkdir()
            (icons_seed / "store.index").write_bytes(b"idx")
            (icons_seed / "store-source-registry.map").write_bytes(b"reg")
            (icons_seed / "app.isdata").write_bytes(b"icon")

            dyld_cache = root / "dyld-cache"
            dyld_cache.mkdir()
            (dyld_cache / "dyld_shared_cache_x86_64").write_bytes(b"cache")

            subproc_cmds: list[list[str]] = []

            def fake_subproc(cmd, **_kw):
                subproc_cmds.append(list(cmd) if isinstance(cmd, list) else [str(cmd)])
                if isinstance(cmd, list) and "tools.prepare_clean_boot" in cmd:
                    (tree / "configuration/jobs").mkdir(parents=True)
                    (tree / "ui-configuration/jobs").mkdir(parents=True)
                    (tree / "device").mkdir(parents=True)
                    (tree / "ui-device").mkdir(parents=True)
                    etc = tree / "prefix/private/etc"
                    etc.mkdir(parents=True)
                    for n in ("passwd", "master.passwd", "group"):
                        (etc / n).write_text("root:*:0:0:root\n")
                    icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                    (tree / "configuration/jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, tree / "configuration/jobs")
                    )
                    (tree / "configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                    )
                    (tree / "ui-configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib"}}})
                    )
                    (tree / "configuration/environment.json").write_text('{"DYLD_INSERT_LIBRARIES": "/base.dylib"}\n')
                    (tree / "ui-configuration/environment.json").write_text('{"DYLD_INSERT_LIBRARIES": "/base.dylib"}\n')
                    (tree / "ui-configuration/jobs/com.apple.backboardd.plist").write_bytes(
                        plistlib.dumps({"Label": "com.apple.backboardd", "EnvironmentVariables": {}})
                    )
                    (tree / "configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"launchd_bootstrap.plist": "s", "environment.json": "s"}, "source_files": []})
                    )
                    (tree / "ui-configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"launchd_bootstrap.plist": "s", "environment.json": "s", "jobs/com.apple.backboardd.plist": "s"}})
                    )
                return mock.Mock(returncode=0, stdout="", stderr="")

            class FakeServices:
                def __init__(self, out, prefix=None):
                    self.out = out
                    self.prefix = prefix
                    self.kit = root / "kit"
                    self.d = ["docker", "exec", "test"]
                    self.jobs = []
                    self.readiness_errors = []

                def start(self):
                    pass

                def command(self, label, argv):
                    pass

                def wait(self, log, needle):
                    Path(log).write_text(needle + "\n")

                def close(self):
                    pass

            fake_lifecycle = SimpleNamespace(
                SERVICE_LABELS=("com.apple.lsd",),
                UI_LABELS=("com.apple.backboardd",),
                ORIGINAL_SERVICE_LABELS=(),
                validate_composition=lambda: None,
            )
            fake_display = SimpleNamespace(lifecycle=fake_lifecycle, select_lifecycle=lambda: None, execute_passive=lambda: None)
            fake_minutetimer = SimpleNamespace(display=fake_display, select_composition=lambda: None, execute=lambda: FakeServices(tree).start())
            fake_host = SimpleNamespace(Services=FakeServices, guest=lambda p: "/Volumes/SystemRoot" + str(p))

            def fake_worker(_tree, _stop_ev, **kw):
                kw["on_before_finish"]({"passed": True})

            argv = [
                "run_metal_boot_trace.py",
                "--tree", str(tree),
                "--build", str(build),
                "--step2-build", str(step2_build),
                "--evidence-dir", str(evidence),
                "--container", "xsim-clean-test-ctr",
                "--clean",
                "--tap-settings",
                "--seed-poster-store", str(poster_seed),
                "--seed-icons-cache", str(icons_seed),
                "--dyld-shared-cache-dir", str(dyld_cache),
                "--settle-seconds", "0.1",
                "--max-seconds", "0.5",
            ]
            with (
                mock.patch.dict(os.environ, os.environ.copy(), clear=True),
                mock.patch.object(sys, "argv", argv),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={"exists": True, "files": []}),
                mock.patch("tools.run_metal_boot_trace._interactive_settings_worker", side_effect=fake_worker),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                boot_trace_main()

            meta = json.loads((evidence / "run-meta.json").read_text())
            self.assertEqual(meta["seed_poster_store"]["copied_files_total"], 4)
            self.assertEqual(meta["dyld_shared_cache_dir"], str(dyld_cache.resolve()))
            self.assertEqual(meta["patch"]["dyld_shared_cache_dir"], "/Volumes/SystemRoot" + str(dyld_cache.resolve()))
            self.assertEqual(len(meta["icons_cache_ownership"]["cache_dirs"]), 2)
            self.assertIn("_iconservices:*:240:", (tree / "prefix/private/etc/passwd").read_text())
            self.assertNotIn(
                ["docker", "exec", "--user", "root", "xsim-clean-test-ctr", "pkill", "-9", "-f", "/System/Library/CoreServices/iconservicesagent"],
                subproc_cmds,
            )
            icons_own_cmds = [c for c in subproc_cmds if _ICONS_CACHE_OWNERSHIP_SCRIPT in c]
            self.assertEqual(len(icons_own_cmds), 2)

            # prepare_reused_boot_tree(dyld_shared_cache_dir=None) strips stale DYLD_SHARED_CACHE_DIR,
            # adds _iconservices, and returns icons_cache_ownership.
            (build / "provider").mkdir(parents=True, exist_ok=True)
            (build / "provider/snapshot.json").write_text('{"files": {}}\n')
            (tree / "receiving.json").write_text(
                json.dumps({"provider_sha256": sha256(build / "provider/snapshot.json")})
            )
            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc):
                reuse_info = prepare_reused_boot_tree(tree, build, container="xsim-clean-test-ctr", dyld_shared_cache_dir=None)
            self.assertIn("icons_cache_ownership", reuse_info)
            self.assertEqual(len(reuse_info["icons_cache_ownership"]["cache_dirs"]), 2)
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                self.assertNotIn(
                    "DYLD_SHARED_CACHE_DIR",
                    plistlib.loads((cfg / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"],
                )
                self.assertNotIn("DYLD_SHARED_CACHE_DIR", json.loads((cfg / "environment.json").read_text()))

            self.assertEqual(meta["poster_store"]["exists"], False)

            def fake_subproc_missing_docker(cmd, **_kw):
                if isinstance(cmd, list) and "pkill" in cmd:
                    raise FileNotFoundError("docker")
                return fake_subproc(cmd, **_kw)

            with (
                mock.patch.dict(os.environ, os.environ.copy(), clear=True),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc_missing_docker),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={"exists": True, "files": []}),
                mock.patch("tools.run_metal_boot_trace._interactive_settings_worker", side_effect=fake_worker),
            ):
                run_boot_trace(
                    tree=tree,
                    build=build,
                    step2_build=step2_build,
                    evidence_dir=root / "evidence-fnf",
                    container="xsim-clean-test-ctr",
                    reuse_tree=True,
                    tap_settings=True,
                    settle_seconds=0.1,
                    max_seconds=0.5,
                )

    def test_wave6_8_os_activity_debug_fast_env_cache_once_and_mapkit(self):
        from types import SimpleNamespace
        from tools.run_metal_boot_trace import (
            WIDGET_TARGET_PROGS,
            main as boot_trace_main,
            summarize_metal_server_log,
        )

        self.assertIn("com.apple.MapKit.SnapshotService", WIDGET_TARGET_PROGS)
        parsed = summarize_metal_server_log(
            "metal-sim-server submit seq=1 commandBufferRef=2 commandQueue=3 "
            "segments=4 synced_bufs=1 vulkan_rc=0 status=4 error=0 sent_100_101=1 skipped_bufs=7\n"
        )
        self.assertEqual(parsed["vulkan_submit_results"][0]["skipped_bufs"], 7)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            (daemons / "com.apple.iconservices.iconservicesagent.plist").write_bytes(
                plistlib.dumps({"Label": "com.apple.iconservices.iconservicesagent"})
            )
            tree = root / "tree"
            step2_build = root / "step2"
            step2_build.mkdir()
            (step2_build / "metal-sim-server").write_bytes(b"srv")
            (step2_build / "XsimXPCShmemWire.dylib").write_bytes(b"wire")
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"metal")
            build = root / "build"
            (build / "provider").mkdir(parents=True)
            (build / "provider/snapshot.json").write_text('{"files": {}}\n')
            (build / "display").mkdir(parents=True)
            (build / "controller").mkdir(parents=True)

            def fake_subproc(cmd, **_kw):
                if isinstance(cmd, list) and "tools.prepare_clean_boot" in cmd:
                    (tree / "configuration/jobs").mkdir(parents=True)
                    (tree / "ui-configuration/jobs").mkdir(parents=True)
                    (tree / "device").mkdir(parents=True)
                    (tree / "ui-device").mkdir(parents=True)
                    (tree / "receiving.json").write_text(
                        json.dumps({"provider_sha256": sha256(build / "provider/snapshot.json")})
                    )
                    etc = tree / "prefix/private/etc"
                    etc.mkdir(parents=True)
                    for n in ("passwd", "master.passwd", "group"):
                        (etc / n).write_text("root:*:0:0:root\n")
                    icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                    (tree / "configuration/jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, tree / "configuration/jobs")
                    )
                    (tree / "configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {"ACTIVITY_LOG_STDERR": "1"}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib", "ACTIVITY_LOG_STDERR": "1"}}})
                    )
                    (tree / "ui-configuration/launchd_bootstrap.plist").write_bytes(
                        plistlib.dumps({"Bootstrap": {"Self": {"ACTIVITY_LOG_STDERR": "1"}, "Child": {"DYLD_INSERT_LIBRARIES": "/base.dylib", "ACTIVITY_LOG_STDERR": "1"}}})
                    )
                    (tree / "configuration/environment.json").write_text('{"DYLD_INSERT_LIBRARIES": "/base.dylib"}\n')
                    (tree / "ui-configuration/environment.json").write_text('{"DYLD_INSERT_LIBRARIES": "/base.dylib"}\n')
                    (tree / "ui-configuration/jobs/com.apple.backboardd.plist").write_bytes(
                        plistlib.dumps({"Label": "com.apple.backboardd", "EnvironmentVariables": {"ACTIVITY_LOG_STDERR": "1"}})
                    )
                    (tree / "configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"launchd_bootstrap.plist": "s", "environment.json": "s"}, "source_files": [], "exception_logging": {"os_log_environment": {"ACTIVITY_LOG_STDERR": "1"}}})
                    )
                    (tree / "ui-configuration/manifest.json").write_text(
                        json.dumps({"runtime_root": str(rt), "generated_files": {"launchd_bootstrap.plist": "s", "environment.json": "s", "jobs/com.apple.backboardd.plist": "s"}, "exception_logging": {"os_log_environment": {"ACTIVITY_LOG_STDERR": "1"}}})
                    )
                return mock.Mock(returncode=0, stdout="", stderr="")

            events: list[str] = []
            seen_envs: dict[str, str | None] = {}

            class FakeServices:
                def __init__(self, out, prefix=None):
                    self.out = out
                    self.prefix = prefix
                    self.kit = root / "kit"
                    self.d = ["docker", "exec", "test"]
                    self.jobs = []
                    self.readiness_errors = []

                def start(self):
                    seen_envs["XSIM_IOSURFACE_QUIET"] = os.environ.get("XSIM_IOSURFACE_QUIET")
                    seen_envs["XSIM_SKIP_WINDOW_CAPTURE"] = os.environ.get("XSIM_SKIP_WINDOW_CAPTURE")

                def command(self, label, argv):
                    pass

                def wait(self, log, needle):
                    Path(log).write_text(needle + "\n")

                def close(self):
                    events.append("close")

            fake_lifecycle = SimpleNamespace(
                SERVICE_LABELS=("com.apple.lsd",),
                UI_LABELS=("com.apple.backboardd",),
                ORIGINAL_SERVICE_LABELS=(),
                validate_composition=lambda: None,
            )
            fake_display = SimpleNamespace(lifecycle=fake_lifecycle, select_lifecycle=lambda: None, execute_passive=lambda: None)

            def fake_execute():
                FakeServices(tree).start()
                FakeServices(tree).close()

            fake_minutetimer = SimpleNamespace(display=fake_display, select_composition=lambda: None, execute=fake_execute)
            fake_host = SimpleNamespace(Services=FakeServices, guest=lambda p: "/Volumes/SystemRoot" + str(p))

            def fake_capture(*_a, **_kw):
                events.append("capture")
                return {"exists": True, "files": []}

            argv_dbg = [
                "run_metal_boot_trace.py",
                "--tree", str(tree),
                "--build", str(build),
                "--step2-build", str(step2_build),
                "--evidence-dir", str(root / "ev-dbg"),
                "--container", "xsim-clean-test-ctr",
                "--clean",
                "--os-activity-debug",
                "--settle-seconds", "0.1",
                "--max-seconds", "0.5",
            ]
            with (
                mock.patch.dict(os.environ, os.environ.copy(), clear=True),
                mock.patch.object(sys, "argv", argv_dbg),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", side_effect=fake_capture),
                mock.patch("tools.run_metal_boot_trace.capture_lsd_store_snapshot", return_value={"files": []}),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                boot_trace_main()

            self.assertEqual(events, ["close", "capture"])
            self.assertIsNone(seen_envs["XSIM_IOSURFACE_QUIET"])
            self.assertIsNone(seen_envs["XSIM_SKIP_WINDOW_CAPTURE"])
            for cfg_name in ("configuration", "ui-configuration"):
                bp = plistlib.loads((tree / cfg_name / "launchd_bootstrap.plist").read_bytes())
                self.assertEqual(bp["Bootstrap"]["Self"]["OS_ACTIVITY_MODE"], "debug")
                self.assertEqual(bp["Bootstrap"]["Child"]["OS_ACTIVITY_MODE"], "debug")
                self.assertNotIn("OS_ACTIVITY_DT_MODE", bp["Bootstrap"]["Child"])
                self.assertEqual(json.loads((tree / cfg_name / "environment.json").read_text())["OS_ACTIVITY_MODE"], "debug")

            # Reusing with --metal-fast --quiet-os-log sets OS_ACTIVITY_MODE=off and sets fast env vars.
            events.clear()
            argv_fast = [
                "run_metal_boot_trace.py",
                "--tree", str(tree),
                "--build", str(build),
                "--step2-build", str(step2_build),
                "--evidence-dir", str(root / "ev-fast"),
                "--container", "xsim-clean-test-ctr",
                "--reuse-tree",
                "--metal-fast",
                "--quiet-os-log",
                "--settle-seconds", "0.1",
                "--max-seconds", "0.5",
            ]
            with (
                mock.patch.dict(os.environ, os.environ.copy(), clear=True),
                mock.patch.object(sys, "argv", argv_fast),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_host)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", side_effect=fake_capture),
                mock.patch("tools.run_metal_boot_trace.capture_lsd_store_snapshot", return_value={"files": []}),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                boot_trace_main()

            self.assertEqual(events, ["close", "capture"])
            self.assertEqual(seen_envs["XSIM_IOSURFACE_QUIET"], "1")
            self.assertEqual(seen_envs["XSIM_SKIP_WINDOW_CAPTURE"], "1")
            for cfg_name in ("configuration", "ui-configuration"):
                bp = plistlib.loads((tree / cfg_name / "launchd_bootstrap.plist").read_bytes())
                self.assertEqual(bp["Bootstrap"]["Self"].get("OS_ACTIVITY_MODE"), "off")
                self.assertEqual(bp["Bootstrap"]["Child"].get("OS_ACTIVITY_MODE"), "off")
                self.assertEqual(json.loads((tree / cfg_name / "environment.json").read_text()).get("OS_ACTIVITY_MODE"), "off")


    def test_wave6_9_poster_capture_fade_in_visuals_and_unload_watch(self):
        from PIL import Image
        from tools import measure_display_mapdb as mapdb
        from tools.run_metal_boot_trace import (
            _POSTER_STORE_SUFFIX,
            capture_poster_store_snapshot,
            check_home_visuals_ready,
            is_home_frame_faded_in,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            frames = tree / "frames"
            frames.mkdir(parents=True)

            # 1. is_home_frame_faded_in rejects dimmed RGB=(150,150,150) fade-in frames.
            dim_path = frames / "dim.png"
            Image.new("RGB", (117, 253), (150, 150, 150)).save(dim_path)
            self.assertFalse(is_home_frame_faded_in(dim_path))

            bright_black = frames / "bright_black.png"
            im_bb = Image.new("RGB", (117, 253), (0, 0, 0))
            for y in range(26, 60):
                for x in range(68, 102):
                    im_bb.putpixel((x, y), (255, 255, 255))
            im_bb.save(bright_black)
            self.assertTrue(is_home_frame_faded_in(bright_black))
            vis_bb = check_home_visuals_ready(bright_black)
            self.assertFalse(vis_bb["wallpaper_ready"])
            self.assertFalse(vis_bb["calendar_ready"])
            self.assertFalse(vis_bb["ready"])

            # Rendered wallpaper + Calendar text passes check_home_visuals_ready.
            ready_path = frames / "ready.png"
            im_ok = Image.new("RGB", (117, 253), (146, 222, 212))
            for y in range(26, 60):
                for x in range(68, 102):
                    im_ok.putpixel((x, y), (255, 255, 255) if y % 2 == 0 else (20, 20, 20 + (x % 30)))
            im_ok.save(ready_path)
            self.assertTrue(is_home_frame_faded_in(ready_path))
            vis_ok = check_home_visuals_ready(ready_path)
            self.assertTrue(vis_ok["wallpaper_ready"])
            self.assertTrue(vis_ok["calendar_ready"])
            self.assertTrue(vis_ok["ready"])

            # 2. _interactive_settings_worker skips dimmed frame, waits up to wait_home_visuals,
            #    and proceeds immediately once visuals become ready.
            dim_home = frames / "000001-1-periodic.png"
            im_dim_c = Image.new("RGB", (1170, 2532), (150, 150, 150))
            for y in range(1083, 1275):
                for x in range(900, 1080):
                    im_dim_c.putpixel((x, y), (40, 120, 150))
            im_dim_c.save(dim_home)

            cal_home = frames / "000002-2-periodic.png"
            im_cal = Image.new("RGB", (1170, 2532), (146, 222, 212))
            for y in range(1083, 1275):
                for x in range(900, 1080):
                    im_cal.putpixel((x, y), (30, 140, 230))
            for y in range(260, 600):
                for x in range(680, 1020):
                    im_cal.putpixel((x, y), (255, 255, 255) if y % 4 else (20, 20, 20 + (x % 40)))
            im_cal.save(cal_home)

            (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
            manifest = frames / "manifest.jsonl"
            manifest.write_text(json.dumps({"sequence": 1, "file": dim_home.name}) + "\n")
            stop_ev = threading.Event()
            with mock.patch("tools.run_metal_boot_trace.find_tap_target_point", return_value={"point": [100, 100]}):
                wt = threading.Thread(
                    target=_interactive_settings_worker,
                    args=(tree, stop_ev),
                    kwargs={"home_timeout": 4.0, "wait_home_visuals": 2.0},
                    daemon=True,
                )
                wt.start()
                time.sleep(0.2)
                manifest.write_text(
                    json.dumps({"sequence": 1, "file": dim_home.name}) + "\n"
                    + json.dumps({"sequence": 2, "file": cal_home.name}) + "\n"
                )
                state_path = tree / "interactive-settings.json"
                deadline = time.monotonic() + 2.5
                st_data = {}
                while time.monotonic() < deadline:
                    if state_path.is_file():
                        st_data = json.loads(state_path.read_text())
                        if st_data.get("phase") == "tapping_settings":
                            break
                    time.sleep(0.03)
                stop_ev.set()
                wt.join(timeout=3.0)
            self.assertEqual(st_data.get("phase"), "tapping_settings")
            self.assertEqual(st_data.get("home_frame"), str(cal_home))
            self.assertTrue((st_data.get("home_visuals_ready") or {}).get("ready"))

            # 3. capture_poster_store_snapshot decodes inline payload safely and skips traversal.
            ev = root / "evidence"
            fake_payload = {
                "exists": True,
                "store_dir": str(tree / "device" / _POSTER_STORE_SUFFIX),
                "files": [
                    {
                        "rel_path": "PBFPosterExtensionDataStoreSQLiteDatabase.sqlite3",
                        "size": 6,
                        "sha256": hashlib.sha256(b"sqlite").hexdigest(),
                        "content_b64": base64.b64encode(b"sqlite").decode("ascii"),
                    },
                    {
                        "rel_path": "../escape.txt",
                        "size": 4,
                        "sha256": hashlib.sha256(b"bad!").hexdigest(),
                        "content_b64": base64.b64encode(b"bad!").decode("ascii"),
                    },
                ],
            }
            fake_proc = subprocess.CompletedProcess([], 0, stdout=json.dumps(fake_payload), stderr="")
            with mock.patch("tools.run_metal_boot_trace.subprocess.run", return_value=fake_proc):
                p_inv = capture_poster_store_snapshot("xsim-test", tree, ev)
            self.assertTrue(p_inv["exists"])
            self.assertEqual(p_inv["copied_count"], 1)
            self.assertTrue((ev / "poster-store/PBFPosterExtensionDataStoreSQLiteDatabase.sqlite3").is_file())
            self.assertFalse((ev / "escape.txt").exists())

            # 4. measure_display_mapdb._unload_parent_with_server_watch stops early when server exits.
            map_root = root / "mapdb-root"
            map_root.mkdir()
            with (
                mock.patch.object(mapdb, "ROOT", map_root),
                mock.patch("sys.argv", ["measure_display_mapdb.py", "execute"]),
            ):
                alive = mapdb._unload_parent_with_server_watch(
                    [sys.executable, "-c", "import time; time.sleep(30)"],
                    "parent",
                    timeout=10.0,
                    poll_interval=0.05,
                    server_alive_fn=lambda: False,
                )
            self.assertFalse(alive)
            up_meta = json.loads((map_root / "unload-parent.json").read_text())
            self.assertEqual(up_meta["error"], "server_exited_during_unload")
            self.assertLess(up_meta["elapsed_seconds"], 3.0)

    def test_patch_boot_config_replaces_iosurface_and_runtime_host_init_with_dyld_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rt = root / "rt"
            daemons = rt / "System/Library/LaunchDaemons"
            daemons.mkdir(parents=True)
            for lbl in ("com.apple.iconservices.iconservicesagent", "com.apple.backboardd", "com.apple.SpringBoard"):
                (daemons / f"{lbl}.plist").write_bytes(plistlib.dumps({"Label": lbl}))

            old_inserts = (
                "/Volumes/SystemRoot/old/XsimXPCShmemSim.dylib:"
                "/Volumes/SystemRoot/old/XsimIOSurfaceHostSim.dylib:"
                "/Volumes/SystemRoot/old/XsimHIDHostSim.dylib:"
                "/Volumes/SystemRoot/old/XsimRuntimeHostInitSim.dylib:"
                "/Volumes/SystemRoot/old/XsimCASoftwareSim.dylib"
            )
            tree = root / "tree"
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                (cfg / "jobs").mkdir(parents=True)
                if cfg_name == "configuration":
                    icon_src = daemons / "com.apple.iconservices.iconservicesagent.plist"
                    (cfg / "jobs/com.apple.iconservices.iconservicesagent.plist").symlink_to(
                        os.path.relpath(icon_src, cfg / "jobs")
                    )
                else:
                    for lbl in ("com.apple.backboardd", "com.apple.SpringBoard"):
                        (cfg / "jobs" / f"{lbl}.plist").write_bytes(
                            plistlib.dumps(
                                {
                                    "Label": lbl,
                                    "EnvironmentVariables": {"DYLD_INSERT_LIBRARIES": old_inserts},
                                },
                                sort_keys=False,
                            )
                        )
                (cfg / "launchd_bootstrap.plist").write_bytes(
                    plistlib.dumps({"Bootstrap": {"Self": {}, "Child": {"DYLD_INSERT_LIBRARIES": old_inserts}}})
                )
                (cfg / "environment.json").write_text(json.dumps({"DYLD_INSERT_LIBRARIES": old_inserts}) + "\n")
                gen_files = {
                    "launchd_bootstrap.plist": "s",
                    "environment.json": "s",
                }
                if cfg_name == "configuration":
                    gen_files["jobs/com.apple.iconservices.iconservicesagent.plist"] = sha256(
                        daemons / "com.apple.iconservices.iconservicesagent.plist"
                    )
                else:
                    for lbl in ("com.apple.backboardd", "com.apple.SpringBoard"):
                        gen_files[f"jobs/{lbl}.plist"] = sha256(cfg / "jobs" / f"{lbl}.plist")
                (cfg / "manifest.json").write_text(json.dumps({"runtime_root": str(rt), "generated_files": gen_files}))

            step2 = root / "step2"
            step2.mkdir()
            metal = step2 / "XsimMetalHostSim.dylib"
            host_init = step2 / "XsimRuntimeHostInitSim.dylib"
            ios_host = step2 / "XsimIOSurfaceHostSim.dylib"
            for p, content in ((metal, b"m"), (host_init, b"r"), (ios_host, b"i")):
                p.write_bytes(content)

            cache_dir = root / "sc"
            cache_dir.mkdir()
            (cache_dir / "dyld_sim_shared_cache_x86_64").write_bytes(b"sc")
            expected_cache = "/Volumes/SystemRoot" + str(cache_dir.resolve())

            res = patch_boot_config_for_metal(
                tree,
                metal,
                target_prog="backboardd,SpringBoard",
                enable_backboardd_metal=True,
                runtime_host_init_dylib=host_init,
                iosurface_host_dylib=ios_host,
                dyld_shared_cache_dir=cache_dir,
            )
            self.assertEqual(res["dyld_shared_cache_dir"], expected_cache)
            self.assertEqual(res["runtime_host_init_dylib"], "/Volumes/SystemRoot" + str(host_init.resolve()))
            self.assertEqual(res["iosurface_host_dylib"], "/Volumes/SystemRoot" + str(ios_host.resolve()))

            expected_rhi = "/Volumes/SystemRoot" + str(host_init.resolve())
            expected_ios = "/Volumes/SystemRoot" + str(ios_host.resolve())
            expected_met = "/Volumes/SystemRoot" + str(metal.resolve())
            for cfg_name in ("configuration", "ui-configuration"):
                cfg = tree / cfg_name
                bp_child = plistlib.loads((cfg / "launchd_bootstrap.plist").read_bytes())["Bootstrap"]["Child"]
                self.assertEqual(bp_child["DYLD_SHARED_CACHE_DIR"], expected_cache)
                parts = bp_child["DYLD_INSERT_LIBRARIES"].split(":")
                self.assertIn(expected_rhi, parts)
                self.assertIn(expected_ios, parts)
                self.assertIn(expected_met, parts)
                self.assertNotIn("/Volumes/SystemRoot/old/XsimRuntimeHostInitSim.dylib", parts)
                self.assertNotIn("/Volumes/SystemRoot/old/XsimIOSurfaceHostSim.dylib", parts)

            for lbl in ("com.apple.backboardd", "com.apple.SpringBoard"):
                job_env = plistlib.loads((tree / "ui-configuration/jobs" / f"{lbl}.plist").read_bytes())["EnvironmentVariables"]
                job_parts = job_env["DYLD_INSERT_LIBRARIES"].split(":")
                self.assertIn(expected_rhi, job_parts)
                self.assertIn(expected_ios, job_parts)
                self.assertIn(expected_met, job_parts)
                self.assertNotIn("/Volumes/SystemRoot/old/XsimRuntimeHostInitSim.dylib", job_parts)
                self.assertNotIn("/Volumes/SystemRoot/old/XsimIOSurfaceHostSim.dylib", job_parts)

    def test_reconcile_reused_tree_providers_validates_and_copies_missing_or_drifted(self):
        from tools.run_metal_boot_trace import reconcile_reused_tree_providers

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            build = root / "build"
            (build / "provider").mkdir(parents=True)
            srv = build / "provider/darlingserver"
            dlib = build / "provider/libxsim_kernel_sim.dylib"
            srv.write_bytes(b"new-dserver")
            dlib.write_bytes(b"new-sim-kernel")
            (build / "provider/snapshot.json").write_text(
                json.dumps(
                    {
                        "files": {
                            "darlingserver": sha256(srv),
                            "libxsim_kernel_sim.dylib": sha256(dlib),
                        }
                    }
                )
            )

            tree.mkdir()
            # 1. Missing installed-report.json skips cleanly without calling docker.
            with mock.patch("tools.run_metal_boot_trace.subprocess.run") as run_mock:
                res_missing = reconcile_reused_tree_providers(tree, build, container="ctr")
            self.assertTrue(res_missing["skipped"])
            run_mock.assert_not_called()

            # 2. Mismatched SHA vs snapshot.json raises ValueError before touching container.
            (tree / "installed-report.json").write_text(
                json.dumps(
                    {
                        "files": {
                            "darlingserver": {
                                "snapshot": str(srv),
                                "installed_path": str(root / "ctr_usr/bin/darlingserver"),
                                "sha256": "0" * 64,
                            }
                        }
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "Provider SHA mismatch"):
                reconcile_reused_tree_providers(tree, build, container="ctr")

            # 3. Valid report triggers single batched docker exec replicating accepted -> candidate drift.
            ctr_srv = root / "ctr_usr/bin/darlingserver"
            ctr_srv.parent.mkdir(parents=True)
            ctr_srv.write_bytes(b"accepted-dserver")
            ctr_dlib = root / "overlay/usr/lib/system/libxsim_kernel.dylib"
            ctr_dlib.parent.mkdir(parents=True)
            ctr_dlib.write_bytes(b"new-sim-kernel")  # already matches

            (tree / "installed-report.json").write_text(
                json.dumps(
                    {
                        "files": {
                            "darlingserver": {
                                "snapshot": str(srv),
                                "installed_path": str(ctr_srv),
                                "sha256": sha256(srv),
                            },
                            "libxsim_kernel_sim.dylib": {
                                "snapshot": str(dlib),
                                "installed_path": str(ctr_dlib),
                                "sha256": sha256(dlib),
                            },
                        }
                    }
                )
            )

            seen_cmds = []

            def fake_subproc(cmd, **kw):
                seen_cmds.append(cmd)
                script = cmd[cmd.index("-c") + 1]
                args = cmd[cmd.index("-c") + 2 :]
                with (
                    mock.patch.object(sys, "argv", ["reconcile.py", *args]),
                    mock.patch("sys.stdout", io.StringIO()) as cap,
                ):
                    exec(script, {"__name__": "__main__"})
                return mock.Mock(returncode=0, stdout=cap.getvalue(), stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_subproc):
                res = reconcile_reused_tree_providers(tree, build, container="ctr")

            self.assertFalse(res["skipped"])
            self.assertEqual(res["checked"], 2)
            self.assertEqual(res["updated"], ["darlingserver"])
            self.assertEqual(len(seen_cmds), 1)
            self.assertEqual(seen_cmds[0][:5], ["docker", "exec", "--user", "root", "ctr"])
            self.assertEqual(ctr_srv.read_bytes(), b"new-dserver")
            self.assertEqual(ctr_srv.stat().st_mode & 0o777, 0o555)
            self.assertEqual(ctr_dlib.read_bytes(), b"new-sim-kernel")

    def test_reconcile_bootstrap_self_shared_cache_and_trim_self_inserts(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "configuration"
            cfg.mkdir(parents=True)
            bp_path = cfg / "launchd_bootstrap.plist"
            bp_path.write_bytes(
                plistlib.dumps(
                    {
                        "Bootstrap": {
                            "Self": {
                                "XPC_SIMULATOR_LAUNCHD_NAME": "org.test",
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/old/XsimXPCShmemSim.dylib:/Volumes/SystemRoot/old/Keep.dylib",
                            },
                            "Child": {
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/old/XsimXPCShmemSim.dylib",
                            },
                        }
                    },
                    sort_keys=False,
                )
            )
            (cfg / "environment.json").write_text(
                json.dumps({"DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/old/XsimXPCShmemSim.dylib"})
            )
            (cfg / "manifest.json").write_text(
                json.dumps(
                    {
                        "generated_files": {
                            "launchd_bootstrap.plist": sha256(bp_path),
                            "environment.json": sha256(cfg / "environment.json"),
                        }
                    }
                )
            )

            # _replace_dylib_in_config_dir updates Bootstrap.Self too when not trimmed.
            _replace_dylib_in_config_dir(
                cfg,
                "XsimXPCShmemSim.dylib",
                "/Volumes/SystemRoot/new/XsimXPCShmemSim.dylib",
            )
            bp1 = plistlib.loads(bp_path.read_bytes())["Bootstrap"]
            self.assertEqual(
                bp1["Self"]["DYLD_INSERT_LIBRARIES"],
                "/Volumes/SystemRoot/new/XsimXPCShmemSim.dylib:/Volumes/SystemRoot/old/Keep.dylib",
            )
            self.assertEqual(
                bp1["Child"]["DYLD_INSERT_LIBRARIES"],
                "/Volumes/SystemRoot/new/XsimXPCShmemSim.dylib",
            )

            # Inject DYLD_SHARED_CACHE_DIR + trim_self_inserts removes Self DYLD_INSERT_LIBRARIES only.
            guest_cache = "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp"
            _reconcile_dyld_shared_cache_in_config_dir(
                cfg,
                guest_cache,
                trim_self_inserts=True,
            )
            bp2 = plistlib.loads(bp_path.read_bytes())["Bootstrap"]
            self.assertEqual(bp2["Self"]["DYLD_SHARED_CACHE_DIR"], guest_cache)
            self.assertEqual(bp2["Child"]["DYLD_SHARED_CACHE_DIR"], guest_cache)
            self.assertNotIn("DYLD_INSERT_LIBRARIES", bp2["Self"])
            self.assertEqual(
                bp2["Child"]["DYLD_INSERT_LIBRARIES"],
                "/Volumes/SystemRoot/new/XsimXPCShmemSim.dylib",
            )
            self.assertEqual(
                json.loads((cfg / "environment.json").read_text())["DYLD_SHARED_CACHE_DIR"],
                guest_cache,
            )

            # Passing None strips DYLD_SHARED_CACHE_DIR from both Self and Child.
            _reconcile_dyld_shared_cache_in_config_dir(cfg, None)
            bp3 = plistlib.loads(bp_path.read_bytes())["Bootstrap"]
            self.assertNotIn("DYLD_SHARED_CACHE_DIR", bp3["Self"])
            self.assertNotIn("DYLD_SHARED_CACHE_DIR", bp3["Child"])

    def test_cropped_and_prefer_white_mask_ocr_mapping_and_fallback(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame = root / "crop_test.png"
            img = Image.new("RGB", (1170, 2000), (20, 60, 120))
            for y in range(1080, 1270):
                for x in range(900, 1080):
                    img.putpixel((x, y), (40, 140, 230))
            img.save(frame)

            # 1. prefer_white_mask=True on icon runs --psm 11 first in a single tesseract call.
            tsv_icon = (
                "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                "5\t1\t1\t1\t1\t1\t460\t649\t70\t16\t95.0\tSettings\n"
            )
            psms: list[str] = []

            def fake_icon(cmd, **_kw):
                psms.append(cmd[cmd.index("--psm") + 1])
                return mock.Mock(returncode=0, stdout=tsv_icon, stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_icon):
                hit = find_tap_target_point(frame, "Settings", mode="icon", prefer_white_mask=True)
            self.assertIsNotNone(hit)
            self.assertEqual(psms, ["11"])

            # 2. Cropped text OCR adjusts top back by crop_y0 and falls back to full-frame when crop misses.
            # Crop (0.25, 0.90) on 1170x2000 -> crop_y0=500, crop_h=1300 -> resized to 585x650 (2x).
            tsv_cropped = (
                "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                "5\t1\t1\t1\t1\t1\t100\t150\t80\t20\t96.0\tGeneral\n"
            )
            observed_crop_sizes: list[tuple[int, int]] = []

            def fake_crop(cmd, **_kw):
                with Image.open(cmd[1]) as ci:
                    observed_crop_sizes.append(ci.size)
                return mock.Mock(returncode=0, stdout=tsv_cropped, stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_crop):
                crop_hit = find_tap_target_point(
                    frame, "General", mode="text", crop_y_frac=(0.25, 0.90)
                )
            self.assertIsNotNone(crop_hit)
            self.assertEqual(observed_crop_sizes, [(585, 650)])
            # y_in_crop = 150*2 = 300, plus crop_y0 = 500 -> top = 800, height = 40 -> y_src = 820.0
            self.assertEqual(crop_hit["label_box"]["top"], "800")
            self.assertAlmostEqual(crop_hit["source_point"][1], 820.0)

            tsv_empty = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            tsv_full = (
                "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                "5\t1\t1\t1\t1\t1\t100\t200\t80\t20\t96.0\tGeneral\n"
            )
            fallback_sizes: list[tuple[int, int]] = []

            def fake_crop_fallback(cmd, **_kw):
                with Image.open(cmd[1]) as ci:
                    fallback_sizes.append(ci.size)
                if len(fallback_sizes) == 1:
                    return mock.Mock(returncode=0, stdout=tsv_empty, stderr="")
                return mock.Mock(returncode=0, stdout=tsv_full, stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_crop_fallback):
                fb_hit = find_tap_target_point(
                    frame, "General", mode="text", crop_y_frac=(0.25, 0.90)
                )
            self.assertIsNotNone(fb_hit)
            self.assertEqual(fallback_sizes, [(585, 650), (585, 1000)])
            self.assertAlmostEqual(fb_hit["source_point"][1], 420.0)

    def test_summarize_boot_profile_aggregates_cpu_rchar_phases_and_xpcproxy(self):
        with tempfile.TemporaryDirectory() as tmp:
            ev = Path(tmp) / "ev"
            ev.mkdir()
            (ev / "passive-lifecycle.json").write_text(
                json.dumps({"started_unix": 100.0, "finished_unix": 104.0})
            )
            (ev / "interactive-settings.json").write_text(
                json.dumps(
                    {
                        "taps": [
                            {"step": "Settings", "down_unix": 102.0, "up_unix": 102.1},
                            {"step": "General", "down_unix": 103.0, "up_unix": 103.1},
                        ]
                    }
                )
            )
            samples = [
                {
                    "t_unix": 100.0,
                    "clk_tck": 100,
                    "procs": [
                        {"pid": 10, "ppid": 1, "start": 5, "comm": "darlingserver", "cmd": "darlingserver", "state": "S", "utime": 10, "stime": 10, "rchar": 1000, "syscr": 5},
                    ],
                },
                {
                    "t_unix": 101.0,
                    "clk_tck": 100,
                    "procs": [
                        {"pid": 10, "ppid": 1, "start": 5, "comm": "darlingserver", "cmd": "darlingserver", "state": "R", "utime": 30, "stime": 30, "rchar": 5000, "syscr": 15},
                        {"pid": 20, "ppid": 10, "start": 50, "comm": "launchd_sim", "cmd": "/sbin/launchd_sim", "state": "S", "utime": 20, "stime": 10, "rchar": 2000, "syscr": 8},
                        {"pid": 30, "ppid": 20, "start": 60, "comm": "xpcproxy_sim", "cmd": "xpcproxy_sim com.apple.x", "state": "R", "utime": 40, "stime": 10, "rchar": 80000, "syscr": 40},
                    ],
                },
                {
                    "t_unix": 102.5,
                    "clk_tck": 100,
                    "procs": [
                        {"pid": 10, "ppid": 1, "start": 5, "comm": "darlingserver", "cmd": "darlingserver", "state": "S", "utime": 50, "stime": 40, "rchar": 9000, "syscr": 25},
                        {"pid": 40, "ppid": 20, "start": 90, "comm": "Preferences", "cmd": "Preferences", "state": "R", "utime": 120, "stime": 30, "rchar": 200000, "syscr": 90},
                        {"pid": 31, "ppid": 20, "start": 95, "comm": "xpcproxy_sim", "cmd": "xpcproxy_sim com.apple.y", "state": "S", "utime": 25, "stime": 5, "rchar": 40000, "syscr": 20},
                    ],
                },
                {
                    "t_unix": 103.5,
                    "clk_tck": 100,
                    "procs": [
                        {"pid": 10, "ppid": 1, "start": 5, "comm": "darlingserver", "cmd": "darlingserver", "state": "S", "utime": 60, "stime": 50, "rchar": 11000, "syscr": 30},
                        {"pid": 40, "ppid": 20, "start": 90, "comm": "Preferences", "cmd": "Preferences", "state": "S", "utime": 150, "stime": 40, "rchar": 220000, "syscr": 99},
                    ],
                },
            ]
            jsonl = ev / "boot-profile.jsonl"
            jsonl.write_text("".join(json.dumps(s) + "\n" for s in samples))
            out_json = ev / "boot-profile-summary.json"
            summary = summarize_boot_profile(jsonl, out_json, evidence_dir=ev)
            self.assertTrue(out_json.is_file())
            self.assertEqual(summary["sample_count"], 4)
            self.assertEqual(summary["top_by_cpu"][0]["comm"], "Preferences")
            self.assertAlmostEqual(summary["top_by_cpu"][0]["cpu_seconds"], 1.9)
            self.assertEqual(summary["xpcproxy_sim"]["spawn_count"], 2)
            self.assertAlmostEqual(summary["xpcproxy_sim"]["total_cpu_seconds"], 0.8)
            self.assertEqual(summary["top_by_rchar"][0]["comm"], "Preferences")
            phase_names = [p["name"] for p in summary["phases"]]
            self.assertIn("0->launchd_sim", phase_names)
            self.assertIn("launchd_sim->Home ready", phase_names)
            self.assertIn("Settings tap->Settings ready", phase_names)
            self.assertIn("General tap->General ready", phase_names)

    def test_collect_phase2_evidence_archives_dserver_call_stats(self):
        from tools.run_metal_boot_trace import _collect_phase2_evidence

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            ev = root / "ev"
            tree.mkdir()
            ev.mkdir()
            payload = {"total": 42, "other": 0, "calls": [{"number": "0x5853000a", "raw": 1481834506, "name": "XSIM_DSERVER_CALLNUM_ADDFILESIGS", "count": 42}]}
            (tree / "dserver-call-stats.json").write_text(json.dumps(payload))
            summary = _collect_phase2_evidence(tree, ev, container="ctr")
            self.assertTrue(summary["dserver_call_stats_archived"])
            self.assertEqual(json.loads((ev / "dserver-call-stats.json").read_text())["total"], 42)

    def test_container_boot_profiler_exits_on_stdin_eof(self):
        from tools.run_metal_boot_trace import (
            _CONTAINER_BOOT_PROFILER_SCRIPT,
            _start_container_boot_profiler,
            _stop_container_boot_profiler,
        )

        env = {**os.environ, "XSIM_PROFILE_INTERVAL": "10.0"}
        proc = subprocess.Popen(
            [sys.executable, "-B", "-u", "-c", _CONTAINER_BOOT_PROFILER_SCRIPT],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        try:
            line = proc.stdout.readline()
            sample_obj = json.loads(line.decode("utf-8"))
            self.assertIn("t_unix", sample_obj)
            self.assertIsInstance(sample_obj["procs"], list)
            t0 = time.monotonic()
            _stop_container_boot_profiler(proc, None)
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 2.0)
            self.assertEqual(proc.returncode, 0)
        finally:
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

        with tempfile.TemporaryDirectory() as tmp:
            fake_proc = mock.Mock()
            with mock.patch("tools.run_metal_boot_trace.subprocess.Popen", return_value=fake_proc) as popen_mock:
                ret_proc, out_fh, jsonl_path = _start_container_boot_profiler("ctr", Path(tmp))
                out_fh.close()
            self.assertIs(ret_proc, fake_proc)
            self.assertEqual(jsonl_path, Path(tmp) / "boot-profile.jsonl")
            argv = popen_mock.call_args.args[0]
            self.assertEqual(argv[:3], ["docker", "exec", "-i"])
            self.assertEqual(popen_mock.call_args.kwargs.get("stdin"), subprocess.PIPE)

    def test_quiesce_and_stop_iconservicesagent_waits_without_sigkill(self):
        import threading
        import time as time_mod
        import tools.run_metal_boot_trace as rmbt

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            cache_dir = tree / "device" / rmbt._ICONS_CACHE_SUFFIX
            cache_dir.mkdir(parents=True)
            (cache_dir / "item.isdata").write_bytes(b"icon-v1")

            def bump_cache():
                time_mod.sleep(0.025)
                (cache_dir / "item2.isdata").write_bytes(b"icon-v2")

            t = threading.Thread(target=bump_cache)
            t.start()
            calls = []

            def unexpected_run(cmd, **kw):
                calls.append((cmd, kw))
                raise AssertionError(f"unexpected subprocess.run: {cmd}")

            try:
                with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=unexpected_run):
                    res = rmbt._quiesce_and_stop_iconservicesagent(
                        "xsim-test-ctr",
                        tree,
                        stable_seconds=0.05,
                        max_wait_seconds=0.5,
                        poll_seconds=0.01,
                    )
            finally:
                t.join(timeout=2.0)

            self.assertEqual(res["killed_pids"], [])
            self.assertEqual(res["docker_rc"], 0)
            self.assertEqual(res["cache_file_count"], 2)
            self.assertGreaterEqual(res["waited_seconds"], 0.06)
            self.assertEqual(calls, [])

    def test_wave6_14_ocr_threshold_stage1_bright_wallpaper_and_stage3_cache_reuse(self):
        from PIL import Image
        import tools.run_metal_boot_trace as rmbt

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. White text mask threshold lowered to 185 (matches bright-wallpaper gray-white text).
            mask_frame = root / "bright_label.png"
            mask_im = Image.new("RGB", (100, 100), (100, 140, 180))
            for y in range(20, 40):
                for x in range(20, 50):
                    mask_im.putpixel((x, y), (190, 190, 190))
            mask_im.save(mask_frame)
            observed_px: list[tuple[int, int]] = []
            tsv_empty = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"

            def fake_mask_run(cmd, **_kw):
                with Image.open(cmd[1]) as inp:
                    observed_px.append((inp.getpixel((5, 5)), inp.getpixel((30, 30))))
                return mock.Mock(returncode=0, stdout=tsv_empty, stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_mask_run):
                _ocr_tsv_rows(mask_frame, white_text_mask=True)
            self.assertEqual(observed_px, [(255, 0)])

            # 2. Bright wallpaper Home uses tight icon-grid crop (0.40, 0.62) without white mask,
            # Settings crops to (0.25, 0.60), Stage 3 reuses cached About OCR,
            # and on_before_finish state mutations are written by flush().
            for color_px, expected_white_mask, expected_crop in (
                (450_000, False, (0.40, 0.62)),
                (50_000, True, (0.28, 0.88)),
            ):
                with self.subTest(color_px=color_px):
                    tree = root / f"tree_{color_px}"
                    frames_dir = tree / "frames"
                    frames_dir.mkdir(parents=True)
                    img1 = frames_dir / "000001-1-milestone.png"
                    img2 = frames_dir / "000002-1-milestone.png"
                    img3 = frames_dir / "000003-1-milestone.png"
                    for p in (img1, img2, img3):
                        Image.new("RGB", (600, 1200), (180, 210, 230)).save(p)
                    (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
                    manifest_path = frames_dir / "manifest.jsonl"
                    manifest_path.write_text(
                        json.dumps({"sequence": 1, "file": img1.name, "saved_unix": 10.0, "payload_sha256": "h1"}) + "\n"
                    )

                    tess_calls: list[list[str]] = []
                    tsv_rows_by_stage = [
                        (
                            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                            "5\t1\t1\t1\t1\t1\t460\t649\t70\t16\t95.0\tSettings\n"
                        ),
                        (
                            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                            "5\t1\t1\t1\t1\t1\t100\t450\t80\t20\t96.0\tGeneral\n"
                        ),
                        (
                            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
                            "5\t1\t1\t1\t1\t1\t100\t420\t80\t20\t96.0\tAbout\n"
                            "5\t1\t1\t1\t1\t2\t190\t420\t90\t20\t96.0\tSoftware\n"
                        ),
                    ]

                    def fake_tess(cmd, **_kw):
                        idx = len(tess_calls)
                        tess_calls.append(list(cmd))
                        return mock.Mock(returncode=0, stdout=tsv_rows_by_stage[idx], stderr="")

                    find_kwargs: list[dict] = []
                    orig_find = rmbt.find_tap_target_point

                    def spy_find(frame_path, label, **kwargs):
                        find_kwargs.append({"label": label, **kwargs})
                        return orig_find(frame_path, label, **kwargs)

                    def before_finish_cb(state):
                        self.assertFalse((tree / "finish").exists())
                        state["iconservicesagent_quiesce"] = {"killed_pids": [77]}

                    stop_event = threading.Event()
                    with (
                        mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_tess),
                        mock.patch("tools.run_metal_boot_trace.find_tap_target_point", side_effect=spy_find),
                        mock.patch("tools.run_metal_boot_trace._inspect_home_frame", return_value=(color_px, True)),
                        mock.patch(
                            "tools.run_metal_boot_trace._send_qt_tap",
                            side_effect=[{"up_unix": 100.0}, {"up_unix": 200.0}],
                        ),
                    ):
                        worker = threading.Thread(
                            target=_interactive_settings_worker,
                            args=(tree, stop_event),
                            kwargs={
                                "home_timeout": 5.0,
                                "settings_timeout": 5.0,
                                "general_wait": 10.0,
                                "pre_tap_wait": 0.02,
                                "adaptive_general": True,
                                "on_before_finish": before_finish_cb,
                            },
                            daemon=True,
                        )
                        worker.start()

                        state_path = tree / "interactive-settings.json"
                        deadline = time.monotonic() + 2.0
                        while time.monotonic() < deadline:
                            if state_path.is_file() and json.loads(state_path.read_text()).get("phase") == "waiting_settings":
                                break
                            time.sleep(0.02)
                        with manifest_path.open("a") as fh:
                            fh.write(json.dumps({"sequence": 2, "file": img2.name, "saved_unix": 150.0, "payload_sha256": "s2"}) + "\n")

                        deadline2 = time.monotonic() + 2.0
                        while time.monotonic() < deadline2:
                            if json.loads(state_path.read_text()).get("phase") == "waiting_general":
                                break
                            time.sleep(0.02)
                        with manifest_path.open("a") as fh:
                            fh.write(json.dumps({"sequence": 3, "file": img3.name, "saved_unix": 210.0, "payload_sha256": "g3"}) + "\n")
                            fh.write(json.dumps({"sequence": 4, "file": img3.name, "saved_unix": 211.0, "payload_sha256": "g3"}) + "\n")

                        worker.join(timeout=3.0)

                    self.assertFalse(worker.is_alive())
                    self.assertEqual(len(tess_calls), 3, "Stage 3 should reuse cached About OCR without a 4th tesseract call")
                    settings_call = next(c for c in find_kwargs if c["label"] == "Settings")
                    self.assertEqual(settings_call["prefer_white_mask"], expected_white_mask)
                    self.assertEqual(settings_call["crop_y_frac"], expected_crop)
                    general_call = next(c for c in find_kwargs if c["label"] == "General")
                    self.assertEqual(general_call["crop_y_frac"], (0.25, 0.60))
                    final_state = json.loads(state_path.read_text())
                    self.assertTrue(final_state["passed"])
                    self.assertEqual(final_state["general_ocr_words"], ["About", "Software"])
                    self.assertEqual(final_state["iconservicesagent_quiesce"], {"killed_pids": [77]})

    def test_wave6_15_single_decode_and_combined_tap(self):
        from PIL import Image
        import tools.run_metal_boot_trace as rmbt

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame_path = root / "home.png"
            im = Image.new("RGB", (600, 1200), (20, 20, 20))
            for y in range(700, 900):
                for x in range(100, 300):
                    im.putpixel((x, y), (240, 80, 40))
            im.save(frame_path)

            open_count = 0
            orig_open = Image.open

            def counting_open(*args, **kwargs):
                nonlocal open_count
                open_count += 1
                return orig_open(*args, **kwargs)

            with mock.patch("PIL.Image.open", side_effect=counting_open):
                color_px, faded_in = rmbt._inspect_home_frame(frame_path)
                self.assertEqual(open_count, 1)
                self.assertEqual(color_px, 40000)
                self.assertTrue(faded_in)

            # Combined xdotool windowsize+windowmove+getwindowgeometry and mousemove+mousedown -> mouseup 1.
            (root / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":99"}))
            xdotool_cmds: list[list[str]] = []

            def fake_run(cmd, **_kw):
                xdotool_cmds.append(list(cmd))
                if cmd[:2] == ["xdotool", "search"]:
                    return mock.Mock(returncode=0, stdout="12345\n", stderr="")
                if "getwindowgeometry" in cmd:
                    return mock.Mock(returncode=0, stdout="WINDOW=12345\nX=0\nY=0\nWIDTH=480\nHEIGHT=800\n", stderr="")
                return mock.Mock(returncode=0, stdout="", stderr="")

            with mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=fake_run):
                tap_meta = rmbt._send_qt_tap(
                    root,
                    ":99",
                    {"point": [120, 340], "frame": "home.png"},
                    "Settings",
                )

            self.assertEqual(tap_meta["window_id"], "12345")
            self.assertEqual(
                xdotool_cmds,
                [
                    ["xdotool", "search", "--name", "^iOS runtime display"],
                    ["xdotool", "windowsize", "12345", "480", "800", "windowmove", "12345", "0", "0", "getwindowgeometry", "--shell", "12345"],
                    ["import", "-window", "12345", "-quality", "10", str(root / "input-before-Settings.png")],
                    ["xdotool", "mousemove", "--window", "12345", "120", "340", "mousedown", "1"],
                    ["xdotool", "mouseup", "1"],
                ],
            )

    def test_wave6_15_ocr_tsv_quote_none_preserves_settings_row(self):
        from PIL import Image
        import tools.run_metal_boot_trace as rmbt

        tsv = (
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t3\t1\t558\t384\t10\t12\t57.1\t\"\n"
            "5\t1\t1\t1\t12\t4\t459\t648\t71\t18\t96.65\tSettings\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            frame = Path(tmp) / "home.png"
            Image.new("RGB", (600, 1200), (120, 180, 210)).save(frame)
            with mock.patch(
                "tools.run_metal_boot_trace.subprocess.run",
                return_value=mock.Mock(returncode=0, stdout=tsv, stderr=""),
            ):
                rows = rmbt._ocr_tsv_rows(frame, white_text_mask=False, crop_y_frac=None)

        texts = [(row.get("text") or "").strip() for row in rows]
        self.assertIn('"', texts)
        self.assertIn("Settings", texts)

    def test_wave6_16_metal_fast_adaptive_general_uses_short_pre_tap_wait(self):
        import tools.run_metal_boot_trace as rmbt

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            build = root / "build"
            step2_build = root / "step2"
            evidence = root / "evidence"
            vk_bin = root / "metal-vulkan-host"
            for d in (tree, build / "controller", step2_build, evidence):
                d.mkdir(parents=True)
            (build / "controller/tools").mkdir(parents=True)
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"")
            vk_bin.write_bytes(b"")

            captured_kwargs: dict = {}
            orig_thread = threading.Thread

            def fake_thread(*a, **kw):
                target = kw.get("target")
                if target in (rmbt._interactive_settings_worker, rmbt._monitor_metal_server):
                    if target is rmbt._interactive_settings_worker:
                        captured_kwargs.update(kw.get("kwargs", {}))
                    t = mock.Mock()
                    t.start = mock.Mock()
                    t.join = mock.Mock()
                    return t
                return orig_thread(*a, **kw)

            fake_minutetimer = mock.Mock()
            fake_minutetimer.display.lifecycle = mock.Mock(SERVICE_LABELS=(), ORIGINAL_SERVICE_LABELS=())
            fake_services_mod = mock.Mock()

            with (
                mock.patch.dict(os.environ, {}, clear=False),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=[mock.Mock(returncode=0), mock.Mock(returncode=0, stdout="")]),
                mock.patch("tools.run_metal_boot_trace.prepare_reused_boot_tree", return_value={"iokitd_suppressed": {}, "icons_cache_ownership": {}}),
                mock.patch("tools.run_metal_boot_trace.patch_boot_config_for_metal", return_value={}),
                mock.patch("tools.run_metal_boot_trace.chown_post_prepare_paths"),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_services_mod)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={}),
                mock.patch("tools.run_metal_boot_trace.capture_lsd_store_snapshot", return_value={}),
                mock.patch("tools.run_metal_boot_trace.capture_poster_store_snapshot", return_value={}),
                mock.patch("tools.run_metal_boot_trace._collect_phase2_evidence", return_value={"diag_logs": []}),
                mock.patch("tools.run_metal_boot_trace.threading.Thread", side_effect=fake_thread),
            ):
                rmbt.run_boot_trace(
                    tree=tree,
                    build=build,
                    step2_build=step2_build,
                    evidence_dir=evidence,
                    vulkan_host_bin=vk_bin,
                    enable_vulkan_host=False,
                    reuse_tree=True,
                    tap_settings=True,
                    metal_fast=True,
                    adaptive_general=True,
                )

        self.assertEqual(captured_kwargs.get("pre_tap_wait"), 0.05)

    def test_wave6_26_seed_sample_content_skipped_on_reuse_tree_and_applied_cold(self):
        import tools.run_metal_boot_trace as rmbt

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            build = root / "build"
            step2_build = root / "step2"
            seed_dir = root / "SampleContent"
            vk_bin = root / "metal-vulkan-host"
            ev_reuse = root / "evidence-reuse"
            ev_cold = root / "evidence-cold"
            for d in (tree, build / "controller/tools", step2_build, seed_dir / "Media/PhotoData", ev_reuse, ev_cold):
                d.mkdir(parents=True)
            (step2_build / "XsimMetalHostSim.dylib").write_bytes(b"")
            vk_bin.write_bytes(b"")
            (seed_dir / "Media/PhotoData/Photos.sqlite").write_bytes(b"SQLite format 3\x00")

            orig_thread = threading.Thread

            def fake_thread(*a, **kw):
                target = kw.get("target")
                if target in (rmbt._interactive_settings_worker, rmbt._monitor_metal_server):
                    t = mock.Mock()
                    t.start = mock.Mock()
                    t.join = mock.Mock()
                    return t
                return orig_thread(*a, **kw)

            fake_minutetimer = mock.Mock()
            fake_minutetimer.display.lifecycle = mock.Mock(SERVICE_LABELS=(), ORIGINAL_SERVICE_LABELS=())
            fake_services_mod = mock.Mock()

            with (
                mock.patch.dict(os.environ, {}, clear=False),
                mock.patch("tools.run_metal_boot_trace.subprocess.run", side_effect=[mock.Mock(returncode=0), mock.Mock(returncode=0, stdout="")]),
                mock.patch("tools.run_metal_boot_trace.prepare_reused_boot_tree", return_value={"iokitd_suppressed": {}, "icons_cache_ownership": {}}),
                mock.patch("tools.run_metal_boot_trace.seed_sample_content_dir") as seed_mock,
                mock.patch("tools.run_metal_boot_trace.patch_boot_config_for_metal", return_value={}),
                mock.patch("tools.run_metal_boot_trace.chown_post_prepare_paths"),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_services_mod)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={}),
                mock.patch("tools.run_metal_boot_trace.capture_lsd_store_snapshot", return_value={}),
                mock.patch("tools.run_metal_boot_trace.capture_poster_store_snapshot", return_value={}),
                mock.patch("tools.run_metal_boot_trace._collect_phase2_evidence", return_value={"diag_logs": []}),
                mock.patch("tools.run_metal_boot_trace.threading.Thread", side_effect=fake_thread),
            ):
                rmbt.run_boot_trace(
                    tree=tree,
                    build=build,
                    step2_build=step2_build,
                    evidence_dir=ev_reuse,
                    vulkan_host_bin=vk_bin,
                    enable_vulkan_host=False,
                    reuse_tree=True,
                    seed_sample_content=seed_dir,
                )
            seed_mock.assert_not_called()
            reuse_meta = json.loads((ev_reuse / "run-meta.json").read_text())
            self.assertIsNone(reuse_meta["seed_sample_content"])

            expected_seed = {"seed_dir": str(seed_dir.resolve()), "copied_files_total": 1}
            with (
                mock.patch.dict(os.environ, {}, clear=False),
                mock.patch(
                    "tools.run_metal_boot_trace.subprocess.run",
                    side_effect=[
                        mock.Mock(returncode=0),
                        mock.Mock(returncode=0, stdout=""),
                        mock.Mock(returncode=0),
                        mock.Mock(returncode=0, stdout="{}\n", stderr=""),
                    ],
                ),
                mock.patch("tools.run_metal_boot_trace.seed_sample_content_dir", return_value=expected_seed) as seed_mock,
                mock.patch("tools.run_metal_boot_trace.suppress_iokitd_override", return_value={}),
                mock.patch("tools.run_metal_boot_trace.patch_boot_config_for_metal", return_value={}),
                mock.patch("tools.run_metal_boot_trace.chown_post_prepare_paths"),
                mock.patch("tools.run_metal_boot_trace._import_controller_modules", return_value=(fake_minutetimer, fake_services_mod)),
                mock.patch("tools.run_metal_boot_trace.capture_icons_cache_inventory", return_value={}),
                mock.patch("tools.run_metal_boot_trace.capture_lsd_store_snapshot", return_value={}),
                mock.patch("tools.run_metal_boot_trace.capture_poster_store_snapshot", return_value={}),
                mock.patch("tools.run_metal_boot_trace._collect_phase2_evidence", return_value={"diag_logs": []}),
                mock.patch("tools.run_metal_boot_trace.threading.Thread", side_effect=fake_thread),
            ):
                rmbt.run_boot_trace(
                    tree=tree,
                    build=build,
                    step2_build=step2_build,
                    evidence_dir=ev_cold,
                    vulkan_host_bin=vk_bin,
                    enable_vulkan_host=False,
                    clean=True,
                    reuse_tree=False,
                    seed_sample_content=seed_dir,
                )
            seed_mock.assert_called_once_with(tree, seed_dir, container=rmbt.DEFAULT_CONTAINER)
            cold_meta = json.loads((ev_cold / "run-meta.json").read_text())
            self.assertEqual(cold_meta["seed_sample_content"], expected_seed)


if __name__ == "__main__":
    unittest.main()
