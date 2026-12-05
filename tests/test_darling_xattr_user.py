"""Tests for Darling libsystem_kernel user.* xattr patch and xattr_user.h helpers."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH_PATH = ROOT / "native/patches/darling-libsystem-kernel-xattr-user.patch"
XATTR_DIR = Path(
    "/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu/darling/"
    "src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/xattr"
)
XNU_SUBMODULE = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu")

HOST_TEST_C = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define EFAULT 14
#define EINVAL 22
#define ERANGE 34
#define ENAMETOOLONG 63
#define ENOATTR 93
#define LINUX_ENODATA 61
#define LINUX_EACCES 13
#define BSD_EACCES 13

static int last_bsd_input = 0;
static int errno_linux_to_bsd(int err) {
    last_bsd_input = err;
    return err == -LINUX_EACCES ? -BSD_EACCES : err;
}

#define XSIM_XATTR_HOST_TEST 1
#include "xattr_user.h"

int main(void) {
    char out[264];

    /* 1. xsim_xattr_errno maps LINUX_ENODATA (-61) -> -ENOATTR (-93) locally only */
    assert(xsim_xattr_errno(-LINUX_ENODATA) == -ENOATTR);
    last_bsd_input = 0;
    assert(xsim_xattr_errno(-LINUX_EACCES) == -BSD_EACCES);
    assert(last_bsd_input == -LINUX_EACCES);

    /* 2. xsim_xattr_linux_flags maps Darwin create/replace bits to Linux flags */
    assert(xsim_xattr_linux_flags(0) == 0);
    assert(xsim_xattr_linux_flags(XATTR_NOFOLLOW) == 0);
    assert(xsim_xattr_linux_flags(XATTR_CREATE) == 1);
    assert(xsim_xattr_linux_flags(XATTR_REPLACE) == 2);
    assert(xsim_xattr_linux_flags(XATTR_CREATE | XATTR_REPLACE) == 3);

    /* 3. xsim_xattr_prefix_name validates inputs and unconditionally adds user. */
    assert(xsim_xattr_prefix_name(NULL, out, sizeof(out)) == -EFAULT);
    assert(xsim_xattr_prefix_name("", out, sizeof(out)) == -EINVAL);
    assert(xsim_xattr_prefix_name("a", out, 6) == -ENAMETOOLONG);
    assert(xsim_xattr_prefix_name("abcdef", out, 10) == -ENAMETOOLONG);
    assert(xsim_xattr_prefix_name("com.apple.FinderInfo", out, sizeof(out)) == 0);
    assert(strcmp(out, "user.com.apple.FinderInfo") == 0);
    assert(xsim_xattr_prefix_name("user.nested", out, sizeof(out)) == 0);
    assert(strcmp(out, "user.user.nested") == 0);

    /* 4. xsim_xattr_filter_user_list filters non-user.* and strips user. */
    assert(xsim_xattr_filter_user_list("", 0, out, sizeof(out)) == 0);
    assert(xsim_xattr_filter_user_list("", 0, NULL, 0) == 0);

    const char only_non_user[] = "security.selinux\0trusted.overlay.opaque\0";
    assert(xsim_xattr_filter_user_list(only_non_user, sizeof(only_non_user) - 1, NULL, 0) == 0);
    assert(xsim_xattr_filter_user_list(only_non_user, sizeof(only_non_user) - 1, out, sizeof(out)) == 0);

    const char mixed[] =
        "security.selinux\0"
        "user.com.apple.FinderInfo\0"
        "trusted.overlay.opaque\0"
        "user.user.nested\0"
        "user.\0"
        "system.posix_acl_access\0";
    const long mixed_len = (long)(sizeof(mixed) - 1);
    const char expected[] = "com.apple.FinderInfo\0user.nested\0";
    const long exp_len = (long)(sizeof(expected) - 1);

    assert(xsim_xattr_filter_user_list(mixed, mixed_len, NULL, 0) == exp_len);
    assert(xsim_xattr_filter_user_list(mixed, mixed_len, out, 0) == exp_len);

    memset(out, 0x5A, sizeof(out));
    assert(xsim_xattr_filter_user_list(mixed, mixed_len, out, (unsigned long)(exp_len - 1)) == -ERANGE);
    assert((unsigned char)out[0] == 0x5A);

    memset(out, 0x5A, sizeof(out));
    assert(xsim_xattr_filter_user_list(mixed, mixed_len, out, (unsigned long)exp_len) == exp_len);
    assert(memcmp(out, expected, (size_t)exp_len) == 0);

    puts("xattr_user_ok");
    return 0;
}
'''


class DarlingXattrUserTests(unittest.TestCase):
    def test_patch_covers_all_eight_xattr_files_and_skips_global_errno(self) -> None:
        self.assertTrue(PATCH_PATH.is_file())
        text = PATCH_PATH.read_text(encoding="utf-8")
        modified = re.findall(r"^\+\+\+ b/(\S+)", text, re.M)
        prefix = "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/xattr/"
        expected_files = {
            prefix + name
            for name in (
                "xattr_user.h",
                "getxattr.c",
                "fgetxattr.c",
                "setxattr.c",
                "fsetxattr.c",
                "removexattr.c",
                "fremovexattr.c",
                "listxattr.c",
                "flistxattr.c",
            )
        }
        self.assertEqual(set(modified), expected_files)
        self.assertNotIn("conversion/errno.c", text)

        if (XNU_SUBMODULE / ".git").exists():
            # Verify rb1/darling's xnu submodule currently matches the applied patch cleanly.
            res = subprocess.run(
                ["git", "-C", str(XNU_SUBMODULE), "apply", "--reverse", "--check", str(PATCH_PATH)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_xattr_user_header_logic(self) -> None:
        header_text = (
            XATTR_DIR / "xattr_user.h" if (XATTR_DIR / "xattr_user.h").is_file() else None
        )
        compiler = shutil.which("clang-19") or shutil.which("cc")
        if not compiler:
            self.skipTest("C compiler unavailable")

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            if header_text is not None:
                shutil.copy2(header_text, work / "xattr_user.h")
            else:
                self.skipTest("xattr_user.h not present in rb1/darling")
            c_path = work / "test_xattr.c"
            c_path.write_text(HOST_TEST_C, encoding="utf-8")
            bin_path = work / "test_xattr"
            subprocess.run(
                [compiler, "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-I", str(work), str(c_path), "-o", str(bin_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            res = subprocess.run([str(bin_path)], check=True, capture_output=True, text=True)
            self.assertIn("xattr_user_ok", res.stdout)


if __name__ == "__main__":
    unittest.main()
