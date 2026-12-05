"""Tests for simulator statx_np / lstatx_np / fstatx_np identity interposition."""
from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


FIXTURE_C = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

extern int xsim_identity_public_statx_np(const char *p, void *b, void *fsec);
extern int xsim_identity_public_lstatx_np(const char *p, void *b, void *fsec);
extern int xsim_identity_public_fstatx_np(int f, void *b, void *fsec);

static int test_err = 0;
int *__error(void) { return &test_err; }

static int statat_calls = 0;
static int fstat_calls = 0;
static int last_dir = 0;
static int last_fd = -1;
static int last_flags = -1;
static int last_abi = -1;
static const char *last_path = NULL;
static long statat_rv = 0;
static long fstat_rv = 0;

long xsim_identity_statat(int directory, const char *path, void *output, int flags, int abi) {
    statat_calls++;
    last_dir = directory;
    last_path = path;
    last_flags = flags;
    last_abi = abi;
    if (statat_rv == 0 && output) {
        *(uint64_t *)output = 0x1122334455667788ULL;
    }
    return statat_rv;
}

long xsim_identity_fstat(int fd, void *output, int abi) {
    fstat_calls++;
    last_fd = fd;
    last_abi = abi;
    if (fstat_rv == 0 && output) {
        *(uint64_t *)output = 0x8877665544332211ULL;
    }
    return fstat_rv;
}

long xsim_identity_statfs(const char *p, void *o, int abi) { (void)p; (void)o; (void)abi; return 0; }
long xsim_identity_fstatfs(int f, void *o, int abi) { (void)f; (void)o; (void)abi; return 0; }
long xsim_identity_getfsstat(void *o, size_t n, int fl, int abi) { (void)o; (void)n; (void)fl; (void)abi; return 0; }
long xsim_sys_getattrlist(const char *p, const void *a, void *b, size_t n, unsigned long o) {
    (void)p; (void)a; (void)b; (void)n; (void)o; return 0;
}
long xsim_sys_getattrlistat(int f, const char *p, const void *a, void *b, size_t n, unsigned long o) {
    (void)f; (void)p; (void)a; (void)b; (void)n; (void)o; return 0;
}
long xsim_identity_fsgetpath(char *b, size_t n, const void *fsid, uint64_t objid) {
    (void)b; (void)n; (void)fsid; (void)objid; return 0;
}

static int orig_statx_calls = 0;
static int orig_lstatx_calls = 0;
static int orig_fstatx_calls = 0;
static int orig_rc = 0;
static int orig_errno = 0;

int statx_np(const char *p, void *b, void *fsec) __asm__("_statx_np");
int lstatx_np(const char *p, void *b, void *fsec) __asm__("_lstatx_np");
int fstatx_np(int f, void *b, void *fsec) __asm__("_fstatx_np");

int statx_np(const char *p, void *b, void *fsec) {
    (void)p;
    orig_statx_calls++;
    if (orig_rc != 0) {
        test_err = orig_errno;
        return orig_rc;
    }
    if (fsec) *(uint32_t *)fsec = 0xCAFEBABEU;
    if (b) *(uint64_t *)b = 0xDEAD0000DEAD0000ULL;
    return 0;
}

int lstatx_np(const char *p, void *b, void *fsec) {
    (void)p;
    orig_lstatx_calls++;
    if (orig_rc != 0) {
        test_err = orig_errno;
        return orig_rc;
    }
    if (fsec) *(uint32_t *)fsec = 0xCAFE0002U;
    if (b) *(uint64_t *)b = 0xDEAD0000DEAD0001ULL;
    return 0;
}

int fstatx_np(int f, void *b, void *fsec) {
    (void)f;
    orig_fstatx_calls++;
    if (orig_rc != 0) {
        test_err = orig_errno;
        return orig_rc;
    }
    if (fsec) *(uint32_t *)fsec = 0xCAFE0003U;
    if (b) *(uint64_t *)b = 0xDEAD0000DEAD0002ULL;
    return 0;
}

