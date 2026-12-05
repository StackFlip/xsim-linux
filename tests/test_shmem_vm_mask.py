"""Offline Linux verification of masked xpc_shmem named-entry map ceiling enforcement."""
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]

FIXTURE_C = textwrap.dedent(
    r"""
    #define _GNU_SOURCE
    #define XSIM_VM_DEALLOCATE_MIG_DELTA 1
    #include "anonymous_vm.c"
    #include <errno.h>
    #include <fcntl.h>
    #include <stdint.h>
    #include <stdio.h>
    #include <stdlib.h>
    #include <string.h>
    #include <sys/mman.h>
    #include <sys/syscall.h>
    #include <unistd.h>

    static int stub_dealloc_calls;
    static int stub_map_calls;
    static int stub_next_prot;
    static int stub_next_fd = -1;
    static int stub_next_return;
    static int mock_uffd_enabled;
    static int mock_uffd_fd = -1;
    static uint32_t next_entry_handle = 0x900;

    long __linux_syscall(long n, long a1, long a2, long a3, long a4, long a5, long a6) {
        if (n == 323) {
            long r = syscall(n, a1, a2, a3, a4, a5, a6);
            if (r < 0 && errno == EPERM && mock_uffd_enabled) {
                int fd = open("/dev/null", O_RDONLY | O_CLOEXEC);
                if (fd < 0) return -errno;
                mock_uffd_fd = fd;
                return fd;
            }
            return r < 0 ? -errno : r;
        }
        if (n == 16 && mock_uffd_fd >= 0 && a1 == mock_uffd_fd) {
            unsigned long req = (unsigned long)a2;
            if (req == 0xc018aa3fUL) {
                struct share_api *api = (struct share_api *)(uintptr_t)a3;
                api->features = SHARE_FEATURES;
                api->ioctls = 0x7;
                return 0;
            }
            if (req == 0xc020aa00UL) {
                struct share_register *reg = (struct share_register *)(uintptr_t)a3;
                reg->ioctls = 1ULL << 6;
                return 0;
            }
            if (req == 0xc018aa06UL) {
                return 0;
            }
            return -22;
        }
        if (n == SYS_CLOSE && mock_uffd_fd >= 0 && a1 == mock_uffd_fd) {
            mock_uffd_fd = -1;
        }
        long r = syscall(n, a1, a2, a3, a4, a5, a6);
        return r < 0 ? -errno : r;
    }

    uint32_t mach_task_self_ = 259;

    int xsim_original_mach_vm_map(uint32_t task, uint64_t *address, uint64_t size,
        uint64_t mask, int flags, uint32_t object, uint64_t offset, int copy,
        int current, int maximum, int inheritance) {
        (void)task; (void)mask; (void)flags; (void)object; (void)offset;
        (void)copy; (void)current; (void)maximum; (void)inheritance;
        stub_map_calls++;
        if (stub_next_return) return stub_next_return;
        void *p = mmap(NULL, size, stub_next_prot, MAP_SHARED, stub_next_fd, 0);
        if (p == MAP_FAILED) return 6;
        *address = (uint64_t)(uintptr_t)p;
        return 0;
    }

    int xsim_original_mach_make_memory_entry_64(uint32_t task, uint64_t *size,
        uint64_t offset, int permission, uint32_t *handle, uint32_t parent) {
        if (task != mach_task_self_ || parent != 0 || !size || !handle) return 46;
        if (!xsim_share_flags_supported((unsigned int)permission)) return 46;
        struct share_region region;
        if (!share_region_at(offset, &region)) return 46;
        unsigned int granted = 0;
        if (!xsim_share_grant((unsigned int)permission, (unsigned int)region.protection, &granted)) return 2;
        if (!region.shared) return 46;
        *handle = next_entry_handle++;
        return 0;
    }

    static int find_converted_slot(uint64_t address, int *maximum_out) {
        for (int i = 0; i < COUNT; i++) {
            if (objects[i].converted && objects[i].address == address) {
                if (maximum_out) *maximum_out = objects[i].maximum;
                return 1;
            }
        }
        return 0;
    }

    int xsim_original_mach_vm_protect(uint32_t task, uint64_t address, uint64_t size,
        int maximum, int protection) {
        (void)task; (void)maximum;
        return mprotect((void *)(uintptr_t)address, size, protection) == 0 ? 0 : 2;
    }

    long xsim_original_sys_mprotect(void *address, size_t size, int protection) {
        return mprotect(address, size, protection) == 0 ? 0 : -errno;
    }

    int xsim_original_mach_vm_deallocate(uint32_t task, uint64_t address, uint64_t size) {
        (void)task;
        stub_dealloc_calls++;
        return munmap((void *)(uintptr_t)address, size) == 0 ? 0 : 1;
    }

    long xsim_original_sys_fork(void) { return -45; }
    long xsim_original_sys_mmap(void *a, size_t s, int p, int f, int fd, int64_t o) {
        void *r = mmap(a, s, p, f, fd, o);
        return r == MAP_FAILED ? -errno : (long)(uintptr_t)r;
    }
    long xsim_original_sys_munmap(void *a, size_t s) {
        return munmap(a, s) == 0 ? 0 : -errno;
    }

    static int verify_ro_shared_mapping(void *mapping, int ro_fd, size_t len) {
        void *remapped = mmap(NULL, len, PROT_READ, MAP_SHARED, ro_fd, 0);
        if (remapped == MAP_FAILED) return -errno;
        int ok = (memcmp(mapping, remapped, 16) == 0);
        /* O_RDONLY MAP_SHARED mapping must reject PROT_WRITE at the Linux kernel too */
        int wr = mprotect(remapped, len, PROT_READ | PROT_WRITE);
        int wr_err = wr == -1 ? errno : 0;
        munmap(remapped, len);
        if (!ok || wr != -1 || wr_err != EACCES) return -1;
        /* If running with CAP_SYS_ADMIN (as darlingserver does), also exercise /proc/self/map_files */
        char path[128];
        uintptr_t start = (uintptr_t)mapping;
        snprintf(path, sizeof(path), "/proc/self/map_files/%lx-%lx",
                 (unsigned long)start, (unsigned long)(start + len));
        int mfd = open(path, O_RDONLY | O_CLOEXEC);
        if (mfd >= 0) {
            void *p2 = mmap(NULL, len, PROT_READ, MAP_SHARED, mfd, 0);
            close(mfd);
            if (p2 == MAP_FAILED) return -2;
            int ok2 = (memcmp(mapping, p2, 16) == 0);
            int wr2 = mprotect(p2, len, PROT_READ | PROT_WRITE);
            munmap(p2, len);
            if (!ok2 || wr2 != -1) return -3;
        } else if (errno != EPERM && errno != EACCES) {
            return -4;
        }
        return 0;
    }

    int main(void) {
        char tmpl[] = "/tmp/xsim-shmem-mask-XXXXXX";
        int rw_fd = mkstemp(tmpl);
        if (rw_fd < 0) return 1;
        unlink(tmpl);
        if (ftruncate(rw_fd, 8192) != 0) return 2;
        if (pwrite(rw_fd, "ICONDATA01234567", 16, 0) != 16) return 3;

        /* Reopen same inode O_RDONLY just like darlingserver does for RO shared entry */
        char fdpath[64];
        snprintf(fdpath, sizeof(fdpath), "/proc/self/fd/%d", rw_fd);
        int ro_fd = open(fdpath, O_RDONLY | O_CLOEXEC);
        if (ro_fd < 0) return 4;

        /* 1. Verify O_RDONLY MAP_SHARED mapping enforces EACCES on PROT_WRITE */
        void *file_ro = mmap(NULL, 8192, PROT_READ, MAP_SHARED, ro_fd, 0);
        if (file_ro == MAP_FAILED) return 5;
        if (verify_ro_shared_mapping(file_ro, ro_fd, 8192) != 0) return 6;
        munmap(file_ro, 8192);

        /* 2. Test xsim_mach_vm_map with copy=0, cur=0x43, max=0x43 on RO shared entry (xpc_shmem_map shape) */
        stub_next_fd = ro_fd;
        stub_next_prot = PROT_READ;
        stub_next_return = 0;
        uint64_t addr_ro = 0;
        int kr = xsim_mach_vm_map(mach_task_self_, &addr_ro, 8192, 0, 1, 77, 0, 0, 0x43, 0x43, VM_INHERIT_NONE);
        if (kr != 0 || addr_ro == 0) { fprintf(stderr, "ro map failed kr=%d\n", kr); return 10; }
        if (memcmp((void *)(uintptr_t)addr_ro, "ICONDATA01234567", 16) != 0) return 11;
        /* Recorded maximum must be 1 (R), so PROT_WRITE and PROT_EXEC are refused locally */
        if (xsim_sys_mprotect((void *)(uintptr_t)addr_ro, 8192, PROT_READ | PROT_WRITE) != -13) return 12;
        if (xsim_mach_vm_protect(mach_task_self_, addr_ro, 8192, 0, PROT_READ | PROT_WRITE) != 2) return 13;
        if (xsim_sys_mprotect((void *)(uintptr_t)addr_ro, 8192, PROT_READ) != 0) return 14;
        munmap((void *)(uintptr_t)addr_ro, 8192);
        forget(addr_ro, 8192);

        /* 3. Test xsim_mach_vm_map with copy=0, cur=0x43, max=0x43 on RW shared entry */
        stub_next_fd = rw_fd;
        stub_next_prot = PROT_READ | PROT_WRITE;
        uint64_t addr_rw = 0;
        kr = xsim_mach_vm_map(mach_task_self_, &addr_rw, 8192, 0, 1, 78, 0, 0, 0x43, 0x43, VM_INHERIT_NONE);
        if (kr != 0 || addr_rw == 0) { fprintf(stderr, "rw map failed kr=%d\n", kr); return 20; }
        if (xsim_sys_mprotect((void *)(uintptr_t)addr_rw, 8192, PROT_READ | PROT_WRITE) != 0) return 21;
        if (xsim_sys_mprotect((void *)(uintptr_t)addr_rw, 8192, PROT_READ | PROT_EXEC) != -13) return 22;
        munmap((void *)(uintptr_t)addr_rw, 8192);
        forget(addr_rw, 8192);

        /* 4. Test xsim_mach_vm_map with copy=1, cur=0x43, max=0x43 (existing large XPC DATA shape) */
        uint64_t addr_copy = 0;
        kr = xsim_mach_vm_map(mach_task_self_, &addr_copy, 8192, 0, 1, 79, 0, 1, 0x43, 0x43, VM_INHERIT_NONE);
        if (kr != 0 || addr_copy == 0) return 30;
        if (xsim_sys_mprotect((void *)(uintptr_t)addr_copy, 8192, PROT_READ | PROT_WRITE) != 0) return 31;
        if (xsim_sys_mprotect((void *)(uintptr_t)addr_copy, 8192, PROT_READ | PROT_EXEC) != -13) return 32;
        munmap((void *)(uintptr_t)addr_copy, 8192);
        forget(addr_copy, 8192);

        /* 5. Mixed / unequal mask shapes must be rejected before calling server */
        int before = stub_map_calls;
        uint64_t addr_bad = 0;
        if (xsim_mach_vm_map(mach_task_self_, &addr_bad, 8192, 0, 1, 80, 0, 0, 0x41, 0x43, VM_INHERIT_NONE) != 46) return 40;
        if (xsim_mach_vm_map(mach_task_self_, &addr_bad, 8192, 0, 1, 80, 0, 0, 0x43, 0x03, VM_INHERIT_NONE) != 46) return 41;
        if (xsim_mach_vm_map(mach_task_self_, &addr_bad, 8192, 0, 1, 80, 0, 0, 0x01, 0x43, VM_INHERIT_NONE) != 46) return 42;
        if (stub_map_calls != before) return 43;

        /* 6. Verify mach_make_memory_entry_64 converts MAP_PRIVATE anonymous RW and RO buffers
         *    for 0x400043 (_xpc_shmem_create), 0x400041 (_xpc_shmem_create_readonly), and 0x500043/41. */
        mock_uffd_enabled = 1;
        static const struct {
            int prot;
            int perm;
            int expected_kr;
            int expect_shared;
            int expect_prot;
            int expect_max;
            const char *tag;
        } cases[] = {
            { PROT_READ | PROT_WRITE, 0x400043, 0, 1, 3, 7, "RW_400043" },
            { PROT_READ | PROT_WRITE, 0x400041, 0, 1, 3, 7, "RW_400041" },
            { PROT_READ | PROT_WRITE, 0x500043, 0, 1, 3, 7, "RW_500043" },
            { PROT_READ | PROT_WRITE, 0x500041, 0, 1, 3, 7, "RW_500041" },
            { PROT_READ,              0x400043, 0, 1, 1, 1, "RO_400043" },
            { PROT_READ,              0x400041, 0, 1, 1, 1, "RO_400041" },
            { PROT_READ,              0x400001, 0, 1, 1, 1, "RO_400001" },
            { PROT_READ,              0x400003, 2, 0, 1, 0, "RO_400003_PROT_FAIL" },
            { PROT_READ | PROT_WRITE, 0x400047, 46, 0, 3, 0, "RW_400047_EXEC_REFUSED" },
            { PROT_READ | PROT_WRITE, 0x200043, 46, 0, 3, 0, "RW_200043_COPY_REFUSED" },
        };
        for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
            void *buf = mmap(NULL, 8192, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            if (buf == MAP_FAILED) return 50;
            snprintf((char *)buf, 64, "PAYLOAD_%s_%zu", cases[i].tag, i);
            if (cases[i].prot != (PROT_READ | PROT_WRITE)) {
                if (mprotect(buf, 8192, cases[i].prot) != 0) return 51;
            }
            uint64_t sz = 4096;
            uint32_t handle = 0;
            int r = xsim_mach_make_memory_entry_64(mach_task_self_, &sz, (uintptr_t)buf, cases[i].perm, &handle, 0);
            if (r != cases[i].expected_kr) {
                fprintf(stderr, "case %s kr=%d expected=%d\n", cases[i].tag, r, cases[i].expected_kr);
                return 52;
            }
            struct share_region reg;
            if (!share_region_at((uintptr_t)buf, &reg)) return 53;
            if (reg.shared != cases[i].expect_shared || reg.protection != cases[i].expect_prot) {
                fprintf(stderr, "case %s shared=%d prot=%d\n", cases[i].tag, reg.shared, reg.protection);
                return 54;
            }
            char expected_payload[64];
            snprintf(expected_payload, sizeof(expected_payload), "PAYLOAD_%s_%zu", cases[i].tag, i);
            if (strcmp((const char *)buf, expected_payload) != 0) return 55;
            if (cases[i].expect_shared) {
                int recorded_max = -1;
                if (!handle || !find_converted_slot((uintptr_t)buf, &recorded_max) || recorded_max != cases[i].expect_max) {
                    fprintf(stderr, "case %s handle=%u max=%d\n", cases[i].tag, handle, recorded_max);
                    return 56;
                }
                if (xsim_mach_vm_deallocate(mach_task_self_, (uintptr_t)buf, 8192) != 0) return 57;
            } else {
                if (handle != 0) return 58;
                munmap(buf, 8192);
            }
        }

        close(ro_fd);
        close(rw_fd);
        printf("shmem_vm_mask_ok=1 ro_max=1 rw_max=3 make_entry_share=1\n");
        return 0;
    }
    """
)


class ShmemVmMaskTests(unittest.TestCase):
    def test_masked_shared_and_copy_ceilings_and_map_files(self):
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='xsim-shmem-mask-') as tmp:
            src = Path(tmp) / 'fixture.c'
            exe = Path(tmp) / 'fixture'
            src.write_text(FIXTURE_C)
            subprocess.run(
                [
                    'cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-function', '-Wno-unused-variable',
                    f'-I{ROOT / "native"}', str(src), '-o', str(exe),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('shmem_vm_mask_ok=1 ro_max=1 rw_max=3 make_entry_share=1', result.stdout)


if __name__ == '__main__':
    unittest.main()
