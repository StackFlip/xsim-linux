"""Offline and frozen-artifact verification tests for Wave 3 bundle assembly."""
from __future__ import annotations

import json
from pathlib import Path
import plistlib
import struct
import subprocess
import tempfile
import unittest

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
