"""Offline unit and frozen-bundle verification tests for Wave 4 Track C -O2 client rebuild."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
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
GETATTRLISTBULK_PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-getattrlistbulk-xsim.patch"
DYLD_ADDFILESIGS_RPC_PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-dyld-addfilesigs-rpc.patch"
PROC_INFO_EXTENDED_ID_PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-proc-info-extended-id.patch"
LIBPLATFORM_FAST_STRING_PATCH_PATH = REPO_ROOT / "native/patches/darling-libplatform-fast-string.patch"
MLDR_STACK_COPY_PATCH_PATH = REPO_ROOT / "native/patches/mldr-copy-args-to-stack.patch"
XNU_SUBMODULE = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu")
LIBPLATFORM_SUBMODULE = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/libplatform")
MLDR_SRC_DIR = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/startup/mldr")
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
            fcntl_rel = "darling/src/libsystem_kernel/emulation/xsim/darling_fcntl.c"
            cs_rel = "darling/src/libsystem_kernel/emulation/xsim/codesign.c"

            (xnu / table_rel).parent.mkdir(parents=True, exist_ok=True)
            (xnu / pc_rel).parent.mkdir(parents=True, exist_ok=True)
            (xnu / cs_rel).parent.mkdir(parents=True, exist_ok=True)

            (xnu / table_rel).write_text(
                "extern void xsim_sys_setegid(void);\n"
                "extern void xsim_sys_seteuid(void);\n"
                "extern void xsim_sysctl_bootargs(void);\n"
                "extern void xsim_sys_getattrlist(void);\n"
                "extern void xsim_sys_initgroups(void);\n"
                "extern void xsim_sys_posix_spawn(void);\n"
                "extern void xsim_sysctlbyname_bootargs(void);\n"
                "extern void xsim_sys_getattrlistat(void);\n"
                "extern void xsim_sys_renameatx_np(void);\n"
                "extern void xsim_sys_kqueue_workloop_ctl(void);\n"
                "#include <darling/emulation/xnu_syscall/bsd/bsd_syscall_table.h>\n"
                "\n"
                "#include <darling/emulation/xnu_syscall/bsd/impl/audit/audit_addr.h>\n"
                "#include <darling/emulation/xnu_syscall/bsd/impl/audit/audit_session_join.h>\n"
                "void* __bsd_syscall_table[600] = {\n"
                "\t[441] = sys_guarded_open_np,\n"
                "\t[442] = sys_guarded_close_np,\n"
                "\t[443] = sys_guarded_kqueue_np,\n"
                "\t[461] = sys_getattrlistbulk,\n"
                "\t[462] = sys_clonefileat,\n"
                "\t[463] = sys_openat,\n"
                "\t[464] = sys_openat_nocancel,\n"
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
            (xnu / fcntl_rel).write_text(
                "/* Prototype adapter for Darling's statically linked dyld syscall wrapper.\n"
                " * Only file-signature commands are changed. Other operations call the original\n"
                " * wrapper through a checked trampoline. See tools/patch_darling_dyld.py.\n"
                " */\n"
                "#include \"codesign.h\"\n"
                "\n"
                "typedef long (*darling_pread)(int, void *, int, int64_t);\n"
                "typedef long (*darling_fcntl)(int, int, long);\n"
                "\n"
                "\n"
                "long xsim_fcntl(int fd, int cmd, long argument);\n"
                "\n"
                "extern long sys_pread_nocancel(int, void *, int, int64_t);\n"
                "extern long xsim_dyld_fcntl_original(int, int, long);\n"
                "\n"
                "static long read_from_darling(void *context, void *buffer, int length, int64_t offset) {\n"
                "    darling_pread read_at = sys_pread_nocancel;\n"
                "    return read_at((int)(intptr_t)context, buffer, length, offset);\n"
                "}\n"
                "\n"
                "long xsim_fcntl(int fd, int cmd, long argument) {\n"
                "    if (cmd == 83 || cmd == 97) {\n"
                "        return xsim_register_file_signature(read_from_darling, (void *)(intptr_t)fd,\n"
                "                                            (struct xsim_file_signature *)argument);\n"
                "    }\n"
                "    darling_fcntl original = xsim_dyld_fcntl_original;\n"
                "    return original(fd, cmd, argument);\n"
                "}\n",
                encoding="utf-8",
            )

            subprocess.run(["git", "init", "-q"], cwd=xnu, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=xnu, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=xnu, check=True)
            subprocess.run(["git", "add", "."], cwd=xnu, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=xnu, check=True)

            stage_xnu = root / "stage-xnu"
            meta = o2.prepare_patched_xnu_source(
                fake_darling,
                stage_xnu,
                patches=(PERSONA_PATCH_PATH, GETATTRLISTBULK_PATCH_PATH, DYLD_ADDFILESIGS_RPC_PATCH_PATH),
            )
            self.assertEqual([p["status"] for p in meta["patches"]], ["applied", "applied", "applied"])
            self.assertEqual(
                (stage_xnu / cs_rel).read_bytes(),
                (REPO_ROOT / "native/codesign.c").read_bytes(),
            )
            staged_table = (stage_xnu / table_rel).read_text(encoding="utf-8")
            self.assertIn("[494] = sys_persona,", staged_table)
            self.assertIn("extern void xsim_sys_getattrlistbulk(void);", staged_table)
            self.assertIn("[461] = xsim_sys_getattrlistbulk,", staged_table)
            self.assertIn("XSIM_DSERVER_CALLNUM_ADDFILESIGS", (stage_xnu / fcntl_rel).read_text(encoding="utf-8"))
            # Original darling_src checkout stays completely clean.
            status = subprocess.check_output(["git", "-C", str(xnu), "status", "--porcelain"], text=True)
            self.assertEqual(status, "")

            # Re-staging when patch is already applied succeeds via already_applied detection.
            subprocess.run(["git", "-C", str(xnu), "apply", str(PERSONA_PATCH_PATH)], check=True)
            subprocess.run(["git", "-C", str(xnu), "apply", str(GETATTRLISTBULK_PATCH_PATH)], check=True)
            subprocess.run(["git", "-C", str(xnu), "apply", str(DYLD_ADDFILESIGS_RPC_PATCH_PATH)], check=True)
            meta2 = o2.prepare_patched_xnu_source(
                fake_darling,
                stage_xnu,
                patches=(PERSONA_PATCH_PATH, GETATTRLISTBULK_PATCH_PATH, DYLD_ADDFILESIGS_RPC_PATCH_PATH),
            )
            self.assertEqual(
                [p["status"] for p in meta2["patches"]],
                ["already_applied", "already_applied", "already_applied"],
            )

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
            mldr_c_lines = [f"/* pad {i} */\n" for i in range(874)] + [
                "static void setup_space(struct load_results* lr, bool is_64_bit) {\n",
                *[f"/* space {i} */\n" for i in range(12)],
                "\n",
                "\tstruct rlimit limit;\n",
                "\tgetrlimit(RLIMIT_STACK, &limit);\n",
                "\t// allocate a few pages 16 pages if it's less than the limit; otherwise, allocate the limit\n",
                "\tunsigned long size = PAGE_SIZE * 16;\n",
                "\tif (limit.rlim_cur != RLIM_INFINITY && limit.rlim_cur < size) {\n",
                "\t\tsize = limit.rlim_cur;\n",
                "\t}\n",
                "}\n",
            ]
            (mldr_dir / "mldr.c").write_text("".join(mldr_c_lines), encoding="utf-8")
            stack_lines = [f"/* pad {i} */\n" for i in range(72)] + [
                "void FUNCTION_NAME(const char* filepath, struct load_results* lr)\n{\n",
                "\tconst bool nano_enabled = (lr->exec_spawn_flags & MLDR_EXEC_SPAWN_NANO) != 0;\n",
                "\tconst size_t applep_count = nano_enabled ? 5 : 4;\n",
                "\tconst size_t nano_size = nano_enabled ? sizeof(nano) : 0;\n",
                "\n",
                "#define user_long_count(_val) (((_val) + (sizeof(user_long_t) - 1)) / sizeof(user_long_t))\n",
                "\n",
                "\telfcalls_make(&_elfcalls);\n",
                "\n",
                "\t// Produce executable_path=... for applep\n",
                *[f"/* mid {i} */\n" for i in range(32)],
                "\t// `argc`-count pointers for arguments (+1 for NULL)\n",
                "\t// `envc`-count pointers for env vars (+1 for NULL)\n",
                "\t// `applep_count`-count pointers for applep arguments (already includes NULL)\n",
                "\t// space for exepath, kernfd, elfcalls and the optional Nano request\n",
                "\tsp -= 1 + 1 + (lr->argc + 1) + (lr->envc + 1) + applep_count + user_long_count(exepath_len + sizeof(EXECUTABLE_PATH) + sizeof(kernfd) + sizeof(elfcalls) + nano_size);\n",
                "\t// Align the new Nano layout without changing ordinary-image placement.\n",
                "\tif (nano_enabled)\n",
                "\t\tsp = (user_long_t*)((uintptr_t)sp & ~(uintptr_t)15);\n",
                "\n",
                "\texepath_user = (char __user*) lr->stack_top - exepath_len - sizeof(EXECUTABLE_PATH);\n",
                "\tmemcpy(exepath_user, EXECUTABLE_PATH, sizeof(EXECUTABLE_PATH)-1);\n",
                "\tmemcpy(exepath_user + sizeof(EXECUTABLE_PATH)-1, executable_path, exepath_len + 1);\n",
                "\n",
                "\tsnprintf(kernfd, sizeof(kernfd), \"kernfd=%d\", lr->kernfd);\n",
                "\tkernfd_user = exepath_user - sizeof(kernfd);\n",
                "\tmemcpy(kernfd_user, kernfd, sizeof(kernfd));\n",
                "\n",
                "#if defined(GEN_64BIT)\n",
                "\t#define POINTER_FORMAT \"%lx\"\n",
                "#elif defined(GEN_32BIT)\n",
                "\t#define POINTER_FORMAT \"%x\"\n",
                "#endif\n",
                "\n",
                "\tsnprintf(elfcalls, sizeof(elfcalls), \"elf_calls=\" POINTER_FORMAT, (unsigned long)(uintptr_t)&_elfcalls);\n",
                "\telfcalls_user = kernfd_user - sizeof(elfcalls);\n",
                "\tmemcpy(elfcalls_user, elfcalls, sizeof(elfcalls));\n",
                "\n",
                "\tapplep_contents[0] = exepath_user;\n",
                "\tapplep_contents[1] = kernfd_user;\n",
                "\tapplep_contents[2] = elfcalls_user;\n",
                "\tif (nano_enabled) {\n",
                "\t\tchar* nano_user = elfcalls_user - sizeof(nano);\n",
                "\t\tmemcpy(nano_user, nano, sizeof(nano));\n",
                "\t\tapplep_contents[3] = nano_user;\n",
                "\t\tapplep_contents[4] = NULL;\n",
                "\t} else {\n",
                "\t\tapplep_contents[3] = NULL;\n",
                "\t}\n",
                "\n",
                "\tlr->stack_top = (unsigned long) sp;\n",
                "\n",
                "\t// XXX: skip this for static executables, but we don't support them anyway...\n",
                "\tif (__put_user((user_long_t) lr->mh, sp++))\n",
                "\t{\n",
                "\t\tfprintf(stderr, \"Failed to copy mach header address to stack\\n\");\n",
                "\t\texit(1);\n",
                "\t}\n",
                "\tif (__put_user((user_long_t) lr->argc, sp++))\n",
                "\t{\n",
                "\t\tfprintf(stderr, \"Failed to copy argument count to stack\\n\");\n",
                "\t\texit(1);\n",
                "\t}\n",
                "\n",
                "\t// Fill in argv pointers\n",
                "\targv = sp;\n",
                "\tfor (int i = 0; i < lr->argc; ++i)\n",
                "\t{\n",
                "\t\tif (!lr->argv[i]) {\n",
                "\t\t\tlr->argc = i;\n",
                "\t\t\tbreak;\n",
                "\t\t}\n",
                "\t\tif (__put_user((user_long_t) lr->argv[i], argv++))\n",
                "\t\t{\n",
                "\t\t\tfprintf(stderr, \"Failed to copy an argument pointer to stack\\n\");\n",
                "\t\t\texit(1);\n",
                "\t\t}\n",
                "\t}\n",
                "\tif (__put_user((user_long_t) 0, argv++))\n",
                "\t{\n",
                "\t\tfprintf(stderr, \"Failed to null-terminate the argument pointer array\\n\");\n",
                "\t\texit(1);\n",
                "\t}\n",
                "\n",
                "\t// Fill in envp pointers\n",
                "\tenvp = argv;\n",
                "\tfor (int i = 0; i < lr->envc; ++i)\n",
                "\t{\n",
                "\t\tif (!lr->envp[i]) {\n",
                "\t\t\tlr->envc = i;\n",
                "\t\t\tbreak;\n",
                "\t\t}\n",
                "\n",
                "\t\tif (__put_user((user_long_t) lr->envp[i], envp++))\n",
                "\t\t{\n",
                "\t\t\tfprintf(stderr, \"Failed to copy an environment variable pointer to stack\\n\");\n",
                "\t\t\texit(1);\n",
                "\t\t}\n",
                "\t}\n",
                "}\n",
            ]
            (mldr_dir / "stack.c").write_text("".join(stack_lines), encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=mldr_dir, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=mldr_dir, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=mldr_dir, check=True)
            subprocess.run(["git", "add", "."], cwd=mldr_dir, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=mldr_dir, check=True)
            stage_mldr = root / "stage-mldr"
            mldr_meta = o2.prepare_patched_mldr_source(fake_darling, stage_mldr)
            self.assertEqual([p["status"] for p in mldr_meta["patches"]], ["applied", "applied"])
            patched_commpage = (stage_mldr / "commpage.c").read_text(encoding="utf-8")
            for tok in ("conf_cpus < 1", "onln_cpus < 1", "kCache64", "kNumCPUsShift", "_COMM_PAGE_CACHE_LINESIZE", "_SC_LEVEL1_DCACHE_LINESIZE"):
                self.assertIn(tok, patched_commpage)
            self.assertIn("arg_env_bytes", (stage_mldr / "mldr.c").read_text(encoding="utf-8"))
            self.assertIn("arg_env_str_bytes", (stage_mldr / "stack.c").read_text(encoding="utf-8"))
            self.assertEqual(subprocess.check_output(["git", "-C", str(mldr_dir), "status", "--porcelain"], text=True), "")

    def test_mldr_stack_copy_patch_wired_and_applies_to_checkout(self) -> None:
        self.assertTrue(MLDR_STACK_COPY_PATCH_PATH.is_file(), f"Missing {MLDR_STACK_COPY_PATCH_PATH}")
        self.assertIn(MLDR_STACK_COPY_PATCH_PATH, o2.DEFAULT_MLDR_PATCHES)
        patch_text = MLDR_STACK_COPY_PATCH_PATH.read_text(encoding="utf-8")
        self.assertIn("Insufficient stack space for argv/envp copy", patch_text)
        if MLDR_SRC_DIR.is_dir():
            with tempfile.TemporaryDirectory() as tmp:
                stage_mldr = Path(tmp) / "stage-mldr"
                meta = o2.prepare_patched_mldr_source(MLDR_SRC_DIR.parents[2], stage_mldr)
                self.assertEqual(len(meta["patches"]), len(o2.DEFAULT_MLDR_PATCHES))
                self.assertTrue(all(p["status"] in ("applied", "already_applied") for p in meta["patches"]))

    def test_dyld_addfilesigs_rpc_patch_wired_and_applies_to_checkout(self) -> None:
        self.assertTrue(DYLD_ADDFILESIGS_RPC_PATCH_PATH.is_file(), f"Missing {DYLD_ADDFILESIGS_RPC_PATCH_PATH}")
        self.assertIn(DYLD_ADDFILESIGS_RPC_PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)
        patch_text = DYLD_ADDFILESIGS_RPC_PATCH_PATH.read_text(encoding="utf-8")
        self.assertIn("XSIM_DSERVER_CALLNUM_ADDFILESIGS", patch_text)
        self.assertIn("try_dserver_addfilesigs", patch_text)
        if (XNU_SUBMODULE / ".git").exists():
            res = subprocess.run(
                ["git", "-C", str(XNU_SUBMODULE), "apply", "--check", str(DYLD_ADDFILESIGS_RPC_PATCH_PATH)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_getattrlistbulk_xsim_patch_wired_and_applies_to_checkout(self) -> None:
        self.assertTrue(GETATTRLISTBULK_PATCH_PATH.is_file(), f"Missing {GETATTRLISTBULK_PATCH_PATH}")
        self.assertIn(GETATTRLISTBULK_PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)
        patch_text = GETATTRLISTBULK_PATCH_PATH.read_text(encoding="utf-8")
        self.assertIn("extern void xsim_sys_getattrlistbulk(void);", patch_text)
        self.assertIn("[461] = xsim_sys_getattrlistbulk,", patch_text)
        self.assertIn("#ifndef VARIANT_DYLD", patch_text)
        if (XNU_SUBMODULE / ".git").exists():
            res = subprocess.run(
                ["git", "-C", str(XNU_SUBMODULE), "apply", "--check", str(GETATTRLISTBULK_PATCH_PATH)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_proc_info_extended_id_patch_wired_and_verified(self) -> None:
        self.assertTrue(PROC_INFO_EXTENDED_ID_PATCH_PATH.is_file(), f"Missing {PROC_INFO_EXTENDED_ID_PATCH_PATH}")
        self.assertIn(PROC_INFO_EXTENDED_ID_PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)
        patch_text = PROC_INFO_EXTENDED_ID_PATCH_PATH.read_text(encoding="utf-8")
        for expected in (
            "[545] = sys_proc_info_extended_id,",
            "XSIM_DSERVER_CALLNUM_PROC_VERIFY_ID",
            "__bsd_syscall_table[336]",
            "if (prefix_path_len == -1)",
            "vchroot_unexpand(&uargs)",
        ):
            self.assertIn(expected, patch_text)

    def test_parse_args_kernel_patch_and_no_sync_codesign(self) -> None:
        args = o2.parse_args([])
        self.assertIsNone(args.kernel_patch)
        self.assertFalse(args.no_sync_codesign)
        custom = o2.parse_args(
            [
                "--kernel-patch",
                str(PERSONA_PATCH_PATH),
                "--libplatform-patch",
                str(LIBPLATFORM_FAST_STRING_PATCH_PATH),
                "--no-sync-codesign",
            ]
        )
        self.assertEqual(custom.kernel_patch, [PERSONA_PATCH_PATH])
        self.assertEqual(custom.libplatform_patch, [LIBPLATFORM_FAST_STRING_PATCH_PATH])
        self.assertTrue(custom.no_sync_codesign)

    def test_libplatform_fast_string_patch_wired_applies_and_passes_c_behavior(self) -> None:
        self.assertTrue(LIBPLATFORM_FAST_STRING_PATCH_PATH.is_file(), f"Missing {LIBPLATFORM_FAST_STRING_PATCH_PATH}")
        self.assertIn(LIBPLATFORM_FAST_STRING_PATCH_PATH, o2.DEFAULT_LIBPLATFORM_PATCHES)

        cmd = o2._bwrap_cmd(
            Path("/src/darling"),
            Path("/tmp/build"),
            ["make"],
            libplatform_src=Path("/tmp/libplatform-stage"),
        )
        lp_idx = cmd.index("/src/darling/src/external/libplatform")
        self.assertEqual(
            cmd[lp_idx - 2:lp_idx + 1],
            ["--ro-bind", "/tmp/libplatform-stage", "/src/darling/src/external/libplatform"],
        )

        if not LIBPLATFORM_SUBMODULE.is_dir():
            self.skipTest(f"libplatform checkout absent: {LIBPLATFORM_SUBMODULE}")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_darling = root / "darling"
            fake_lp = fake_darling / "src/external/libplatform"
            rels = (
                "src/string/generic/bzero.c",
                "src/string/generic/memset_pattern.c",
                "src/string/generic/memmove.c",
                "src/string/generic/memcmp.c",
            )
            for rel in rels:
                dst = fake_lp / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(LIBPLATFORM_SUBMODULE / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=fake_lp, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=fake_lp, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=fake_lp, check=True)
            subprocess.run(["git", "add", "."], cwd=fake_lp, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=fake_lp, check=True)

            stage_lp = root / "stage-libplatform"
            meta = o2.prepare_patched_libplatform_source(fake_darling, stage_lp)
            self.assertEqual([p["status"] for p in meta["patches"]], ["applied"])

            subprocess.run(["git", "-C", str(fake_lp), "apply", str(LIBPLATFORM_FAST_STRING_PATCH_PATH)], check=True)
            meta_idempotent = o2.prepare_patched_libplatform_source(fake_darling, root / "stage-libplatform-2")
            self.assertEqual([p["status"] for p in meta_idempotent["patches"]], ["already_applied"])

            inc_dir = root / "inc/platform"
            inc_dir.mkdir(parents=True)
            (inc_dir / "string.h").write_text(
                "#ifndef _PLATFORM_STRING_H_\n"
                "#define _PLATFORM_STRING_H_\n"
                "#include <stddef.h>\n"
                "#include <stdint.h>\n"
                "#include <sys/types.h>\n"
                "#define _PLATFORM_OPTIMIZED_BZERO 0\n"
                "#define _PLATFORM_OPTIMIZED_MEMCMP 0\n"
                "#define _PLATFORM_OPTIMIZED_MEMMOVE 0\n"
                "#define _PLATFORM_OPTIMIZED_MEMSET 0\n"
                "#define _PLATFORM_OPTIMIZED_MEMSET_PATTERN4 0\n"
                "#define _PLATFORM_OPTIMIZED_MEMSET_PATTERN8 0\n"
                "#define _PLATFORM_OPTIMIZED_MEMSET_PATTERN16 0\n"
                "void *_platform_memset(void *b, int c, size_t len);\n"
                "void _platform_bzero(void *s, size_t n);\n"
                "void _platform_memset_pattern4(void *b, const void *pattern4, size_t len);\n"
                "void _platform_memset_pattern8(void *b, const void *pattern8, size_t len);\n"
                "void _platform_memset_pattern16(void *b, const void *pattern16, size_t len);\n"
                "void *_platform_memmove(void *dst, const void *src, size_t n);\n"
                "int _platform_memcmp(const void *s1, const void *s2, size_t n);\n"
                "#endif\n",
                encoding="utf-8",
            )
            harness_c = root / "harness.c"
            harness_c.write_text(
                r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "platform/string.h"

#define GUARD 32U
#define BUF_CAP (70000U + GUARD * 2U)

static uint8_t buf[BUF_CAP];
static uint8_t ref_src[BUF_CAP];
static uint8_t work_a[BUF_CAP];
static uint8_t ref_a[BUF_CAP];

static void fill_guard(uint8_t *p, size_t n, uint8_t seed) {
    for (size_t i = 0; i < n; i++) p[i] = (uint8_t)((i * 73U + seed) ^ 0xA5U);
}

static void check_guard(const uint8_t *p, size_t off, size_t len, uint8_t seed) {
    for (size_t i = 0; i < off; i++) {
        assert(p[i] == (uint8_t)((i * 73U + seed) ^ 0xA5U));
    }
    for (size_t i = off + len; i < off + len + GUARD; i++) {
        assert(p[i] == (uint8_t)((i * 73U + seed) ^ 0xA5U));
    }
}

static void naive_memmove(uint8_t *d, const uint8_t *s, size_t n) {
    if (n == 0 || d == s) return;
    if (d < s) {
        for (size_t i = 0; i < n; i++) d[i] = s[i];
    } else {
        for (size_t i = n; i > 0; i--) d[i - 1] = s[i - 1];
    }
}

static void test_memset_and_bzero(void) {
    static const size_t extra_lens[] = {4096U, 4097U, 65536U, 65551U};
    for (size_t off = 0; off < 16U; off++) {
        for (size_t len = 0; len <= 512U; len++) {
            uint8_t val = (uint8_t)((len + off * 13U) & 0xffU);
            size_t total = GUARD + off + len + GUARD;
            fill_guard(buf, total, 0x11U);
            void *ret = _platform_memset(buf + GUARD + off, (int)val | 0x200, len);
            assert(ret == buf + GUARD + off);
            check_guard(buf, GUARD + off, len, 0x11U);
            for (size_t i = 0; i < len; i++) assert(buf[GUARD + off + i] == val);

            fill_guard(buf, total, 0x22U);
            _platform_bzero(buf + GUARD + off, len);
            check_guard(buf, GUARD + off, len, 0x22U);
            for (size_t i = 0; i < len; i++) assert(buf[GUARD + off + i] == 0);
        }
        for (size_t k = 0; k < sizeof(extra_lens) / sizeof(extra_lens[0]); k++) {
            size_t len = extra_lens[k];
            size_t total = GUARD + off + len + GUARD;
            fill_guard(buf, total, 0x33U);
            assert(_platform_memset(buf + GUARD + off, 0x5d, len) == buf + GUARD + off);
            check_guard(buf, GUARD + off, len, 0x33U);
            for (size_t i = 0; i < len; i++) assert(buf[GUARD + off + i] == 0x5d);

            fill_guard(buf, total, 0x44U);
            _platform_bzero(buf + GUARD + off, len);
            check_guard(buf, GUARD + off, len, 0x44U);
            for (size_t i = 0; i < len; i++) assert(buf[GUARD + off + i] == 0);
        }
    }
}

static void test_memset_patterns(void) {
    uint8_t pat16[16];
    for (size_t i = 0; i < 16U; i++) pat16[i] = (uint8_t)(0x10U + i * 11U);

    for (size_t off = 0; off < 16U; off++) {
        for (size_t len = 0; len <= 512U; len++) {
            size_t total = GUARD + off + len + GUARD;

            fill_guard(buf, total, 0x51U);
            _platform_memset_pattern4(buf + GUARD + off, pat16, len);
            check_guard(buf, GUARD + off, len, 0x51U);
            for (size_t i = 0; i < len; i++) assert(buf[GUARD + off + i] == pat16[i % 4U]);

            fill_guard(buf, total, 0x52U);
            _platform_memset_pattern8(buf + GUARD + off, pat16, len);
            check_guard(buf, GUARD + off, len, 0x52U);
            for (size_t i = 0; i < len; i++) assert(buf[GUARD + off + i] == pat16[i % 8U]);

            fill_guard(buf, total, 0x53U);
            _platform_memset_pattern16(buf + GUARD + off, pat16, len);
            check_guard(buf, GUARD + off, len, 0x53U);
            for (size_t i = 0; i < len; i++) assert(buf[GUARD + off + i] == pat16[i % 16U]);
        }
    }
    /* Large 4096 test + overlapping pattern-inside-dest */
    size_t len = 4096U;
    fill_guard(buf, GUARD + len + GUARD, 0x54U);
    _platform_memset_pattern4(buf + GUARD, pat16, len);
    check_guard(buf, GUARD, len, 0x54U);
    for (size_t i = 0; i < len; i++) assert(buf[GUARD + i] == pat16[i % 4U]);

    fill_guard(buf, GUARD + len + GUARD, 0x55U);
    _platform_memset_pattern8(buf + GUARD, pat16, len);
    check_guard(buf, GUARD, len, 0x55U);
    for (size_t i = 0; i < len; i++) assert(buf[GUARD + i] == pat16[i % 8U]);

    fill_guard(buf, GUARD + len + GUARD, 0x56U);
    _platform_memset_pattern16(buf + GUARD, pat16, len);
    check_guard(buf, GUARD, len, 0x56U);
    for (size_t i = 0; i < len; i++) assert(buf[GUARD + i] == pat16[i % 16U]);

    /* Overlapping pattern placed inside destination buffer at multiple offsets */
    uint8_t expect[128];
    for (size_t po = 0; po <= 32U; po += 4U) {
        fill_guard(buf, 256U, 0x61U);
        naive_memmove(expect, buf + GUARD + po, 16U);
        _platform_memset_pattern4(buf + GUARD, buf + GUARD + po, 97U);
        for (size_t i = 0; i < 97U; i++) assert(buf[GUARD + i] == expect[i % 4U]);

        fill_guard(buf, 256U, 0x62U);
        naive_memmove(expect, buf + GUARD + po, 16U);
        _platform_memset_pattern8(buf + GUARD, buf + GUARD + po, 97U);
        for (size_t i = 0; i < 97U; i++) assert(buf[GUARD + i] == expect[i % 8U]);

        fill_guard(buf, 256U, 0x63U);
        naive_memmove(expect, buf + GUARD + po, 16U);
        _platform_memset_pattern16(buf + GUARD, buf + GUARD + po, 97U);
        for (size_t i = 0; i < 97U; i++) assert(buf[GUARD + i] == expect[i % 16U]);
    }
}

static void test_memmove(void) {
    static const size_t lens_short[] = {0U, 1U, 2U, 3U, 4U, 7U, 8U, 15U, 16U, 17U, 31U, 32U, 33U, 63U, 64U, 65U, 127U, 128U, 255U, 256U, 257U, 512U};
    static const size_t lens_large[] = {4096U, 4099U, 65536U, 65553U};
    for (size_t i = 0; i < BUF_CAP; i++) ref_src[i] = (uint8_t)((i * 29U + 7U) & 0xffU);

    for (size_t sa = 0; sa < 16U; sa++) {
        for (size_t da = 0; da < 16U; da++) {
            for (size_t li = 0; li < sizeof(lens_short) / sizeof(lens_short[0]); li++) {
                size_t len = lens_short[li];
                size_t total = GUARD + da + len + GUARD;
                fill_guard(buf, total, 0x71U);
                void *ret = _platform_memmove(buf + GUARD + da, ref_src + GUARD + sa, len);
                assert(ret == buf + GUARD + da);
                check_guard(buf, GUARD + da, len, 0x71U);
                for (size_t i = 0; i < len; i++) assert(buf[GUARD + da + i] == ref_src[GUARD + sa + i]);
            }
        }
    }
    for (size_t sa = 0; sa < 16U; sa += 3U) {
        for (size_t da = 0; da < 16U; da += 5U) {
            for (size_t li = 0; li < sizeof(lens_large) / sizeof(lens_large[0]); li++) {
                size_t len = lens_large[li];
                size_t total = GUARD + da + len + GUARD;
                fill_guard(buf, total, 0x72U);
                void *ret = _platform_memmove(buf + GUARD + da, ref_src + GUARD + sa, len);
                assert(ret == buf + GUARD + da);
                check_guard(buf, GUARD + da, len, 0x72U);
                for (size_t i = 0; i < len; i++) assert(buf[GUARD + da + i] == ref_src[GUARD + sa + i]);
            }
        }
    }
    /* Exhaustive overlap tests for deltas in [-64..+64] across key lengths */
    static const size_t overlap_lens[] = {0U, 1U, 3U, 7U, 15U, 16U, 17U, 31U, 32U, 33U, 48U, 64U, 95U, 256U, 257U, 512U, 4096U};
    for (size_t li = 0; li < sizeof(overlap_lens) / sizeof(overlap_lens[0]); li++) {
        size_t len = overlap_lens[li];
        for (int delta = -64; delta <= 64; delta++) {
            size_t base = 128U;
            size_t total = base + len + 128U;
            fill_guard(work_a, total, 0x81U);
            naive_memmove(ref_a, work_a, total);
            uint8_t *d = work_a + base + delta;
            const uint8_t *s = work_a + base;
            assert(_platform_memmove(d, s, len) == d);
            naive_memmove(ref_a + base + delta, ref_a + base, len);
            for (size_t i = 0; i < total; i++) assert(work_a[i] == ref_a[i]);
        }
    }
}

static void test_memcmp(void) {
    uint8_t a[160], b[160];
    for (size_t n = 0; n <= 128U; n++) {
        for (size_t i = 0; i < sizeof(a); i++) {
            a[i] = b[i] = (uint8_t)(i * 37U + 5U);
        }
        assert(_platform_memcmp(a, b, n) == 0);
        for (size_t off = 0; off < 8U; off++) {
            assert(_platform_memcmp(a + off, b + off, n) == 0);
            for (size_t pos = 0; pos < n; pos++) {
                a[off + pos] = 0x00U;
                b[off + pos] = 0xffU;
                assert(_platform_memcmp(a + off, b + off, n) < 0);
                a[off + pos] = 0xffU;
                b[off + pos] = 0x00U;
                assert(_platform_memcmp(a + off, b + off, n) > 0);
                a[off + pos] = b[off + pos] = (uint8_t)((off + pos) * 37U + 5U);
            }
        }
    }
}

int main(void) {
    test_memset_and_bzero();
    test_memset_patterns();
    test_memmove();
    test_memcmp();
    return 0;
}
""",
                encoding="utf-8",
            )
            cc = shutil.which("clang-19") or shutil.which("/usr/bin/clang-18") or shutil.which("cc")
            if not cc:
                self.skipTest("No C compiler available")
            out_bin = root / "harness"
            subprocess.run(
                [
                    cc,
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-DVARIANT_STATIC=0",
                    "-I",
                    str(root / "inc"),
                    str(stage_lp / "src/string/generic/bzero.c"),
                    str(stage_lp / "src/string/generic/memset_pattern.c"),
                    str(stage_lp / "src/string/generic/memmove.c"),
                    str(stage_lp / "src/string/generic/memcmp.c"),
                    str(harness_c),
                    "-o",
                    str(out_bin),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run([str(out_bin)], check=True, capture_output=True, text=True, timeout=60)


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
