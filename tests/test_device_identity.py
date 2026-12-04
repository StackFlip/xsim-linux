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
    def call(self,path,mask=0x8800000a,options=0x29,size=1084,directory=0,file=0,fork=0):
        a=Attrs(5,0,mask,0,directory,file,fork);b=C.create_string_buffer(b'\xa5'*4096,4096)
        rc=self.lib.fixture_call(-2,os.fsencode(path),C.byref(a),b,size,options)
        return rc,b.raw
    def pair(self,fd):
        pair=(C.c_uint*2)();rc=self.lib.fixture_pair(fd,pair)
        self.assertEqual(rc,0);return list(pair)
    def test_public_stat_family_real_device_inode_and_errors(self):
        import errno
        for name in ['fixture_public_stat','fixture_public_lstat']:
            getattr(self.lib,name).argtypes=[C.c_char_p,C.c_void_p]
        self.lib.fixture_public_fstatat.argtypes=[C.c_int,C.c_char_p,C.c_void_p,C.c_int]
        for directory in [self.root,Path('/dev/shm')]:
            with tempfile.TemporaryDirectory(dir=directory) as temporary:
                p=Path(temporary)/'file';p.write_text('real metadata')
                link=p.parent/'link';link.symlink_to(p.name)
                fd=os.open(p,os.O_RDONLY);parent=os.open(p.parent,os.O_RDONLY)
                try:
                    expected=C.create_string_buffer(144)
                    self.assertEqual(self.lib.fixture_public_fstat(fd,expected),0)
                    pair=struct.unpack_from('<I4xQ',expected.raw)
                    for name,args in [('fixture_public_stat',(os.fsencode(p),)),('fixture_public_lstat',(os.fsencode(p),)),('fixture_public_stat',(os.fsencode(link),)),('fixture_public_fstatat',(parent,b'file'))]:
                        b=C.create_string_buffer(144);fn=getattr(self.lib,name)
                        rc=fn(*args,b,0) if name.endswith('fstatat') else fn(*args,b)
                        self.assertEqual(rc,0);self.assertEqual(struct.unpack_from('<I4xQ',b.raw),pair)
                    b=C.create_string_buffer(144)
                    self.assertEqual(self.lib.fixture_public_fstatat(parent,b'link',b,0x20),0)
                    self.assertEqual(struct.unpack_from('<Q',b.raw,8)[0],os.lstat(link).st_ino)
                    for path,flags,wanted in [(b'missing',0,errno.ENOENT),(b'file',1,45)]:
                        self.assertEqual(self.lib.fixture_public_fstatat(parent,path,b,flags),-1)
                        self.assertEqual(self.lib.fixture_error_value(),wanted)
                finally:os.close(fd);os.close(parent)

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
            rc,b=self.call(d,0xa004000d,0x25,822,4);self.assertEqual(rc,0)
            self.assertTrue(struct.unpack_from('<I',b,4)[0]&0x40000)
            self.assertEqual(struct.unpack_from('<I',b,44)[0],1)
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
    def bulk(self,fd,size=16440,options=0x20,attrs=None,pointer=None):
        a=attrs or Attrs(5,0,0xa004000d,0,4,0,0)
        b=C.create_string_buffer(b'\xa5'*20000,20000)
        self.lib.getattrlistbulk.argtypes=[C.c_int,C.c_void_p,C.c_void_p,C.c_size_t,C.c_uint64]
        self.lib.getattrlistbulk.restype=C.c_int
        rc=self.lib.getattrlistbulk(fd,C.byref(a),b if pointer is None else pointer,size,options)
        return rc,b.raw
    def bulk_records(self,b,count):
        rows=[];pos=0
        for i in range(count):
            n,common,vol,dirs,files,fork=struct.unpack_from('<6I',b,pos)
            self.assertGreater(n,32);self.assertLessEqual(pos+n,len(b));self.assertEqual((vol,files,fork),(0,0,0))
            off=pos+24;error=None
            if common&0x20000000:error=struct.unpack_from('<I',b,off)[0];off+=4
            delta,length=struct.unpack_from('<iI',b,off);name=b[off+delta:off+delta+length]
            self.assertTrue(name.endswith(b'\0'));self.assertNotIn(b'/',name);off+=8
            row=dict(name=os.fsdecode(name[:-1]),error=error,common=common,dirs=dirs,length=n)
            if common&4:row['pair']=list(struct.unpack_from('<2I',b,off));off+=8
            if common&8:row['type']=struct.unpack_from('<I',b,off)[0];off+=4
            if common&0x40000:row['flags']=struct.unpack_from('<I',b,off)[0];off+=4
            if dirs&4:row['mount']=struct.unpack_from('<I',b,off)[0]
            rows.append(row);pos+=n
        return rows,pos
    def test_catalog_scanner_exact_request_real_children_and_eof(self):
        # InstalledContentLibrary 0x3855-0x38df; MIFileManager 0x59dd9-0x59dec.
        d=self.root/'catalog';d.mkdir();(d/'real.app').mkdir()
        (d/'real.app'/'Info.plist').write_bytes(b'fixture metadata')
        (d/'real.app'/'nested').mkdir();(d/'empty').mkdir()
        (d/'file').write_bytes(b'real file');(d/'link').symlink_to('real.app')
        attrs=Attrs(5,0,0xa0000009,0,6,0,0)
        fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
        try:
            rc,b=self.bulk(fd,16384,options=0,attrs=attrs)
            self.assertEqual(rc,4)
            rows={};pos=0
            for _ in range(rc):
                n,common,vol,dirs,files,fork=struct.unpack_from('<6I',b,pos)
                self.assertEqual((common,vol,files,fork),(0x80000009,0,0,0))
                delta,length,kind=struct.unpack_from('<iII',b,pos+24)
                name=os.fsdecode(b[pos+24+delta:pos+24+delta+length-1])
                self.assertEqual(b[pos+24+delta+length-1],0)
                rows[name]=kind
                if kind==2:
                    self.assertEqual(dirs,6)
                    children,mount=struct.unpack_from('<II',b,pos+36)
                    self.assertEqual(children,len(os.listdir(d/name)))
                    self.assertEqual(mount,0)
                else:self.assertEqual(dirs,0)
                self.assertEqual(n%8,0);pos+=n
            self.assertEqual(rows,{'real.app':2,'empty':2,'file':1,'link':5})
            self.assertEqual(self.bulk(fd,16384,options=0,attrs=attrs)[0],0)
            # XNU implicitly enables extended common mode even with options0.
            os.lseek(fd,0,0)
            self.assertEqual(self.bulk(fd,16384,options=32,attrs=attrs)[0],4)
        finally:os.close(fd)

    def test_catalog_scanner_named_error_is_not_empty_success(self):
        d=self.root/'catalog-errors';d.mkdir();(d/'denied').mkdir()
        fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
        try:
            self.lib.fixture_fail(257,13)
            try:
                rc,b=self.bulk(fd,16384,options=0,attrs=Attrs(5,0,0xa0000009,0,6,0,0))
                self.assertEqual(rc,1)
                row=self.bulk_records(b,rc)[0][0]
                self.assertEqual((row['name'],row['error'],row['common']),('denied',13,0xa0000001))
            finally:self.lib.fixture_fail(0,0)
        finally:os.close(fd)
    def test_bulk_real_entries_cookies_aliases_and_eof(self):
        d=self.root/'bulk';d.mkdir();(d/'a').write_bytes(b'first');os.link(d/'a',d/'hard')
        (d/'dir').mkdir();(d/'link').symlink_to('a');(d/'dangling').symlink_to('absent')
        fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
        try:
            pair=self.pair(fd);rc,b=self.bulk(fd);self.assertEqual(rc,5)
            rows,used=self.bulk_records(b,rc);self.assertEqual({r['name'] for r in rows},set(os.listdir(d)))
            self.assertEqual(b[used:],b'\xa5'*(len(b)-used))
            for row in rows:
                self.assertIsNone(row['error']);self.assertEqual(row['pair'],pair)
                self.assertEqual(row['type'],2 if row['name']=='dir' else 5 if row['name'] in ['link','dangling'] else 1)
                if row['type']==2:self.assertEqual(row['mount'],0)
                if 'flags' in row:self.assertEqual(row['flags'],0)
            self.assertEqual(self.bulk(fd)[0],0)
            os.lseek(fd,0,0);alias=os.dup(fd);names=[]
            try:
                for i in range(8):
                    rc,b=self.bulk(alias if i%2 else fd,80)
                    if not rc:break
                    self.assertGreater(rc,0);r,_=self.bulk_records(b,rc);names.extend(x['name'] for x in r)
                self.assertEqual(set(names),set(os.listdir(d)));self.assertEqual(len(names),5)
            finally:os.close(alias)
            os.lseek(fd,0,0);self.assertEqual(self.bulk(fd)[0],5)
        finally:os.close(fd)
    def test_bulk_actual_empty_directory_and_small_buffer_no_drop(self):
        d=self.root/'empty';d.mkdir();fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
        try:
            self.assertEqual(self.bulk(fd)[0],0)
            (d/'long-name-needs-record').write_bytes(b'content');os.lseek(fd,0,0)
            for cap in [0,32,33,48]:
                rc,b=self.bulk(fd,cap);self.assertEqual(rc,-1);self.assertEqual(self.lib.fixture_error_value(),34);self.assertEqual(b,b'\xa5'*len(b))
            rc,b=self.bulk(fd);self.assertEqual(rc,1);self.assertEqual(self.bulk_records(b,rc)[0][0]['name'],'long-name-needs-record')
        finally:os.close(fd)
    def test_bulk_error_rows_and_distinct_mount_refusal(self):
        d=self.root/'errors';d.mkdir();(d/'file').write_bytes(b'actual');fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
        try:
            self.lib.fixture_fail(16,5)
            try:
                rc,b=self.bulk(fd);self.assertEqual(rc,1);rows,_=self.bulk_records(b,rc)
                self.assertEqual(rows[0]['name'],'file');self.assertEqual(rows[0]['error'],5);self.assertEqual(rows[0]['common'],0xa0000001)
            finally:self.lib.fixture_fail(0,0)
        finally:os.close(fd)
        fd=os.open('/dev',os.O_RDONLY|os.O_DIRECTORY)
        try:
            rc,b=self.bulk(fd);self.assertGreater(rc,0);rows,_=self.bulk_records(b,rc)
            row=next(x for x in rows if x['name']=='shm');self.assertEqual(row['error'],45);self.assertNotIn('pair',row)
        finally:os.close(fd)
    def test_bulk_errors_copyout_offset_epoch_and_unknown_request(self):
        d=self.root/'failure';d.mkdir();(d/'file').write_bytes(b'actual');fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
        try:
            for number,error in [(217,5),(332,5)]:
                self.lib.fixture_fail(number,error)
                try:
                    rc,b=self.bulk(fd);self.assertEqual(rc,-1);self.assertEqual(self.lib.fixture_error_value(),error);self.assertEqual(b,b'\xa5'*len(b));self.assertEqual(os.lseek(fd,0,1),0)
                finally:self.lib.fixture_fail(0,0)
            self.assertEqual(self.bulk(fd,pointer=C.c_void_p(1))[0],-1);self.assertEqual(self.lib.fixture_error_value(),14)
            rc,b=self.bulk(fd);self.assertEqual(rc,1);self.assertEqual(self.bulk_records(b,rc)[0][0]['name'],'file')
            os.lseek(fd,0,0)
            for a,opt,err in [(Attrs(5,0,0xa004000c,0,4,0,0),32,22),(Attrs(5,0,0xa004000d,0,4,0,0),64,45),(Attrs(5,0,0xa004001d,0,4,0,0),32,45),(Attrs(5,0,0xa804000d,0,4,0,0),32,45)]:
                rc,b=self.bulk(fd,options=opt,attrs=a);self.assertEqual(rc,-1);self.assertEqual(self.lib.fixture_error_value(),err);self.assertEqual(os.lseek(fd,0,1),0)
            self.lib.fixture_registry_limits(4096,0xffffffff)
            self.assertEqual(self.bulk(fd)[0],-1);self.assertEqual(self.lib.fixture_error_value(),70)
        finally:os.close(fd)
        self.assertEqual(self.bulk(fd)[0],-1);self.assertEqual(self.lib.fixture_error_value(),9)
    def test_bulk_short_copyout_commits_only_copied_records_and_reuse(self):
        import mmap
        d=self.root/'partial';d.mkdir();(d/'a').write_bytes(b'a');(d/'b').write_bytes(b'b')
        fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY);region=mmap.mmap(-1,8192)
        addr=C.addressof(C.c_char.from_buffer(region));libc=C.CDLL(None)
        self.assertEqual(libc.mprotect(C.c_void_p(addr+4096),4096,0),0)
        try:
            rc,_=self.bulk(fd,16440,pointer=C.c_void_p(addr+4096-60));self.assertEqual(rc,1)
            first,_=self.bulk_records(C.string_at(addr+4096-60,56),1)
            rc,b=self.bulk(fd);self.assertEqual(rc,1);second,_=self.bulk_records(b,rc)
            self.assertEqual({first[0]['name'],second[0]['name']},{'a','b'});self.assertEqual(self.bulk(fd)[0],0)
            other=self.root/'other';other.mkdir();(other/'new').write_bytes(b'new')
            f=os.open(other,os.O_RDONLY|os.O_DIRECTORY)
            try:os.dup2(f,fd)
            finally:os.close(f)
            rc,b=self.bulk(fd);self.assertEqual(rc,1);self.assertEqual(self.bulk_records(b,rc)[0][0]['name'],'new')
        finally:libc.mprotect(C.c_void_p(addr+4096),4096,3);region.close();os.close(fd)
    def mixed_decode(self,b,requested=0xd81f9e0d,pack=False):
        total,mask,vol,dirs,files,ext=struct.unpack_from('<6I',b);self.assertEqual(vol,0)
        self.assertEqual(mask&~requested,0);self.assertEqual(ext&~0x240,0)
        off=24;out=dict(total=total,mask=mask,dirs=dirs,files=files,ext=ext)
        widths=[(1,8),(4,8),(8,4),(0x200,16),(0x400,16),(0x800,16),(0x1000,16),(0x8000,4),(0x10000,4),(0x20000,4),(0x40000,4),(0x80000,4),(0x100000,4),(0x08000000,8),(0x10000000,16),(0x40000000,4)]
        for bit,n in widths:
            if not ((requested if pack else mask)&bit):continue
            data=b[off:off+n];out[bit]=data
            if bit in [1,0x08000000]:
                delta,length=struct.unpack('<iI',data);self.assertEqual((off+delta)%4,0);self.assertLessEqual(off+delta+length,total)
                self.assertGreater(length,0);self.assertEqual(b[off+delta+length-1],0);out['name' if bit==1 else 'path']=os.fsdecode(b[off+delta:off+delta+length-1]);out['name_position' if bit==1 else 'path_position']=off+delta
            off+=n
        dtype=struct.unpack('<I',out[8])[0]
        if dtype==2:
            if (5 if pack else dirs)&1:out['dirlinks']=struct.unpack_from('<I',b,off)[0];off+=4
            if (5 if pack else dirs)&4:out['mount']=struct.unpack_from('<I',b,off)[0];off+=4
        elif (1 if pack else files)&1:out['links']=struct.unpack_from('<I',b,off)[0];off+=4
        if (0x240 if pack else ext)&0x40:out['realdev']=struct.unpack_from('<I',b,off)[0];off+=4
        if (0x240 if pack else ext)&0x200:out['extended_flags']=struct.unpack_from('<Q',b,off)[0];off+=8
        self.assertLessEqual(off,out['name_position']);self.assertEqual(b[total:],b'\xa5'*(len(b)-total));return out
    def test_exact_mixed_fullpath_real_descriptor_fields_and_aliases(self):
        d=self.root/'Mixed.bundle';d.mkdir();(d/'Info.plist').write_bytes(b'actual fixture')
        for path in [d,str(d)+'/.']:
            fd=os.open(path,os.O_PATH)
            try:pair=self.pair(fd);st=os.fstat(fd)
            finally:os.close(fd)
            rc,b=self.call(path,0xd81f9e0d,0x25,1962,5,1,0x240);self.assertEqual(rc,0);v=self.mixed_decode(b)
            self.assertEqual((v['name'],v['path']),('Mixed.bundle',str(d.resolve())))
            self.assertEqual(struct.unpack('<2I',v[4]),tuple(pair));self.assertEqual(v['realdev'],pair[0]);self.assertEqual(v['ext'],0x40)
            self.assertEqual(v['mask']&(0x180000|0x10000000|0x40000000),0);self.assertFalse(v['dirs']&1)
            for bit,wanted in [(0x8000,st.st_uid),(0x10000,st.st_gid),(0x20000,st.st_mode)]:self.assertEqual(struct.unpack('<I',v[bit])[0],wanted)
            for bit,nano in [(0x400,st.st_mtime_ns),(0x800,st.st_ctime_ns),(0x1000,st.st_atime_ns)]:
                sec,ns=struct.unpack('<qq',v[bit]);self.assertEqual(sec*10**9+ns,nano)
            self.assertEqual(v['name_position'],180);self.assertEqual(v['path_position'],180+((len(b'Mixed.bundle\0')+3)&~3))
        f=d/'Info.plist';rc,b=self.call(f,0xd81f9e0d,0x25,1962,5,1,0x240);self.assertEqual(rc,0);v=self.mixed_decode(b)
        self.assertEqual(v['name_position'],176);self.assertEqual(v['files'],1);self.assertEqual(v['links'],os.stat(f).st_nlink);self.assertEqual(v['path'],str(f.resolve()))
    def test_exact_mixed_pack_short_refusals_and_backend_errors(self):
        d=self.root/'short.bundle';d.mkdir()
        rc,full=self.call(d,0xd81f9e0d,0x25,1962,5,1,0x240);self.assertEqual(rc,0);v=self.mixed_decode(full)
        for cap in [0,3,4,24,44,179,180,v['total']-1,v['total'],1962]:
            rc,b=self.call(d,0xd81f9e0d,0x25,cap,5,1,0x240);self.assertEqual(rc,-34 if cap<4 else 0)
            used=0 if cap<4 else min(cap,v['total']);self.assertEqual(b[:used],full[:used]);self.assertEqual(b[used:],b'\xa5'*(len(b)-used))
        rc,b=self.call(d,0xd81f9e0d,0x2d,1962,5,1,0x240);self.assertEqual(rc,0);packed=self.mixed_decode(b,pack=True)
        self.assertEqual((packed['path'],packed['name']),(str(d.resolve()),'short.bundle'));self.assertEqual(packed['ext'],0x40)
        self.assertEqual(packed['extended_flags'],0);self.assertEqual(packed['dirlinks'],0)
        for bit in [0x80000,0x100000,0x10000000,0x40000000]:self.assertEqual(packed[bit],bytes(len(packed[bit])))
        for mask,opt,ext,wanted in [(0x581f9e0d,0x25,0x240,-22),(0xd81f9e1d,0x25,0x240,-45),(0xd81f9e0d,0x65,0x240,-45),(0xd81f9e0d,0x25,0x241,-22)]:
            rc,b=self.call(d,mask,opt,1962,5,1,ext);self.assertEqual(rc,wanted);self.assertEqual(b,b'\xa5'*len(b))
        self.lib.fixture_unexpand_error(-13)
        try:
            rc,b=self.call(d,0xd81f9e0d,0x25,1962,5,1,0x240);self.assertEqual(rc,-13);self.assertEqual(b,b'\xa5'*len(b))
        finally:self.lib.fixture_unexpand_error(0)
    def test_exact_mixed_readonly_runtime_backend_and_namespace_path(self):
        path=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/System/Library/CoreServices/MobileCoreTypes.bundle')
        fd=os.open(path,os.O_PATH)
        try:
            pair=self.pair(fd);st=os.fstat(fd)
            rc,b=self.call(path,0xd81f9e0d,0x25,1962,5,1,0x240);self.assertEqual(rc,0);v=self.mixed_decode(b)
            self.assertEqual(v['path'],str(path));self.assertEqual(v['name'],path.name)
            self.assertEqual(struct.unpack('<2I',v[4]),tuple(pair));self.assertEqual(v['realdev'],pair[0]);self.assertEqual(struct.unpack('<I',v[8])[0],2)
            self.assertEqual(v['mask']&(0x180000|0x10000000|0x40000000),0);self.assertEqual(v['ext'],0x40);self.assertEqual(v['dirs']&1,0)
            for bit,wanted in [(0x8000,st.st_uid),(0x10000,st.st_gid),(0x20000,st.st_mode)]:self.assertEqual(struct.unpack('<I',v[bit])[0],wanted)
            self.lib.fixture_inversion(1)
            try:
                rc,b=self.call(path,0xd81f9e0d,0x25,1962,5,1,0x240);self.assertEqual(rc,0)
                self.assertEqual(self.mixed_decode(b)['path'],'/Volumes/SystemRoot'+str(path))
            finally:self.lib.fixture_inversion(0)
            self.lib.fixture_registry_limits(4096,0xffffffff)
            rc,b=self.call(path,0xd81f9e0d,0x25,1962,5,1,0x240);self.assertEqual(rc,-70);self.assertEqual(b,b'\xa5'*len(b))
        finally:os.close(fd)
