import ctypes
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT=Path(__file__).resolve().parents[1]


class Header(ctypes.Structure):
    _fields_=[(name,ctypes.c_uint32) for name in ("bits","size","remote","local","voucher","id")]


class Vector(ctypes.Structure):
    _fields_=[("data",ctypes.c_uint64),("receive_address",ctypes.c_uint64),
              ("send_size",ctypes.c_uint32),("receive_size",ctypes.c_uint32)]


class MachMessageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory()
        fixture=Path(cls.directory.name)/"trap.c"
        fixture.write_text("""
#include <stdint.h>
extern long syscall(long,...);
int __linux_syscall(int number,long a,long b,long c,long d,long e,long f) {
 return (int)syscall(number,a,b,c,d,e,f);
}
uint64_t calls[8][9];
int results[8], call_count;
uint64_t auxiliary[4];
int mach_msg_overwrite_trap(void *msg,uint32_t flags,uint32_t send_size,
 uint32_t receive_size,uint32_t receive_port,uint32_t timeout,uint32_t priority,
 void *receive_msg,uint32_t scatter) {
 int i=call_count++;
 if (i>=8) return -1;
 uint64_t values[]={ (uintptr_t)msg,flags,send_size,receive_size,receive_port,
 timeout,priority,(uintptr_t)receive_msg,scatter };
 for(int j=0;j<9;j++) calls[i][j]=values[j];
 return results[i];
}
int xsim_mach_msg_aux_transport(void *msg,uint32_t flags,uint32_t send_size,
 uint32_t receive_size,uint32_t receive_port,uint32_t timeout,uint32_t priority,
 void *receive_msg,void *send_aux,uint32_t send_aux_size,
 void *receive_aux,uint32_t receive_aux_size) {
 auxiliary[0]=(uintptr_t)send_aux;auxiliary[1]=send_aux_size;
 auxiliary[2]=(uintptr_t)receive_aux;auxiliary[3]=receive_aux_size;
 return mach_msg_overwrite_trap(msg,flags,send_size,receive_size,receive_port,
                              timeout,priority,receive_msg,0);
}
""")
        library=Path(cls.directory.name)/"test.so"
        subprocess.run(["cc","-shared","-fPIC","-Wall","-Wextra","-Werror",
                        str(ROOT/"native/mach_msg2.c"),str(fixture),"-o",str(library)],check=True)
        cls.library=ctypes.CDLL(str(library))
        cls.function=cls.library.mach_msg2_internal
        cls.function.argtypes=[ctypes.c_void_p]+[ctypes.c_uint64]*7
        cls.function.restype=ctypes.c_int
        cls.calls=((ctypes.c_uint64*9)*8).in_dll(cls.library,"calls")
        cls.results=(ctypes.c_int*8).in_dll(cls.library,"results")
        cls.count=ctypes.c_int.in_dll(cls.library,"call_count")
        cls.auxiliary=(ctypes.c_uint64*4).in_dll(cls.library,"auxiliary")

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def setUp(self):
        self.count.value=0
        for i in range(8):
            self.results[i]=0

    def invoke(self,data,flags=3,send_size=24,receive_size=128,bits=19):
        return self.function(data,flags,bits|(send_size<<32),101|(202<<32),
                             303|(404<<32),2|(505<<32),receive_size|(606<<32),707)

    def test_packed_scalar_header_and_trap_arguments(self):
        message=Header()
        self.assertEqual(self.invoke(ctypes.byref(message)),0)
        self.assertEqual([getattr(message,n) for n,_ in Header._fields_],
                         [19,24,101,202,303,404])
        self.assertEqual(list(self.calls[0])[1:7],[3,24,128,505,707,606])
        self.assertEqual(self.calls[0][7],ctypes.addressof(message))

    def test_complex_descriptor_count(self):
        buffer=ctypes.create_string_buffer(64)
        self.assertEqual(self.invoke(buffer,send_size=64,bits=0x80000013),0)
        self.assertEqual(ctypes.c_uint32.from_buffer(buffer,24).value,2)

    def test_vector_uses_distinct_receive_buffer(self):
        message=Header()
        received=ctypes.create_string_buffer(128)
        vector=Vector(ctypes.addressof(message),ctypes.addressof(received),24,128)
        self.assertEqual(self.invoke(ctypes.byref(vector),flags=3|(1<<32),send_size=1,receive_size=1),0)
        self.assertEqual(self.calls[0][0],ctypes.addressof(message))
        self.assertEqual(self.calls[0][7],ctypes.addressof(received))
        self.assertEqual(self.calls[0][2],24)

    def test_receive_retry_does_not_resend(self):
        message=Header()
        self.results[0]=0x10004005
        self.results[1]=0x10004005
        self.assertEqual(self.invoke(ctypes.byref(message),flags=3|0x4000),0)
        self.assertEqual(self.count.value,3)
        self.assertEqual(self.calls[0][1],3|0x4000)
        for i in (1,2):
            self.assertEqual(self.calls[i][1],2)
            self.assertEqual(self.calls[i][2],0)

    def test_requested_interrupt_is_returned(self):
        message=Header()
        self.results[0]=0x10000007
        self.assertEqual(self.invoke(ctypes.byref(message),flags=3|0x40),0x10000007)
        self.assertEqual(self.count.value,1)
        self.assertEqual(self.calls[0][1],3)

    def test_invalid_auxiliary_vector_and_flags_do_not_send(self):
        vectors=(Vector*2)()
        vectors[1].send_size=8
        self.assertEqual(self.invoke(vectors,flags=1|(1<<32),send_size=2),0x10000002)
        message=Header()
        self.assertEqual(self.invoke(ctypes.byref(message),flags=3|(1<<60)),0x10000013)
        self.assertEqual(self.count.value,0)

    def test_auxiliary_addresses_and_sizes_reach_kernel_transport(self):
        message=Header()
        received=ctypes.create_string_buffer(128)
        auxiliary=(ctypes.c_uint32*2)(0xffffffff,0xffffffff)
        vectors=(Vector*2)(Vector(ctypes.addressof(message),ctypes.addressof(received),24,128),
                           Vector(0,ctypes.addressof(auxiliary),0,8))
        self.assertEqual(self.invoke(vectors,flags=3|(5<<32),send_size=2,receive_size=2),0)
        self.assertEqual(self.count.value,1)
        self.assertEqual(self.calls[0][0],ctypes.addressof(message))
        self.assertEqual(self.calls[0][7],ctypes.addressof(received))
        self.assertEqual(list(self.auxiliary),[0,0,ctypes.addressof(auxiliary),8])
        self.assertEqual(self.calls[0][1],3)

    def test_auxiliary_receive_failure_and_early_validation_preserve_contract(self):
        received=ctypes.create_string_buffer(128)
        auxiliary=(ctypes.c_uint32*2)(0xabcdef,0x123456)
        vectors=(Vector*2)(Vector(0,ctypes.addressof(received),0,128),
                           Vector(0,ctypes.addressof(auxiliary),0,7))
        self.assertEqual(self.invoke(vectors,flags=2|(1<<32),receive_size=2),0x10004013)
        self.assertEqual(self.count.value,0)
        vectors[1].receive_size=8
        self.results[0]=0x10004003
        self.assertEqual(self.invoke(vectors,flags=2|(1<<32),receive_size=2),0x10004003)
        self.assertEqual(list(auxiliary),[0xabcdef,0x123456])
        vectors[1].receive_address=8
        self.assertEqual(self.invoke(vectors,flags=2|(1<<32),receive_size=2),0)
        self.assertEqual(self.auxiliary[2],8) # actual kernel validates copyout
        self.assertEqual(self.count.value,2)

    def test_auxiliary_limits_and_receive_retry_clear_send(self):
        message=Header()
        auxiliary=ctypes.create_string_buffer(40)
        received=ctypes.create_string_buffer(128)
        vectors=(Vector*2)(Vector(ctypes.addressof(message),ctypes.addressof(received),24,128),
            Vector(ctypes.addressof(auxiliary),ctypes.addressof(auxiliary),7,40))
        self.assertEqual(self.invoke(vectors,flags=3|(1<<32),send_size=2,receive_size=2),0x10000018)
        vectors[1].send_size=1025
        self.assertEqual(self.invoke(vectors,flags=3|(1<<32),send_size=2,receive_size=2),0x10000019)
        self.assertEqual(self.count.value,0)
        vectors[1].send_size=40
        self.results[0]=0x10004005
        self.assertEqual(self.invoke(vectors,flags=3|(1<<32),send_size=2,receive_size=2),0)
        self.assertEqual(self.count.value,2)
        self.assertEqual(self.calls[0][1],3)
        self.assertEqual(self.calls[1][1],2)
        self.assertEqual(self.auxiliary[1],0)

    def test_invalid_vector_memory_does_not_call_transport(self):
        self.assertEqual(self.invoke(8,flags=1|(1<<32),send_size=2),0x10000002)
        self.assertEqual(self.count.value,0)

    def test_small_message_does_not_dereference_body(self):
        message=Header()
        self.assertEqual(self.invoke(ctypes.byref(message),send_size=24,bits=0x80000013),0x10000008)
        self.assertEqual(self.count.value,0)


if __name__=="__main__":
    unittest.main()
