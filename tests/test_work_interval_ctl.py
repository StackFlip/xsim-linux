"""Unit tests for syscall 499 (work_interval_ctl) Darling kernel patch."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import build_v1_o2_clients as o2

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-work-interval-ctl.patch"
DARLING_XNU = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu")


def _extract_patch_c_block(patch_path: Path) -> str:
    lines: list[str] = []
    capture = False
    for raw in patch_path.read_text(encoding="utf-8").splitlines():
        if raw.startswith("+/* XSIM_WORK_INTERVAL_CTL_BEGIN */"):
            capture = True
        if capture:
            if raw.startswith("+"):
                lines.append(raw[1:])
            if raw.startswith("+/* XSIM_WORK_INTERVAL_CTL_END */"):
                break
    if not lines or "sys_work_interval_ctl" not in "\n".join(lines):
        raise AssertionError(f"Failed to extract sys_work_interval_ctl block from {patch_path}")
    return "\n".join(lines) + "\n"


_HOST_HARNESS = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

/* Provide BSD errno values matching Darling's sys/errno.h. */
#undef ENOMEM
#undef EINVAL
#undef EALREADY
#undef ENOTSUP
#define ENOMEM 12
#define EINVAL 22
#define EALREADY 37
#define ENOTSUP 45
#define LINUX_ESRCH 3

static long host_linux_syscall(long nr, long a1, long a2, long a3) {
    long r = syscall(nr, a1, a2, a3);
    return (r < 0) ? -errno : r;
}

#define LINUX_SYSCALL2(nr, a1, a2) host_linux_syscall((nr), (long)(a1), (long)(a2), 0)
#define LINUX_SYSCALL3(nr, a1, a2, a3) host_linux_syscall((nr), (long)(a1), (long)(a2), (long)(a3))
#define LINUX_SYSCALL1(nr, a1) host_linux_syscall((nr), (long)(a1), 0, 0)
#define LINUX_SYSCALL0(nr) host_linux_syscall((nr), 0, 0, 0)
#define __SYSCALL_NARGS_X(a,b,c,d,e,f,g,h,n,...) n
#define __SYSCALL_NARGS(...) __SYSCALL_NARGS_X(__VA_ARGS__,7,6,5,4,3,2,1,0)
#define __SYSCALL_CONCAT_X(a,b) a##b
#define __SYSCALL_CONCAT(a,b) __SYSCALL_CONCAT_X(a,b)
#define LINUX_SYSCALL(...) __SYSCALL_CONCAT(LINUX_SYSCALL,__SYSCALL_NARGS(__VA_ARGS__))(__VA_ARGS__)

__WI_IMPL__

static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_cv = PTHREAD_COND_INITIALIZER;
static int g_hold = 1;
static int g_ready = 0;

static void *live_ca_worker(void *arg) {
    (void)arg;
    struct xsim_wi_create_params p = { .wicp_id = 0, .wicp_port = 0, .wicp_create_flags = 0x30000000u };
    long rc = sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p));
    assert(rc == 0);
    assert(p.wicp_id > 0);
    pthread_mutex_lock(&g_mu);
    g_ready = 1;
    pthread_cond_broadcast(&g_cv);
    while (g_hold)
        pthread_cond_wait(&g_cv, &g_mu);
    pthread_mutex_unlock(&g_mu);
    assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, p.wicp_id, NULL, 0) == 0);
    return NULL;
}

static void *abandoned_ca_worker(void *arg) {
    (void)arg;
    struct xsim_wi_create_params p = { .wicp_id = 0, .wicp_port = 0, .wicp_create_flags = 0x30000000u };
    long rc = sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p));
    assert(rc == 0);
    assert(p.wicp_id > 0);
    /* Exit without calling DESTROY to verify dead-thread reclamation. */
    return NULL;
}

int main(void) {
    /* 1. Legacy CREATE is ENOTSUP. */
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE, 0, NULL, 0) == -ENOTSUP);

    /* 2. Unsupported operations return -ENOTSUP. */
    uint32_t dummy = 0;
    assert(sys_work_interval_ctl(5, 1, &dummy, sizeof(dummy)) == -ENOTSUP);
    assert(sys_work_interval_ctl(9, 1, &dummy, sizeof(dummy)) == -ENOTSUP);
    assert(sys_work_interval_ctl(10, 1, &dummy, sizeof(dummy)) == -ENOTSUP);
    assert(sys_work_interval_ctl(11, 1, &dummy, sizeof(dummy)) == -ENOTSUP);

    /* 3. CREATE2 arg validation. */
    struct xsim_wi_create_params p = { .wicp_create_flags = 0x30000000u };
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, NULL, sizeof(p)) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 99, &p, sizeof(p)) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p) - 1) == -EINVAL);

    /* 4. Flag validation: CA_CLIENT | GROUP -> -EINVAL, JOINABLE/GROUP/AUTO_JOIN/WORKLOAD_ID -> -ENOTSUP. */
    p.wicp_create_flags = 0x30000002u;
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p)) == -EINVAL);
    p.wicp_create_flags = 0x30000001u; /* JOINABLE */
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p)) == -ENOTSUP);
    p.wicp_create_flags = 0x20000002u; /* CA_RENDER_SERVER | GROUP */
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p)) == -ENOTSUP);
    p.wicp_create_flags = 0x30000080u; /* HAS_WORKLOAD_ID */
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p)) == -ENOTSUP);

    /* 5. UIKitCore exact CA_CLIENT flag 0x30000000 succeeds. */
    p.wicp_id = 0xdeadbeefULL;
    p.wicp_port = 0x1234u;
    p.wicp_create_flags = 0x30000000u;
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p)) == 0);
    uint64_t id1 = p.wicp_id;
    assert(id1 == 1);
    assert(p.wicp_port == 0);
    assert(p.wicp_create_flags == 0x30000000u);

    /* 6. Same thread second CREATE2 -> -EALREADY. */
    struct xsim_wi_create_params p2 = { .wicp_create_flags = 0x00000000u };
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p2, sizeof(p2)) == -EALREADY);

    /* 7. NOTIFY validation and success. */
    struct xsim_wi_notification note = {
        .start = 100, .finish = 150, .deadline = 200, .next_start = 250,
        .notify_flags = 0, .create_flags = 0x30000000u
    };
    assert(sys_work_interval_ctl(XSIM_WI_OP_NOTIFY, id1, &note, sizeof(note)) == 0);
    assert(sys_work_interval_ctl(XSIM_WI_OP_NOTIFY, id1 + 1, &note, sizeof(note)) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_NOTIFY, id1, NULL, sizeof(note)) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_NOTIFY, id1, &note, sizeof(note) - 1) == -EINVAL);

    /* 8. DESTROY validation, success, double-destroy, and re-create. */
    assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, id1, &dummy, 0) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, 0, NULL, 0) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, id1 + 1, NULL, 0) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, id1, NULL, 0) == 0);
    assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, id1, NULL, 0) == -EINVAL);
    assert(sys_work_interval_ctl(XSIM_WI_OP_NOTIFY, id1, &note, sizeof(note)) == -EINVAL);

    /* 9. Second live thread holding CA_CLIENT blocks main thread with -EALREADY until destroyed. */
    pthread_t t_live;
    assert(pthread_create(&t_live, NULL, live_ca_worker, NULL) == 0);
    pthread_mutex_lock(&g_mu);
    while (!g_ready)
        pthread_cond_wait(&g_cv, &g_mu);
    pthread_mutex_unlock(&g_mu);

    p.wicp_id = 0;
    p.wicp_create_flags = 0x30000000u;
    assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p)) == -EALREADY);

    pthread_mutex_lock(&g_mu);
    g_hold = 0;
    pthread_cond_broadcast(&g_cv);
    pthread_mutex_unlock(&g_mu);
    assert(pthread_join(t_live, NULL) == 0);

    /* 10. Exited thread without DESTROY has its CA_CLIENT slot reclaimed via tgkill ESRCH. */
    pthread_t t_dead;
    assert(pthread_create(&t_dead, NULL, abandoned_ca_worker, NULL) == 0);
    assert(pthread_join(t_dead, NULL) == 0);
    /* Wait briefly if kernel task teardown hasn't reaped tid yet (pthread_join joins after clone exit futex). */
    long create_rc = -1;
    for (int attempt = 0; attempt < 50; ++attempt) {
        p.wicp_id = 0;
        p.wicp_create_flags = 0x30000000u;
        create_rc = sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &p, sizeof(p));
        if (create_rc == 0)
            break;
        usleep(1000);
    }
    assert(create_rc == 0);
    assert(p.wicp_id > id1);

    /* 11. Fork resets parent slots in child without deadlock or -EALREADY. */
    pid_t pid = fork();
    assert(pid >= 0);
    if (pid == 0) {
        struct xsim_wi_create_params cp = { .wicp_create_flags = 0x30000000u };
        assert(sys_work_interval_ctl(XSIM_WI_OP_CREATE2, 0, &cp, sizeof(cp)) == 0);
        assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, cp.wicp_id, NULL, 0) == 0);
        _exit(0);
    }
    int st = 0;
    assert(waitpid(pid, &st, 0) == pid);
    assert(WIFEXITED(st) && WEXITSTATUS(st) == 0);

    assert(sys_work_interval_ctl(XSIM_WI_OP_DESTROY, p.wicp_id, NULL, 0) == 0);
    printf("WORK_INTERVAL_CTL_OK\n");
    return 0;
}
"""


