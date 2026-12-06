"""Offline tests for fixed anonymous overwrite (mach_vm_map) and set_maximum (mach_vm_protect)."""
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]

FREEZE_FIXTURE_C = textwrap.dedent(
    r"""
    #define _GNU_SOURCE
    #define XSIM_VM_DEALLOCATE_MIG_DELTA 1
    #include "anonymous_vm.c"
    #include <assert.h>
    #include <errno.h>
    #include <stdint.h>
    #include <stdio.h>
    #include <string.h>
    #include <sys/mman.h>
    #include <sys/syscall.h>
    #include <unistd.h>

    static int stub_orig_map_calls;

    long __linux_syscall(long n, long a1, long a2, long a3, long a4, long a5, long a6) {
        long r = syscall(n, a1, a2, a3, a4, a5, a6);
        return r < 0 ? -errno : r;
    }

    uint32_t mach_task_self_ = 259;

    int xsim_original_mach_vm_map(uint32_t task, uint64_t *address, uint64_t size,
        uint64_t mask, int flags, uint32_t object, uint64_t offset, int copy,
        int current, int maximum, int inheritance) {
        (void)task; (void)address; (void)size; (void)mask; (void)flags; (void)object;
        (void)offset; (void)copy; (void)current; (void)maximum; (void)inheritance;
        stub_orig_map_calls++;
        return 46;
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

    int main(void) {
        const size_t kConfigBytes = 16384;

        /* 1. Pre-allocate a dirty 4-page region like dyld/malloc backing before WTF::makePagesFreezable. */
        void *region = mmap(NULL, kConfigBytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        assert(region != MAP_FAILED);
        memset(region, 0x5A, kConfigBytes);

        /* 2. WTF::makePagesFreezable first tries flags=0x4080 (OVERWRITE | PERMANENT) -> K_NOT_SUPPORTED (46). */
        uint64_t addr = (uint64_t)(uintptr_t)region;
        int before_orig = stub_orig_map_calls;
        int kr = xsim_mach_vm_map(
            mach_task_self_, &addr, kConfigBytes, 0xfff, 0x4080, 0, 0, 0,
            PROT_READ | PROT_WRITE, PROT_READ | PROT_WRITE, VM_INHERIT_COPY
        );
        assert(kr == 46);
        assert(stub_orig_map_calls == before_orig);

        /* 3. Fallback flags=0x4000 (OVERWRITE) succeeds locally, zeroes pages, and records fixed_anon slot. */
        kr = xsim_mach_vm_map(
            mach_task_self_, &addr, kConfigBytes, 0xfff, 0x4000, 0, 0, 0,
            PROT_READ | PROT_WRITE, PROT_READ | PROT_WRITE, VM_INHERIT_COPY
        );
        assert(kr == 0);
        assert(addr == (uint64_t)(uintptr_t)region);
        for (size_t i = 0; i < kConfigBytes; i++) {
            assert(((unsigned char *)region)[i] == 0);
        }

        /* 4. Populate config bytes while writable. */
        uint64_t *words = (uint64_t *)region;
        words[0] = 0x1122334455667788ULL;
        words[512] = 0x8877665544332211ULL;

        /* 5. WTF::Config::permanentlyFreeze calls mach_vm_protect(self, addr, size, set_maximum=1, VM_PROT_READ). */
        assert(xsim_mach_vm_protect(mach_task_self_, addr, kConfigBytes, 1, PROT_READ) == 0);
        assert(words[0] == 0x1122334455667788ULL);
        assert(words[512] == 0x8877665544332211ULL);

        /* 6. Ceiling cannot be exceeded or raised afterward. */
        assert(xsim_mach_vm_protect(mach_task_self_, addr, kConfigBytes, 0, PROT_READ | PROT_WRITE) == 2);
        assert(xsim_sys_mprotect(region, kConfigBytes, PROT_READ | PROT_WRITE) == -13);
        assert(xsim_mach_vm_protect(mach_task_self_, addr, kConfigBytes, 1, PROT_READ | PROT_WRITE) == 2);
        assert(xsim_mach_vm_protect(mach_task_self_, addr, kConfigBytes, 0, PROT_READ) == 0);

        /* 7. Downgrading further to VM_PROT_NONE via set_maximum=1 also succeeds. */
        assert(xsim_mach_vm_protect(mach_task_self_, addr, kConfigBytes, 1, PROT_NONE) == 0);
        assert(xsim_mach_vm_protect(mach_task_self_, addr, kConfigBytes, 0, PROT_READ) == 2);

        /* 8. Partial range or untracked address set_maximum=1 still returns K_NOT_SUPPORTED (46). */
        assert(xsim_mach_vm_protect(mach_task_self_, addr, PAGE, 1, PROT_NONE) == 46);
        void *untracked = mmap(NULL, PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        assert(untracked != MAP_FAILED);
        assert(xsim_mach_vm_protect(mach_task_self_, (uint64_t)(uintptr_t)untracked, PAGE, 1, PROT_READ) == 46);
        munmap(untracked, PAGE);

        /* 9. Deallocate cleans up fixed_anon range and clears tracking. */
        assert(xsim_mach_vm_deallocate(mach_task_self_, addr, kConfigBytes) == 0);
        assert(xsim_mach_vm_protect(mach_task_self_, addr, kConfigBytes, 1, PROT_READ) == 46);

        /* 10. Aligned VM_INHERIT_COPY reservation (JSC StructureMemoryManager pattern: 32 MiB aligned, max=RW). */
        const uint64_t kAlign32M = 32ULL * 1024ULL * 1024ULL;
        uint64_t jsc_addr = 0;
        kr = xsim_mach_vm_map(
            mach_task_self_, &jsc_addr, kAlign32M, kAlign32M - 1, 0x3f000001, 0, 0, 0,
            PROT_READ | PROT_WRITE, PROT_READ | PROT_WRITE, VM_INHERIT_COPY
        );
        assert(kr == 0);
        assert(jsc_addr != 0);
        assert((jsc_addr & (kAlign32M - 1)) == 0);
        volatile unsigned char *jsc_bytes = (volatile unsigned char *)(uintptr_t)jsc_addr;
        jsc_bytes[0] = 0xAB;
        jsc_bytes[kAlign32M - 1] = 0xCD;
        assert(jsc_bytes[0] == 0xAB && jsc_bytes[kAlign32M - 1] == 0xCD);
        assert(xsim_sys_mprotect((void *)(uintptr_t)jsc_addr, PAGE, PROT_READ | PROT_EXEC) == -13);
        assert(xsim_mach_vm_protect(mach_task_self_, jsc_addr, PAGE, 0, PROT_READ | PROT_EXEC) == 2);

        /* 11. Subrange deallocate splits tracking so both prefix and suffix keep max=RW enforcement. */
        assert(xsim_mach_vm_deallocate(mach_task_self_, jsc_addr + PAGE, 2 * PAGE) == 0);
        assert(xsim_sys_mprotect((void *)(uintptr_t)jsc_addr, PAGE, PROT_READ | PROT_EXEC) == -13);
        assert(xsim_mach_vm_protect(mach_task_self_, jsc_addr + 3 * PAGE, PAGE, 0, PROT_READ | PROT_EXEC) == 2);
        assert(xsim_sys_mprotect((void *)(uintptr_t)(jsc_addr + 3 * PAGE), PAGE, PROT_READ | PROT_EXEC) == -13);
        assert(xsim_mach_vm_deallocate(mach_task_self_, jsc_addr, PAGE) == 0);
        assert(xsim_mach_vm_deallocate(mach_task_self_, jsc_addr + 3 * PAGE, kAlign32M - 3 * PAGE) == 0);

        printf("ANONYMOUS_VM_FREEZE_OK\n");
        return 0;
    }
    """
)


class AnonymousVmFreezeTests(unittest.TestCase):
    def test_wtf_make_pages_freezable_and_permanently_freeze(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="xsim-vm-freeze-") as tmp:
            src = Path(tmp) / "freeze_fixture.c"
            exe = Path(tmp) / "freeze_fixture"
            src.write_text(FREEZE_FIXTURE_C, encoding="utf-8")
            subprocess.run(
                [
                    "cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-function", "-Wno-unused-variable",
                    f"-I{ROOT / 'native'}", str(src), "-o", str(exe),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            res = subprocess.run([str(exe)], check=True, capture_output=True, text=True, timeout=10)
            self.assertIn("ANONYMOUS_VM_FREEZE_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
