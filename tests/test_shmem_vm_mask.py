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

    long __linux_syscall(long n, long a1, long a2, long a3, long a4, long a5, long a6) {
        return syscall(n, a1, a2, a3, a4, a5, a6);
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
        (void)task; (void)size; (void)offset; (void)permission; (void)handle; (void)parent;
        return 46;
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

        close(ro_fd);
        close(rw_fd);
        printf("shmem_vm_mask_ok=1 ro_max=1 rw_max=3\n");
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
            self.assertIn('shmem_vm_mask_ok=1 ro_max=1 rw_max=3', result.stdout)


if __name__ == '__main__':
    unittest.main()
