"""Exercise production parser/copyout and actual Linux credential worker."""
import ctypes as C
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from tools import build_access_extended_v88 as b
from tools.build_store_replace_v87 import bind_rename
from xsim.macho import MachO

class AccessExtendedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=b.ROOT/'.cache/large');cls.work=Path(cls.temp.name)
        subprocess.run(['cc','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror',str(b.ROOT/'tests/access_extended_fixture.c'),'-o',str(cls.work/'fixture.so')],check=True,capture_output=True)
        cls.lib=C.CDLL(str(cls.work/'fixture.so'));cls.call=cls.lib.xsim_sys_access_extended
        cls.call.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_uint];cls.call.restype=C.c_long
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def request(self,path,flags=0x400,offset=16,size=1040):
        return C.create_string_buffer((struct.pack('<IiII',offset,flags,0,0)+os.fsencode(path)+b'\0').ljust(size,b'\0'),size)
    def test_static_shape_existing_missing_and_malformed(self):
        p=self.work/'destination';p.write_text('real bytes');out=(C.c_int*2)(99,77)
        r=self.request(p)
        self.assertEqual(self.call(r,1040,out,1000),0);self.assertEqual(list(out),[0,77])
        p.unlink();self.assertEqual(self.call(r,1040,out,1000),0);self.assertEqual(out[0],2)
        for offset in (0,16*65,1040,1):
            bad=self.request(p,offset=offset);out[0]=99
            self.assertEqual(self.call(bad,1040,out,1000),-22);self.assertEqual(out[0],99)
    def test_fault_limits_chaining_and_fatal_lookup(self):
        out=(C.c_int*3)(99,98,97)
        self.assertEqual(self.call(None,1040,out,0),-14)
        self.assertEqual(self.call(None,17,out,0),-22)
        self.assertEqual(self.call(None,16385,out,0),-12)
        p=self.work/'exists';p.write_text('data')
        data=struct.pack('<IiII',32,4,0,0)+struct.pack('<IiII',0,0x400,0,0)+os.fsencode(p)+b'\0'
        data=C.create_string_buffer(data)
        self.assertEqual(self.call(data,len(data),out,123),0);self.assertEqual(list(out),[0,0,97])
        self.assertEqual(self.call(data,len(data),None,0),-14)
        link=self.work/'loop';link.symlink_to('loop')
        r=self.request(link);self.assertLess(self.call(r,1040,out,0),0)
    def test_unsupported_rights_are_not_success(self):
        p=self.work/'rights';p.write_text('data');r=self.request(p,0x1000);out=C.c_int(99)
        self.assertEqual(self.call(r,1040,C.byref(out),0),0);self.assertEqual(out.value,45)
    def test_probe_compiles(self):
        subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-Wall','-Wextra','-Werror','-c',str(b.ROOT/'native/access_extended_probe.c'),'-o',str(self.work/'probe.o')],check=True,capture_output=True)
    def test_binding_slot_284_and_existing_488(self):
        dest=self.work/'host.dylib';receipt=bind_rename(b.BASE/'libsystem_kernel.dylib',dest,number=284,target='_xsim_sys_access_extended',base=b.BASE)
        self.assertEqual(receipt['number'],284)
        self.assertEqual(MachO.open(dest).symbols,MachO.open(b.BASE/'libsystem_kernel.dylib').symbols)
        self.assertIn(b'_xsim_sys_renameatx_np\0',dest.read_bytes())

    def test_controller_rejects_incomplete_results(self):
        from tools.access_extended_v88 import parse,measure
        with self.assertRaises(ValueError):parse('SUMMARY component_only=1 pass=1 original_bytes_captured=0')
        with self.assertRaises(ValueError):measure('attempt4')
