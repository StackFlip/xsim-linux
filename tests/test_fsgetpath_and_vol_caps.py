"""Unit tests for truthful attr_volume capabilities and xsim_identity_fsgetpath."""
import ctypes as C
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RETURNED = 0x80000000

FIXTURE_C = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static int mock_fs_enabled;
static uint64_t mock_fs_type;
static uint64_t mock_mount_id = 77;
static uint64_t mock_empty_ino = 1234;
static int mock_ioctl_rc;
static char mock_btrfs_rel[4096];
static int mock_xattr_cap_rc;
static char mock_xattr_cap_val[16];
static int mock_xattr_path_rc;
static char mock_xattr_path_val[4096];

static int mock_mountinfo_enabled;
static char mock_mountinfo_file[4096];
static char mock_stat_dir_path[4096];
static uint64_t mock_stat_dir_mount_id;
static int mock_dir_fd = -1;

static int mock_verify_enabled;
static char mock_verify_path[4096];
static uint64_t mock_verify_ino;
static uint64_t mock_verify_mount_id;
static int mock_sibling_unexpand;

static int raw(int n, long a, long b, long c, long d, long e, long f)
{
    if (n == 257 && mock_mountinfo_enabled &&
        strcmp((const char *)b, "/proc/self/mountinfo") == 0) {
        long r = syscall(n, -100, (long)mock_mountinfo_file, O_RDONLY | O_CLOEXEC, 0);
        return r == -1 ? -errno : (int)r;
    }
    if (n == 257 && mock_mountinfo_enabled &&
        strcmp((const char *)b, mock_stat_dir_path) == 0) {
        long r = syscall(n, -100, (long)"/dev/null", O_RDONLY | O_CLOEXEC, 0);
        if (r >= 0) mock_dir_fd = (int)r;
        return r == -1 ? -errno : (int)r;
    }
    if (n == 3 && mock_dir_fd >= 0 && (int)a == mock_dir_fd) {
        mock_dir_fd = -1;
        long r = syscall(n, a, b, c, d, e, f);
        return r == -1 ? -errno : (int)r;
    }
    if (mock_fs_enabled || mock_mountinfo_enabled) {
        int is_mock_fd = (mock_dir_fd >= 0 && (int)a == mock_dir_fd);
        if (n == 138 && (mock_fs_enabled || is_mock_fd)) {
            uint64_t *fs = (uint64_t *)b;
            memset(fs, 0, 15 * sizeof(uint64_t));
            fs[0] = mock_fs_type;
            return 0;
        }
        if (n == 332 && (mock_fs_enabled || is_mock_fd) &&
            ((const char *)b)[0] == '\0' && (c & 0x1000)) {
            uint32_t *u32 = (uint32_t *)e;
            uint64_t *u64 = (uint64_t *)e;
            memset((void *)e, 0, 256);
            u32[0] = 0x1fff;
            u32[1] = 4096;
            u32[4] = 1;
            *(uint16_t *)((char *)e + 28) = 0040755;
            u64[4] = mock_empty_ino;
            *(uint64_t *)((char *)e + 144) = mock_stat_dir_mount_id ? mock_stat_dir_mount_id : mock_mount_id;
            return 0;
        }
        if (n == 193 && (mock_fs_enabled || is_mock_fd)) {
            const char *name = (const char *)b;
            if (strcmp(name, "user.xsim.apfs.path_from_id_cap") == 0) {
                if (mock_xattr_cap_rc < 0) return mock_xattr_cap_rc;
                size_t cp = (size_t)mock_xattr_cap_rc;
                if (cp > (size_t)d) cp = (size_t)d;
                memcpy((void *)c, mock_xattr_cap_val, cp);
                return (int)cp;
            }
            if (strncmp(name, "user.xsim.apfs.path_from_id.", 28) == 0) {
                if (mock_xattr_path_rc < 0) return mock_xattr_path_rc;
                size_t len = strlen(mock_xattr_path_val);
                if (len > (size_t)d) return -ERANGE;
                memcpy((void *)c, mock_xattr_path_val, len);
                return (int)len;
            }
        }
        if (n == 16 && (unsigned long)b == 0xc0389423UL && (mock_fs_enabled || is_mock_fd)) {
            if (mock_ioctl_rc < 0) return mock_ioctl_rc;
            struct { uint64_t inum, size, reserved[4], fspath; } *args = (void *)c;
            if (mock_btrfs_rel[0] && args->fspath && args->size >= 64) {
                char *out = (char *)(uintptr_t)args->fspath;
                memset(out, 0, args->size);
                size_t slen = strlen(mock_btrfs_rel) + 1;
                if (16 + 8 + slen <= args->size) {
                    size_t pos = args->size - slen;
                    memcpy(out + pos, mock_btrfs_rel, slen);
                    uint32_t ec = 1;
                    uint64_t off = (uint64_t)(pos - 16);
                    memcpy(out + 8, &ec, 4);
                    memcpy(out + 16, &off, 8);
                }
            }
            return 0;
        }
    }
    if (n == 332 && mock_verify_enabled && ((const char *)b)[0] == '/') {
        const char *path = (const char *)b;
        if (strcmp(path, mock_verify_path) == 0) {
            uint32_t *u32 = (uint32_t *)e;
            uint64_t *u64 = (uint64_t *)e;
            memset((void *)e, 0, 256);
            u32[0] = 0x1fff;
            u64[4] = mock_verify_ino;
            *(uint64_t *)((char *)e + 144) = mock_verify_mount_id;
            return 0;
        }
        return -ENOENT;
    }
    long r = syscall(n, a, b, c, d, e, f);
    return r == -1 ? -errno : (int)r;
}
#define __linux_syscall raw
int *__error(void) { return &errno; }
static int fixture_atfd(int n) { return n == -2 ? -100 : n; }
struct lookup { char path[4096]; unsigned flags; int directory; };
static int fixture_expand(struct lookup *p) { (void)p; return 0; }
static int fixture_unexpand(void *p) {
    char *s = (char *)p;
    if (mock_sibling_unexpand) {
        memmove(s, s + 1, strlen(s)); /* simulate missing leading '/' sibling bug */
        return 0;
    }
    if (s[0] == '/') {
        static const char pfx[] = "/Volumes/SystemRoot";
        size_t plen = sizeof(pfx) - 1, slen = strlen(s);
        if (plen + slen >= 4096) return -ENAMETOOLONG;
        memmove(s + plen, s, slen + 1);
        memcpy(s, pfx, plen);
    }
    return 0;
}
static int fixture_translate(int n) {
    switch (-n) {
    case ENAMETOOLONG: return -63;
    case ELOOP: return -62;
    case ENOSPC: return -28;
    case EOPNOTSUPP: return -45;
    case ENOSYS: return -78;
    default: return n;
    }
}
static long fixture_original(void) { return -45; }
#define XSIM_VCHROOT_POINTER_DELTA ((intptr_t)fixture_expand - (intptr_t)raw)
#define XSIM_ATFD_POINTER_DELTA ((intptr_t)fixture_atfd - (intptr_t)raw)
#define XSIM_UNEXPAND_POINTER_DELTA ((intptr_t)fixture_unexpand - (intptr_t)raw)
#define XSIM_GETATTRLISTAT_POINTER_DELTA ((intptr_t)fixture_original - (intptr_t)raw)
#define XSIM_ERRNO_POINTER_DELTA ((intptr_t)fixture_translate - (intptr_t)raw)
#define XSIM_FILESYSTEM_IDENTITY

