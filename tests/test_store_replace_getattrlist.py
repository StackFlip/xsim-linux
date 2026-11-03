"""Real writable files, independent record decode, and atomic inode exchange."""
import ctypes as C
import errno
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tests.test_getattrlist_common import Attrs
from tools import store_replace_getattrlist as component
from tools import build_store_replace_v87 as builder
from xsim.macho import MachO

ROOT=Path(__file__).resolve().parents[1]


class StoreReplaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'.cache/large');cls.work=Path(cls.temp.name)
        def run(args):subprocess.run(args,check=True,capture_output=True)
        registry=cls.work/'registry.o'
        run(['c++','-std=c++17','-O2','-fPIC','-pthread','-c',str(ROOT/'tests/device_identity_registry.cpp'),'-o',str(registry)])
        obj=cls.work/'fixture.o'
        run(['cc','-std=c11','-O2','-fPIC','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/device_identity_fixture.c'),'-o',str(obj)])
        run(['c++','-shared','-pthread',str(obj),str(registry),'-o',str(cls.work/'fixture.so')])
        run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/store_replace_fixture.c'),'-o',str(cls.work/'probe.o')])
        cls.program=cls.work/'probe';run(['c++','-pthread',str(cls.work/'probe.o'),str(registry),'-o',str(cls.program)])
        cls.lib=C.CDLL(str(cls.work/'fixture.so'))
        cls.lib.fixture_call.argtypes=[C.c_int,C.c_char_p,C.c_void_p,C.c_void_p,C.c_size_t,C.c_ulong]
        cls.lib.fixture_call.restype=C.c_long
        cls.lib.xsim_sys_renameatx_np.argtypes=[C.c_int,C.c_char_p,C.c_int,C.c_char_p,C.c_uint]
        cls.lib.xsim_sys_renameatx_np.restype=C.c_long
    @classmethod
    def tearDownClass(cls):cls.lib.fixture_registry_shutdown();cls.temp.cleanup()

    def call(self,path,options=0x25,capacity=1310,attrs=None):
        a=attrs or Attrs(5,0,*component.ATTRS);out=C.create_string_buffer(b'\xa5'*1310)
        rc=self.lib.fixture_call(-2,os.fsencode(path),C.byref(a),out,capacity,options)
        return rc,bytes(out)[:1310]

    def test_exact_tuple_on_writable_file_matches_real_metadata(self):
        with tempfile.TemporaryDirectory(dir=self.work) as d:
            p=Path(d)/'existing';p.write_bytes(b'real existing store bytes')
            rc,data=self.call(p);self.assertEqual(rc,0)
            row=component.decode(data);st=os.stat(p);f=row['fields'];valid=row['returned']
            self.assertEqual(f['name'],'existing');self.assertEqual(f['0:8'],1)
            self.assertEqual(f['0:2000000'],st.st_ino);self.assertEqual(f['4:10'],st.st_ino)
            self.assertEqual(f['3:1'],st.st_nlink);self.assertEqual(f['3:200'],st.st_size)
            self.assertEqual(f['3:400'],st.st_blocks*512);self.assertEqual(valid[3],0x601)
            self.assertEqual(valid[0]&0x01c04000,0);self.assertEqual(valid[0]&0x54180000,0)
            self.assertEqual(data[row['length']:],b'\xa5'*(1310-row['length']))
            self.assertEqual(f['0:8000'],st.st_uid);self.assertEqual(f['0:10000'],st.st_gid)
            self.assertEqual(f['0:20000'],st.st_mode)
            self.assertEqual(f['0:400'],[st.st_mtime_ns//10**9,st.st_mtime_ns%10**9])

    def test_nofollow_truncation_invalid_slots_and_unavailable_masks(self):
        with tempfile.TemporaryDirectory(dir=self.work) as d:
            p=Path(d)/'file';p.write_text('data');link=Path(d)/'link';link.symlink_to('file')
            rc,data=self.call(link);self.assertEqual(rc,0)
            row=component.decode(data);self.assertEqual(row['fields']['0:8'],5)
            self.assertEqual(row['returned'][3]&0x3600,0)
            rc,full=self.call(p);self.assertEqual(rc,0)
            rc,short=self.call(p,capacity=8);self.assertEqual(rc,0)
            self.assertEqual(short[:8],full[:8]);self.assertEqual(short[8:],b'\xa5'*1302)
            rc,data=self.call(p,options=0x2d);self.assertEqual(rc,0)
            row=component.decode(data,packed=True)
            for field in ['0:4000','0:800000','0:1000000','3:1000','3:2000']:
                self.assertEqual(row['fields'][field],0)
            self.assertEqual(row['returned'][0]&0x1c04000,0)
            a=Attrs(5,0,0x80000000|0x400000,0,0,0,0)
            self.assertEqual(self.call(p,attrs=a)[0],0)
            a.common=0x400000
            self.assertEqual(self.call(p,attrs=a)[0],-22)
            a.common=0x80000010
            self.assertEqual(self.call(p,attrs=a)[0],-45)
            self.assertEqual(self.call(Path(d)/'absent')[0],-2)

    def rename(self,a,b,flags=2,afd=-2,bfd=-2):
        return self.lib.xsim_sys_renameatx_np(afd,os.fsencode(a),bfd,os.fsencode(b),flags)

    def test_swap_exclusive_plain_errors_relative_and_symlink(self):
        with tempfile.TemporaryDirectory(dir=self.work) as d:
            a=Path(d)/'a';b=Path(d)/'b';a.write_text('a');b.write_text('b')
            old=(a.stat().st_ino,b.stat().st_ino)
            fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
            try:self.assertEqual(self.rename('a','b',afd=fd,bfd=fd),0)
            finally:os.close(fd)
            self.assertEqual((b.stat().st_ino,a.stat().st_ino),old)
            self.assertEqual(self.rename(a,b,4),-errno.EEXIST)
            self.assertEqual(self.rename(a,b,6),-errno.EINVAL)
            self.assertEqual(self.rename(a,b,8),-errno.EINVAL)
            self.assertEqual(self.rename(a,b,1),-45)
            self.assertEqual(self.rename(a,b,0x10),-45)
            missing=Path(d)/'absent';self.assertEqual(self.rename(a,missing),-errno.ENOENT)
            self.assertEqual(self.rename('a',b,afd=987654),-errno.EBADF)
            link=Path(d)/'link';link.symlink_to('absent')
            self.assertEqual(self.rename(link,a),0);self.assertTrue(a.is_symlink())
            self.assertEqual(os.readlink(a),'absent');self.assertEqual(link.stat().st_ino,old[1])
            self.assertEqual(self.rename(b,missing,0),0);self.assertFalse(b.exists())

    def test_different_filesystems_return_exdev_and_preserve_both(self):
        with tempfile.TemporaryDirectory(dir=self.work) as d, tempfile.TemporaryDirectory(dir='/dev/shm') as other:
            a=Path(d)/'a';b=Path(other)/'b';a.write_text('a');b.write_text('b')
            if a.stat().st_dev==b.stat().st_dev:self.skipTest('different filesystem unavailable')
            before=(a.stat().st_ino,b.stat().st_ino)
            self.assertEqual(self.rename(a,b),-errno.EXDEV)
            self.assertEqual((a.stat().st_ino,b.stat().st_ino),before)
            self.assertEqual((a.read_text(),b.read_text()),('a','b'))

    def test_native_probe_and_reject_corrupt_receipt(self):
        with tempfile.TemporaryDirectory(dir=self.work) as d:
            r=subprocess.run([str(self.program),d],capture_output=True,text=True,timeout=15)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            result=component.parse(r.stdout);self.assertTrue(result['component_pass'])
            self.assertEqual(result['getattrlist']['fields']['3:200'],13)
            self.assertEqual(list(Path(d).iterdir()),[])
            with self.assertRaises(ValueError):component.parse(r.stdout.replace('pass=1','pass=0'))
            with self.assertRaises(ValueError):component.parse(r.stdout+r.stdout)

    def test_production_probe_cross_compiles(self):
        subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-std=c11','-O2','-ffreestanding',
            '-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(ROOT/'native/store_replace_probe.c'),
            '-o',str(self.work/'sim.o')],check=True,capture_output=True)

    def test_new_fixed_slots_fit_with_maximum_fullpath_and_name(self):
        with tempfile.TemporaryDirectory(dir=self.work) as d:
            parent=Path(d).resolve()
            # readlink reserves its final byte as a truncation sentinel.
            path_limit=4094
            while len(os.fsencode(parent))+1+255+1<path_limit:
                n=min(100,path_limit-len(os.fsencode(parent))-1-255-1)
                if n<1:break
                parent=parent/('d'*n);parent.mkdir()
            path=parent/('n'*255);path.write_bytes(b'data')
            a=Attrs(5,0,0xffdfde0f,0,5,0x3601,0x350)
            out=C.create_string_buffer(b'\xa5'*8192)
            rc=self.lib.fixture_call(-2,os.fsencode(path),C.byref(a),out,8192,0x2d)
            self.assertEqual(rc,0)
            length=struct.unpack_from('<I',out)[0]
            self.assertGreater(length,4608);self.assertLessEqual(length,5120)
            self.assertEqual(bytes(out)[length:8192],b'\xa5'*(8192-length))

    def test_maximum_path_also_works_below_a_long_staged_export_alias(self):
        with tempfile.TemporaryDirectory(dir=self.work) as d:
            alias=Path(d)/('staged-checkout-'+'x'*100)
            alias.symlink_to(self.work.resolve(),target_is_directory=True)
            self.work=alias
            try:self.test_new_fixed_slots_fit_with_maximum_fullpath_and_name()
            finally:del self.work

    def test_checked_syscall_binding_preserves_code_tables_and_old_bindings(self):
        source=builder.BASE/'libsystem_kernel.dylib';dest=self.work/'bound.dylib'
        receipt=builder.bind_rename(source,dest);before=MachO.open(source);after=MachO.open(dest)
        self.assertEqual(receipt['number'],488);self.assertEqual(before.symbols,after.symbols)
        for segment in before.segments:
            if segment.name!='__LINKEDIT':
                start=segment.file_offset;end=start+segment.file_size
                # TEXT includes changed linkedit size/offset load commands.
                if start==0:start=32+before.command_size
                self.assertEqual(before.data[start:end],after.data[start:end])
        info=next(o for k,o,_ in before.commands if k==0x80000022)
        bo,bs=struct.unpack_from('<II',before.data,info+16);ao,az=struct.unpack_from('<II',after.data,info+16)
        old=before.data[bo:bo+bs].rstrip(b'\0')
        self.assertEqual(after.data[ao:ao+len(old)],old)
        self.assertIn(bytes.fromhex(receipt['added_bind_hex']),after.data[ao:ao+az])
        changed=self.work/'changed.dylib';shutil.copyfile(source,changed)
        raw=bytearray(changed.read_bytes());raw[before.file_offset(receipt['address'])]=1;changed.write_bytes(raw)
        with self.assertRaises(ValueError):builder.bind_rename(changed,dest)


if __name__=='__main__':unittest.main()
