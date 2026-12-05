"""Tests for Darling libsystem_kernel madvise page-alignment patch and helper."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH_PATH = ROOT / "native/patches/darling-libsystem-kernel-madvise-align.patch"
MMAN_DIR = Path(
    "/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu/darling/"
    "src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/mman"
)
XNU_SUBMODULE = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu")

HOST_TEST_C = r'''
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>

#include "madvise_align.h"

int main(void) {
    uintptr_t out_addr = 0;
    unsigned long out_len = 0;

    /* 1. Page-aligned range stays unchanged */
    assert(xsim_madvise_align_range(0x10000UL, 0x1000UL, 4096UL, &out_addr, &out_len) == 1);
    assert(out_addr == 0x10000UL && out_len == 0x1000UL);

    /* 2. Unaligned mid-page range (exact -[_LSDataBackedPropertyList prewarm] pattern) */
    assert(xsim_madvise_align_range(0x10890UL, 0x120UL, 4096UL, &out_addr, &out_len) == 1);
    assert(out_addr == 0x10000UL && out_len == 0x1000UL);

    /* 3. Unaligned range crossing page boundary */
    assert(xsim_madvise_align_range(0x10f00UL, 0x200UL, 4096UL, &out_addr, &out_len) == 1);
    assert(out_addr == 0x10000UL && out_len == 0x2000UL);

    /* 4. Exact last byte of page */
    assert(xsim_madvise_align_range(0x10fffUL, 1UL, 4096UL, &out_addr, &out_len) == 1);
    assert(out_addr == 0x10000UL && out_len == 0x1000UL);

    /* 5. Zero-length range is no-op success (rc == 0) */
    out_addr = 0xdeadbeefUL;
    out_len = 0xdeadbeefUL;
    assert(xsim_madvise_align_range(0x10000UL, 0UL, 4096UL, &out_addr, &out_len) == 0);
    assert(xsim_madvise_align_range(0x10890UL, 0UL, 4096UL, &out_addr, &out_len) == 0);
    assert(out_addr == 0xdeadbeefUL && out_len == 0xdeadbeefUL);

    /* 6. Wraparound and length overflow return -1 (EINVAL) */
    assert(xsim_madvise_align_range((uintptr_t)UINTPTR_MAX - 0x100UL, 0x200UL, 4096UL, &out_addr, &out_len) == -1);
    assert(xsim_madvise_align_range(0x10890UL, ULONG_MAX, 4096UL, &out_addr, &out_len) == -1);
    assert(xsim_madvise_align_range((uintptr_t)(~0xfffULL), 1UL, 4096UL, &out_addr, &out_len) == -1);

    /* 7. Invalid page sizes return -1 */
    assert(xsim_madvise_align_range(0x10000UL, 0x1000UL, 0UL, &out_addr, &out_len) == -1);
    assert(xsim_madvise_align_range(0x10000UL, 0x1000UL, 4095UL, &out_addr, &out_len) == -1);

    puts("madvise_align_ok");
    return 0;
}
'''


class DarlingMadviseAlignTests(unittest.TestCase):
    def test_patch_covers_only_madvise_files_and_reverse_checks(self) -> None:
        self.assertTrue(PATCH_PATH.is_file())
        text = PATCH_PATH.read_text(encoding="utf-8")
        modified = re.findall(r"^\+\+\+ b/(\S+)", text, re.M)
        prefix = "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/mman/"
        expected_files = {prefix + "madvise.c", prefix + "madvise_align.h"}
        self.assertEqual(set(modified), expected_files)
        self.assertNotIn("conversion/errno.c", text)

        if (XNU_SUBMODULE / ".git").exists():
            res = subprocess.run(
                ["git", "-C", str(XNU_SUBMODULE), "apply", "--reverse", "--check", str(PATCH_PATH)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_madvise_align_header_logic(self) -> None:
        header_path = MMAN_DIR / "madvise_align.h"
        if not header_path.is_file():
            self.skipTest("madvise_align.h not present in rb1/darling")
        compiler = shutil.which("clang-19") or shutil.which("cc")
        if not compiler:
            self.skipTest("C compiler unavailable")

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shutil.copy2(header_path, work / "madvise_align.h")
            c_path = work / "test_madvise.c"
            c_path.write_text(HOST_TEST_C, encoding="utf-8")
            bin_path = work / "test_madvise"
            subprocess.run(
                [compiler, "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-I", str(work), str(c_path), "-o", str(bin_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            res = subprocess.run([str(bin_path)], check=True, capture_output=True, text=True)
            self.assertIn("madvise_align_ok", res.stdout)


if __name__ == "__main__":
    unittest.main()