static uint32_t mock_id_pair[2] = { 0x11223344, 0x55667788 };
int xsim_filesystem_identity(int fd, uint32_t pair[2]) {
    if (raw(72, fd, 1, 0, 0, 0, 0) < 0) return -9;
    pair[0] = mock_id_pair[0];
    pair[1] = mock_id_pair[1];
    return 0;
}

#include "../native/filesystem.c"
#include "../native/filesystem_private_dispatch.c"

long fixture_getattrlist(const char *path, const struct xsim_attrs *a, void *b, size_t n, unsigned long opt) {
    return xsim_sys_getattrlist(path, a, b, n, opt);
}

void fixture_reset_mocks(void) {
    mock_fs_enabled = 0;
    mock_fs_type = 0;
    mock_mount_id = 77;
    mock_empty_ino = 1234;
    mock_ioctl_rc = 0;
    mock_btrfs_rel[0] = 0;
    mock_xattr_cap_rc = -ENODATA;
    mock_xattr_cap_val[0] = 0;
    mock_xattr_path_rc = -ENODATA;
    mock_xattr_path_val[0] = 0;
    mock_mountinfo_enabled = 0;
    mock_mountinfo_file[0] = 0;
    mock_stat_dir_path[0] = 0;
    mock_stat_dir_mount_id = 0;
    mock_dir_fd = -1;
    mock_verify_enabled = 0;
    mock_verify_path[0] = 0;
    mock_verify_ino = 0;
    mock_verify_mount_id = 0;
    mock_sibling_unexpand = 0;
    mock_id_pair[0] = 0x11223344;
    mock_id_pair[1] = 0x55667788;
}

