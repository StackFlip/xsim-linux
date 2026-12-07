"""Offline and frozen-artifact verification tests for Wave 3 bundle assembly."""
from __future__ import annotations

import json
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tools import build_dserver_perf_phase1 as p1
from tools import build_step6_wave3_bundle as wave3
from tools import check_source_hooks

REPO_ROOT = Path(__file__).resolve().parent.parent
LIVE_BUNDLE = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave3/b-fix")
LIVE_CLIENT = wave3.DEFAULT_CLIENT_BUNDLE
LIVE_V1 = wave3.DEFAULT_V1_BASE
LIVE_DSERVER = wave3.DEFAULT_DARLINGSERVER
LIVE_RECEIPT = wave3.DEFAULT_RECEIPT


def _rpc_bytes(*callnums: int) -> bytes:
    return b"".join(struct.pack("<I", callnum) for callnum in callnums)


def _make_fake_bundle(root: Path, *, files: dict[str, bytes], with_controller: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    provider = root / "provider"
    provider.mkdir(exist_ok=True)
    hashes: dict[str, str] = {}
    for name, payload in files.items():
        dst = provider / name
        dst.write_bytes(payload)
        dst.chmod(0o555 if name in wave3.EXECUTABLE_PROVIDER_FILES else 0o444)
        hashes[name] = p1.sha256_file(dst)
    (provider / "snapshot.json").write_text(
        json.dumps({"files": hashes, "runtime_apple_files_modified": False}, indent=2) + "\n",
        encoding="utf-8",
    )
    p1.freeze_tree(provider)
    helpers = root / "helpers"
    helpers.mkdir(exist_ok=True)
    (helpers / "helper-bin").write_bytes(b"helper")
    (helpers / "helper-bin").chmod(0o555)
    (helpers / "snapshot.json").write_text(
        json.dumps({"files": {"helper-bin": p1.sha256_file(helpers / "helper-bin")}}, indent=2) + "\n",
        encoding="utf-8",
    )
    p1.freeze_tree(helpers)
    if with_controller:
        ctrl = root / "controller/tools"
        ctrl.mkdir(parents=True, exist_ok=True)
        (ctrl / "__init__.py").write_text("", encoding="utf-8")
        (root / "logs").mkdir(exist_ok=True)
    return root


class Step6Wave3BundleUnitTests(unittest.TestCase):
    def test_convert_kernel_init_for_source_bindings(self) -> None:
        raw = (REPO_ROOT / "native/kernel_init.c").read_text(encoding="utf-8")
        converted = wave3.convert_kernel_init_for_source_bindings(raw)
        self.assertIn("extern void xsim_raw_sys_posix_spawn(void);", converted)
        self.assertIn("(uintptr_t)&xsim_raw_sys_posix_spawn", converted)
        self.assertNotIn("XSIM_SYS_POSIX_SPAWN_POINTER_DELTA", converted)
        self.assertIn("#define original_init xsim_original___libkernel_init", converted)
        self.assertNotIn("__attribute__((naked)) static void original_init", converted)
        self.assertIn("xsim_workqueue_fork_prepare", converted)
        self.assertIn("xsim_workqueue_fork_parent", converted)
        self.assertIn("xsim_workqueue_fork_child", converted)

    def test_rewrite_compile_command_enforces_o2_depfile_and_event5_defines(self) -> None:
        recorded = [
            "clang-19",
            "-DXSIM_SOURCE_BINDINGS=1",
            "-MD",
            "-MF",
            "/old/workloop.o.d",
            "--target=x86_64-apple-macos11.0",
            "-O0",
            "-Wall",
            "-Werror",
            "-I",
            "/old/fork-headers",
            "-c",
            "/old/workloop.c",
            "-o",
            "/old/workloop.o",
        ]
        rewritten = wave3.rewrite_compile_command(
            recorded,
            src_path=REPO_ROOT / "native/workloop.c",
            obj_path=Path("/new/workloop.o"),
            dep_path=Path("/new/workloop.o.d"),
            extra_defines=(wave3.WORKLOOP_EVENT_DEFINE,),
            extra_includes=(REPO_ROOT / "native",),
        )
        self.assertIn("-O2", rewritten)
        self.assertNotIn("-O0", rewritten)
        self.assertEqual(rewritten[rewritten.index("-MF") + 1], "/new/workloop.o.d")
        self.assertEqual(rewritten[rewritten.index("-c") + 1], str(REPO_ROOT / "native/workloop.c"))
        self.assertEqual(rewritten[rewritten.index("-o") + 1], "/new/workloop.o")
        self.assertIn(wave3.WORKLOOP_EVENT_DEFINE, rewritten)
        self.assertNotIn("-DXSIM_WORKQUEUE_LOCAL_EVENT_LOCK", rewritten)
        self.assertLess(rewritten.index("/old/fork-headers"), rewritten.index(str(REPO_ROOT / "native")))

    def test_rewrite_link_commands_swap_objects_base_and_lib_dir(self) -> None:
        base_cmd = [
            "ld64.lld",
            "-L/mnt/DATA/xsim-linux-cache/v1/b1/adapters",
            "-dylib",
            "-o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel-base/linked.dylib",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel-base/objects/voucher.o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel-base/objects/kernel_init.o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel-base/objects/workqueue.o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel-base/objects/workloop.o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel-base/objects/anonymous_vm.o",
        ]
        work = Path("/tmp/w3-work")
        overrides = {
            "anonymous_vm.o": work / "anonymous_vm.o",
            "kernel_init.o": work / "kernel_init.o",
            "workqueue.o": work / "workqueue.o",
            "workloop.o": work / "workloop.o",
        }
        linked = wave3.rewrite_base_link_command(
            base_cmd,
            object_overrides=overrides,
            out_dylib=work / "linked.dylib",
            work_dir=work,
        )
        self.assertIn(f"-L{work}", linked)
        self.assertNotIn("-L/mnt/DATA/xsim-linux-cache/v1/b1/adapters", linked)
        self.assertEqual(linked[linked.index("-o") + 1], str(work / "linked.dylib"))
        for obj in overrides.values():
            self.assertIn(str(obj), linked)
        self.assertIn(
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel-base/objects/voucher.o",
            linked,
        )

        k_cmd = [
            "ld64.lld",
            "-L/mnt/DATA/xsim-linux-cache/v1/b1/adapters",
            "-weak_library",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/libxsim_kernel_base.dylib",
            "-reexport_library",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/libxsim_kernel_base.dylib",
            "-o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/libxsim_kernel.dylib",
        ]
        rk_cmd = wave3.rewrite_kernel_link_command(
            k_cmd,
            orig_base_suffix="/adapters/libxsim_kernel_base.dylib",
            new_base=work / "libxsim_kernel_base.dylib",
            out_dylib=work / "libxsim_kernel.dylib",
            work_dir=work,
        )
        self.assertEqual(rk_cmd.count(str(work / "libxsim_kernel_base.dylib")), 2)
        self.assertEqual(rk_cmd[rk_cmd.index("-o") + 1], str(work / "libxsim_kernel.dylib"))
        self.assertIn(f"-L{work}", rk_cmd)

    def test_resolve_mldr_source_checks_embedded_sha(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            v1_b1 = root / "v1"
            alt_client = root / "alt-client"
            (v1_b1 / "provider").mkdir(parents=True)
            (alt_client / "provider").mkdir(parents=True)
            (v1_b1 / "provider/mldr").write_bytes(b"v1-mldr-bytes")
            (alt_client / "provider/mldr").write_bytes(b"alt-mldr-bytes")
            v1_sha = p1.sha256_file(v1_b1 / "provider/mldr")

            dserver = root / "darlingserver"
            dserver.write_bytes(b"\x00header\x00" + v1_sha.encode("ascii") + b"\x00trailer")

            origin, chosen_path, chosen_sha = wave3.resolve_mldr_source(
                darlingserver=dserver,
                v1_base=v1_b1,
                client_bundle=alt_client,
                mode="auto",
            )
            self.assertEqual(origin, "v1/b1")
            self.assertEqual(chosen_path, v1_b1 / "provider/mldr")
            self.assertEqual(chosen_sha, v1_sha)

            origin_same, same_path, same_sha = wave3.resolve_mldr_source(
                darlingserver=dserver,
                v1_base=v1_b1,
                client_bundle=v1_b1,
                mode="auto",
            )
            self.assertEqual(origin_same, "v1/b1")
            self.assertEqual(same_path, v1_b1 / "provider/mldr")
            self.assertEqual(same_sha, v1_sha)

            with self.assertRaises(ValueError):
                wave3.resolve_mldr_source(
                    darlingserver=dserver,
                    v1_base=v1_b1,
                    client_bundle=alt_client,
                    mode="client",
                )

    def _build_synthetic_bundle_inputs(self, root: Path, *, legacy_rpc: bool = False):
        base_names = [
            "darlingserver",
            "dyld",
            "host-launchd",
            "libsystem_c.dylib",
            "libsystem_kernel.dylib",
            "libsystem_platform.dylib",
            "libsystem_pthread.dylib",
            "libsystem_sim_kernel.dylib",
            "libxsim_kernel.dylib",
            "libxsim_kernel_base.dylib",
            "libxsim_kernel_base_sim.dylib",
            "libxsim_kernel_sim.dylib",
            "libxsim_mk_timer.dylib",
            "libxsim_mk_timer_sim.dylib",
            "libxsim_process.dylib",
            "libxsim_process_sim.dylib",
            "libxsim_remap.dylib",
            "libxsim_remap_sim.dylib",
            "mldr",
        ]
        rpc_all = _rpc_bytes(*wave3.XSIM_RPC_CALLNUMS)
        rpc_timer = _rpc_bytes(wave3.XSIM_MK_TIMER_CALLNUM)
        v1_files = {n: f"v1-{n}".encode() for n in base_names}
        v1_files["darlingserver"] += rpc_all
        v1_files["libsystem_kernel.dylib"] += rpc_all
        v1_files["libxsim_mk_timer.dylib"] += rpc_timer
        v1_files["libxsim_mk_timer_sim.dylib"] += rpc_timer

        if legacy_rpc:
            client_files = {n: f"pf4-{n}".encode() for n in base_names}
            client_files["libsystem_kernel.dylib"] += _rpc_bytes(*range(0x51, 0x5A))
            client_files["libxsim_mk_timer.dylib"] += _rpc_bytes(0x59)
            client_files["libxsim_mk_timer_sim.dylib"] += _rpc_bytes(0x59)
            client_bundle = _make_fake_bundle(root / "pf4", files=client_files)
            v1_bundle = _make_fake_bundle(root / "v1", files=v1_files, with_controller=True)
        else:
            v1_bundle = _make_fake_bundle(root / "v1", files=v1_files, with_controller=True)
            client_bundle = v1_bundle

        step6d_files = {n: (v1_files[n] if n == "mldr" else f"s6d-{n}".encode()) for n in base_names}
        step6d = root / "step6d"
        _make_fake_bundle(step6d, files=step6d_files)
        (step6d / "controller").symlink_to(v1_bundle / "controller", target_is_directory=True)
        (step6d / "logs").symlink_to(v1_bundle / "logs", target_is_directory=True)

        v1_mldr_sha = p1.sha256_file(v1_bundle / "provider/mldr")
        new_dserver = root / "new-darlingserver"
        new_dserver.write_bytes(b"wave3-dserver:" + v1_mldr_sha.encode("ascii") + rpc_all)
        receipt = root / "dserver-build-receipt.json"
        receipt.write_text(
            json.dumps(
                {
                    "darlingserver_sha256": p1.sha256_file(new_dserver),
                    "catalog_sha256": "cat123",
                    "source": "/fake/server",
                    "source_head": "deadbeef",
                    "patch": "/fake/patch",
                    "patch_sha256": "patch123",
                    "compile_flags": ["-O2"],
                }
            ),
            encoding="utf-8",
        )
        adapters = {}
        for name in wave3.ADAPTER_DYLIB_NAMES:
            p = root / name
            p.write_bytes(f"rebuilt-{name}".encode())
            adapters[name] = p
        return client_bundle, v1_bundle, step6d, new_dserver, receipt, adapters

    def test_assemble_bundle_synthetic_freezes_and_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            client_bundle, v1, step6d, new_dserver, receipt, adapters = self._build_synthetic_bundle_inputs(root)

            out_bundle = root / "out/b-fix"
            snap_sha, manifest = wave3.assemble_bundle(
                bundle_dir=out_bundle,
                client_bundle=client_bundle,
                v1_base=v1,
                step6d_parent=step6d,
                darlingserver=new_dserver,
                receipt_path=receipt,
                adapter_outputs=adapters,
                adapter_records={"compile_workloop": {"command": ["clang-19", "-O2", wave3.WORKLOOP_EVENT_DEFINE]}},
                mldr_mode="auto",
            )
            verified_sha, verified_snap = p1.verify_bundle(out_bundle)
            self.assertEqual(snap_sha, verified_sha)
            self.assertFalse(verified_snap["runtime_apple_files_modified"])
            self.assertTrue(verified_snap["rpc_abi_verified"])
            self.assertTrue(manifest["rpc_abi_verified"])
            self.assertEqual(manifest["mldr_source"], "v1/b1")
            self.assertEqual(len(verified_snap["files"]), 19)
            self.assertTrue((out_bundle / "controller").is_dir() and not (out_bundle / "controller").is_symlink())
            self.assertTrue((out_bundle / "helpers").is_dir() and not (out_bundle / "helpers").is_symlink())
            self.assertTrue((out_bundle / "logs").is_symlink())
            self.assertEqual(verified_snap["client_bundle_snapshot_sha256"], p1.sha256_file(client_bundle / "provider/snapshot.json"))
            self.assertEqual(verified_snap["v1_b1_snapshot_sha256"], p1.sha256_file(v1 / "provider/snapshot.json"))
            self.assertEqual(verified_snap["dserver_build_receipt_sha256"], p1.sha256_file(receipt))
            self.assertEqual(
                (out_bundle / "provider/libsystem_c.dylib").stat().st_mode & 0o777,
                0o444,
            )
            self.assertEqual(
                (out_bundle / "provider/darlingserver").stat().st_mode & 0o777,
                0o555,
            )

    def test_assemble_bundle_rejects_mismatched_rpc_abi(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pf4_client, v1, step6d, new_dserver, receipt, adapters = self._build_synthetic_bundle_inputs(
                root,
                legacy_rpc=True,
            )
            out_bundle = root / "out/b-fix-mismatch"
            with self.assertRaises(ValueError) as ctx:
                wave3.assemble_bundle(
                    bundle_dir=out_bundle,
                    client_bundle=pf4_client,
                    v1_base=v1,
                    step6d_parent=step6d,
                    darlingserver=new_dserver,
                    receipt_path=receipt,
                    adapter_outputs=adapters,
                    adapter_records={"compile_workloop": {"command": ["clang-19", "-O2"]}},
                    mldr_mode="auto",
                )
            self.assertIn("RPC ABI mismatch", str(ctx.exception))
            self.assertIn("0x58530009", str(ctx.exception))


@unittest.skipUnless(LIVE_BUNDLE.exists(), "Live Wave 3 b-fix bundle not present")
class LiveWave3BundleTests(unittest.TestCase):
    def test_live_bundle_snapshot_composition_and_permissions(self) -> None:
        snap_sha, snap = p1.verify_bundle(LIVE_BUNDLE)
        client_sha, client_snap = p1.verify_bundle(LIVE_CLIENT)
        self.assertEqual(len(snap["files"]), 19)
        self.assertFalse(snap["runtime_apple_files_modified"])
        self.assertTrue(snap["rpc_abi_verified"])
        self.assertEqual(snap["client_bundle_snapshot_sha256"], client_sha)
        self.assertEqual(snap["v1_b1_snapshot_sha256"], client_sha)
        self.assertEqual(snap["dserver_build_receipt_sha256"], p1.sha256_file(LIVE_RECEIPT))
        self.assertEqual(snap["darlingserver_sha256"], p1.sha256_file(LIVE_DSERVER))
        self.assertEqual(snap["mldr_source"], "v1/b1")
        self.assertEqual(snap["files"]["mldr"], p1.sha256_file(LIVE_V1 / "provider/mldr"))
        self.assertEqual(len(snap["client_files"]), 13)
        for name in snap["client_files"]:
            self.assertEqual(snap["files"][name], client_snap["files"][name], name)
        rpc_abi = wave3.verify_rpc_abi_alignment(LIVE_BUNDLE / "provider")
        self.assertEqual(len(rpc_abi["libsystem_kernel.dylib"]), 9)
        self.assertEqual(rpc_abi["libxsim_mk_timer.dylib"], ["0x58530009"])
        provider = LIVE_BUNDLE / "provider"
        self.assertEqual(provider.stat().st_mode & 0o222, 0)
        for name in snap["files"]:
            expected_mode = 0o555 if name in wave3.EXECUTABLE_PROVIDER_FILES else 0o444
            self.assertEqual((provider / name).stat().st_mode & 0o777, expected_mode, name)
        self.assertTrue((LIVE_BUNDLE / "controller").is_dir() and not (LIVE_BUNDLE / "controller").is_symlink())
        self.assertTrue((LIVE_BUNDLE / "helpers").is_dir() and not (LIVE_BUNDLE / "helpers").is_symlink())
        self.assertEqual((LIVE_BUNDLE / "provider/snapshot.json").stat().st_mode & 0o222, 0)
        manifest = json.loads((LIVE_BUNDLE / "wave3-bundle-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["provider_snapshot_sha256"], snap_sha)
        self.assertTrue(manifest["rpc_abi_verified"])

    def test_live_adapters_flags_platforms_hooks_and_symbols(self) -> None:
        cmds = json.loads(
            (LIVE_BUNDLE.parent / "adapters-build/commands-used.json").read_text(encoding="utf-8")
        )
        for unit in ("compile_anonymous_vm", "compile_kernel_init", "compile_workqueue", "compile_workloop"):
            argv = cmds[unit]["command"]
            self.assertIn("-O2", argv, unit)
            self.assertNotIn("-DXSIM_WORKQUEUE_LOCAL_EVENT_LOCK", argv, unit)
            self.assertNotIn("-DXSIM_WORKLOOP_COUNTER_DIR", " ".join(argv), unit)
        self.assertIn(wave3.WORKQUEUE_EVENT_DEFINE, cmds["compile_workqueue"]["command"])
        self.assertIn(wave3.WORKLOOP_EVENT_DEFINE, cmds["compile_workloop"]["command"])

        provider = LIVE_BUNDLE / "provider"
        base_syms = subprocess.check_output(
            ["llvm-nm-19", str(provider / "libxsim_kernel_base.dylib")],
            text=True,
        )
        for expected_sym in (
            "_xsim_workqueue_fork_prepare",
            "_xsim_workqueue_fork_parent",
            "_xsim_workqueue_fork_child",
            "_xsim_workloop_setup",
            "_share_region_at",
            "_xsim_mach_vm_map",
        ):
            self.assertIn(expected_sym, base_syms)

        for dylib_name, want_platform in (
            ("libxsim_kernel_base.dylib", "platform macos"),
            ("libxsim_kernel.dylib", "platform macos"),
            ("libxsim_kernel_base_sim.dylib", "platform iossimulator"),
            ("libxsim_kernel_sim.dylib", "platform iossimulator"),
        ):
            hdrs = subprocess.check_output(
                ["llvm-objdump-19", "--macho", "--private-headers", str(provider / dylib_name)],
                text=True,
            )
            self.assertIn(want_platform, hdrs, dylib_name)

        manifest = json.loads((REPO_ROOT / "tools/xsim_source_bindings.json").read_text(encoding="utf-8"))
        kernel_img = provider / "libsystem_kernel.dylib"
        bindings = subprocess.check_output(
            ["llvm-objdump-19", "--macho", "--bind", str(kernel_img)],
            text=True,
        )
        results = check_source_hooks.check(kernel_img, manifest, bindings)
        self.assertEqual(len(results), 87)
        self.assertTrue(all(r["verified"] for r in results))
        check_source_hooks.check_weak_entries(
            subprocess.check_output(["llvm-nm-19", "-m", str(kernel_img)], text=True)
        )
        check_source_hooks.check_spawn_aliases(check_source_hooks.MachO.open(kernel_img).symbols)
        check_source_hooks.check_libc_coalescing(
            subprocess.check_output(
                ["llvm-objdump-19", "--macho", "--weak-bind", str(provider / "libsystem_c.dylib")],
                text=True,
            )
        )
        check_source_hooks.check_pthread_imports(
            subprocess.check_output(
                ["llvm-objdump-19", "--macho", "--bind", "--lazy-bind", str(provider / "libsystem_pthread.dylib")],
                text=True,
            )
        )

        # Verify all symbols bound by client libsystem_kernel from libxsim_kernel exist in our built adapters,
        # and all imports of our built adapters resolve against client dylibs.
        exported_adapters = set()
        for adapter_name in ("libxsim_kernel_base.dylib", "libxsim_kernel.dylib"):
            out = subprocess.check_output(
                ["llvm-nm-19", "--defined-only", "--extern-only", str(provider / adapter_name)],
                text=True,
            )
            exported_adapters.update(line.split()[-1] for line in out.splitlines() if line.strip())
        missing_kernel_exports = [
            line.split()[5]
            for line in bindings.splitlines()
            if len(line.split()) >= 6 and line.split()[2] == "pointer" and line.split()[4] == "libxsim_kernel"
            and line.split()[5] not in exported_adapters
        ]
        self.assertEqual(missing_kernel_exports, [])

        client_exported = set()
        for client_name in (
            "libsystem_kernel.dylib",
            "libsystem_c.dylib",
            "libsystem_pthread.dylib",
            "libsystem_platform.dylib",
            "dyld",
        ):
            out = subprocess.check_output(
                ["llvm-nm-19", "--defined-only", "--extern-only", str(provider / client_name)],
                text=True,
            )
            client_exported.update(line.split()[-1] for line in out.splitlines() if line.strip())
        for adapter_name in ("libxsim_kernel_base.dylib", "libxsim_kernel.dylib"):
            abind = subprocess.check_output(
                ["llvm-objdump-19", "--macho", "--bind", str(provider / adapter_name)],
                text=True,
            )
            missing_client = [
                (line.split()[4], line.split()[5])
                for line in abind.splitlines()
                if len(line.split()) >= 6
                and line.split()[2] == "pointer"
                and line.split()[4] in ("libsystem_kernel", "libsystem_c", "libsystem_pthread", "libsystem_platform")
                and line.split()[5] not in client_exported
            ]
            self.assertEqual(missing_client, [], adapter_name)

        # Verify unannounced-work logging guard helpers exist cleanly in source.
        self.assertIn("unannounced_log_enabled", (REPO_ROOT / "native/workloop.c").read_text(encoding="utf-8"))
        self.assertIn("event_wait_log_enabled", (REPO_ROOT / "native/workqueue.c").read_text(encoding="utf-8"))

    def test_validate_composition_accepts_expected_layout(self) -> None:
        from tools import measure_display_mapdb as mapdb

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime_root = root / "rt"
            orig_dir = runtime_root / "System/Library/LaunchDaemons"
            orig_dir.mkdir(parents=True)
            for cfg_name, labels, host_init in (
                ("configuration", mapdb.SERVICE_LABELS, "0"),
                ("ui-configuration", mapdb.UI_LABELS, "1"),
            ):
                cdir = root / cfg_name
                (cdir / "jobs").mkdir(parents=True)
                generated_files = {}
                for label in labels:
                    p = cdir / "jobs" / f"{label}.plist"
                    if label in getattr(mapdb, "ORIGINAL_SERVICE_LABELS", ()):
                        orig = orig_dir / f"{label}.plist"
                        orig.write_bytes(plistlib.dumps({"Label": label}))
                        p.symlink_to(Path("../../../rt/System/Library/LaunchDaemons") / orig.name)
                    else:
                        p.write_bytes(
                            plistlib.dumps(
                                {
                                    "Label": label,
                                    "EnvironmentVariables": {
                                        "ACTIVITY_LOG_STDERR": "1",
                                        "DYLD_INSERT_LIBRARIES": "/usr/lib/fake.dylib",
                                        "XSIM_RUNTIME_HOST_INIT": host_init,
                                    },
                                }
                            )
                        )
                    generated_files[f"jobs/{label}.plist"] = mapdb.sha(p)
                (cdir / "manifest.json").write_text(
                    json.dumps({"runtime_root": str(runtime_root), "generated_files": generated_files}),
                    encoding="utf-8",
                )
            old_root = mapdb.ROOT
            try:
                mapdb.ROOT = root
                mapdb.validate_composition()
            finally:
                mapdb.ROOT = old_root


class Step6Wave5AndMapdbTests(unittest.TestCase):
    _build_synthetic_bundle_inputs = Step6Wave3BundleUnitTests._build_synthetic_bundle_inputs

    def test_convert_filesystem_for_source_bindings(self) -> None:
        raw = (REPO_ROOT / "native/filesystem.c").read_text(encoding="utf-8")
        converted = wave3.convert_filesystem_for_source_bindings(raw)
        for decl in (
            "extern void xsim_raw_atfd(void);",
            "extern void xsim_raw_vchroot_expand(void);",
            "extern void xsim_raw_errno_linux_to_bsd(void);",
            "extern void xsim_raw_vchroot_unexpand(void);",
            "extern void xsim_raw_sys_getattrlistat(void);",
        ):
            self.assertIn(decl, converted)
        self.assertIn("#ifndef XSIM_SOURCE_BINDINGS", converted)
        for key, _ in wave3.FILESYSTEM_SOURCE_BINDINGS:
            self.assertNotIn(key, converted)

    def test_rewrite_kernel_link_command_replaces_object_overrides_and_rejects_missing(self) -> None:
        work = Path("/tmp/w5-work")
        k_cmd = [
            "ld64.lld",
            "-L/mnt/DATA/xsim-linux-cache/v1/b1/adapters",
            "-weak_library",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/libxsim_kernel_base.dylib",
            "-reexport_library",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/libxsim_kernel_base.dylib",
            "-o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/libxsim_kernel.dylib",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel/rpc/helpers.o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel/filesystem.o",
            "/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel/filesystem_identity.o",
        ]
        rewritten = wave3.rewrite_kernel_link_command(
            k_cmd,
            orig_base_suffix="/adapters/libxsim_kernel_base.dylib",
            new_base=work / "libxsim_kernel_base.dylib",
            out_dylib=work / "libxsim_kernel.dylib",
            work_dir=work,
            object_overrides={"filesystem.o": work / "kernel_filesystem.o"},
        )
        self.assertIn(str(work / "kernel_filesystem.o"), rewritten)
        self.assertNotIn("/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel/filesystem.o", rewritten)
        self.assertIn("/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel/filesystem_identity.o", rewritten)
        self.assertIn("/mnt/DATA/xsim-linux-cache/v1/b1/adapters/work/kernel/rpc/helpers.o", rewritten)

        with self.assertRaisesRegex(ValueError, "missing.o"):
            wave3.rewrite_kernel_link_command(
                k_cmd,
                orig_base_suffix="/adapters/libxsim_kernel_base.dylib",
                new_base=work / "libxsim_kernel_base.dylib",
                out_dylib=work / "libxsim_kernel.dylib",
                work_dir=work,
                object_overrides={"missing.o": work / "missing.o"},
            )

    def test_build_kernel_adapters_compiles_filesystem_base_and_kernel_with_extra_defines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            v1_base = root / "v1"
            cmd_dir = v1_base / "logs/adapters/commands"
            cmd_dir.mkdir(parents=True)
            kqueue_cmd_dir = v1_base / "logs/adapters/kqueue/commands"
            kqueue_cmd_dir.mkdir(parents=True)
            work_dir = root / "work"

            def write_compile_log(fname: str, unit: str, extra: list[str] | None = None, *, target_dir: Path = cmd_dir) -> None:
                cmd = [
                    "clang-19",
                    "-DXSIM_SOURCE_BINDINGS=1",
                    "-MD",
                    "-MF",
                    f"/old/{unit}.o.d",
                    "--target=x86_64-apple-macos11.0",
                    "-O2",
                    *(extra or []),
                    "-I",
                    "/old/fork-headers",
                    "-c",
                    f"/old/{unit}.c",
                    "-o",
                    f"/old/{unit}.o",
                ]
                (target_dir / fname).write_text(json.dumps({"command": cmd}), encoding="utf-8")

            write_compile_log("008-base-filesystem.json", "filesystem")
            write_compile_log("009-kqueue-linux_platform.json", "linux_platform", target_dir=kqueue_cmd_dir)
            write_compile_log("013-kqueue-linux_vnode.json", "linux_vnode", target_dir=kqueue_cmd_dir)
            write_compile_log("014-kqueue-linux_write.json", "linux_write", target_dir=kqueue_cmd_dir)
            write_compile_log("015-kqueue-linux_read.json", "linux_read", target_dir=kqueue_cmd_dir)
            write_compile_log("018-kqueue-linux_fs.json", "linux_fs", target_dir=kqueue_cmd_dir)
            write_compile_log("019-kqueue-common_filter.json", "common_filter", target_dir=kqueue_cmd_dir)
            write_compile_log("021-kqueue-common_map.json", "common_map", target_dir=kqueue_cmd_dir)
            write_compile_log("023-kqueue-common_kqueue.json", "common_kqueue", target_dir=kqueue_cmd_dir)
            write_compile_log("014-base-kernel_init.json", "kernel_init")
            write_compile_log("015-base-spawnattr.json", "spawnattr")
            write_compile_log("016-base-spawn_ports.json", "spawn_ports")
            write_compile_log("006-base-pthread_compat.json", "pthread_compat")
            write_compile_log("017-base-workqueue.json", "workqueue")
            write_compile_log("019-base-workloop.json", "workloop")
            write_compile_log("026-base-anonymous_vm.json", "anonymous_vm")
            write_compile_log("054-kernel-filesystem.json", "filesystem", ["-DXSIM_FILESYSTEM_IDENTITY"])
            write_compile_log("055-kernel-filesystem_identity.json", "filesystem_identity", ["-DXSIM_FILESYSTEM_IDENTITY"])
            write_compile_log(
                "056-kernel-filesystem_private_dispatch.json",
                "filesystem_private_dispatch",
                ["-DXSIM_FILESYSTEM_IDENTITY"],
            )
            write_compile_log("057-kernel-interpose-host.json", "filesystem_api_interpose", ["-DXSIM_DISABLE_PUBLIC_INTERPOSE"])
            write_compile_log("058-kernel-interpose-sim.json", "filesystem_api_interpose", ["-DXSIM_SIMULATOR_PUBLIC"])

            base_objs = [
                f"/old/objects/{n}"
                for n in (
                    "anonymous_vm.o",
                    "kqueue/common_map.o",
                    "kqueue/common_filter.o",
                    "kqueue/common_kqueue.o",
                    "kqueue/linux_fs.o",
                    "kqueue/linux_platform.o",
                    "kqueue/linux_read.o",
                    "kqueue/linux_vnode.o",
                    "kqueue/linux_write.o",
                    "filesystem.o",
                    "kernel_init.o",
                    "spawnattr.o",
                    "spawn_ports.o",
                    "pthread_compat.o",
                    "workqueue.o",
                    "workloop.o",
                    "voucher.o",
                )
            ]
            (cmd_dir / "053-base-link.json").write_text(
                json.dumps(
                    {
                        "command": [
                            "ld64.lld",
                            "-L/old/adapters",
                            "-dylib",
                            "-o",
                            "/old/linked.dylib",
                            *base_objs,
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (cmd_dir / "070-kernel-link-libxsim_kernel.dylib.json").write_text(
                json.dumps(
                    {
                        "command": [
                            "ld64.lld",
                            "-L/old/adapters",
                            "-weak_library",
                            "/old/adapters/libxsim_kernel_base.dylib",
                            "-o",
                            "/old/adapters/libxsim_kernel.dylib",
                            "/old/adapters/work/kernel/filesystem.o",
                            "/old/adapters/work/kernel/filesystem_identity.o",
                            "/old/adapters/work/kernel/filesystem_private_dispatch.o",
                            "/old/adapters/work/kernel/interpose-host.o",
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (cmd_dir / "071-kernel-link-libxsim_kernel_sim.dylib.json").write_text(
                json.dumps(
                    {
                        "command": [
                            "ld64.lld",
                            "-L/old/adapters",
                            "-weak_library",
                            "/old/adapters/work/kernel/libxsim_kernel_base_sim-platform1.dylib",
                            "-o",
                            "/old/adapters/libxsim_kernel_sim.dylib",
                            "/old/adapters/work/kernel/filesystem.o",
                            "/old/adapters/work/kernel/filesystem_identity.o",
                            "/old/adapters/work/kernel/filesystem_private_dispatch.o",
                            "/old/adapters/work/kernel/interpose-sim.o",
                        ]
                    }
                ),
                encoding="utf-8",
            )

            recorded_cmds: list[list[str]] = []

            def fake_run(cmd: list[str], cwd: Path = REPO_ROOT) -> dict:
                recorded_cmds.append(list(cmd))
                out_path = Path(cmd[cmd.index("-o") + 1])
                out_path.write_bytes(f"built:{out_path.name}".encode())
                return {"command": cmd, "cwd": str(cwd), "exit_code": 0, "elapsed_seconds": 0.01}

            with (
                mock.patch.object(wave3, "_run_cmd", side_effect=fake_run),
                mock.patch.object(wave3, "set_platform"),
            ):
                outputs, records = wave3.build_kernel_adapters(
                    v1_base=v1_base,
                    work_dir=work_dir,
                    repo_root=REPO_ROOT,
                    extra_defines={
                        "*": ("-DXSIM_GLOBAL_FLAG=1",),
                        "filesystem": ("-DXSIM_FS_BASE_TEST=1",),
                        "kernel_filesystem": ("-DXSIM_BULK_SEEK=test_seek",),
                    },
                )

            self.assertEqual(set(outputs), set(wave3.ADAPTER_DYLIB_NAMES))
            base_fs_cmd = records["compile_filesystem"]["command"]
            self.assertEqual(base_fs_cmd[base_fs_cmd.index("-c") + 1], str(work_dir / "filesystem.c"))
            self.assertEqual(base_fs_cmd[base_fs_cmd.index("-o") + 1], str(work_dir / "filesystem.o"))
            self.assertNotIn("-DXSIM_FILESYSTEM_IDENTITY", base_fs_cmd)
            self.assertIn("-DXSIM_GLOBAL_FLAG=1", base_fs_cmd)
            self.assertIn("-DXSIM_FS_BASE_TEST=1", base_fs_cmd)
            self.assertIn(str(REPO_ROOT / "native"), base_fs_cmd)

            kern_fs_cmd = records["compile_kernel_filesystem"]["command"]
            self.assertEqual(kern_fs_cmd[kern_fs_cmd.index("-c") + 1], str(work_dir / "filesystem.c"))
            self.assertEqual(kern_fs_cmd[kern_fs_cmd.index("-o") + 1], str(work_dir / "kernel_filesystem.o"))
            self.assertIn("-DXSIM_FILESYSTEM_IDENTITY", kern_fs_cmd)
            self.assertIn("-DXSIM_BULK_SEEK=test_seek", kern_fs_cmd)
            self.assertIn(str(REPO_ROOT / "native"), kern_fs_cmd)

            kern_id_cmd = records["compile_kernel_filesystem_identity"]["command"]
            self.assertEqual(
                kern_id_cmd[kern_id_cmd.index("-c") + 1],
                str(REPO_ROOT / "native/filesystem_identity.c"),
            )
            self.assertEqual(
                kern_id_cmd[kern_id_cmd.index("-o") + 1],
                str(work_dir / "kernel_filesystem_identity.o"),
            )
            self.assertIn(wave3.FILESYSTEM_IDENTITY_CACHE_DEFINE, kern_id_cmd)
            self.assertIn(str(REPO_ROOT / "native"), kern_id_cmd)

            base_link_cmd = records["link_base"]["command"]
            self.assertIn(str(work_dir / "common_map.o"), base_link_cmd)
            self.assertIn(str(work_dir / "common_filter.o"), base_link_cmd)
            self.assertIn(str(work_dir / "common_kqueue.o"), base_link_cmd)
            self.assertIn(str(work_dir / "linux_fs.o"), base_link_cmd)
            self.assertIn(str(work_dir / "linux_platform.o"), base_link_cmd)
            self.assertIn(str(work_dir / "linux_read.o"), base_link_cmd)
            self.assertIn(str(work_dir / "linux_vnode.o"), base_link_cmd)
            self.assertIn(str(work_dir / "linux_write.o"), base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/common_map.o", base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/common_filter.o", base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/common_kqueue.o", base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/linux_fs.o", base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/linux_platform.o", base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/linux_read.o", base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/linux_vnode.o", base_link_cmd)
            self.assertNotIn("/old/objects/kqueue/linux_write.o", base_link_cmd)
            self.assertIn(str(work_dir / "filesystem.o"), base_link_cmd)
            self.assertIn(str(work_dir / "pthread_compat.o"), base_link_cmd)
            self.assertIn(str(work_dir / "spawnattr.o"), base_link_cmd)
            self.assertIn(str(work_dir / "spawn_ports.o"), base_link_cmd)
            self.assertNotIn("/old/objects/filesystem.o", base_link_cmd)
            self.assertNotIn("/old/objects/pthread_compat.o", base_link_cmd)
            self.assertNotIn("/old/objects/spawnattr.o", base_link_cmd)
            self.assertNotIn("/old/objects/spawn_ports.o", base_link_cmd)

            for link_key, expected_interpose in (
                ("link_kernel", "kernel_interpose_host.o"),
                ("link_kernel_sim", "kernel_interpose_sim.o"),
            ):
                lcmd = records[link_key]["command"]
                self.assertIn(str(work_dir / "kernel_filesystem.o"), lcmd)
                self.assertIn(str(work_dir / "kernel_filesystem_identity.o"), lcmd)
                self.assertIn(str(work_dir / "kernel_dispatch.o"), lcmd)
                self.assertIn(str(work_dir / expected_interpose), lcmd)
                self.assertNotIn("/old/adapters/work/kernel/filesystem.o", lcmd)
                self.assertNotIn("/old/adapters/work/kernel/filesystem_identity.o", lcmd)
                self.assertNotIn("/old/adapters/work/kernel/filesystem_private_dispatch.o", lcmd)
                self.assertNotIn("/old/adapters/work/kernel/interpose-host.o", lcmd)
                self.assertNotIn("/old/adapters/work/kernel/interpose-sim.o", lcmd)

            with self.assertRaisesRegex(ValueError, "Unknown unit"):
                wave3.build_kernel_adapters(
                    v1_base=v1_base,
                    work_dir=root / "work-bad",
                    repo_root=REPO_ROOT,
                    extra_defines={"bogus_unit": ("-DFOO",)},
                )

    def test_assemble_bundle_controller_from_repo_overlays_tools_without_pycache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            client_bundle, v1, step6d, new_dserver, receipt, adapters = self._build_synthetic_bundle_inputs(root)
            (v1 / "controller/tools/prepare_clean_boot.py").write_text("# stale controller\n", encoding="utf-8")
            (v1 / "controller/xsim").mkdir(parents=True)
            (v1 / "controller/xsim/keep.py").write_text("# keep xsim\n", encoding="utf-8")

            fake_repo = root / "repo"
            (fake_repo / "tools/__pycache__").mkdir(parents=True)
            (fake_repo / "tools/__pycache__/prepare_clean_boot.cpython-312.pyc").write_bytes(b"pyc")
            (fake_repo / "tools/stale.pyc").write_bytes(b"pyc")
            (fake_repo / "tools/prepare_clean_boot.py").write_text("# updated repo tool\n", encoding="utf-8")
            (fake_repo / "tools/new_wave5_tool.py").write_text("# wave5\n", encoding="utf-8")

            out_default = root / "out-default/b-fix"
            out_repo = root / "out-repo/b-fix"
            with mock.patch.object(wave3, "REPO_ROOT", fake_repo):
                _, man_default = wave3.assemble_bundle(
                    bundle_dir=out_default,
                    client_bundle=client_bundle,
                    v1_base=v1,
                    step6d_parent=step6d,
                    darlingserver=new_dserver,
                    receipt_path=receipt,
                    adapter_outputs=adapters,
                    adapter_records={"compile_workloop": {"command": ["clang-19", "-O2"]}},
                    controller_from_repo=False,
                )
                _, man_repo = wave3.assemble_bundle(
                    bundle_dir=out_repo,
                    client_bundle=client_bundle,
                    v1_base=v1,
                    step6d_parent=step6d,
                    darlingserver=new_dserver,
                    receipt_path=receipt,
                    adapter_outputs=adapters,
                    adapter_records={"compile_workloop": {"command": ["clang-19", "-O2"]}},
                    controller_from_repo=True,
                )

            self.assertFalse(man_default["controller_from_repo"])
            self.assertEqual(
                (out_default / "controller/tools/prepare_clean_boot.py").read_text(encoding="utf-8"),
                "# stale controller\n",
            )
            self.assertFalse((out_default / "controller/tools/new_wave5_tool.py").exists())

            self.assertTrue(man_repo["controller_from_repo"])
            snap_repo = json.loads((out_repo / "provider/snapshot.json").read_text(encoding="utf-8"))
            self.assertTrue(snap_repo["controller_from_repo"])
            self.assertEqual(snap_repo["composition"]["controller_tools_override"], str(fake_repo / "tools"))
            self.assertEqual(
                (out_repo / "controller/tools/prepare_clean_boot.py").read_text(encoding="utf-8"),
                "# updated repo tool\n",
            )
            self.assertEqual(
                (out_repo / "controller/tools/new_wave5_tool.py").read_text(encoding="utf-8"),
                "# wave5\n",
            )
            self.assertEqual(
                (out_repo / "controller/xsim/keep.py").read_text(encoding="utf-8"),
                "# keep xsim\n",
            )
            self.assertFalse((out_repo / "controller/tools/__pycache__").exists())
            self.assertFalse((out_repo / "controller/tools/stale.pyc").exists())

    def test_validate_composition_quiet_os_log_and_mapdb_batch_helpers(self) -> None:
        from tools import measure_display_mapdb as mapdb

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime_root = root / "rt"
            runtime_root.mkdir()
            for cfg_name, labels, host_init in (
                ("configuration", mapdb.SERVICE_LABELS, "0"),
                ("ui-configuration", mapdb.UI_LABELS, "1"),
            ):
                cdir = root / cfg_name
                (cdir / "jobs").mkdir(parents=True)
                generated_files = {}
                for label in labels:
                    p = cdir / "jobs" / f"{label}.plist"
                    p.write_bytes(
                        plistlib.dumps(
                            {
                                "Label": label,
                                "EnvironmentVariables": {
                                    "DYLD_INSERT_LIBRARIES": "/usr/lib/fake.dylib",
                                    "XSIM_RUNTIME_HOST_INIT": host_init,
                                },
                            }
                        )
                    )
                    generated_files[f"jobs/{label}.plist"] = mapdb.sha(p)
                (cdir / "manifest.json").write_text(
                    json.dumps({"runtime_root": str(runtime_root), "generated_files": generated_files}),
                    encoding="utf-8",
                )

            with (
                mock.patch.object(mapdb, "ROOT", root),
                mock.patch.dict(os.environ, {}, clear=True),
            ):
                with self.assertRaises(KeyError):
                    mapdb.validate_composition()

            with (
                mock.patch.object(mapdb, "ROOT", root),
                mock.patch.dict(os.environ, {"XSIM_QUIET_OS_LOG": "1"}, clear=True),
            ):
                mapdb.validate_composition()

            # Verify _INSTALL_PROVIDERS_SCRIPT copies only missing/mismatched files and enforces modes.
            snap_dir = root / "snap"
            inst_dir = root / "installed"
            snap_dir.mkdir()
            inst_dir.mkdir()
            (snap_dir / "darlingserver").write_bytes(b"srv-bytes")
            (snap_dir / "libsystem_kernel.dylib").write_bytes(b"kern-bytes")
            (snap_dir / "libxsim_kernel_sim.dylib").write_bytes(b"sim-skip")
            (inst_dir / "darlingserver").write_bytes(b"srv-bytes")
            (inst_dir / "darlingserver").chmod(0o644)
            report = {
                "files": {
                    "darlingserver": {
                        "snapshot": str(snap_dir / "darlingserver"),
                        "installed_path": str(inst_dir / "darlingserver"),
                        "sha256": mapdb.sha(snap_dir / "darlingserver"),
                    },
                    "libsystem_kernel.dylib": {
                        "snapshot": str(snap_dir / "libsystem_kernel.dylib"),
                        "installed_path": str(inst_dir / "libsystem_kernel.dylib"),
                        "sha256": mapdb.sha(snap_dir / "libsystem_kernel.dylib"),
                    },
                    "libxsim_kernel_sim.dylib": {
                        "snapshot": str(snap_dir / "libxsim_kernel_sim.dylib"),
                        "installed_path": str(inst_dir / "libxsim_kernel_sim.dylib"),
                        "sha256": mapdb.sha(snap_dir / "libxsim_kernel_sim.dylib"),
                    },
                }
            }
            report_path = root / "installed-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-c", mapdb._INSTALL_PROVIDERS_SCRIPT, str(report_path)],
                capture_output=True,
                text=True,
                check=True,
            )
            install_summary = json.loads(proc.stdout)
            self.assertEqual(install_summary["skipped"], ["darlingserver"])
            self.assertEqual(install_summary["copied"], ["libsystem_kernel.dylib"])
            self.assertEqual((inst_dir / "darlingserver").stat().st_mode & 0o777, 0o555)
            self.assertEqual((inst_dir / "libsystem_kernel.dylib").stat().st_mode & 0o777, 0o444)
            self.assertFalse((inst_dir / "libxsim_kernel_sim.dylib").exists())

    def test_mapdb_execute_batches_provider_install_and_private_mounts(self) -> None:
        from tools import measure_display_mapdb as mapdb
        from tools import run_display_host_services as host_services

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            root.mkdir()
            snap_dir = root / "provider"
            snap_dir.mkdir()
            (snap_dir / "darlingserver").write_bytes(b"srv")
            (snap_dir / "darlingserver").chmod(0o555)
            (snap_dir / "snapshot.json").write_text(
                json.dumps({"files": {"darlingserver": mapdb.sha(snap_dir / "darlingserver")}}),
                encoding="utf-8",
            )
            for f in snap_dir.iterdir():
                if f.name != "darlingserver":
                    f.chmod(0o444)
            snap_dir.chmod(0o555)
            try:
                (root / "receiving.json").write_text(
                    json.dumps({"provider_sha256": mapdb.sha(snap_dir / "snapshot.json")}),
                    encoding="utf-8",
                )
                (root / "installed-report.json").write_text(
                    json.dumps(
                        {
                            "files": {
                                "darlingserver": {
                                    "snapshot": str(snap_dir / "darlingserver"),
                                    "installed_path": "/usr/bin/darlingserver",
                                    "sha256": mapdb.sha(snap_dir / "darlingserver"),
                                }
                            }
                        }
                    ),
                    encoding="utf-8",
                )
                cfg = root / "configuration"
                cfg.mkdir()
                (cfg / "environment.json").write_text(
                    json.dumps(
                        {
                            "IPHONE_SIMULATOR_ROOT": "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/fixed/overlay",
                            "XPC_SIMULATOR_LAUNCHD_NAME": "org.xsim.test",
                            "HOME": "/Volumes/SystemRoot/tmp/home",
                            "SIMULATOR_ROOT": "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/fixed/overlay",
                        }
                    ),
                    encoding="utf-8",
                )
                (cfg / "manifest.json").write_text(
                    json.dumps(
                        {
                            "runtime_applications": {
                                "kind": "read-only-directory-bind",
                                "options": ["bind", "ro"],
                                "source": "/rt/Applications",
                                "target": "/old/Applications",
                            },
                            "fixed_overlay": {
                                "source": str(mapdb.BASE / "owned/overlay"),
                                "target": "/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r8/overlay",
                            },
                        }
                    ),
                    encoding="utf-8",
                )
                build_out = root / "build"
                (build_out / "helpers").mkdir(parents=True)
                for h in ("bootstrap-host-rendezvous", "bootstrap-numeric-exec"):
                    (build_out / "helpers" / h).write_bytes(b"h")
                    (build_out / "helpers" / h).chmod(0o555)
                (build_out / "helpers/snapshot.json").write_text(
                    json.dumps(
                        {
                            "files": {
                                h: mapdb.sha(build_out / "helpers" / h)
                                for h in ("bootstrap-host-rendezvous", "bootstrap-numeric-exec")
                            }
                        }
                    ),
                    encoding="utf-8",
                )
                for f in (build_out / "helpers").iterdir():
                    if f.name == "snapshot.json":
                        f.chmod(0o444)
                (build_out / "helpers").chmod(0o555)
                val_dir = build_out / "validators"
                val_dir.mkdir()
                (val_dir / "bindings.json").write_text("[]", encoding="utf-8")

                recorded: list[tuple[str, list[str]]] = []

                def fake_command(label, argv, timeout=120, check=True):
                    recorded.append((label, list(map(str, argv))))
                    if label == "entry":
                        (root / "entry.stdout").write_text(json.dumps({"server": [], "originals": []}))
                    elif label == "install-providers":
                        (root / "candidate/startup-completed").parent.mkdir(parents=True, exist_ok=True)
                        (root / "candidate/startup-completed").touch()
                    elif label == "candidate-installed":
                        (root / "candidate-installed.stdout").write_text(json.dumps({"server": [{"pid": 4321}]}))
                    elif label == "stop-candidate":
                        (root / "candidate/final.json").write_text("{}")
                    return 0

                class FakeServices:
                    def __init__(self, out, prefix=None):
                        self.readiness_errors = []
                        self.jobs = []

                    def start(self):
                        pass

                    def close(self):
                        pass

                class FakePopen:
                    def __init__(self, *a, **kw):
                        (root / "observer-ready").touch()

                    def poll(self):
                        return None

                    def wait(self, timeout=None):
                        return 0

                (root / "bridge-identity.json").write_text(json.dumps({"pid": 999999, "birth": "1"}))
                (root / "finish").touch()
                with (
                    mock.patch.dict(
                        os.environ,
                        {"XSIM_BUILD_OUTPUT": str(build_out)},
                        clear=False,
                    ),
                    mock.patch.object(mapdb, "ROOT", root),
                    mock.patch.object(mapdb, "ENUMERATION_MODE", True),
                    mock.patch.object(mapdb, "validate_composition"),
                    mock.patch.object(mapdb, "command", side_effect=fake_command),
                    mock.patch.object(mapdb, "launch_helpers", return_value=("/h1", "/h2")),
                    mock.patch.object(mapdb.owner, "host_start_bridge"),
                    mock.patch.object(mapdb.owner, "identity", return_value={"birth": "1"}),
                    mock.patch.object(mapdb.os, "kill"),
                    mock.patch.object(mapdb.subprocess, "Popen", side_effect=FakePopen),
                    mock.patch.object(host_services, "Services", FakeServices),
                    mock.patch("tools.build_validation_payload.bind_commands", return_value=[["mount", "--bind", "/v", "/t"]]),
                ):
                    mapdb.execute()

                labels = [lbl for lbl, _ in recorded]
                self.assertIn("install-providers", labels)
                self.assertIn("mount-private-namespace", labels)
                self.assertFalse(any(lbl.startswith("install-") and lbl != "install-providers" for lbl in labels))
                self.assertFalse(any(lbl.startswith(("validator-bind-", "private-view-host", "private-view-runtime", "fixed-overlay-", "applications-bind-")) for lbl in labels))
                mount_argv = dict(recorded)["mount-private-namespace"]
                self.assertIn("nsenter", mount_argv)
                mount_cmds = json.loads(mount_argv[-1])
                self.assertEqual(mount_cmds[0], ["mount", "--bind", "/v", "/t"])
                self.assertEqual(mount_cmds[-2][:3], ["mount", "--no-canonicalize", "--bind"])
                self.assertEqual(mount_cmds[-1][:3], ["mount", "--no-canonicalize", "-o"])
                self.assertTrue(all(cmd[0] == "mount" for cmd in mount_cmds))
            finally:
                snap_dir.chmod(0o755)
                for f in snap_dir.iterdir():
                    f.chmod(0o644)
                (build_out / "helpers").chmod(0o755)
                for f in (build_out / "helpers").iterdir():
                    f.chmod(0o644)

    @unittest.skipUnless(
        LIVE_V1.is_dir() and shutil.which("clang-19") and shutil.which("ld64.lld") and shutil.which("llvm-nm-19"),
        "v1/b1 or LLVM toolchain unavailable",
    )
    def test_build_kernel_adapters_real_toolchain_compiles_filesystem_and_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "adapters-work"
            outputs, records = wave3.build_kernel_adapters(
                v1_base=LIVE_V1,
                work_dir=work_dir,
                repo_root=REPO_ROOT,
            )
            self.assertIn("compile_filesystem", records)
            self.assertIn("compile_kernel_filesystem", records)
            self.assertTrue((work_dir / "filesystem.o").is_file())
            self.assertTrue((work_dir / "kernel_filesystem.o").is_file())
            for name, path in outputs.items():
                self.assertTrue(path.is_file(), name)
            base_syms = subprocess.check_output(
                ["llvm-nm-19", str(outputs["libxsim_kernel_base.dylib"])],
                text=True,
            )
            self.assertIn("_xsim_sys_fileport_makefd", base_syms)
            self.assertIn("_xsim_workloop_setup", base_syms)
            kern_syms = subprocess.check_output(
                ["llvm-nm-19", str(outputs["libxsim_kernel.dylib"])],
                text=True,
            )
            self.assertIn("_xsim_filesystem_identity", kern_syms)
            sim_syms = subprocess.check_output(
                ["llvm-nm-19", str(outputs["libxsim_kernel_sim.dylib"])],
                text=True,
            )
            for sym in (
                "_xsim_identity_fsgetpath",
                "_xsim_identity_public_fsgetpath",
                "_xsim_identity_public_statx_np",
                "_xsim_identity_public_lstatx_np",
                "_xsim_identity_public_fstatx_np",
            ):
                self.assertIn(sym, sim_syms)

    def test_filesystem_identity_cache_behavior(self) -> None:
        harness = r"""
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "filesystem_identity.h"

static uint64_t mock_mount_id[8];
static uint64_t mock_f_type[8];
static int mock_statfs_rc[8];
static uint32_t mock_rpc_low[8];
static uint32_t mock_rpc_high[8];
static int mock_rpc_calls = 0;
static int mock_syscalls = 0;
static uint64_t mock_epoch = 0x1122334455667788ULL;

int __linux_syscall(int nr, long a1, long a2, long a3, long a4, long a5, long a6) {
    (void)a2;
    (void)a3;
    (void)a4;
    (void)a6;
    mock_syscalls++;
    int fd = (int)a1;
    if (nr == 332) {
        if (fd < 0 || fd >= 8) return -9;
        uint32_t *mask = (uint32_t *)(uintptr_t)a5;
        uint64_t *mnt_id = (uint64_t *)((uintptr_t)a5 + 144U);
        *mask = 0x4000U;
        *mnt_id = mock_mount_id[fd];
        return 0;
    }
    if (nr == 138) {
        if (fd < 0 || fd >= 8) return -9;
        if (mock_statfs_rc[fd] != 0) return mock_statfs_rc[fd];
        uint64_t *fs = (uint64_t *)(uintptr_t)a2;
        fs[0] = mock_f_type[fd];
        return 0;
    }
    return -38;
}

int xsim_filesystem_identity_rpc(int fd, uint64_t expected, uint64_t *observed, uint32_t *low, uint32_t *high) {
    (void)expected;
    mock_rpc_calls++;
    if (fd < 0 || fd >= 8) return -9;
    if (mock_statfs_rc[fd] != 0) return -5;
    *observed = mock_epoch;
    *low = mock_rpc_low[fd];
    *high = mock_rpc_high[fd];
    return 0;
}

int main(void) {
    mock_mount_id[3] = 0x80000001ULL;
    mock_f_type[3] = 0x794c7630ULL;
    mock_rpc_low[3] = 10;
    mock_rpc_high[3] = 0x11223344U;

    mock_mount_id[4] = 0x80000002ULL;
    mock_f_type[4] = 0x9123683eULL;
    mock_rpc_low[4] = 20;
    mock_rpc_high[4] = 0x11223344U;

    uint32_t pair[2] = {0, 0};
    /* 5. NULL pair returns -14 without calling syscalls or RPC. */
    assert(xsim_filesystem_identity(3, 0) == -14);
    assert(mock_syscalls == 0);
    assert(mock_rpc_calls == 0);

    /* 1. First call misses and populates cache. */
    assert(xsim_filesystem_identity(3, pair) == 0);
    assert(pair[0] == 10 && pair[1] == 0x11223344U);
    assert(mock_rpc_calls == 1);

    /* 2. Second call with same mount_id + matching f_type hits cache. */
    pair[0] = pair[1] = 0;
    assert(xsim_filesystem_identity(3, pair) == 0);
    assert(pair[0] == 10 && pair[1] == 0x11223344U);
    assert(mock_rpc_calls == 1);

    /* 3. Different mount_id misses, then hits independently. */
    pair[0] = pair[1] = 0;
    assert(xsim_filesystem_identity(4, pair) == 0);
    assert(pair[0] == 20 && pair[1] == 0x11223344U);
    assert(mock_rpc_calls == 2);
    pair[0] = pair[1] = 0;
    assert(xsim_filesystem_identity(4, pair) == 0);
    assert(pair[0] == 20 && pair[1] == 0x11223344U);
    assert(mock_rpc_calls == 2);

    /* 4a. f_type mismatch bypasses cache and falls through to RPC. */
    mock_f_type[3] = 0x65735546ULL;
    mock_rpc_low[3] = 30;
    pair[0] = pair[1] = 0;
    assert(xsim_filesystem_identity(3, pair) == 0);
    assert(pair[0] == 30 && pair[1] == 0x11223344U);
    assert(mock_rpc_calls == 3);

    /* 4b. Dead FUSE (fstatfs -> -EIO = -5) bypasses cache and falls through to RPC error. */
    mock_statfs_rc[3] = -5;
    pair[0] = pair[1] = 99;
    assert(xsim_filesystem_identity(3, pair) == -5);
    assert(mock_rpc_calls == 4);
    assert(pair[0] == 99 && pair[1] == 99);
    return 0;
}
"""
        cc = shutil.which("cc") or shutil.which("clang-19")
        if not cc:
            self.skipTest("No C compiler available")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            harness_c = root / "harness.c"
            out_bin = root / "harness"
            harness_c.write_text(harness, encoding="utf-8")
            subprocess.run(
                [
                    cc,
                    "-std=c11",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-DXSIM_FILESYSTEM_IDENTITY_CACHE",
                    "-I",
                    str(REPO_ROOT / "native"),
                    str(REPO_ROOT / "native/filesystem_identity.c"),
                    str(harness_c),
                    "-o",
                    str(out_bin),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run([str(out_bin)], check=True, capture_output=True, text=True)

    def test_kqueue_map_fast_behavior(self) -> None:
        harness = r"""
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

struct map;
struct map *map_new(size_t);
int map_insert(struct map *, int, void *);
int map_remove(struct map *, int, void *);
int map_replace(struct map *, int, void *, void *);
void *map_lookup(struct map *, int);
void *map_delete(struct map *, int);
void map_free(struct map *);
void map_foreach(struct map *, void (*cb)(int, void *, void *), void *);

struct visit_log {
    int idxs[16];
    void *ptrs[16];
    size_t count;
    int delete_inside;
    struct map *m;
};

static void record_cb(int idx, void *val, void *priv) {
    struct visit_log *log = (struct visit_log *)priv;
    assert(log->count < 16U);
    log->idxs[log->count] = idx;
    log->ptrs[log->count] = val;
    log->count++;
    if (log->delete_inside == idx) {
        assert(map_delete(log->m, idx) == val);
    }
}

struct thread_arg {
    struct map *m;
    int base_fd;
    int stride;
};

static void *stress_worker(void *argp) {
    struct thread_arg *arg = (struct thread_arg *)argp;
    for (int round = 0; round < 50; round++) {
        for (int k = 0; k < 16; k++) {
            int idx = arg->base_fd + k * arg->stride;
            void *p = (void *)(uintptr_t)(0x100000ULL + (unsigned long long)idx);
            assert(map_insert(arg->m, idx, p) == 0);
            assert(map_lookup(arg->m, idx) == p);
        }
        struct visit_log noop = {.count = 0, .delete_inside = -1, .m = arg->m};
        /* Also test concurrent foreach while peers insert/delete. */
        (void)noop;
        for (int k = 0; k < 16; k++) {
            int idx = arg->base_fd + k * arg->stride;
            void *p = (void *)(uintptr_t)(0x100000ULL + (unsigned long long)idx);
            if (k & 1) {
                assert(map_remove(arg->m, idx, p) == 0);
            } else {
                assert(map_delete(arg->m, idx) == p);
            }
            assert(map_lookup(arg->m, idx) == NULL);
        }
    }
    return NULL;
}

static void noop_cb(int idx, void *val, void *priv) {
    (void)idx;
    (void)val;
    int *hits = (int *)priv;
    (*hits)++;
}

int main(void) {
    struct map *empty = map_new(0);
    assert(empty != NULL);
    assert(map_insert(empty, 0, (void *)1) == -1);
    assert(map_lookup(empty, 0) == NULL);
    assert(map_delete(empty, 0) == (void *)-1);
    map_foreach(empty, noop_cb, NULL);
    map_free(empty);

    const size_t cap = 524288U;
    struct map *m = map_new(cap);
    assert(m != NULL);

    /* Out-of-bounds guards including cap exact off-by-one and negatives. */
    assert(map_insert(m, -1, (void *)0x1) == -1);
    assert(map_insert(m, (int)cap, (void *)0x1) == -1);
    assert(map_lookup(m, -1) == NULL);
    assert(map_lookup(m, (int)cap) == NULL);
    assert(map_remove(m, (int)cap, (void *)0x1) == -1);
    assert(map_replace(m, (int)cap, (void *)0x1, (void *)0x2) == -1);
    assert(map_delete(m, -1) == (void *)-1);
    assert(map_delete(m, (int)cap) == (void *)-1);

    const int idxs[] = {0, 3, 63, 64, 4095, 4096, 123456, 524287};
    const size_t n = sizeof(idxs) / sizeof(idxs[0]);
    for (size_t i = 0; i < n; i++) {
        void *p = (void *)(uintptr_t)(0x2000ULL + i * 8ULL);
        assert(map_insert(m, idxs[i], p) == 0);
        assert(map_insert(m, idxs[i], p) == -1);
        assert(map_lookup(m, idxs[i]) == p);
    }

    /* Replace and wrong-old-value remove/replace checks. */
    assert(map_replace(m, 4095, (void *)0x9999, (void *)0x8888) == -1);
    assert(map_replace(m, 4095, (void *)(uintptr_t)(0x2000ULL + 4U * 8ULL), (void *)0xdeadbeefULL) == 0);
    assert(map_remove(m, 64, (void *)0x7777) == -1);

    struct visit_log vl = {.count = 0, .delete_inside = 4096, .m = m};
    map_foreach(m, record_cb, &vl);
    assert(vl.count == n);
    for (size_t i = 0; i < n; i++) {
        assert(vl.idxs[i] == idxs[i]);
    }
    assert(map_lookup(m, 4096) == NULL);

    /* Remove and delete remaining entries; verify sticky-bit slots yield empty foreach. */
    assert(map_remove(m, 64, (void *)(uintptr_t)(0x2000ULL + 3U * 8ULL)) == 0);
    assert(map_delete(m, 4095) == (void *)0xdeadbeefULL);
    for (size_t i = 0; i < n; i++) {
        if (idxs[i] != 64 && idxs[i] != 4095 && idxs[i] != 4096) {
            void *expected = (void *)(uintptr_t)(0x2000ULL + i * 8ULL);
            assert(map_delete(m, idxs[i]) == expected);
        }
        assert(map_lookup(m, idxs[i]) == NULL);
    }
    vl.count = 0;
    vl.delete_inside = -1;
    map_foreach(m, record_cb, &vl);
    assert(vl.count == 0);

    /* Re-insert on already-marked sticky slots + 4-thread concurrent stress. */
    pthread_t th[4];
    struct thread_arg args[4];
    for (int t = 0; t < 4; t++) {
        args[t].m = m;
        args[t].base_fd = t * 65 + 10;
        args[t].stride = 1021;
        assert(pthread_create(&th[t], NULL, stress_worker, &args[t]) == 0);
    }
    assert(map_insert(m, 500000, (void *)0x500000ULL) == 0);
    for (int iter = 0; iter < 50; iter++) {
        int hits = 0;
        map_foreach(m, noop_cb, &hits);
        assert(hits >= 1);
    }
    for (int t = 0; t < 4; t++) {
        assert(pthread_join(th[t], NULL) == 0);
    }
    assert(map_delete(m, 500000) == (void *)0x500000ULL);
    int final_hits = 0;
    map_foreach(m, noop_cb, &final_hits);
    assert(final_hits == 0);

    map_free(m);
    return 0;
}
"""
        cc = shutil.which("clang-19") or shutil.which("cc")
        if not cc:
            self.skipTest("No C compiler available")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            harness_c = root / "map_harness.c"
            out_bin = root / "map_harness"
            harness_c.write_text(harness, encoding="utf-8")
            subprocess.run(
                [
                    cc,
                    "-std=c99",
                    "-O2",
                    "-pthread",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-DXSIM_KQUEUE_MAP_HOST_TEST",
                    str(REPO_ROOT / "native/kqueue_map_fast.c"),
                    str(harness_c),
                    "-o",
                    str(out_bin),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run([str(out_bin)], check=True, capture_output=True, text=True, timeout=30)