int main(void) {
    uint64_t st = 0;
    uint32_t fsec = 0;

    /* 1. fsec == NULL bypasses original_*statx_np and remaps directly with ABI=1 */
    assert(xsim_identity_public_statx_np("/tmp/a", &st, NULL) == 0);
    assert(orig_statx_calls == 0);
    assert(statat_calls == 1 && last_dir == -2 && last_flags == 0 && last_abi == 1);
    assert(st == 0x1122334455667788ULL);

    st = 0;
    assert(xsim_identity_public_lstatx_np("/tmp/b", &st, NULL) == 0);
    assert(orig_lstatx_calls == 0);
    assert(statat_calls == 2 && last_dir == -2 && last_flags == 0x20 && last_abi == 1);
    assert(st == 0x1122334455667788ULL);

    st = 0;
    assert(xsim_identity_public_fstatx_np(7, &st, NULL) == 0);
    assert(orig_fstatx_calls == 0);
    assert(fstat_calls == 1 && last_fd == 7 && last_abi == 1);
    assert(st == 0x8877665544332211ULL);

    /* 2. fsec != NULL calls original_*statx_np, preserves fsec, remaps *b */
    st = 0;
    fsec = 0;
    assert(xsim_identity_public_statx_np("/tmp/c", &st, &fsec) == 0);
    assert(orig_statx_calls == 1);
    assert(fsec == 0xCAFEBABEU);
    assert(st == 0x1122334455667788ULL);
    assert(last_flags == 0 && last_abi == 1);

    st = 0;
    fsec = 0;
    assert(xsim_identity_public_lstatx_np("/tmp/d", &st, &fsec) == 0);
    assert(orig_lstatx_calls == 1);
    assert(fsec == 0xCAFE0002U);
    assert(st == 0x1122334455667788ULL);
    assert(last_flags == 0x20 && last_abi == 1);

    st = 0;
    fsec = 0;
    assert(xsim_identity_public_fstatx_np(9, &st, &fsec) == 0);
    assert(orig_fstatx_calls == 1);
    assert(fsec == 0xCAFE0003U);
    assert(st == 0x8877665544332211ULL);
    assert(last_fd == 9 && last_abi == 1);

    /* 3. fsec != NULL and b == NULL skips stat overwrite and returns 0 */
    fsec = 0;
    int prev_statat = statat_calls;
    int prev_fstat = fstat_calls;
    assert(xsim_identity_public_statx_np("/tmp/e", NULL, &fsec) == 0);
    assert(statat_calls == prev_statat);
    assert(fsec == 0xCAFEBABEU);
    assert(xsim_identity_public_fstatx_np(11, NULL, &fsec) == 0);
    assert(fstat_calls == prev_fstat);
    assert(fsec == 0xCAFE0003U);

    /* 4. Error from original_*statx_np propagates rc and errno without touching remapped stat */
    orig_rc = -1;
    orig_errno = 2; /* ENOENT */
    test_err = 0;
    st = 0x5555ULL;
    assert(xsim_identity_public_statx_np("/missing", &st, &fsec) == -1);
    assert(test_err == 2 && st == 0x5555ULL);
    test_err = 0;
    assert(xsim_identity_public_lstatx_np("/missing", &st, &fsec) == -1);
    assert(test_err == 2 && st == 0x5555ULL);
    test_err = 0;
    assert(xsim_identity_public_fstatx_np(-1, &st, &fsec) == -1);
    assert(test_err == 2 && st == 0x5555ULL);

    /* 5. Identity failure sets errno via public_result */
    orig_rc = 0;
    statat_rv = -45;
    test_err = 0;
    assert(xsim_identity_public_statx_np("/bad", &st, NULL) == -1 && test_err == 45);
    fstat_rv = -9;
    test_err = 0;
    assert(xsim_identity_public_fstatx_np(-1, &st, &fsec) == -1 && test_err == 9);

    puts("statx_interpose_ok");
    return 0;
}
'''


class StatxNpInterposeTests(unittest.TestCase):
    def test_statx_np_compile_both_modes_and_runtime_logic(self) -> None:
        src = ROOT / "native/filesystem_api_interpose.c"
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name, defs in (
                ("sim.o", ["-DXSIM_SIMULATOR_PUBLIC"]),
                ("host.o", ["-DXSIM_DISABLE_PUBLIC_INTERPOSE"]),
            ):
                subprocess.run(
                    [
                        "clang-19",
                        "--target=x86_64-apple-macos11.0",
                        "-std=c11",
                        "-ffreestanding",
                        "-fPIC",
                        "-O2",
                        "-Wall",
                        "-Wextra",
                        "-Werror",
                        *defs,
                        "-I",
                        str(ROOT / "native"),
                        "-c",
                        str(src),
                        "-o",
                        str(work / name),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )

            obj = work / "interpose_host_test.o"
            subprocess.run(
                [
                    "clang-19",
                    "-std=c11",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-DXSIM_SIMULATOR_PUBLIC",
                    "-DXSIM_DISABLE_PUBLIC_INTERPOSE",
                    "-DXSIM_TEST_STATX_NP",
                    "-I",
                    str(ROOT / "native"),
                    "-c",
                    str(src),
                    "-o",
                    str(obj),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            fix_c = work / "fixture.c"
            fix_c.write_text(FIXTURE_C, encoding="utf-8")
            fix_bin = work / "fixture"
            subprocess.run(
                ["clang-19", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", str(fix_c), str(obj), "-o", str(fix_bin)],
                check=True,
                capture_output=True,
                text=True,
            )
            res = subprocess.run([str(fix_bin)], check=True, capture_output=True, text=True)
            self.assertIn("statx_interpose_ok", res.stdout)


if __name__ == "__main__":
    unittest.main()
