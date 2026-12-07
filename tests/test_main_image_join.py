"""Real file/memory mapping joins to synthetic approved-verdict records, no signing claims."""
import ctypes
import errno
import hashlib
import mmap
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = r'''
#include "main_image_join.hpp"
extern "C" int inspect(int fd, uint64_t offset, uint64_t size, uintptr_t address,
        const char *image, const char *slice, int approved, uint64_t *output) {
    Xsim::ApprovedMainVerdict record{image,slice,approved?image:"",image,image,8192,0,8192};
    auto result=Xsim::inspectMainImage(fd,getpid(),offset,size,address,record);
    output[0]=result.segments;output[1]=result.fileBytes;output[2]=result.verdictMatched;
    output[3]=result.mountReadonly;output[4]=result.backingProven;
    return result.error;
}
extern "C" int hash_range(int fd, uint64_t offset, uint64_t size) {
    std::string digest;
    return Xsim::joinHash(fd, offset, size, digest);
}
'''

class MainImageJoinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('c++'):
            raise unittest.SkipTest('C++ compiler required')
        cls.temporary = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temporary.name)
        source = cls.directory / 'join.cpp'
        source.write_text(WRAPPER)
        target = source.with_suffix('.so')
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-O2', '-shared', '-fPIC',
                        '-I', str(ROOT/'native'), str(source), '-o', str(target)], check=True)
        cls.library = ctypes.CDLL(str(target))
        cls.library.inspect.argtypes = [ctypes.c_int, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_size_t,
                                       ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
                                       ctypes.POINTER(ctypes.c_uint64)]
        cls.library.hash_range.argtypes = [ctypes.c_int, ctypes.c_uint64, ctypes.c_uint64]
        cls.library.hash_range.restype = ctypes.c_int
        cls.libc = ctypes.CDLL(None, use_errno=True)
        cls.libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
        cls.libc.mmap.restype = ctypes.c_void_p
        cls.libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]

    @classmethod
    def tearDownClass(cls): cls.temporary.cleanup()

    def exercise(self, mode):
        initial = len(os.listdir('/proc/self/fd'))
        def segment(name, address, offset, protection):
            return struct.pack('<II16sQQQQIIII',0x19,72,name,address,4096,offset,4096,7,protection,0,0)
        data = struct.pack('<8I',0xfeedfacf,0x1000007,3,2,2,144,0,0)
        data += segment(b'__TEXT',0x100000000,0,5)+segment(b'__DATA',0x100001000,4096,3)
        data = data.ljust(8192,b'\x37')
        image = self.directory/'image'
        other = self.directory/'other'
        image.write_bytes(data);other.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest().encode()
        fd = os.open(image,os.O_RDONLY)
        backing = -1
        address = self.libc.mmap(None,8192,0,0x22,-1,0)
        self.assertNotEqual(address,ctypes.c_void_p(-1).value)
        try:
            for index,protection in [(0,5),(1,3)]:
                if mode == 'missing' and index == 1: continue
                if mode == 'nonexec' and index == 0: protection=1
                value=self.libc.mmap(address+4096*index,4096,protection,0x12,fd,4096*index)
                self.assertEqual(value,address+4096*index)
            if mode == 'mutated': ctypes.c_ubyte.from_address(address+4096).value ^= 1
            backing = os.open(other,os.O_RDONLY) if mode == 'wrong' else os.dup(fd)
            output = (ctypes.c_uint64*5)()
            error=self.library.inspect(backing,1 if mode=='offset'else 0,8191 if mode=='offset'else 8192,address,
                b'0'*64 if mode=='imagehash'else digest,b'0'*64 if mode=='slicehash'else digest,
                mode!='unapproved',output)
            want={'valid':0,'wrong':errno.ESTALE,'missing':errno.ESTALE,'nonexec':errno.ESTALE,
                  'mutated':errno.ESTALE,'offset':errno.ENOEXEC,'imagehash':errno.ENOTSUP,
                  'slicehash':errno.ENOTSUP,'unapproved':errno.ENOTSUP}[mode]
            self.assertEqual(error,want)
            if mode=='valid':
                self.assertEqual(list(output),[2,8192,1,0,0])
        finally:
            if backing>=0:os.close(backing)
            os.close(fd)
            self.assertEqual(self.libc.munmap(address,8192),0)
        self.assertEqual(len(os.listdir('/proc/self/fd')),initial)

    def test_all_actual_file_segments(self):self.exercise('valid')
    def test_same_bytes_wrong_backing(self):self.exercise('wrong')
    def test_missing_data_mapping(self):self.exercise('missing')
    def test_private_data_modification(self):self.exercise('mutated')
    def test_wrong_executable_protection(self):self.exercise('nonexec')
    def test_wrong_slice(self):self.exercise('offset')
    def test_wrong_full_image(self):self.exercise('imagehash')
    def test_wrong_slice_digest(self):self.exercise('slicehash')
    def test_unapproved_verdict(self):self.exercise('unapproved')

    def test_join_hash_accepts_above_32mib_and_caps_512mib(self):
        sparse = self.directory / 'sparse_large'
        mib56 = 56 * 1024 * 1024
        mib512 = 512 * 1024 * 1024
        with sparse.open('wb') as fh:
            fh.truncate(mib512 + 4096)
        fd = os.open(sparse, os.O_RDONLY)
        try:
            self.assertEqual(self.library.hash_range(fd, 0, mib56), 0)
            self.assertEqual(self.library.hash_range(fd, 0, mib512 + 1), errno.EINVAL)
        finally:
            os.close(fd)
        sparse.unlink()
