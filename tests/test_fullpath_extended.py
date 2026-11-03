"""Independent XNU ABI decode of production packing on real Linux descriptors."""
import ctypes as C
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class Attrs(C.Structure):
    _fields_=[('count',C.c_uint16),('reserved',C.c_uint16)]+[(n,C.c_uint32) for n in ('common','volume','directory','file','fork')]
class FullpathExtendedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work=tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='fullpath-extended-')
        cls.base=Path(cls.work.name).resolve()
        binary=cls.base/'fixture.so'
        p=subprocess.run(['cc','-shared','-fPIC','-std=c11','-O2','-Wall','-Wextra','-Werror',str(ROOT/'tests/fullpath_extended_fixture.c'),'-o',str(binary)],capture_output=True,text=True)
        if p.returncode:raise RuntimeError(p.stdout+p.stderr)
        cls.lib=C.CDLL(str(binary))
        cls.lib.fixture_call.argtypes=[C.c_int,C.c_char_p,C.c_void_p,C.c_void_p,C.c_size_t,C.c_ulong]
        cls.lib.fixture_call.restype=C.c_long
        cls.lib.fixture_action.argtypes=[C.c_int,C.c_char_p,C.c_char_p]
    @classmethod
    def tearDownClass(cls):cls.work.cleanup()
    def call(self,path=None,mask=0x8800000a,options=0x29,size=1084,fd=-2,attrs=None,output=None):
        a=Attrs(5,0,mask,0,0,0,0) if attrs is None else attrs
        b=C.create_string_buffer(b'\xa5'*5000,5000)
        rc=self.lib.fixture_call(fd,os.fsencode(self.base if path is None else path),C.byref(a),C.byref(b,8) if output is None else output,size,options)
        self.assertEqual(b.raw[:8],b'\xa5'*8)
        return rc,b.raw[8:]
    def decode(self,data,path,kind=2,mask=0x88000008,invalid=True):
        encoded=os.fsencode(path)+b'\0'
        fixed=40
        total=fixed+((len(encoded)+3)//4)*4
        self.assertEqual(struct.unpack_from('<6I',data), (total,mask,0,0,0,0))
        if invalid:self.assertEqual(data[24:28],b'\0'*4)
        off=28 if invalid else 24
        self.assertEqual(struct.unpack_from('<IiI',data,off),(kind,8 if invalid else 12,len(encoded)))
        self.assertEqual(data[fixed:fixed+len(encoded)],encoded)
        self.assertEqual(data[fixed+len(encoded):total],b'\0'*(total-fixed-len(encoded)))
        self.assertEqual(data[total:],b'\xa5'*(len(data)-total))
    def test_exact_measured_tuple_and_padding(self):
        for n in range(4):
            p=self.base/('dir'+'x'*n);p.mkdir(exist_ok=True)
            rc,b=self.call(p);self.assertEqual(rc,0);self.decode(b,p)
    def test_capacities_and_report_fullsize(self):
        rc,full=self.call();self.assertEqual(rc,0)
        total=struct.unpack_from('<I',full)[0]
        for opt in (0x29,0x2d):
            for n in (0,3,4,23,24,31,32,39,40,total-1,total,total+1,1084):
                rc,b=self.call(size=n,options=opt)
                self.assertEqual(rc,-34 if n<4 else 0)
                used=0 if n<4 else min(n,total)
                self.assertEqual(b[:used],full[:used]);self.assertEqual(b[used:],b'\xa5'*(len(b)-used))
    def test_no_pack_and_plain_regressions(self):
        rc,b=self.call(options=0x21);self.assertEqual(rc,0)
        self.decode(b,self.base,invalid=False)
        for opt in (0,1,4,0x20,0x21,0x24,0x25):
            rc,b=self.call(mask=0x08000000,options=opt);self.assertEqual(rc,0)
            path=os.fsencode(self.base)+b'\0';total=12+((len(path)+3)//4)*4
            self.assertEqual(struct.unpack_from('<IiI',b),(total,8,len(path)))
            self.assertEqual(b[12:12+len(path)],path)
        before=self.lib.fixture_legacy_calls()
        self.assertEqual(self.call(mask=0x10)[0],-45)
        self.assertEqual(self.lib.fixture_legacy_calls(),before+1)
    def test_checked_namespace_inversion(self):
        self.lib.fixture_inversion(1)
        try:
            rc,b=self.call();self.assertEqual(rc,0)
            self.decode(b,'/Volumes/SystemRoot'+str(self.base))
        finally:self.lib.fixture_inversion(0)
    def test_errors_and_pointer_faults(self):
        self.assertEqual(self.call(mask=0x08000000)[0],-22)
        self.assertEqual(self.call(options=0x69)[0],-45)
        self.assertEqual(self.call(path=self.base/'absent')[0],-2)
        self.assertEqual(self.call(path='relative',fd=999999)[0],-9)
        self.assertEqual(self.call(output=C.c_void_p(1))[0],-14)
        a=Attrs(5,0,0x8800000a,0,0,0,1)
        self.assertEqual(self.call(attrs=a)[0],-22)
        self.lib.fixture_unexpand_error(-13)
        try:self.assertEqual(self.call()[0],-13)
        finally:self.lib.fixture_unexpand_error(0)
        a=Attrs(5,0,0x8800000a,0,0,0,0)
        self.assertEqual(self.lib.fixture_call(-2,None,C.byref(a),None,1084,0x29),-14)
        self.assertEqual(self.lib.fixture_call(-2,os.fsencode(self.base),None,None,1084,0x29),-14)
    def test_descriptor_relative_nofollow_rename_unlink(self):
        f=self.base/'file';f.write_bytes(b'data')
        link=self.base/'symlink'
        if not link.exists():link.symlink_to('file')
        fd=os.open(self.base,os.O_RDONLY|os.O_DIRECTORY)
        try:
            rc,b=self.call('symlink',fd=fd);self.assertEqual(rc,0);self.decode(b,link,kind=5)
            rc,b=self.call('symlink',fd=fd,options=0x28);self.assertEqual(rc,0);self.decode(b,f,kind=1)
        finally:os.close(fd)
        dest=self.base/'renamed'
        source_bytes,dest_bytes=os.fsencode(f),os.fsencode(dest)
        self.lib.fixture_action(1,source_bytes,dest_bytes)
        rc,b=self.call(f);self.assertEqual(rc,0);self.decode(b,dest,kind=1)
        self.lib.fixture_action(2,dest_bytes,None)
        self.assertEqual(self.call(dest)[0],-2)

    def test_per_bit_unknown_options_and_fork_refusals(self):
        for bit in range(C.sizeof(C.c_ulong)*8):
            if (1 << bit) & 0x2d: continue
            with self.subTest(option_bit=bit):
                rc,b=self.call(options=0x29 | (1 << bit))
                self.assertEqual(rc,-45);self.assertEqual(b,b'\xa5'*len(b))
        for opt in (1,0x21,0x29):
            for bit in range(32):
                a=Attrs(5,0,0x8800000a,0,0,0,1 << bit)
                rc,b=self.call(attrs=a,options=opt)
                expected=-22 if not opt&0x20 or bit<2 else 0 if ((1<<bit)&0x350) else -45
                self.assertEqual(rc,expected)
                if expected:self.assertEqual(b,b'\xa5'*len(b))

    def test_fullpath_composes_known_groups_and_refuses_unknown_bits(self):
        for group in ('common','volume','directory','file'):
            for bit in range(32):
                if group=='common' and (1 << bit)&0x8800000a:continue
                a=Attrs(5,0,0x8800000a,0,0,0,0)
                setattr(a,group,getattr(a,group)|(1 << bit))
                rc,b=self.call(attrs=a)
                known={'common':0xffdfde0f,'volume':0,'directory':5,'file':0x3601,'fork':0x350}[group]
                expected=0 if known&(1<<bit) else -45
                if group=='fork' and bit<2:expected=-22
                self.assertEqual(rc,expected,(group,bit))
                if expected:self.assertEqual(b,b'\xa5'*len(b))

    def test_unavailable_statx_type_refuses_without_output(self):
        self.lib.fixture_missing_type(1)
        try:
            rc,b=self.call();self.assertEqual(rc,-45)
            self.assertEqual(b,b'\xa5'*len(b))
        finally:self.lib.fixture_missing_type(0)
