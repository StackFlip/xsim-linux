"""Actual descriptor ownership and fail-closed domain/epoch checks."""
import ctypes as C
import errno
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work=tempfile.TemporaryDirectory(dir=ROOT/'.cache/large/native-filesystem-identity-20261029-r1')
        binary=Path(os.environ.get('XSIM_FILESYSTEM_FIXTURE',Path(cls.work.name)/'registry.so'))
        if 'XSIM_FILESYSTEM_FIXTURE' not in os.environ: subprocess.run(['c++','-x','c++','-std=c++17','-Wall','-Wextra','-Werror','-fPIC','-shared','-pthread',str(ROOT/'tests/filesystem_identity_fixture.c'),'-o',str(binary)],check=True,capture_output=True)
        cls.lib=C.CDLL(str(binary))
        cls.lib.registry_new.argtypes=[C.c_uint,C.c_uint];cls.lib.registry_new.restype=C.c_void_p
        for n in ['registry_delete','registry_close','registry_epoch','registry_size']:getattr(cls.lib,n).argtypes=[C.c_void_p]
        cls.lib.registry_epoch.restype=C.c_ulonglong
        cls.lib.registry_lookup.argtypes=[C.c_void_p,C.c_int,C.c_int,C.c_ulonglong,C.c_void_p,C.c_void_p,C.c_void_p]
    @classmethod
    def tearDownClass(cls):cls.work.cleanup()
    def setUp(self):self.registry=self.lib.registry_new(4,3)
    def tearDown(self):self.lib.registry_delete(self.registry)
    def lookup(self,fd,admitted=1,epoch=0):
        e=C.c_ulonglong(99);l=C.c_uint(99);h=C.c_uint(99)
        rc=self.lib.registry_lookup(self.registry,fd,admitted,epoch,C.byref(e),C.byref(l),C.byref(h))
        return rc,e.value,l.value,h.value
    def test_admission_closes_received_duplicate(self):
        fd=os.open('/',os.O_RDONLY)
        self.assertEqual(self.lookup(fd,0),(errno.EPERM,0,0,0))
        with self.assertRaises(OSError):os.fstat(fd)
    def test_bad_descriptor(self):self.assertEqual(self.lookup(-1),(errno.EBADF,0,0,0))
    def test_superblock_key_aliases_and_anchor_ownership(self):
        before=len(os.listdir('/proc/self/fd'))
        first=self.lookup(os.open('/',os.O_PATH))
        if first[0] in [errno.ENOSYS,errno.EPERM,errno.EACCES]:
            self.assertEqual(first[1:],(0,0,0));return
        self.assertEqual(first[0],0)
        for _ in range(100):self.assertEqual(self.lookup(os.open('/',os.O_PATH)),first)
        self.assertEqual(len(os.listdir('/proc/self/fd')),before+1)
        self.assertEqual(self.lib.registry_size(self.registry),1)
        self.lib.registry_close(self.registry)
        self.assertEqual(len(os.listdir('/proc/self/fd')),before)

    def test_directory_and_regular_file_share_superblock_key(self):
        path=Path(self.work.name)/'same-filesystem-object';path.write_text('identity')
        first=self.lookup(os.open(self.work.name,os.O_PATH))
        if first[0] in [errno.ENOSYS,errno.EPERM,errno.EACCES]:
            self.assertEqual(first[1:],(0,0,0));return
        self.assertEqual(first[0],0)
        self.assertEqual(self.lookup(os.open(path,os.O_PATH)),first)
        self.assertEqual(self.lib.registry_size(self.registry),1)

    def test_new_registry_refuses_surviving_client_epoch(self):
        epoch=self.lib.registry_epoch(self.registry)
        self.lib.registry_delete(self.registry);self.registry=self.lib.registry_new(4,3)
        self.assertNotEqual(epoch,self.lib.registry_epoch(self.registry))
        self.assertEqual(self.lookup(os.open('/',os.O_PATH),epoch=epoch),(errno.ESTALE,0,0,0))

    def test_epoch_mismatch_precedes_allocation(self):
        epoch=self.lib.registry_epoch(self.registry)
        self.assertNotEqual(epoch,0)
        self.assertEqual(self.lookup(os.open('/',os.O_RDONLY),epoch=epoch^1),(errno.ESTALE,0,0,0))
    def test_shutdown_irreversible(self):
        self.lib.registry_close(self.registry)
        self.lib.registry_close(self.registry)
        self.assertEqual(self.lookup(os.open('/',os.O_RDONLY)),(errno.EIO,0,0,0))

class MappedProducerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work=tempfile.TemporaryDirectory(dir=ROOT/'.cache/large/native-filesystem-identity-20261029-r1')
        binary=Path(cls.work.name)/'producers.so'
        subprocess.run(['cc','-std=c11','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror','-DXSIM_TEST_IDENTITY',str(ROOT/'tests/getattrlist_common_fixture.c'),'-o',str(binary)],check=True,capture_output=True)
        cls.lib=C.CDLL(str(binary))
        cls.lib.fixture_call.argtypes=[C.c_int,C.c_char_p,C.c_void_p,C.c_void_p,C.c_size_t,C.c_ulong]
        cls.lib.fixture_call.restype=C.c_long
        cls.lib.xsim_identity_fstat.argtypes=[C.c_int,C.c_void_p,C.c_int]
        cls.lib.xsim_identity_fstat.restype=C.c_long
        cls.lib.xsim_identity_getfsstat.argtypes=[C.c_void_p,C.c_size_t,C.c_int,C.c_int]
        cls.lib.xsim_identity_getfsstat.restype=C.c_long
        cls.lib.fixture_fs_table.argtypes=[C.c_void_p,C.c_size_t,C.c_int,C.c_int]
        cls.lib.fixture_fs_table.restype=C.c_long
    @classmethod
    def tearDownClass(cls):cls.work.cleanup()
    def test_visible_mount_domain_requires_positive_cover_and_preserves_aliases(self):
        fn=self.lib.fixture_visible
        fn.argtypes=[C.c_char_p,C.c_char_p,C.c_ulonglong,C.c_ulonglong]
        table=b'7 1 1:2 / /target rw - fuse none rw\n8 7 1:3 / /target rw - fuse none rw\n9 1 1:2 / /alias rw - fuse none rw\n'
        self.assertEqual(fn(table,b'/target',7,8),0)
        self.assertEqual(fn(table,b'/target/hidden',7,8),0)
        self.assertEqual(fn(table,b'/alias',9,9),1)
        self.assertEqual(fn(table,b'/target',8,8),1)
        self.assertEqual(fn(table,b'/target2',7,8),-70)
        self.assertEqual(fn(table,b'/target',7,99),-70)
        self.assertEqual(fn(table+table,b'/target',7,8),-70)
        self.assertEqual(fn(b'invalid\n',b'/target',7,8),-5)

    def test_common_volume_and_stat_share_pair_without_rdev_rewrite(self):
        import struct
        from tests.test_getattrlist_common import Attrs
        path=Path(self.work.name)/'object';path.write_text('pinned')
        for volume in [0,0x80020000]:
            a=Attrs(5,0,0x80000004,volume,0,0,0);b=C.create_string_buffer(256)
            self.assertEqual(self.lib.fixture_call(-2,os.fsencode(path),C.byref(a),b,256,0),0)
            self.assertEqual(struct.unpack_from('<2I',b.raw,24),(0x12345678,0x10203040))
        fd=os.open(path,os.O_RDONLY)
        try:
            for abi,rdev_offset in [(0,20),(1,24)]:
                b=C.create_string_buffer(144)
                rc=self.lib.xsim_identity_fstat(fd,b,abi)
                if abi==0 and os.fstat(fd).st_ino>0xffffffff:
                    self.assertEqual(rc,-84);continue
                self.assertEqual(rc,0)
                self.assertEqual(struct.unpack_from('<I',b.raw)[0],0x12345678)
                self.assertEqual(struct.unpack_from('<I',b.raw,rdev_offset)[0],0)
        finally:os.close(fd)
    def test_registry_failure_never_publishes_packed_identity(self):
        from tests.test_getattrlist_common import Attrs
        a=Attrs(5,0,0x80000004,0,0,0,0);b=C.create_string_buffer(b'\xa5'*256)
        self.lib.fixture_identity_error(-70)
        try:
            self.assertEqual(self.lib.fixture_call(-2,os.fsencode(self.work.name),C.byref(a),b,256,0),-70)
            self.assertEqual(b.raw[:256],b'\xa5'*256)
        finally:self.lib.fixture_identity_error(0)

    def test_invalid_enumeration_capacity_precedes_metadata_and_copyout(self):
        self.lib.fixture_identity_error(-45)
        try:
            for abi in [0,1]:
                for size in [C.c_size_t(-1).value,0x80000000]:
                    with self.subTest(abi=abi,size=size):
                        b=C.create_string_buffer(b'\xa5'*2168)
                        self.assertEqual(self.lib.xsim_identity_getfsstat(b,size,2,abi),-22)
                        self.assertEqual(b.raw[:2168],b'\xa5'*2168)
                        self.assertEqual(self.lib.xsim_identity_getfsstat(None,size,2,abi),-22)
                self.assertEqual(self.lib.xsim_identity_getfsstat(None,0,2,abi),-45)
        finally:self.lib.fixture_identity_error(0)

    def test_legacy_table_preflights_every_returned_row(self):
        import struct
        for defect,wanted in [(1,-84),(2,-63)]:
            with self.subTest(defect=defect):
                b=C.create_string_buffer(b'\xa5'*672)
                self.assertEqual(self.lib.fixture_fs_table(b,672,0,defect),wanted)
                self.assertEqual(b.raw[:672],b'\xa5'*672)
                self.assertEqual(self.lib.fixture_fs_table(b,336,0,defect),1)
                self.assertEqual(struct.unpack_from('<I',b.raw,64)[0],1)
                self.assertEqual(b.raw[336:672],b'\xa5'*336)
                self.assertEqual(self.lib.fixture_fs_table(None,0,0,defect),2)
        b=C.create_string_buffer(4336)
        self.assertEqual(self.lib.fixture_fs_table(b,4336,1,1),2)
        self.assertEqual(struct.unpack_from('<Q',b.raw,2168+8)[0],0xffffffffffffffff)

    def test_descriptor_statfs_layouts_and_truthful_enumeration_failure(self):
        import struct
        self.lib.xsim_identity_fstatfs.argtypes=[C.c_int,C.c_void_p,C.c_int]
        self.lib.xsim_identity_fstatfs.restype=C.c_long
        self.lib.xsim_identity_getfsstat.argtypes=[C.c_void_p,C.c_size_t,C.c_int,C.c_int]
        self.lib.xsim_identity_getfsstat.restype=C.c_long
        fd=os.open(self.work.name,os.O_RDONLY)
        try:
            for abi,offset in [(0,64),(1,48)]:
                b=C.create_string_buffer(2168)
                self.assertEqual(self.lib.xsim_identity_fstatfs(fd,b,abi),0)
                self.assertEqual(struct.unpack_from('<2I',b.raw,offset),(0x12345678,0x10203040))
        finally:os.close(fd)
        self.lib.fixture_identity_error(-45)
        try:
            b=C.create_string_buffer(b'\xa5'*2168)
            self.assertEqual(self.lib.xsim_identity_getfsstat(b,2168,2,1),-45)
            self.assertEqual(b.raw[:2168],b'\xa5'*2168)
            self.assertEqual(self.lib.xsim_identity_getfsstat(None,0,2,1),-45)
        finally:self.lib.fixture_identity_error(0)

