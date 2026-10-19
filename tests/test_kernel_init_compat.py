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
#include <errno.h>
int *__error(void) {return &errno;}
static void *typed_malloc(size_t size, uint64_t type) {
    (void)size; (void)type; abort();
}
static unsigned int phases,wrong_flags,raw_calls;
#ifdef XSIM_KERNEL_INIT_KQUEUE
static unsigned int close_phases;
void xsim_kqueue_spawn_prepare(void) {}
void xsim_kqueue_spawn_parent(void) {}
void xsim_kqueue_spawn_child(void) {}
int xsim_kqueue_owns_fd(int fd) {return fd==7;}
int xsim_kqueue_close(int fd) {if(fd!=7)abort();close_phases|=1;return 1;}
int kqueue_close(int fd) {if(fd!=8)abort();close_phases|=2;return 1;}
void xsim_workqueue_closed_fd(int fd) {if(fd!=9)abort();close_phases|=4;errno=2;}
void kqueue_closed_fd(int fd) {if(fd!=9)abort();close_phases|=8;errno=9;}
#endif
static void prepare(unsigned int flags,...) {phases|=1;wrong_flags|=flags!=1;}
static void parent(unsigned int flags,...) {phases|=2;wrong_flags|=flags!=1;}
static void child(unsigned int flags,...) {phases|=4;wrong_flags|=flags!=1;}
long xsim_test_original_spawn(int *pid,const char *path,const void *description,char **arguments,char **environment) {
    (void)pid;(void)path;(void)description;(void)arguments;(void)environment;++raw_calls;return -2;
}
int main(int argc, const char **argv) {
    struct { unsigned long version; uintptr_t callbacks[15]; } modern = {5,{0}};
    for (size_t i=0; i<12; ++i) modern.callbacks[i]=0x1000+i;
    modern.callbacks[12]=(uintptr_t)typed_malloc;
    struct xsim_kernel_functions legacy={.version=4};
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
#ifdef XSIM_KERNEL_INIT_KQUEUE
    if(offsetof(struct xsim_kernel_functions,kqueue_closed_fd)!=0x88||
       offsetof(struct xsim_kernel_functions,kqueue_close)!=0x90)return 15;
    if(!translated->kqueue_close||!translated->kqueue_closed_fd)return 16;
    if(translated->kqueue_close(7)!=1||translated->kqueue_close(8)!=1)return 17;
    errno=34;
    translated->kqueue_closed_fd(9);
    if(close_phases!=15)return 18;
    if(errno!=34)return 20;
    puts("complete_Darling_callback_prefix=1 close_uses_queue_owner=1 monitored_close_reaches_both_registries=1");
    puts("void_close_notification_preserves_errno_across_both_registries=1");
#else
    if(translated->kqueue_close||translated->kqueue_closed_fd)return 19;
#endif
    if(xsim_sys_posix_spawn(NULL,"missing",NULL,NULL,NULL)!=-45||raw_calls)return 9;
    struct xsim_libc_functions supplied={.version=2,.atfork_prepare_v2=prepare,.atfork_parent_v2=parent,.atfork_child_v2=child};
    struct xsim_libc_functions unsupported={.version=1},missing={.version=2};
    if(xsim_libc_functions_install(NULL)!=45||xsim_libc_functions_install(&unsupported)!=45||xsim_libc_functions_install(&missing)!=22)return 10;
    if(xsim_libc_functions_registered()||translated->posix_spawn_prepare)return 11;
    if(xsim_libc_functions_install(&supplied)||xsim_libc_functions_registered()!=&supplied)return 12;
    if(!translated->posix_spawn_prepare||!translated->posix_spawn_parent||!translated->posix_spawn_child)return 13;
    translated->posix_spawn_prepare();translated->posix_spawn_parent();translated->posix_spawn_child();
    if(phases!=7||wrong_flags||xsim_sys_posix_spawn(NULL,"missing",NULL,NULL,NULL)!=-2||raw_calls!=1)return 14;
    puts("supplied_libc_v2_callbacks=3 original_flags1=1 missing_backend_ENOTSUP45=1 actual_spawn_result_forwarded=1");
    puts("modern allocator slot never called; real handoff pointer retained");
    return 0;
}
''')
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-DXSIM_KERNEL_INIT_TEST", "-I", str(ROOT/"native"),
                        str(fixture), str(ROOT/"native/kernel_init.c"), "-o", str(cls.binary)], check=True)
        cls.queue_binary = pathlib.Path(cls.directory.name)/"kernel-queue-table"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-DXSIM_KERNEL_INIT_TEST", "-DXSIM_KERNEL_INIT_KQUEUE", "-I", str(ROOT/"native"),
                        str(fixture), str(ROOT/"native/kernel_init.c"), "-o", str(cls.queue_binary)], check=True)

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

    def test_private_queue_callbacks_use_complete_table_and_matching_backend(self):
        result=subprocess.run([str(self.queue_binary)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("close_uses_queue_owner=1 monitored_close_reaches_both_registries=1",result.stdout)
        self.assertIn("void_close_notification_preserves_errno_across_both_registries=1",result.stdout)
