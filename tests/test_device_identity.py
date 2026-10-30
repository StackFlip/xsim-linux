"""Real descriptor/registry DEVID coherence and material failure controls."""
import ctypes as C
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from tests.test_fullpath_extended import Attrs
ROOT=Path(__file__).resolve().parents[1]

class DeviceIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work=tempfile.TemporaryDirectory(dir=ROOT/'.cache/large')
        cls.root=Path(cls.work.name);cls.binary=cls.root/'fixture.so'
        subprocess.run(['cc','-O2','-fPIC','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/device_identity_fixture.c'),'-o',str(cls.root/'fixture.o')],check=True,capture_output=True)
        subprocess.run(['c++','-std=c++17','-O2','-fPIC','-shared','-pthread','-Wall','-Wextra','-Werror',str(ROOT/'tests/device_identity_registry.cpp'),str(cls.root/'fixture.o'),'-o',str(cls.binary)],check=True,capture_output=True)
        cls.serial=0
    @classmethod
    def tearDownClass(cls):cls.work.cleanup()
    def setUp(self):
        type(self).serial+=1;p=self.root/('case'+str(self.serial)+'.so');shutil.copyfile(self.binary,p);self.lib=C.CDLL(str(p))
        self.lib.fixture_call.argtypes=[C.c_int,C.c_char_p,C.c_void_p,C.c_void_p,C.c_size_t,C.c_ulong];self.lib.fixture_call.restype=C.c_long
        self.lib.fixture_pair.argtypes=[C.c_int,C.c_void_p]
        for n in ['xsim_identity_fstat','xsim_identity_fstatfs']:
            getattr(self.lib,n).argtypes=[C.c_int,C.c_void_p,C.c_int];getattr(self.lib,n).restype=C.c_long
        self.lib.fixture_registry_limits.argtypes=[C.c_uint,C.c_uint]
        self.lib.fixture_override.argtypes=[C.c_int,C.c_uint]
    def tearDown(self):self.lib.fixture_registry_shutdown()
    def call(self,path,mask=0x8800000a,options=0x29,size=1084):
        a=Attrs(5,0,mask,0,0,0,0);b=C.create_string_buffer(b'\xa5'*4096,4096)
        rc=self.lib.fixture_call(-2,os.fsencode(path),C.byref(a),b,size,options)
        return rc,b.raw
    def pair(self,fd):
        pair=(C.c_uint*2)();rc=self.lib.fixture_pair(fd,pair)
        self.assertEqual(rc,0);return list(pair)
    def test_actual_tuple_aliases_and_stat_fsid_coherence(self):
        d=self.root/'directory';d.mkdir();(d/'alias').symlink_to('.',target_is_directory=True)
        fd=os.open(d,os.O_PATH)
        try:
            pair=self.pair(fd);self.assertGreater(pair[0],0)
            for path in [d,str(d)+'/.',d/'alias']:
                for opt in [0x29,0x21]:
                    rc,b=self.call(path,options=opt);self.assertEqual(rc,0)
                    self.assertEqual(struct.unpack_from('<6I',b)[1:],(0x8800000a,0,0,0,0))
                    self.assertEqual(struct.unpack_from('<II',b,24),(pair[0],2 if path!=d/'alias' else 5))
            for name,offset in [('xsim_identity_fstat',0),('xsim_identity_fstatfs',48)]:
                b=C.create_string_buffer(2168);self.assertEqual(getattr(self.lib,name)(fd,b,1),0)
                self.assertEqual(struct.unpack_from('<I',b.raw,offset)[0],pair[0])
            before=self.lib.fixture_rpc_count()
            rc,b=self.call(d,mask=0x80000006);self.assertEqual(rc,0)
            self.assertEqual(self.lib.fixture_rpc_count()-before,1)
            self.assertEqual(struct.unpack_from('<3I',b,24),(pair[0],*pair))
        finally:os.close(fd)
    def test_distinct_actual_backing_and_registry_limits(self):
        fds=[os.open(p,os.O_PATH) for p in ['/proc','/dev/shm']]
        try:
            pairs=[self.pair(fd) for fd in fds];self.assertNotEqual(pairs[0][0],pairs[1][0])
            for path,wanted in zip(['/proc','/dev/shm'],pairs):
                rc,b=self.call(path);self.assertEqual(rc,0);self.assertEqual(struct.unpack_from('<I',b,24)[0],wanted[0])
        finally:
            for fd in fds:os.close(fd)
    def test_representability_and_no_copyout_on_bad_reply(self):
        for low,wanted in [(0,-5),(0xffffffff,-84),(0x80000000,0),(0xfffffffe,0)]:
            self.lib.fixture_override(1,low);rc,b=self.call(self.root)
            self.assertEqual(rc,wanted)
            if wanted:self.assertEqual(b,b'\xa5'*len(b))
            else:self.assertEqual(struct.unpack_from('<I',b,24)[0],low)
    def test_epoch_change_refuses_without_publishing(self):
        self.assertEqual(self.call(self.root)[0],0)
        self.lib.fixture_registry_limits(4096,0xffffffff)
        rc,b=self.call(self.root);self.assertEqual(rc,-70);self.assertEqual(b,b'\xa5'*len(b))
    def test_exhaustion_does_not_collide(self):
        self.lib.fixture_registry_limits(4,1)
        self.assertEqual(self.call('/proc')[0],0)
        rc,b=self.call('/dev/shm');self.assertEqual(rc,-84);self.assertEqual(b,b'\xa5'*len(b))
    def test_backend_failure_and_short_buffer(self):
        self.assertEqual(self.call(self.root/'absent')[0],-2)
        before=self.lib.fixture_rpc_count();rc,b=self.call(self.root,size=3)
        self.assertEqual(rc,-34);self.assertEqual(b,b'\xa5'*len(b));self.assertEqual(self.lib.fixture_rpc_count(),before)
        self.lib.fixture_registry_shutdown();rc,b=self.call(self.root)
        self.assertEqual(rc,-5);self.assertEqual(b,b'\xa5'*len(b))