class ClientEpochTests(unittest.TestCase):
    def test_epoch_survives_errors_and_wrong_server_success_is_refused(self):
        data=ROOT/'.cache/large/native-filesystem-identity-20261029-r1'
        with tempfile.TemporaryDirectory(dir=data) as work:
            obj=Path(work)/'client.o';binary=Path(work)/'client.so'
            subprocess.run(['cc','-std=c11','-fPIC','-c',str(ROOT/'native/filesystem_identity.c'),'-o',str(obj)],check=True,capture_output=True)
            subprocess.run(['c++','-std=c++17','-fPIC','-shared','-DXSIM_CLIENT_STUB','-x','c++',str(ROOT/'tests/filesystem_identity_fixture.c'),'-x','none',str(obj),'-o',str(binary)],check=True,capture_output=True)
            lib=C.CDLL(str(binary))
            lib.xsim_filesystem_identity.argtypes=[C.c_int,C.c_void_p]
            lib.client_response.argtypes=[C.c_ulonglong,C.c_int]
            lib.client_expected.restype=C.c_ulonglong
            pair=(C.c_uint*2)(99,99)
            self.assertEqual(lib.xsim_filesystem_identity(3,pair),0)
            self.assertEqual(tuple(pair),(7,1));self.assertEqual(lib.client_expected(),0)
            for epoch,code,wanted in [(12,-70,-70),(12,0,-70),(11,-32,-32)]:
                lib.client_response(epoch,code);pair[0]=99;pair[1]=99
                self.assertEqual(lib.xsim_filesystem_identity(3,pair),wanted)
                self.assertEqual(lib.client_expected(),11);self.assertEqual(tuple(pair),(99,99))
            lib.client_response(11,0)
            self.assertEqual(lib.xsim_filesystem_identity(3,pair),0)
            self.assertEqual(lib.client_expected(),11)
