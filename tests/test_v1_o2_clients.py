"""Offline unit and frozen-bundle verification tests for Wave 4 Track C -O2 client rebuild."""
from __future__ import annotations

import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unittest

from tools import build_dserver_perf_phase1 as p1
from tools import build_step6_wave3_bundle as w3
from tools import build_v1_o2_clients as o2
from tools import check_source_hooks

REPO_ROOT = Path(__file__).resolve().parent.parent
PERSONA_PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-persona-enosys.patch"
PTHREAD_CANCELED_PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-pthread-canceled.patch"
XNU_SUBMODULE = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu")
LIVE_OUT_ROOT = o2.DEFAULT_OUT_ROOT
LIVE_BO2 = LIVE_OUT_ROOT / "b-o2"
LIVE_V1 = o2.DEFAULT_V1_BASE


class V1O2ClientsUnitTests(unittest.TestCase):
    def test_rewrite_flags_make_for_o2_preserves_defines_includes_asm_and_custom_lines(self) -> None:
        sample = (
            "# CMAKE generated file: DO NOT EDIT!\n"
            "ASM_DEFINES = -DDARLING -O0\n"
            "ASM_INCLUDES = -I/src/darling/include\n"
            "ASM_FLAGS = -Wno-undef-prefix -fPIC -O0 -arch x86_64\n"
            "C_DEFINES = -DDARLING -D__MACH__ -DOPT_LEVEL=-O0\n"
            "C_INCLUDES = -I/src/darling/include -isystem /usr/lib/llvm-18/lib/clang/18/include\n"
            "C_FLAGS = -Wno-undef-prefix -O0 -g -std=gnu11 '-D__XNU_PRIVATE_EXTERN=' -fPIC\n"
            "CXX_FLAGS = -std=c++17 -include /src/darling/src/duct/include/CrashReporterClient.h -ggdb -O3\n"
            "# Custom defines: foo.c.o_DEFINES = mach_make_memory_entry_64=xsim_original_mach_make_memory_entry_64\n"
            "# Custom flags: bar.c.o_FLAGS = -O0 -DLIBC_ALIAS_PTHREAD_CANCEL\n"
        )
        rewritten = o2.rewrite_flags_make_for_o2(sample)
        lines = rewritten.splitlines()

        self.assertEqual(lines[1], "ASM_DEFINES = -DDARLING -O0")
        self.assertEqual(lines[2], "ASM_INCLUDES = -I/src/darling/include")
        self.assertEqual(lines[3], "ASM_FLAGS = -Wno-undef-prefix -fPIC -O0 -arch x86_64")
        self.assertEqual(lines[4], "C_DEFINES = -DDARLING -D__MACH__ -DOPT_LEVEL=-O0")
        self.assertEqual(lines[5], "C_INCLUDES = -I/src/darling/include -isystem /usr/lib/llvm-18/lib/clang/18/include")
        self.assertEqual(
            lines[6],
            "C_FLAGS = -Wno-undef-prefix -g -std=gnu11 '-D__XNU_PRIVATE_EXTERN=' -fPIC -O2",
        )
        self.assertEqual(
            lines[7],
            "CXX_FLAGS = -std=c++17 -include /src/darling/src/duct/include/CrashReporterClient.h -ggdb -O2",
        )
        self.assertEqual(
            lines[8],
            "# Custom defines: foo.c.o_DEFINES = mach_make_memory_entry_64=xsim_original_mach_make_memory_entry_64",
        )
        self.assertEqual(
            lines[9],
            "# Custom flags: bar.c.o_FLAGS = -O0 -DLIBC_ALIAS_PTHREAD_CANCEL",
        )

    def test_rewrite_flags_make_for_o2_strips_all_opt_variants_and_handles_empty(self) -> None:
        sample = (
            "C_FLAGS =   \n"
            "CXX_FLAGS = -O1 -Os -Oz -O2 -Ofast --optimize=0 -fno-exceptions\r\n"
        )
        rewritten = o2.rewrite_flags_make_for_o2(sample)
        self.assertEqual(
            rewritten,
            "C_FLAGS = -O2\nCXX_FLAGS = -fno-exceptions -O2\r\n",
        )

    def test_verify_o2_build_log_checks_c_cpp_and_allows_asm(self) -> None:
        good_log = (
            "cd /build/x && /usr/bin/clang -DDARLING -fPIC -O2 -c /src/darling/foo.c\n"
            "cd /build/x && /usr/bin/clang++ -std=c++17 -O2 -c /src/darling/bar.cpp\n"
            "cd /build/x && /usr/bin/clang -fPIC -c /src/darling/asm.S\n"
        )
        stats = o2.verify_o2_build_log(good_log)
        self.assertEqual(stats, {"cc_compiles": 2, "asm_compiles": 1})

        bad_o0 = "cd /build/x && /usr/bin/clang -O0 -O2 -c /src/darling/foo.c\n"
        with self.assertRaises(ValueError):
            o2.verify_o2_build_log(bad_o0)

        missing_o2 = "cd /build/x && /usr/bin/clang -fPIC -c /src/darling/foo.c\n"
        with self.assertRaises(ValueError):
            o2.verify_o2_build_log(missing_o2)

    def test_collect_target_outputs_and_rewrite_launchd_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = o2.DarlingTargetSpec("demo", "src/demo/CMakeFiles/demo.dir")
            bm_dir = root / spec.cmake_dir
            bm_dir.mkdir(parents=True)
            obj = root / "src/demo/CMakeFiles/demo.dir/a.c.o"
            lib = root / "src/demo/libdemo.a"
            missing = root / "src/demo/CMakeFiles/demo.dir/missing.c.o"
            obj.write_bytes(b"o")
            lib.write_bytes(b"a")
            (bm_dir / "build.make").write_text(
                f"src/demo/CMakeFiles/demo.dir/a.c.o: /src/a.c\n"
                f"src/demo/CMakeFiles/demo.dir/missing.c.o: /src/m.c\n"
                f"src/demo/libdemo.a: src/demo/CMakeFiles/demo.dir/a.c.o\n",
                encoding="utf-8",
            )
            found = o2.collect_target_outputs(root, (spec,))
            self.assertEqual(found, [obj, lib])
            self.assertNotIn(missing, found)

            mldr_dir = root / o2.MLDR_TARGET.cmake_dir
            mldr_dir.mkdir(parents=True)
            mldr_obj = root / "src/startup/mldr/CMakeFiles/mldr.dir/mldr.c.o"
            mldr_bin = root / "src/startup/mldr/mldr"
            mldr_obj.write_bytes(b"mo")
            mldr_bin.write_bytes(b"mldr-elf")
            (mldr_dir / "build.make").write_text(
                "src/startup/mldr/CMakeFiles/mldr.dir/mldr.c.o: /src/mldr.c\n"
                "src/startup/mldr/mldr: src/startup/mldr/CMakeFiles/mldr.dir/mldr.c.o\n",
                encoding="utf-8",
            )
            found_mldr = o2.collect_target_outputs(root, (o2.MLDR_TARGET,))
            self.assertEqual(found_mldr, [mldr_obj, mldr_bin])

            args = o2.parse_args([])
            self.assertTrue(args.rebuild_mldr)
            args_no_mldr = o2.parse_args(["--no-rebuild-mldr"])
            self.assertFalse(args_no_mldr.rebuild_mldr)
            self.assertEqual(o2.MLDR_TARGET.name, "mldr")
            self.assertEqual(o2.MLDR_TARGET.output_rel, "src/startup/mldr/mldr")

            work = root / "launchd-work"
            work.mkdir()
            recorded_compile = [
                "clang-19", "-DPLATFORM_MacOSX=1", "-O0", "-w",
                "-MD", "-MF", "/old/core.o.d", "-c", "/old/core.c", "-o", "/old/core.o",
            ]
            rewritten_c = o2._rewrite_launchd_compile(recorded_compile, work)
            self.assertIn("-O2", rewritten_c)
            self.assertNotIn("-O0", rewritten_c)
            self.assertEqual(rewritten_c[rewritten_c.index("-o") + 1], str(work / "core.o"))
            self.assertEqual(rewritten_c[rewritten_c.index("-MF") + 1], str(work / "core.o.d"))

            objs = []
            for idx in range(15):
                name = f"u{idx}.o"
                (work / name).write_bytes(b"obj")
                objs.append(f"/old/{name}")
            recorded_link = [
                "ld64.lld",
                "-L/mnt/DATA/xsim-linux-cache/v1/b1/adapters",
                "-syslibroot",
                "/mnt/DATA/xsim-linux-cache/v1/b1/darling/stage/core/usr/libexec/darling",
                "-o",
                "/old/host-launchd",
                *objs,
                "-lSystem",
                "-lbsm",
            ]
            rewritten_l = o2._rewrite_launchd_link(recorded_link, work, work / "host-launchd")
            self.assertEqual(rewritten_l[rewritten_l.index("-o") + 1], str(work / "host-launchd"))
            self.assertEqual(
                rewritten_l[rewritten_l.index("-syslibroot") + 1],
                "/mnt/DATA/xsim-linux-cache/v1/b1/darling/stage/core/usr/libexec/darling",
            )
            self.assertIn("-L/mnt/DATA/xsim-linux-cache/v1/b1/adapters", rewritten_l)
            self.assertTrue(all(str(work / f"u{idx}.o") in rewritten_l for idx in range(15)))

    def test_persona_enosys_patch_and_default_patches_wired(self) -> None:
        self.assertTrue(PERSONA_PATCH_PATH.is_file(), f"Missing {PERSONA_PATCH_PATH}")
        self.assertIn(PERSONA_PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)
        self.assertIn(PTHREAD_CANCELED_PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)
        self.assertEqual(o2.DEFAULT_PATCHES, o2.DEFAULT_KERNEL_PATCHES)

        patch_text = PERSONA_PATCH_PATH.read_text(encoding="utf-8")
        modified = re.findall(r"^\+\+\+ b/(\S+)", patch_text, re.M)
        self.assertEqual(
            modified,
            ["darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/bsd_syscall_table.c"],
        )
        self.assertIn("static long sys_persona(", patch_text)
        self.assertIn("[494] = sys_persona,", patch_text)
        self.assertIn("return -ENOSYS;", patch_text)

        if (XNU_SUBMODULE / ".git").exists():
            res = subprocess.run(
                ["git", "-C", str(XNU_SUBMODULE), "apply", "--check", str(PERSONA_PATCH_PATH)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_prepare_patched_xnu_source_and_bwrap_xnu_overlay(self) -> None:
        cmd = o2._bwrap_cmd(
            Path("/src/darling"),
            Path("/tmp/build"),
            ["make"],
            xnu_src=Path("/tmp/xnu-stage"),
        )
        darling_idx = cmd.index("/src/darling")
        xnu_idx = cmd.index("/src/darling/src/external/xnu")
        self.assertGreater(xnu_idx, darling_idx)
        self.assertEqual(cmd[xnu_idx - 2:xnu_idx + 1], ["--ro-bind", "/tmp/xnu-stage", "/src/darling/src/external/xnu"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_darling = root / "darling"
            xnu = fake_darling / "src/external/xnu"
            table_rel = "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/bsd_syscall_table.c"
            pc_rel = "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/bsdthread/pthread_canceled.c"
            cs_rel = "darling/src/libsystem_kernel/emulation/xsim/codesign.c"

            (xnu / table_rel).parent.mkdir(parents=True, exist_ok=True)
            (xnu / pc_rel).parent.mkdir(parents=True, exist_ok=True)
            (xnu / cs_rel).parent.mkdir(parents=True, exist_ok=True)

            (xnu / table_rel).write_text(
                "extern void xsim_sys_getattrlistat(void);\n"
                "extern void xsim_sys_renameatx_np(void);\n"
                "extern void xsim_sys_kqueue_workloop_ctl(void);\n"
                "#include <darling/emulation/xnu_syscall/bsd/bsd_syscall_table.h>\n"
                "\n"
                "#include <darling/emulation/xnu_syscall/bsd/impl/audit/audit_addr.h>\n"
                "#include <darling/emulation/xnu_syscall/bsd/impl/audit/audit_session_join.h>\n"
                "void* __bsd_syscall_table[600] = {\n"
                "#endif\n"
                "\t[478] = sys_bsdthread_ctl,\n"
                "\t[483] = sys_csrctl,\n"
                "\t[500] = sys_getentropy,\n"
                "\t[515] = sys_ulock_wait,\n"
                "\t[516] = sys_ulock_wake,\n"
                "};\n",
                encoding="utf-8",
            )
            (xnu / pc_rel).write_text("long sys_pthread_canceled(int action) { return -ENOSYS; }\n", encoding="utf-8")
            (xnu / cs_rel).write_text("/* old codesign */\n", encoding="utf-8")

            subprocess.run(["git", "init", "-q"], cwd=xnu, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=xnu, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=xnu, check=True)
            subprocess.run(["git", "add", "."], cwd=xnu, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=xnu, check=True)

            stage_xnu = root / "stage-xnu"
            meta = o2.prepare_patched_xnu_source(
                fake_darling,
                stage_xnu,
                patches=(PERSONA_PATCH_PATH,),
            )
            self.assertEqual(meta["patches"][0]["status"], "applied")
            self.assertEqual(
                (stage_xnu / cs_rel).read_bytes(),
                (REPO_ROOT / "native/codesign.c").read_bytes(),
            )
            self.assertIn("[494] = sys_persona,", (stage_xnu / table_rel).read_text(encoding="utf-8"))
            # Original darling_src checkout stays completely clean.
            status = subprocess.check_output(["git", "-C", str(xnu), "status", "--porcelain"], text=True)
            self.assertEqual(status, "")

            # Re-staging when patch is already applied succeeds via already_applied detection.
            subprocess.run(["git", "-C", str(xnu), "apply", str(PERSONA_PATCH_PATH)], check=True)
            meta2 = o2.prepare_patched_xnu_source(
                fake_darling,
                stage_xnu,
                patches=(PERSONA_PATCH_PATH,),
            )
            self.assertEqual(meta2["patches"][0]["status"], "already_applied")

            cmd_mldr = o2._bwrap_cmd(
                Path("/src/darling"),
                Path("/tmp/build"),
                ["make"],
                mldr_src=Path("/tmp/mldr-stage"),
            )
            self.assertIn("/src/darling/src/startup/mldr", cmd_mldr)
            m_idx = cmd_mldr.index("/src/darling/src/startup/mldr")
            self.assertEqual(cmd_mldr[m_idx - 2:m_idx + 1], ["--ro-bind", "/tmp/mldr-stage", "/src/darling/src/startup/mldr"])

            mldr_dir = fake_darling / "src/startup/mldr"
            mldr_dir.mkdir(parents=True)
            commpage_lines = [f"/* pad {i} */\n" for i in range(15)] + [
                "static const char* SIGNATURE32 = \"commpage 32-bit\";\n",
                "static const char* SIGNATURE64 = \"commpage 64-bit\";\n",
                "\n",
                "static uint64_t get_cpu_caps(void);\n",
                "\n",
                "#define CGET(p) (commpage + ((p)-_COMM_PAGE_START_ADDRESS))\n",
                "\n",
                "void commpage_setup(bool _64bit)\n",
                "{\n",
            ] + [f"/* decl {i} */\n" for i in range(24)] + [
                "\tstrcpy(signature, _64bit ? SIGNATURE64 : SIGNATURE32);\n",
                "\t*version = _COMM_PAGE_THIS_VERSION;\n",
                "\n",
                "\tncpus = (uint8_t*)CGET(_COMM_PAGE_NCPUS);\n",
                "\t*ncpus = sysconf(_SC_NPROCESSORS_CONF);\n",
                "\n",
                "\tnactivecpus = (uint8_t*)CGET(_COMM_PAGE_ACTIVE_CPUS);\n",
                "\t*nactivecpus = sysconf(_SC_NPROCESSORS_ONLN);\n",
                "\n",
                "\t// Better imprecise information than no information\n",
                "\tphyscpus = (uint8_t*)CGET(_COMM_PAGE_PHYSICAL_CPUS);\n",
                "\tlogcpus = (uint8_t*)CGET(_COMM_PAGE_LOGICAL_CPUS);\n",
                "\t*physcpus = *logcpus = *ncpus;\n",
                "\n",
            ] + [f"/* shift {i} */\n" for i in range(8)] + [
                "\tmy_caps = get_cpu_caps();\n",
                "\tif (*ncpus == 1)\n",
                "\t\tmy_caps |= kUP;\n",
                "\n",
                "\t*cpu_caps = (uint32_t) my_caps;\n",
                "\t*cpu_caps64 = my_caps;\n",
                "\n",
                "\tif (sysinfo(&si) == 0)\n",
                "\t{\n",
                "\t}\n",
                "}\n",
            ]
            (mldr_dir / "commpage.c").write_text("".join(commpage_lines), encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=mldr_dir, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=mldr_dir, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=mldr_dir, check=True)
            subprocess.run(["git", "add", "."], cwd=mldr_dir, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=mldr_dir, check=True)
            stage_mldr = root / "stage-mldr"
            mldr_meta = o2.prepare_patched_mldr_source(fake_darling, stage_mldr)
            self.assertEqual(mldr_meta["patches"][0]["status"], "applied")
            patched_commpage = (stage_mldr / "commpage.c").read_text(encoding="utf-8")
            for tok in ("conf_cpus < 1", "onln_cpus < 1", "kCache64", "kNumCPUsShift", "_COMM_PAGE_CACHE_LINESIZE", "_SC_LEVEL1_DCACHE_LINESIZE"):
                self.assertIn(tok, patched_commpage)
            self.assertEqual(subprocess.check_output(["git", "-C", str(mldr_dir), "status", "--porcelain"], text=True), "")

    def test_parse_args_kernel_patch_and_no_sync_codesign(self) -> None:
        args = o2.parse_args([])
        self.assertIsNone(args.kernel_patch)
        self.assertFalse(args.no_sync_codesign)
        custom = o2.parse_args(["--kernel-patch", str(PERSONA_PATCH_PATH), "--no-sync-codesign"])
        self.assertEqual(custom.kernel_patch, [PERSONA_PATCH_PATH])
        self.assertTrue(custom.no_sync_codesign)


@unittest.skipUnless(LIVE_BO2.is_dir() and LIVE_V1.is_dir(), "Frozen b-o2 or v1/b1 bundle not present")
class V1O2ClientsFrozenBundleTests(unittest.TestCase):
    def test_frozen_b_o2_bundle_integrity_permissions_and_shas(self) -> None:
        _, v1_manifest = p1.verify_bundle(LIVE_V1)
        snap_sha, bo2_manifest = p1.verify_bundle(LIVE_BO2)
        self.assertTrue(snap_sha)
        self.assertFalse(bo2_manifest["runtime_apple_files_modified"])
        self.assertEqual(bo2_manifest["opt_level"], "-O2")
        self.assertEqual(set(bo2_manifest["rebuilt_o2_files"]), set(o2.REBUILT_O2_FILES))
        self.assertEqual(set(bo2_manifest["files"]), set(v1_manifest["files"]))

        for name in o2.REBUILT_O2_FILES:
            self.assertNotEqual(
                bo2_manifest["files"][name],
                v1_manifest["files"][name],
                f"{name} SHA-256 unchanged vs v1/b1",
            )
        for name in v1_manifest["files"]:
            if name not in o2.REBUILT_O2_FILES:
                self.assertEqual(
                    bo2_manifest["files"][name],
                    v1_manifest["files"][name],
                    f"untouched file {name} differs from v1/b1",
                )

        provider = LIVE_BO2 / "provider"
        self.assertEqual(stat.S_IMODE(LIVE_BO2.stat().st_mode), 0o555)
        self.assertEqual(stat.S_IMODE(provider.stat().st_mode), 0o555)
        self.assertEqual(stat.S_IMODE((provider / "snapshot.json").stat().st_mode), 0o444)
        for name in bo2_manifest["files"]:
            expected_mode = 0o555 if name in w3.EXECUTABLE_PROVIDER_FILES else 0o444
            self.assertEqual(stat.S_IMODE((provider / name).stat().st_mode), expected_mode, name)

    def test_frozen_b_o2_source_hooks_and_rpc_abi(self) -> None:
        provider = LIVE_BO2 / "provider"
        rpc_abi = w3.verify_rpc_abi_alignment(provider)
        self.assertEqual(len(rpc_abi["libsystem_kernel.dylib"]), 9)

        with tempfile.TemporaryDirectory() as tmp:
            hooks_out = Path(tmp) / "hooks.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools/check_source_hooks.py"),
                    str(provider / "libsystem_kernel.dylib"),
                    str(REPO_ROOT / "tools/xsim_source_bindings.json"),
                    str(hooks_out),
                    "--libc",
                    str(provider / "libsystem_c.dylib"),
                    "--pthread",
                    str(provider / "libsystem_pthread.dylib"),
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("87/87 verified", proc.stdout)
            results = json.loads(hooks_out.read_text(encoding="utf-8"))
            self.assertEqual(len(results), 87)
            self.assertTrue(all(r["verified"] for r in results))

        kernel_img = provider / "libsystem_kernel.dylib"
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

    def test_frozen_b_o2_build_logs_and_cleanup(self) -> None:
        self.assertFalse((LIVE_OUT_ROOT / "build").exists())
        self.assertFalse((LIVE_OUT_ROOT / "host-launchd-work").exists())
        log_path = LIVE_OUT_ROOT / "logs/build-darling.log"
        self.assertTrue(log_path.is_file())
        stats = o2.verify_o2_build_log(log_path.read_text(encoding="utf-8"))
        self.assertGreater(stats["cc_compiles"], 400)

        launchd_cmds = json.loads((LIVE_OUT_ROOT / "logs/host-launchd-commands.json").read_text(encoding="utf-8"))
        compile_rows = [row for row in launchd_cmds if row["source_log"] != "030-launchd-link.json"]
        self.assertEqual(len(compile_rows), 15)
        for row in compile_rows:
            self.assertIn("-O2", row["command"])
            self.assertNotIn("-O0", row["command"])


if __name__ == "__main__":
    unittest.main()
