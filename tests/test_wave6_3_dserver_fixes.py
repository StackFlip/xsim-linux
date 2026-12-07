"""Unit tests for Wave 6.3 darlingserver patch (RLIMIT_NOFILE fallback, AppNonUI 0x200, kqchan & fatal signal logging)."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-step6-wave6_3.patch"
WAVE6_4_PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-step6-wave6_4.patch"
WAVE6_5_PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-step6-wave6_5.patch"
WAVE6_SERVER_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6")


def _extract_file_section(patch_text: str, rel_path: str) -> str:
    marker = f"diff --git a/{rel_path} b/{rel_path}\n"
    start = patch_text.index(marker)
    next_idx = patch_text.find("\ndiff --git ", start + len(marker))
    return patch_text[start:] if next_idx < 0 else patch_text[start:next_idx + 1]


def _extract_new_lines(section_text: str) -> str:
    lines: list[str] = []
    for line in section_text.splitlines():
        if line.startswith(("diff ", "index ", "--- ", "+++ ", "@@ ")):
            continue
        if line.startswith(("+", " ")):
            lines.append(line[1:])
    return "\n".join(lines)


class Wave63DserverFixesTests(unittest.TestCase):
    def test_patch_structure_and_guards(self) -> None:
        patch_text = PATCH_PATH.read_text(encoding="utf-8")
        call_section = _extract_file_section(patch_text, "src/call.cpp")
        self.assertEqual(call_section.count("-			process->registerKqchan(kqchan);"), 2)
        self.assertEqual(
            call_section.count("+			if (code == 0) {\n+				process->registerKqchan(kqchan);\n+			}"),
            2,
        )
        self.assertIn("if (code == 0 && newBSDSignal != 0)", call_section)
        self.assertIn("XSIM_FATAL_SIGNAL", call_section)
        for sig in (4, 5, 6, 8, 10, 11):
            self.assertIn(f"bsdSignal != {sig}", call_section)

    @unittest.skipUnless(WAVE6_SERVER_SRC.is_dir(), "server-step6-wave6 source unavailable")
    def test_patch_applies_cleanly_to_wave6_source(self) -> None:
        with tempfile.TemporaryDirectory(prefix="w63_apply_") as tmp:
            dst = Path(tmp) / "server"
            dst.mkdir()
            for rel in ("duct-tape/src/task.c", "src/call.cpp", "src/darlingserver.cpp"):
                target = dst / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(WAVE6_SERVER_SRC / rel, target)
            subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=dst, check=True)
            subprocess.run(["git", "add", "."], cwd=dst, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=dst, check=True)
            res = subprocess.run(
                ["git", "-C", str(dst), "apply", "--check", str(PATCH_PATH)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_task_app_nonui_metadata_and_live_donor_flags(self) -> None:
        patch_text = PATCH_PATH.read_text(encoding="utf-8")
        task_section = _extract_file_section(patch_text, "duct-tape/src/task.c")
        task_code = _extract_new_lines(task_section)

        m_define = re.search(
            r"#ifndef TASK_APPTYPE_APP_NONUI.*?#endif",
            task_code,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m_define)
        m_cond = re.search(
            r"if\s*\(task->xnu_task\.requested_policy\.trp_apptype\s*==\s*TASK_APPTYPE_APP_DEFAULT.*?\{\s*",
            task_code,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m_cond)

        base_patch = (REPO_ROOT / "native/patches/darlingserver-spawn-darwin-roles.patch").read_text(encoding="utf-8")
        base_task = "\n".join(
            line[1:]
            for line in base_patch.splitlines()
            if line.startswith(("+", " ")) and not line.startswith("+++")
        )
        start = base_task.index("int dtape_task_ui_spawn_metadata(")
        end = base_task.index("\n}", start) + 2
        fn = base_task[start:end]
        # Replace the op=6 validation & pending_apptype assignment with the Wave 6.3 updated logic.
        old_op6 = re.search(
            r"\(apptype != 0 && apptype != 0x100 && apptype != 0x400 && apptype != 0x300 && apptype != 0x600\) \|\|.*?"
            r"task->pending_apptype = .*?;",
            fn,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(old_op6)
        new_op6_m = re.search(
            r"\(apptype != 0 && apptype != 0x100 && apptype != 0x200.*?task->pending_apptype = .*?;",
            task_code,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(new_op6_m)
        fn = fn[:old_op6.start()] + new_op6_m.group(0) + fn[old_op6.end():]

        c_src = f"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#define TASK_FOREGROUND_APPLICATION 1
#define TASK_BACKGROUND_APPLICATION 2
#define TASK_NONUI_APPLICATION 6
#define TASK_DEFAULT_APPLICATION 7

#define TASK_APPTYPE_APP_DEFAULT 5
#define TASK_APPTYPE_APP_TAL 6
#define TASK_APPTYPE_DAEMON_INTERACTIVE 2
#define TASK_APPTYPE_DAEMON_ADAPTIVE 3
#define TASK_APPTYPE_DAEMON_STANDARD 4

{m_define.group(0)}

typedef int ipc_importance_task_t;
#define ipc_importance_task_is_marked_donor(x) ((x) & 1)
#define ipc_importance_task_is_marked_live_donor(x) (((x) >> 1) & 1)
#define ipc_importance_task_is_marked_receiver(x) (((x) >> 2) & 1)
#define ipc_importance_task_is_marked_denap_receiver(x) (((x) >> 3) & 1)

struct xtask {{
    struct {{ int trp_apptype; }} requested_policy;
    struct {{ int tep_live_donor; }} effective_policy;
    int task_imp_base;
}};
typedef struct {{
    struct xtask xnu_task;
    bool spawn_metadata_pending;
    uint32_t pending_nano, exec_nano;
    int pending_apptype, pending_role;
}} dtape_task_t;

static void task_lock(struct xtask *t) {{ (void)t; }}
static void task_unlock(struct xtask *t) {{ (void)t; }}
static void ipc_importance_task_mark_donor(int *imp, bool v) {{
    if (v) *imp |= 1; else *imp &= ~1;
}}
static void ipc_importance_task_mark_live_donor(int *imp, bool v) {{
    if (v) *imp |= 2; else *imp &= ~2;
}}
static void ipc_importance_task_mark_receiver(int *imp, bool v) {{
    if (v) *imp |= 4; else *imp &= ~4;
}}
static void ipc_importance_task_mark_denap_receiver(int *imp, bool v) {{
    if (v) *imp |= 8; else *imp &= ~8;
}}
static void ipc_importance_task_update_live_donor(int *imp) {{ (void)imp; }}

{fn}

static void apply_create_importance(dtape_task_t *task) {{
    {m_cond.group(0)}
        ipc_importance_task_mark_donor(&task->xnu_task.task_imp_base, false);
        ipc_importance_task_mark_live_donor(&task->xnu_task.task_imp_base, true);
        ipc_importance_task_mark_receiver(&task->xnu_task.task_imp_base, false);
        ipc_importance_task_mark_denap_receiver(&task->xnu_task.task_imp_base, true);
        task->xnu_task.effective_policy.tep_live_donor = 1;
        ipc_importance_task_update_live_donor(&task->xnu_task.task_imp_base);
    }}
}}

int main(void) {{
    dtape_task_t t = {{0}};
    uint64_t val = 0;
    /* 0x200 (AppNonUI) with role 0 preserves apptype=6 (APP_TAL) and role=0. */
    assert(dtape_task_ui_spawn_metadata(&t, 6, 0, 0x200, 0, &val) == 0);
    assert(t.spawn_metadata_pending);
    assert(t.pending_apptype == 6);
    assert(t.pending_apptype == TASK_APPTYPE_APP_NONUI);
    assert(t.pending_apptype != TASK_APPTYPE_APP_DEFAULT);
    assert(t.pending_role == 0);

    dtape_task_t created = {{0}};
    created.xnu_task.requested_policy.trp_apptype = t.pending_apptype;
    apply_create_importance(&created);
    assert(!ipc_importance_task_is_marked_donor(created.xnu_task.task_imp_base));
    assert(ipc_importance_task_is_marked_live_donor(created.xnu_task.task_imp_base));
    assert(!ipc_importance_task_is_marked_receiver(created.xnu_task.task_imp_base));
    assert(ipc_importance_task_is_marked_denap_receiver(created.xnu_task.task_imp_base));
    assert(created.xnu_task.effective_policy.tep_live_donor == 1);

    /* Query op=9 and op=10 return authentic preserved values. */
    assert(dtape_task_ui_spawn_metadata(&created, 9, 0, 0, 0, &val) == 0 && val == 6);
    assert(dtape_task_ui_spawn_metadata(&created, 10, 0, 0, 0, &val) == 0 && val == (2 | 8));

    /* Unsupported apptypes 0x500 (Background) and 0x700 (Driver) remain rejected atomically. */
    assert(dtape_task_ui_spawn_metadata(&t, 7, 0, 0, 0, &val) == 0);
    const uint32_t bad_types[] = {{ 0x500, 0x700 }};
    for (unsigned i = 0; i < 2; ++i) {{
        dtape_task_t before = t;
        val = 1234;
        assert(dtape_task_ui_spawn_metadata(&t, 6, 0, bad_types[i], 0, &val) == -45);
        assert(memcmp(&t, &before, sizeof(t)) == 0 && val == 1234);
    }}
    return 0;
}}
"""
        with tempfile.TemporaryDirectory(prefix="w63_task_") as tmp:
            src = Path(tmp) / "task_test.c"
            exe = Path(tmp) / "task_test"
            src.write_text(c_src, encoding="utf-8")
            subprocess.run(
                ["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", str(src), "-o", str(exe)],
                check=True,
            )
            subprocess.run([str(exe)], check=True)

    def test_rlimit_nofile_fallback_preserves_default_limit(self) -> None:
        patch_text = PATCH_PATH.read_text(encoding="utf-8")
        srv_section = _extract_file_section(patch_text, "src/darlingserver.cpp")
        srv_code = _extract_new_lines(srv_section)
        m_block = re.search(
            r"if\s*\(setrlimit\(RLIMIT_NOFILE,\s*&increased_limit\)\s*!=\s*0\)\s*\{.*?\n\t\t\}",
            srv_code,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m_block)

        cpp_src = f"""
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>

static struct rlimit g_active_limit;
static struct rlimit g_default_return;
static rlim_t g_kernel_max;
static int g_set_calls;

static int mock_getrlimit(int res, struct rlimit *r) {{
    (void)res;
    *r = g_default_return;
    return 0;
}}

static int mock_setrlimit(int res, const struct rlimit *r) {{
    (void)res;
    g_set_calls++;
    if (r->rlim_max > g_kernel_max || r->rlim_cur > r->rlim_max) {{
        errno = EPERM;
        return -1;
    }}
    g_active_limit = *r;
    return 0;
}}

#define getrlimit mock_getrlimit
#define setrlimit mock_setrlimit

static void run_nofile_logic(rlim_t nr_open_val, struct rlimit *out_default_limit) {{
    struct rlimit default_limit = {{0, 0}};
    struct rlimit increased_limit = {{0, 0}};
    assert(getrlimit(RLIMIT_NOFILE, &default_limit) == 0);
    increased_limit.rlim_cur = nr_open_val;
    increased_limit.rlim_max = nr_open_val;
    {m_block.group(0)}
    *out_default_limit = default_limit;
}}

#undef getrlimit
#undef setrlimit

int main(void) {{
    struct rlimit def_out = {{0, 0}};

    /* Case 1: nr_open 1048576 > hard max 524288 -> fallback to 524288 without clobbering default_limit. */
    g_default_return = (struct rlimit){{1024, 524288}};
    g_active_limit = g_default_return;
    g_kernel_max = 524288;
    g_set_calls = 0;
    run_nofile_logic(1048576, &def_out);
    assert(g_set_calls == 2);
    assert(g_active_limit.rlim_cur == 524288 && g_active_limit.rlim_max == 524288);
    assert(def_out.rlim_cur == 1024 && def_out.rlim_max == 524288);

    /* Case 2: fallback also fails when rlim_cur == rlim_max. */
    g_default_return = (struct rlimit){{1024, 1024}};
    g_active_limit = g_default_return;
    g_kernel_max = 1024;
    g_set_calls = 0;
    run_nofile_logic(1048576, &def_out);
    assert(g_set_calls == 1);
    assert(g_active_limit.rlim_cur == 1024 && g_active_limit.rlim_max == 1024);
    return 0;
}}
"""
        with tempfile.TemporaryDirectory(prefix="w63_rlimit_") as tmp:
            src = Path(tmp) / "rlimit_test.cpp"
            exe = Path(tmp) / "rlimit_test"
            src.write_text(cpp_src, encoding="utf-8")
            subprocess.run(
                ["c++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", str(src), "-o", str(exe)],
                check=True,
            )
            res = subprocess.run([str(exe)], capture_output=True, text=True, check=True)
            lines = [line for line in res.stderr.splitlines() if line.strip()]
            self.assertEqual(lines[0], "Info: increased FD rlimit to hard max 524288")
            self.assertTrue(lines[1].startswith("Warning: failed to increase FD rlimit:"))
            self.assertEqual(len(lines), 2)

    def test_wave6_4_patch_preserves_wave6_3_and_raises_sync_ipc_cap(self) -> None:
        w63_text = PATCH_PATH.read_text(encoding="utf-8")
        w64_text = WAVE6_4_PATCH_PATH.read_text(encoding="utf-8")
        for rel in ("duct-tape/src/task.c", "src/call.cpp", "src/darlingserver.cpp"):
            self.assertEqual(
                _extract_file_section(w64_text, rel),
                _extract_file_section(w63_text, rel),
            )
        sync_section = _extract_file_section(w64_text, "duct-tape/src/sync-ipc-backend.c")
        self.assertIn("-    if(loops>=64 || notes>=64){error=12;ip_release(port);goto out;}", sync_section)
        self.assertIn("+    if(loops>=4096 || notes>=4096){error=12;ip_release(port);goto out;}", sync_section)
        with tempfile.TemporaryDirectory(prefix="w64_syn_") as tmp:
            dst = Path(tmp) / "duct-tape/src/sync-ipc-backend.c"
            dst.parent.mkdir(parents=True)
            shutil.copyfile(REPO_ROOT / "native/workloop_sync_ipc_backend_v67.c", dst)
            patch_only = Path(tmp) / "sync.patch"
            patch_only.write_text(sync_section, encoding="utf-8")
            subprocess.run(
                ["git", "apply", "--unsafe-paths", "--directory", "", str(patch_only)],
                cwd=tmp,
                check=True,
            )
            self.assertIn("if(loops>=4096 || notes>=4096){error=12;ip_release(port);goto out;}", dst.read_text(encoding="utf-8"))

    @unittest.skipUnless(WAVE6_SERVER_SRC.is_dir(), "server-step6-wave6 source unavailable")
    def test_wave6_4_patch_applies_cleanly_to_wave6_source(self) -> None:
        with tempfile.TemporaryDirectory(prefix="w64_apply_") as tmp:
            dst = Path(tmp) / "server"
            dst.mkdir()
            for rel in ("duct-tape/src/sync-ipc-backend.c", "duct-tape/src/task.c", "src/call.cpp", "src/darlingserver.cpp"):
                target = dst / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(WAVE6_SERVER_SRC / rel, target)
            subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=dst, check=True)
            subprocess.run(["git", "add", "."], cwd=dst, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=dst, check=True)
            res = subprocess.run(
                ["git", "-C", str(dst), "apply", "--check", str(WAVE6_4_PATCH_PATH)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_wave6_5_patch_preserves_wave6_4_and_expands_sandbox_tokens(self) -> None:
        w64_text = WAVE6_4_PATCH_PATH.read_text(encoding="utf-8")
        w65_text = WAVE6_5_PATCH_PATH.read_text(encoding="utf-8")
        for rel in ("duct-tape/src/sync-ipc-backend.c", "duct-tape/src/task.c", "src/call.cpp", "src/darlingserver.cpp"):
            self.assertEqual(
                _extract_file_section(w65_text, rel),
                _extract_file_section(w64_text, rel),
            )
        sbx_section = _extract_file_section(w65_text, "src/sandbox.cpp")
        self.assertIn("bool machClass=isMachServiceClass(klass);", sbx_section)
        self.assertIn("bool needWrite=(klass==\"com.apple.app-sandbox.read-write\");", sbx_section)
        self.assertIn("authorizePath(process->id(),thread->id(),process->_cachedVchrootPath,path,normalized,needWrite)", sbx_section)
        self.assertIn("validFlags(flags,targeted)", _extract_file_section(w65_text, "xsim/sandbox_tokens.hpp"))
        self.assertIn("bool needWrite=false", _extract_file_section(w65_text, "xsim/sandbox_token_path.hpp"))

    @unittest.skipUnless(WAVE6_SERVER_SRC.is_dir(), "server-step6-wave6 source unavailable")
    def test_wave6_5_patch_applies_cleanly_to_wave6_source(self) -> None:
        with tempfile.TemporaryDirectory(prefix="w65_apply_") as tmp:
            dst = Path(tmp) / "server"
            dst.mkdir()
            for rel in (
                "duct-tape/src/sync-ipc-backend.c",
                "duct-tape/src/task.c",
                "src/call.cpp",
                "src/darlingserver.cpp",
                "src/sandbox.cpp",
                "xsim/sandbox_tokens.hpp",
                "xsim/sandbox_token_path.hpp",
            ):
                target = dst / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(WAVE6_SERVER_SRC / rel, target)
            subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=dst, check=True)
            subprocess.run(["git", "add", "."], cwd=dst, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=dst, check=True)
            subprocess.run(["git", "-C", str(dst), "apply", str(WAVE6_5_PATCH_PATH)], check=True)
            self.assertIn(
                "if(flags & ~0x30043ULL) return false;",
                (dst / "xsim/sandbox_tokens.hpp").read_text(encoding="utf-8"),
            )
            self.assertIn(
                "bool needWrite=false",
                (dst / "xsim/sandbox_token_path.hpp").read_text(encoding="utf-8"),
            )

    @unittest.skipUnless(
        Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_19/xsim/sandbox_tokens.hpp").is_file(),
        "server-step6-wave6_19 source unavailable",
    )
    def test_wave6_22_patch_applies_cleanly_to_wave6_19_and_matches_wave6_22_flags(self) -> None:
        wave6_22_patch = REPO_ROOT / "native/patches/darlingserver-step6-wave6_22.patch"
        src_tokens = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_19/xsim/sandbox_tokens.hpp")
        with tempfile.TemporaryDirectory(prefix="w622_apply_") as tmp:
            dst = Path(tmp) / "server"
            (dst / "xsim").mkdir(parents=True)
            shutil.copyfile(src_tokens, dst / "xsim/sandbox_tokens.hpp")
            subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=dst, check=True)
            subprocess.run(["git", "add", "."], cwd=dst, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=dst, check=True)
            subprocess.run(["git", "-C", str(dst), "apply", str(wave6_22_patch)], check=True)
            patched = (dst / "xsim/sandbox_tokens.hpp").read_text(encoding="utf-8")
            self.assertIn("if(flags & ~0x30053ULL) return false;", patched)
            self.assertIn("return targeted==(tbits==0x30000ULL);", patched)

    @unittest.skipUnless(
        Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_24/xsim/sandbox_token_path.hpp").is_file(),
        "server-step6-wave6_24 source unavailable",
    )
    def test_wave6_25_patch_applies_cleanly_to_wave6_24_and_matches_native_sandbox_token_path(self) -> None:
        wave6_25_patch = REPO_ROOT / "native/patches/darlingserver-step6-wave6_25.patch"
        src_root = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_24")
        with tempfile.TemporaryDirectory(prefix="w625_apply_") as tmp:
            dst = Path(tmp) / "server"
            for rel in ("xsim/sandbox_token_path.hpp", "src/sandbox.cpp"):
                target = dst / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src_root / rel, target)
            subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=dst, check=True)
            subprocess.run(["git", "add", "."], cwd=dst, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=dst, check=True)
            subprocess.run(["git", "-C", str(dst), "apply", str(wave6_25_patch)], check=True)
            self.assertEqual(
                (dst / "xsim/sandbox_token_path.hpp").read_bytes(),
                (REPO_ROOT / "native/sandbox_token_path.hpp").read_bytes(),
            )

    @unittest.skipUnless(
        Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_25/xsim/sandbox_tokens.hpp").is_file(),
        "server-step6-wave6_25 source unavailable",
    )
    def test_wave6_26_patch_applies_cleanly_to_wave6_25_and_matches_wave6_26_tokens(self) -> None:
        wave6_26_patch = REPO_ROOT / "native/patches/darlingserver-step6-wave6_26.patch"
        src_root = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_25")
        with tempfile.TemporaryDirectory(prefix="w626_apply_") as tmp:
            dst = Path(tmp) / "server"
            for rel in (
                "xsim/sandbox_tokens.hpp",
                "src/sandbox.cpp",
                "internal-include/darlingserver/process.hpp",
                "src/process.cpp",
                "src/call.cpp",
                "duct-tape/src/semaphore.c",
                "duct-tape/xnu/osfmk/mach/exception_types.h",
                "duct-tape/xnu/osfmk/kern/ipc_tt.c",
                "duct-tape/xnu/osfmk/kern/ipc_host.c",
                "duct-tape/xnu/osfmk/kern/exception.c",
            ):
                target = dst / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src_root / rel, target)
            subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=dst, check=True)
            subprocess.run(["git", "add", "."], cwd=dst, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=dst, check=True)
            subprocess.run(["git", "-C", str(dst), "apply", str(wave6_26_patch)], check=True)
            patched = (dst / "xsim/sandbox_tokens.hpp").read_text(encoding="utf-8")
            self.assertIn("isTccServiceClass", patched)
            self.assertIn("com.apple.tcc.kTCCService", patched)
            self.assertIn("return targeted==(tbits!=0);", patched)

    @unittest.skipUnless(
        Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_26/xsim/sandbox_tokens.hpp").is_file(),
        "server-step6-wave6_26 source unavailable",
    )
    def test_wave6_27c_patch_applies_cleanly_to_wave6_26_and_matches_native_headers(self) -> None:
        wave6_27c_patch = REPO_ROOT / "native/patches/darlingserver-step6-wave6_27c.patch"
        src_root = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_26")
        with tempfile.TemporaryDirectory(prefix="w627c_apply_") as tmp:
            dst = Path(tmp) / "server"
            for rel in (
                "xsim/sandbox_tokens.hpp",
                "xsim/main_image_join.hpp",
                "src/sandbox.cpp",
                "src/thread.cpp",
                "duct-tape/src/memory.c",
            ):
                target = dst / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src_root / rel, target)
            subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=dst, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=dst, check=True)
            subprocess.run(["git", "add", "."], cwd=dst, check=True)
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base"], cwd=dst, check=True)
            subprocess.run(["git", "-C", str(dst), "apply", str(wave6_27c_patch)], check=True)
            self.assertEqual(
                (dst / "xsim/sandbox_tokens.hpp").read_bytes(),
                (REPO_ROOT / "native/sandbox_tokens.hpp").read_bytes(),
            )
            self.assertEqual(
                (dst / "xsim/main_image_join.hpp").read_bytes(),
                (REPO_ROOT / "native/main_image_join.hpp").read_bytes(),
            )
            thread_cpp = (dst / "src/thread.cpp").read_text(encoding="utf-8")
            self.assertIn("const std::string filename = entry.path().filename().native();", thread_cpp)
            self.assertNotIn("const std::string& filename = entry.path().filename().native();", thread_cpp)
            memory_c = (dst / "duct-tape/src/memory.c").read_text(encoding="utf-8")
            self.assertIn(
                "kern_return_t mach_memory_entry_ownership(ipc_port_t entry_port, task_t owner, int ledger_tag, int ledger_flags) {\n"
                "\treturn KERN_NOT_SUPPORTED;\n"
                "};",
                memory_c,
            )