void fixture_set_fs_mock(int enabled, uint64_t fs_type, uint64_t empty_ino, int ioctl_rc,
                         int xattr_cap_rc, const char *xattr_cap_val) {
    mock_fs_enabled = enabled;
    mock_fs_type = fs_type;
    mock_empty_ino = empty_ino;
    mock_ioctl_rc = ioctl_rc;
    mock_xattr_cap_rc = xattr_cap_rc;
    if (xattr_cap_val && xattr_cap_rc > 0) {
        size_t n = (size_t)xattr_cap_rc;
        if (n >= sizeof(mock_xattr_cap_val)) n = sizeof(mock_xattr_cap_val) - 1;
        memcpy(mock_xattr_cap_val, xattr_cap_val, n);
    }
}

void fixture_set_fsgetpath_mock(const char *mountinfo_file, const char *mount_on, uint64_t mount_id,
                                uint64_t fs_type, uint32_t fsid0, uint32_t fsid1,
                                int xattr_rc, const char *xattr_val,
                                int ioctl_rc, const char *btrfs_rel,
                                const char *verify_path, uint64_t verify_ino, uint64_t verify_mount_id,
                                int sibling_unexpand) {
    mock_mountinfo_enabled = 1;
    snprintf(mock_mountinfo_file, sizeof(mock_mountinfo_file), "%s", mountinfo_file);
    snprintf(mock_stat_dir_path, sizeof(mock_stat_dir_path), "%s", mount_on);
    mock_stat_dir_mount_id = mount_id;
    mock_fs_type = fs_type;
    mock_id_pair[0] = fsid0;
    mock_id_pair[1] = fsid1;
    mock_xattr_path_rc = xattr_rc;
    if (xattr_val) snprintf(mock_xattr_path_val, sizeof(mock_xattr_path_val), "%s", xattr_val);
    else mock_xattr_path_val[0] = 0;
    mock_ioctl_rc = ioctl_rc;
    if (btrfs_rel) snprintf(mock_btrfs_rel, sizeof(mock_btrfs_rel), "%s", btrfs_rel);
    else mock_btrfs_rel[0] = 0;
    mock_verify_enabled = verify_path != NULL;
    if (verify_path) snprintf(mock_verify_path, sizeof(mock_verify_path), "%s", verify_path);
    else mock_verify_path[0] = 0;
    mock_verify_ino = verify_ino;
    mock_verify_mount_id = verify_mount_id;
    mock_sibling_unexpand = sibling_unexpand;
}
"""


class Attrs(C.Structure):
    _fields_ = [
        ("count", C.c_uint16),
        ("reserved", C.c_uint16),
        ("common", C.c_uint32),
        ("volume", C.c_uint32),
        ("directory", C.c_uint32),
        ("file", C.c_uint32),
        ("fork", C.c_uint32),
    ]


class FsgetpathAndVolCapsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory()
        cls.base = Path(cls.work.name).resolve()
        src = cls.base / "fixture.c"
        so = cls.base / "fixture.so"
        src.write_text(FIXTURE_C, encoding="utf-8")
        proc = subprocess.run(
            [
                "cc",
                "-shared",
                "-fPIC",
                "-std=c11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-I",
                str(ROOT / "native"),
                str(src),
                "-o",
                str(so),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stdout + proc.stderr)
        cls.lib = C.CDLL(str(so))
        cls.lib.fixture_getattrlist.argtypes = [
            C.c_char_p,
            C.c_void_p,
            C.c_void_p,
            C.c_size_t,
            C.c_ulong,
        ]
        cls.lib.fixture_getattrlist.restype = C.c_long
        cls.lib.fixture_set_fs_mock.argtypes = [
            C.c_int,
            C.c_uint64,
            C.c_uint64,
            C.c_int,
            C.c_int,
            C.c_char_p,
        ]
        cls.lib.fixture_set_fsgetpath_mock.argtypes = [
            C.c_char_p,
            C.c_char_p,
            C.c_uint64,
            C.c_uint64,
            C.c_uint32,
            C.c_uint32,
            C.c_int,
            C.c_char_p,
            C.c_int,
            C.c_char_p,
            C.c_char_p,
            C.c_uint64,
            C.c_uint64,
            C.c_int,
        ]
        cls.lib.xsim_identity_fsgetpath.argtypes = [
            C.c_void_p,
            C.c_size_t,
            C.c_void_p,
            C.c_uint64,
        ]
        cls.lib.xsim_identity_fsgetpath.restype = C.c_long
        cls.probe_dir = cls.base / "target"
        cls.probe_dir.mkdir()

    @classmethod
    def tearDownClass(cls):
        cls.work.cleanup()

    def setUp(self):
        self.lib.fixture_reset_mocks()

    def call_vol_caps(self):
        attrs = Attrs(5, 0, RETURNED, 0x20000, 0, 0, 0)
        buf = C.create_string_buffer(256)
        rc = self.lib.fixture_getattrlist(
            str(self.probe_dir).encode(), C.byref(attrs), buf, 256, 1
        )
        self.assertEqual(rc, 0)
        length = struct.unpack_from("<I", buf.raw, 0)[0]
        self.assertEqual(length, 56)
        return struct.unpack_from("<8I", buf.raw, 24)

    def test_attr_volume_caps_ext4_tmp_zero(self):
        self.assertEqual(self.call_vol_caps(), (0,) * 8)

    def test_attr_volume_caps_btrfs_variants(self):
        expected = (0x00024307, 0, 0, 0, 0x00024307, 0, 0, 0)
        self.lib.fixture_set_fs_mock(1, 0x9123683E, 1234, 0, 0, None)
        self.assertEqual(self.call_vol_caps(), expected)

        self.lib.fixture_set_fs_mock(1, 0x9123683E, 256, -2, 0, None)
        self.assertEqual(self.call_vol_caps(), expected)

        for err in (-1, -25):
            self.lib.fixture_set_fs_mock(1, 0x9123683E, 1234, err, 0, None)
            self.assertEqual(self.call_vol_caps(), (0,) * 8)

    def test_attr_volume_caps_fuse_apfs_variants(self):
        self.lib.fixture_set_fs_mock(1, 0x65735546, 1, 0, 1, b"1")
        self.assertEqual(self.call_vol_caps(), (0x00024207, 0, 0, 0, 0x00024207, 0, 0, 0))

        self.lib.fixture_set_fs_mock(1, 0x65735546, 1, 0, 1, b"2")
        self.assertEqual(self.call_vol_caps(), (0x00024307, 0, 0, 0, 0x00024307, 0, 0, 0))

        self.lib.fixture_set_fs_mock(1, 0x65735546, 1, 0, -61, None)
        self.assertEqual(self.call_vol_caps(), (0,) * 8)

    def _write_mountinfo(self, line: str) -> bytes:
        mi = self.base / "mountinfo"
        mi.write_text(line + "\n", encoding="utf-8")
        return str(mi).encode()

    def test_fsgetpath_validation_and_errors(self):
        fsid = (C.c_uint32 * 2)(0x11223344, 0x55667788)
        buf = C.create_string_buffer(256)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(None, 256, C.byref(fsid), 1), -12)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, 0, C.byref(fsid), 1), -22)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, 4097, C.byref(fsid), 1), -22)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, 256, None, 1), -14)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, 256, C.c_void_p(1), 1), -14)

        mi = self._write_mountinfo("77 1 0:99 / /mock/ext4 ro - ext4 /dev/nvme0 rw")
        self.lib.fixture_set_fsgetpath_mock(
            mi, b"/mock/ext4", 77, 0xEF53, 0x11223344, 0x55667788, -61, None, -25, None, None, 0, 0, 0
        )
        other_fsid = (C.c_uint32 * 2)(0x99999999, 0)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, 256, C.byref(other_fsid), 1), -2)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, 256, C.byref(fsid), 1), -45)

    def test_fsgetpath_fuse_root_and_bind_mount(self):
        fsid = (C.c_uint32 * 2)(0xAABBCCDD, 0x11223344)
        mi = self._write_mountinfo("77 1 0:105 / /ios-mount-root ro - fuse /dmg ro")
        self.lib.fixture_set_fsgetpath_mock(
            mi,
            b"/ios-mount-root",
            77,
            0x65735546,
            0xAABBCCDD,
            0x11223344,
            1,
            b"/root/Applications/MobileSMS.app/MobileSMS",
            0,
            None,
            b"/ios-mount-root/root/Applications/MobileSMS.app/MobileSMS",
            50587,
            77,
            0,
        )
        buf = C.create_string_buffer(256)
        rc = self.lib.xsim_identity_fsgetpath(buf, 256, C.byref(fsid), 50587)
        expected = b"/Volumes/SystemRoot/ios-mount-root/root/Applications/MobileSMS.app/MobileSMS\0"
        self.assertEqual(rc, len(expected))
        self.assertEqual(buf.raw[:rc], expected)

        # Too small buffer -> -ENOSPC (-28)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, len(expected) - 1, C.byref(fsid), 50587), -28)
        # Mismatched inode -> -ENOENT (-2)
        self.assertEqual(self.lib.xsim_identity_fsgetpath(buf, 256, C.byref(fsid), 99999), -2)

        # Bind mount with non-root r.root and space escaping in mountinfo
        mi2 = self._write_mountinfo(
            r"88 1 0:105 /root/iOS\040Apps /mock/Apps ro - fuse /dmg ro"
        )
        self.lib.fixture_set_fsgetpath_mock(
            mi2,
            b"/mock/Apps",
            88,
            0x65735546,
            0xAABBCCDD,
            0x11223344,
            1,
            b"/root/iOS Apps/Preferences.app/Preferences",
            0,
            None,
            b"/mock/Apps/Preferences.app/Preferences",
            60001,
            88,
            0,
        )
        rc2 = self.lib.xsim_identity_fsgetpath(buf, 256, C.byref(fsid), 60001)
        expected2 = b"/Volumes/SystemRoot/mock/Apps/Preferences.app/Preferences\0"
        self.assertEqual(rc2, len(expected2))
        self.assertEqual(buf.raw[:rc2], expected2)

    def test_fsgetpath_btrfs_subvol_and_root_256(self):
        fsid = (C.c_uint32 * 2)(0x22334455, 0)
        mi = self._write_mountinfo(
            "91 1 0:58 /xsim-linux-cache /mnt/DATA/xsim-linux-cache rw - btrfs /dev/sda1 rw"
        )
        self.lib.fixture_set_fsgetpath_mock(
            mi,
            b"/mnt/DATA/xsim-linux-cache",
            91,
            0x9123683E,
            0x22334455,
            0,
            -61,
            None,
            0,
            b"xsim-linux-cache/overlay/usr/bin/foo",
            b"/mnt/DATA/xsim-linux-cache/overlay/usr/bin/foo",
            324980940,
            91,
            0,
        )
        buf = C.create_string_buffer(256)
        rc = self.lib.xsim_identity_fsgetpath(buf, 256, C.byref(fsid), 324980940)
        expected = b"/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/overlay/usr/bin/foo\0"
        self.assertEqual(rc, len(expected))
        self.assertEqual(buf.raw[:rc], expected)

        # btrfs subvolume root objid == 256 when mounted at r.root == "/"
        mi_root = self._write_mountinfo("92 1 0:58 / /mnt/btrfs-root rw - btrfs /dev/sda1 rw")
        self.lib.fixture_set_fsgetpath_mock(
            mi_root,
            b"/mnt/btrfs-root",
            92,
            0x9123683E,
            0x22334455,
            0,
            -61,
            None,
            -2,
            None,
            b"/mnt/btrfs-root",
            256,
            92,
            0,
        )
        rc2 = self.lib.xsim_identity_fsgetpath(buf, 256, C.byref(fsid), 256)
        expected2 = b"/Volumes/SystemRoot/mnt/btrfs-root\0"
        self.assertEqual(rc2, len(expected2))
        self.assertEqual(buf.raw[:rc2], expected2)


if __name__ == "__main__":
    unittest.main()
