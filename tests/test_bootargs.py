"""Buffer/ABI checks using the module's actual Linux memory-copy syscalls.

The fallback is explicitly a recording callback fixture. Genuine Darwin
sysctl passthrough is checked separately by native/bootargs_probe.c.
"""
import ctypes
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class BootargsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler=shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("a C compiler is required")
        cls.directory=tempfile.TemporaryDirectory()
        directory=Path(cls.directory.name)
        fixture=directory/"linux_syscall.c"
        fixture.write_text("""#define _GNU_SOURCE
#include <unistd.h>
#include <errno.h>
long __linux_syscall(int n,long a,long b,long c,long d,long e,long f) {
    long result=syscall(n,a,b,c,d,e,f);
    return result<0?-errno:result;
}
""")
        output=directory/"bootargs.so"
        subprocess.run([compiler,"-std=c11","-Wall","-Wextra","-Werror","-shared","-fPIC",
                        str(ROOT/"native/bootargs.c"),str(fixture),"-o",str(output)],check=True)
        cls.library=ctypes.CDLL(str(output))
        cls.call=cls.library.xsim_sysctlbyname_bootargs
        cls.call.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,
                          ctypes.POINTER(ctypes.c_size_t),ctypes.c_void_p,ctypes.c_size_t]
        cls.call.restype=ctypes.c_long
        cls.fallback_type=ctypes.CFUNCTYPE(ctypes.c_long,*cls.call.argtypes)
        cls.recorded=[]
        def fallback(name,size,old,length,new,new_size):
            cls.recorded.append((ctypes.string_at(name,size),old,new,new_size))
            return -2
        cls.fallback=cls.fallback_type(fallback)
        cls.library.xsim_bootargs_set_fallback.argtypes=[ctypes.c_void_p]
        cls.library.xsim_bootargs_set_fallback.restype=ctypes.c_int
        assert cls.library.xsim_bootargs_set_fallback(cls.fallback)==0

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_query_copy_and_zero_capacity_preserve_unwritten_bytes(self):
        length=ctypes.c_size_t()
        self.assertEqual(self.call(b"kern.bootargs",13,None,ctypes.byref(length),None,0),0)
        self.assertEqual(length.value,1)
        buffer=ctypes.create_string_buffer(b"SENTINEL")
        length.value=0
        self.assertEqual(self.call(b"kern.bootargs",13,buffer,ctypes.byref(length),None,0),-12)
        self.assertEqual(buffer.raw,b"SENTINEL\0")
        self.assertEqual(length.value,0)
        length.value=8
        self.assertEqual(self.call(b"kern.bootargs",13,buffer,ctypes.byref(length),None,0),0)
        self.assertEqual(buffer.raw,b"\0ENTINEL\0")
        self.assertEqual(length.value,1)

    def test_invalid_memory_and_read_only_write_fail_without_crashing(self):
        length=ctypes.c_size_t(1)
        self.assertEqual(self.call(b"kern.bootargs",13,8,ctypes.byref(length),None,0),-14)
        bad_length=ctypes.cast(8,ctypes.POINTER(ctypes.c_size_t))
        self.assertEqual(self.call(b"kern.bootargs",13,None,bad_length,None,0),-14)
        self.assertEqual(self.call(8,13,None,ctypes.byref(length),None,0),-14)
        self.assertEqual(self.call(b"kern.bootargs",13,None,ctypes.byref(length),b"-v",2),-1)
        self.assertEqual(length.value,1)
        self.assertEqual(self.call(b"kern.bootargs",13,None,None,None,0),0)

    def test_other_names_and_lengths_reach_original_unchanged(self):
        before=len(self.recorded)
        output=ctypes.create_string_buffer(b"unchanged")
        length=ctypes.c_size_t(9)
        self.assertEqual(self.call(b"kern.osrelease",14,output,ctypes.byref(length),None,0),-2)
        self.assertEqual(self.call(b"kern.bootargs",12,None,None,None,0),-2)
        self.assertEqual(len(self.recorded),before+2)
        self.assertEqual(self.recorded[-2][0],b"kern.osrelease")
        self.assertEqual(self.recorded[-1][0],b"kern.bootarg")
        self.assertEqual(output.value,b"unchanged")
        self.assertEqual(length.value,9)

    def test_boot_uuid_is_real_kernel_identity_and_has_atomic_string_copyout(self):
        expected=Path("/proc/sys/kernel/random/boot_id").read_text().strip().encode()+b"\0"
        self.assertEqual(len(expected),37)
        name=b"kern.bootsessionuuid"
        length=ctypes.c_size_t()
        self.assertEqual(self.call(name,len(name),None,ctypes.byref(length),None,0),0)
        self.assertEqual(length.value,37)
        for capacity in (0,1,36,37,64):
            buffer=ctypes.create_string_buffer(b"X"*64)
            length.value=capacity
            result=self.call(name,len(name),buffer,ctypes.byref(length),None,0)
            if capacity<37:
                self.assertEqual((result,length.value),(-12,0))
                self.assertEqual(buffer.raw,b"X"*64+b"\0")
            else:
                self.assertEqual((result,length.value),(0,37))
                self.assertEqual(buffer.raw[:37],expected)
                self.assertEqual(buffer.raw[37:64],b"X"*27)
        length.value=37
        self.assertEqual(self.call(name,len(name),8,ctypes.byref(length),None,0),-14)
        self.assertEqual(self.call(name,len(name),None,ctypes.byref(length),b"changed",7),-1)
        self.assertEqual(self.call(name,len(name),None,ctypes.byref(length),None,1),-22)

    def test_boot_uuid_is_consistent_for_parallel_callers(self):
        from concurrent.futures import ThreadPoolExecutor
        expected=Path("/proc/sys/kernel/random/boot_id").read_text().strip().encode()
        def read_value(_):
            buffer=ctypes.create_string_buffer(37)
            length=ctypes.c_size_t(37)
            result=self.call(b"kern.bootsessionuuid",20,buffer,ctypes.byref(length),None,0)
            return result,length.value,buffer.value
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(list(pool.map(read_value,range(24))),[(0,37,expected)]*24)

    def test_registration_preserves_the_original_callback(self):
        self.assertEqual(self.library.xsim_bootargs_set_fallback(self.fallback),0)
        self.assertEqual(self.library.xsim_bootargs_set_fallback(None),22)
        other=self.fallback_type(lambda *args:-78)
        self.assertEqual(self.library.xsim_bootargs_set_fallback(other),16)
        self.assertEqual(self.library.xsim_bootargs_set_fallback(self.call),22)


if __name__=="__main__":
    unittest.main()
