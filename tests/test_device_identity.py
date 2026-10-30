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
        self.lib.fixture_public_fstat.argtypes=[C.c_int,C.c_void_p]
        self.lib.fixture_public_fstat.restype=C.c_int
        for n in ['xsim_identity_fstat','xsim_identity_fstatfs']:
            getattr(self.lib,n).argtypes=[C.c_int,C.c_void_p,C.c_int];getattr(self.lib,n).restype=C.c_long
        self.lib.fixture_registry_limits.argtypes=[C.c_uint,C.c_uint]
        self.lib.fixture_override.argtypes=[C.c_int,C.c_uint]
    def tearDown(self):self.lib.fixture_registry_shutdown()
    def call(self,path,mask=0x8800000a,options=0x29,size=1084,directory=0):
        a=Attrs(5,0,mask,0,directory,0,0);b=C.create_string_buffer(b'\xa5'*4096,4096)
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
    def test_complete_root_packet_error_semantics_and_lengths(self):
        path=self.root/'lsd';path.mkdir();name=b'lsd\0'
        pairfd=os.open(path,os.O_PATH)
        try:pair=self.pair(pairfd)
        finally:os.close(pairfd)
        for opt in [0x25,0x2d]:
            rc,b=self.call(path,0xa004000d,opt,822,4);self.assertEqual(rc,0)
            packed=bool(opt&8);self.assertEqual(struct.unpack_from('<6I',b),(60,0xa004000d if packed else 0x8004000d,0,4,0,0))
            off=28 if packed else 24
            if packed:self.assertEqual(struct.unpack_from('<I',b,24)[0],0)
            delta,n=struct.unpack_from('<iI',b,off);self.assertEqual((off+delta,n),(56,4))
            self.assertEqual(struct.unpack_from('<2I',b,off+8),tuple(pair))
            self.assertEqual(struct.unpack_from('<3I',b,off+16),(2,0,0))
            self.assertEqual(b[56:60],name);self.assertEqual(b[60:],b'\xa5'*(len(b)-60))
            for cap in [0,3,4,24,28,51,55,59,60,61]:
                rc,short=self.call(path,0xa004000d,opt,cap,4);self.assertEqual(rc,-34 if cap<4 else 0)
                used=0 if cap<4 else min(cap,60);self.assertEqual(short[:used],b[:used]);self.assertEqual(short[used:],b'\xa5'*(len(short)-used))
        rc,b=self.call(path,0x2004000d,0x25,822,4);self.assertEqual(rc,0)
        self.assertEqual(struct.unpack_from('<II',b),(40,0))
        rc,b=self.call(path/'absent',0xa004000d,0x25,822,4);self.assertEqual(rc,-2);self.assertEqual(b,b'\xa5'*len(b))
    def test_root_mount_alias_nonmount_and_unavailable_flags(self):
        d=self.root/'plain';d.mkdir();(self.root/'alias').symlink_to(d)
        for path,opt,wanted in [(d,0x25,0),(str(d)+'/.',0x25,0),(self.root/'alias',0x24,0),('/proc',0x25,1),('/dev/shm',0x25,1)]:
            rc,b=self.call(path,0xa004000d,opt,822,4);self.assertEqual(rc,0)
            common=struct.unpack_from('<I',b,4)[0];self.assertEqual(struct.unpack_from('<I',b,12)[0],4)
            off=24+8+8+4+(4 if common&0x40000 else 0)
            self.assertEqual(struct.unpack_from('<I',b,off)[0],wanted)
        os.setxattr(d,'user.r51',b'unmodeled')
        try:
            rc,b=self.call(d,0xa004000d,0x25,822,4);self.assertEqual(rc,0);self.assertFalse(struct.unpack_from('<I',b,4)[0]&0x40000)
            rc,b=self.call(d,0x2004000d,0x25,822,4);self.assertEqual(rc,-22);self.assertEqual(b,b'\xa5'*len(b))
            rc,b=self.call(d,0xa004000d,0x2d,822,4);self.assertEqual(rc,0);self.assertFalse(struct.unpack_from('<I',b,4)[0]&0x40000);self.assertEqual(struct.unpack_from('<I',b,48)[0],0)
        finally:os.removexattr(d,'user.r51')
    def test_root_backend_faults_pointers_and_real_nonzero_flags(self):
        import fcntl
        d=self.root/'flags';d.mkdir()
        fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
        original=bytearray(8);fcntl.ioctl(fd,0x80086601,original,True)
        try:
            modified=bytearray((int.from_bytes(original,'little')|0x40).to_bytes(8,'little'))
            fcntl.ioctl(fd,0x40086602,modified)
            rc,b=self.call(d,0xa004000d,0x25,822,4);self.assertEqual(rc,0);self.assertFalse(struct.unpack_from('<I',b,4)[0]&0x40000)
        finally:fcntl.ioctl(fd,0x40086602,original);os.close(fd)
        for operation in [16,138,196,332]:
            self.lib.fixture_fail(operation,5)
            try:
                rc,b=self.call(d,0xa004000d,0x25,822,4);self.assertEqual(rc,-5);self.assertEqual(b,b'\xa5'*len(b))
            finally:self.lib.fixture_fail(0,0)
        a=Attrs(5,0,0xa004000d,0,4,0,0)
        self.assertEqual(self.lib.fixture_call(-2,os.fsencode(d),C.byref(a),C.c_void_p(1),822,0x25),-14)
        self.assertEqual(self.lib.fixture_call(-2,os.fsencode(d),C.c_void_p(1),None,822,0x25),-14)
    def test_public_fstat_full_record_coherence_and_descriptor_reuse(self):
        f=self.root/'stat-file';f.write_bytes(b'actual stat contents')
        fd=os.open(f,os.O_RDONLY)
        def reply(f):
            b=C.create_string_buffer(b'\xa5'*160,160);self.lib.fixture_set_error(71)
            self.assertEqual(self.lib.fixture_public_fstat(f,b),0)
            self.assertEqual(self.lib.fixture_error_value(),71);self.assertEqual(b.raw[144:],b'\xa5'*16)
            return b.raw[:144]
        try:
            pair=self.pair(fd);b=reply(fd);st=os.fstat(fd)
            self.assertEqual(struct.unpack_from('<IHHQIII',b),(pair[0],st.st_mode,st.st_nlink,st.st_ino,st.st_uid,st.st_gid,st.st_rdev))
            for off,wanted in [(32,st.st_atime_ns),(48,st.st_mtime_ns),(64,st.st_ctime_ns)]:
                sec,nano=struct.unpack_from('<qq',b,off);self.assertEqual(sec*10**9+nano,wanted)
            self.assertEqual(struct.unpack_from('<qqi',b,96),(st.st_size,st.st_blocks,st.st_blksize))
            sx=C.create_string_buffer(256);libc=C.CDLL(None)
            self.assertEqual(libc.syscall(332,fd,C.c_char_p(b''),0x1100,0x1fff,C.byref(sx)),0)
            mask=struct.unpack_from('<I',sx.raw)[0]
            birth=(struct.unpack_from('<qI',sx.raw,80) if mask&0x800 else (0,0))
            self.assertEqual(struct.unpack_from('<qq',b,80),birth)
            self.assertEqual(b[116:],bytes(28))
            alias=os.dup(fd)
            try:self.assertEqual(reply(alias),b)
            finally:os.close(alias)
            other=os.open('/proc',os.O_RDONLY|os.O_DIRECTORY)
            try:
                os.dup2(other,fd);new=self.pair(fd);self.assertNotEqual(new[0],pair[0]);self.assertEqual(struct.unpack_from('<I',reply(fd))[0],new[0])
            finally:os.close(other)
        finally:os.close(fd)
    def test_public_fstat_unavailable_and_unrepresentable_metadata(self):
        fd=os.open(self.root,os.O_PATH);b=C.create_string_buffer(b'\xa5'*144,144)
        try:
            for method,wanted in [('fixture_missing_type',45),('fixture_overflow_links',84)]:
                getattr(self.lib,method)(1)
                try:
                    self.assertEqual(self.lib.fixture_public_fstat(fd,b),-1);self.assertEqual(self.lib.fixture_error_value(),wanted);self.assertEqual(b.raw,b'\xa5'*144)
                finally:getattr(self.lib,method)(0)
        finally:os.close(fd)
        b=C.create_string_buffer(b'\xa5'*144,144)
        self.assertEqual(self.lib.fixture_public_fstat(fd,b),-1);self.assertEqual(self.lib.fixture_error_value(),9);self.assertEqual(b.raw,b'\xa5'*144)
    def test_public_fstat_real_errors_epoch_and_guarded_copyout(self):
        import mmap,socket
        b=C.create_string_buffer(b'\xa5'*144,144)
        for fd in [-1,0x7fffffff]:
            self.assertEqual(self.lib.fixture_public_fstat(fd,b),-1);self.assertEqual(self.lib.fixture_error_value(),9);self.assertEqual(b.raw,b'\xa5'*144)
        pipes=os.pipe();sock=socket.socket()
        try:
            for fd in [*pipes,sock.fileno()]:
                self.assertEqual(self.lib.fixture_public_fstat(fd,b),-1);self.assertEqual(self.lib.fixture_error_value(),45);self.assertEqual(b.raw,b'\xa5'*144)
        finally:
            for fd in pipes:os.close(fd)
            sock.close()
        fd=os.open(self.root,os.O_PATH)
        try:
            self.assertEqual(self.lib.fixture_public_fstat(fd,C.c_void_p(1)),-1);self.assertEqual(self.lib.fixture_error_value(),14)
            region=mmap.mmap(-1,8192);address=C.addressof(C.c_char.from_buffer(region));libc=C.CDLL(None)
            self.assertEqual(libc.mprotect(C.c_void_p(address+4096),4096,0),0)
            try:
                self.assertEqual(self.lib.fixture_public_fstat(fd,C.c_void_p(address+4096-100)),-1);self.assertEqual(self.lib.fixture_error_value(),14)
            finally:libc.mprotect(C.c_void_p(address+4096),4096,3);region.close()
            self.lib.fixture_registry_limits(4096,0xffffffff)
            self.assertEqual(self.lib.fixture_public_fstat(fd,b),-1);self.assertEqual(self.lib.fixture_error_value(),70);self.assertEqual(b.raw,b'\xa5'*144)
        finally:os.close(fd)
