import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class KernelInitializerCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.binary = pathlib.Path(cls.directory.name)/"kernel-table"
        fixture = pathlib.Path(cls.directory.name)/"fixture.c"
        fixture.write_text(r'''
#include "kernel_init.h"
#include <stdio.h>
#include <stdlib.h>
static void *typed_malloc(size_t size, uint64_t type) {
    (void)size; (void)type; abort();
}
int main(int argc, const char **argv) {
    struct { unsigned long version; uintptr_t callbacks[15]; } modern = {5,{0}};
    for (size_t i=0; i<12; ++i) modern.callbacks[i]=0x1000+i;
    modern.callbacks[12]=(uintptr_t)typed_malloc;
    struct xsim_kernel_functions legacy={4,{0},0,0,0,0};
    if (xsim_kernel_functions_prepare(&legacy,NULL)!=&legacy) return 1;
    if (xsim_kernel_functions_prepare(NULL,NULL)!=NULL) return 2;
    const char *apple[]={argc>1?argv[1]:"elf_calls=0x12345678",NULL};
    const struct xsim_kernel_functions *translated=xsim_kernel_functions_prepare(
        (const struct xsim_kernel_functions *)&modern,apple);
    if (argc>1) return translated!=NULL;
    if (!translated || translated->version!=4) return 3;
    for (size_t i=0; i<12; ++i)
        if (translated->callbacks[i]!=modern.callbacks[i]) return 4;
    void *getter=NULL;
    if (!translated->dyld_func_lookup("__dyld_get_elfcalls",&getter) || !getter) return 5;
    void *(*get_pointer)(void)=getter;
    if (get_pointer()!=(void *)0x12345678) return 6;
    if (translated->dyld_func_lookup("unsupported-name",&getter) || getter) return 7;
    if (translated->posix_spawn_prepare || translated->posix_spawn_parent ||
        translated->posix_spawn_child) return 8;
    puts("modern allocator slot never called; real handoff pointer retained");
    return 0;
}
''')
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-DXSIM_KERNEL_INIT_TEST", "-I", str(ROOT/"native"),
                        str(fixture), str(ROOT/"native/kernel_init.c"), "-o", str(cls.binary)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_modern_allocator_slot_is_not_used_as_loader_callback(self):
        result=subprocess.run([str(self.binary)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("real handoff pointer retained",result.stdout)

    def test_missing_malformed_unaligned_or_overflowing_handoff_fails(self):
        for value in ["other=0x1000", "elf_calls=0", "elf_calls=0x", "elf_calls=0xg",
                      "elf_calls=0x12345679", "elf_calls=0x10000000000000000"]:
            with self.subTest(value=value):
                result=subprocess.run([str(self.binary),value],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