class WorkIntervalCtlTests(unittest.TestCase):
    def test_patch_listed_in_default_kernel_patches(self) -> None:
        self.assertTrue(PATCH_PATH.is_file())
        self.assertIn(PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)

    def test_host_behavior_from_patch_source(self) -> None:
        cc = shutil.which("clang-19") or shutil.which("clang") or shutil.which("gcc")
        self.assertIsNotNone(cc)
        impl = _extract_patch_c_block(PATCH_PATH)
        src = _HOST_HARNESS.replace("__WI_IMPL__", impl)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            c_path = td / "test_wi.c"
            bin_path = td / "test_wi"
            c_path.write_text(src, encoding="utf-8")
            subprocess.run(
                [cc, "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", str(c_path), "-o", str(bin_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            res = subprocess.run([str(bin_path)], check=True, capture_output=True, text=True)
            self.assertIn("WORK_INTERVAL_CTL_OK", res.stdout)

    def test_default_kernel_patches_apply_cleanly_to_darling_xnu(self) -> None:
        if not DARLING_XNU.is_dir():
            self.skipTest(f"Missing {DARLING_XNU}")
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "xnu"
            meta = o2.prepare_patched_xnu_source(o2.DEFAULT_DARLING_SRC, stage)
            table = (
                stage / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/bsd_syscall_table.c"
            ).read_text(encoding="utf-8")
            self.assertIn("[499] = sys_work_interval_ctl,", table)
            self.assertTrue(any(p["patch"].endswith("darling-libsystem-kernel-work-interval-ctl.patch") for p in meta["patches"]))


if __name__ == "__main__":
    unittest.main()
