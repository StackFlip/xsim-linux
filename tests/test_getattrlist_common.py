"""Decode the production packer independently against real Linux objects."""
import ctypes as C
import errno
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RETURNED = 0x80000000
CAPTURED = 0xd01f9e0d

class Attrs(C.Structure):
    _fields_ = [('count', C.c_uint16), ('reserved', C.c_uint16),
                ('common', C.c_uint32), ('volume', C.c_uint32),
                ('directory', C.c_uint32), ('file', C.c_uint32), ('fork', C.c_uint32)]

class GetattrlistCommonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory()
        cls.base = Path(cls.work.name).resolve()
        binary = cls.base/'fixture.so'
        p = subprocess.run(['cc', '-shared', '-fPIC', '-std=c11', '-O2', '-Wall',
                            '-Wextra', '-Werror', str(ROOT/'tests/getattrlist_common_fixture.c'),
                            '-o', str(binary)], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(p.stdout+p.stderr)
        cls.lib = C.CDLL(str(binary), use_errno=True)
        cls.lib.fixture_call.argtypes = [C.c_int, C.c_char_p, C.c_void_p, C.c_void_p,
                                        C.c_size_t, C.c_ulong]
        cls.lib.fixture_call.restype = C.c_long
        cls.lib.fixture_root.argtypes = [C.c_char_p]
        cls.libc = C.CDLL(None, use_errno=True)
        cls.rootbytes = os.fsencode(cls.base)
        cls.lib.fixture_root(cls.rootbytes)
        (cls.base/'directory').mkdir()
        (cls.base/'file').write_bytes(b'filesystem fixture\n')
        (cls.base/'symlink').symlink_to('file')
        (cls.base/'dangling').symlink_to('missing')
        os.link(cls.base/'file', cls.base/'hardlink')

    @classmethod
    def tearDownClass(cls):
        cls.work.cleanup()

    def call(self, path, attrs=None, options=0x25, size=930, fd=-2, output=None):
        if attrs is None:
            attrs = Attrs(5, 0, CAPTURED, 0, 5, 1, 0x240)
        buf = output if output is not None else C.create_string_buffer(b'\xa5'*1024)
        result = self.lib.fixture_call(fd, os.fsencode(path) if path is not None else None,
                                       C.byref(attrs), buf, size, options)
        return result, bytes(buf)

    def linux(self, path, follow=False):
        raw = C.create_string_buffer(256)
        rc = self.libc.syscall(C.c_long(332), C.c_int(-100), C.c_char_p(os.fsencode(path)),
                               C.c_int(0 if follow else 0x100), C.c_uint(0xfff), C.byref(raw))
        self.assertEqual(rc, 0)
        return raw.raw

    def check_record(self, path, follow=False, modern=False):
        options = 0x24 if follow else 0x25
        rc, out = self.call(path, Attrs(5,0,0xd61f9e0d,0,5,1,0x350) if modern else None, options=options)
        self.assertEqual(rc, 0)
        actual = struct.unpack_from('<5I', out, 4)
        sx = self.linux(path, follow)
        mask = struct.unpack_from('<I', sx)[0]
        st = os.stat(path, follow_symlinks=follow)
        common = RETURNED | 1 | 4 | 8
        for linuxbit, applebit in [(0x800,0x200),(0x40,0x400),(0x80,0x800),
                                    (0x20,0x1000),(8,0x8000),(0x10,0x10000),(2,0x20000)]:
            if mask & linuxbit:
                common |= applebit
        directory = st.st_mode & 0o170000 == 0o040000
        # Query the generic Linux flags interface, independent of filesystem.
        backed_flags = False
        expected_flags = 0
        if st.st_mode & 0o170000 in (0o040000,0o100000):
            import fcntl
            fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK)
            try:
                rawflags=bytearray(8)
                try:
                    fcntl.ioctl(fd,0x80086601,rawflags,True)
                except OSError as exc:
                    if exc.errno not in (errno.ENOTTY, errno.EOPNOTSUPP):
                        raise
                value=int.from_bytes(rawflags,'little')
                expected_flags=(0x20000 if value&0x10 else 0)|(0x40000 if value&0x20 else 0)|(1 if value&0x40 else 0)
                backed_flags=not os.listxattr(fd)
            except OSError:pass
            finally:os.close(fd)
        if backed_flags:common|=0x40000
        flagsmask = struct.unpack_from('<Q', sx, 56)[0]
        dirmask = 4 if directory and flagsmask & 0x2000 else 0
        filemask = 1 if not directory and mask & 4 else 0
        if modern and mask & 0x100:
            common |= 0x02000000
        self.assertEqual(actual, (common, 0, dirmask, filemask,
                                  0x50 if modern and mask & 0x100 else 0x40))
        self.assertEqual(common & 0x50180000, 0)
        cursor = 24
        relative, length = struct.unpack_from('<iI', out, cursor)
        name_at = cursor+relative
        self.assertEqual(out[name_at:name_at+length], os.fsencode(Path(path).name or '/')+b'\0')
        cursor += 8
        fs = C.create_string_buffer(120)
        self.assertEqual(self.libc.statfs(C.c_char_p(os.fsencode(path)), C.byref(fs)), 0)
        self.assertEqual(out[cursor:cursor+8], fs.raw[56:64])
        cursor += 8
        expected_type = {0o100000:1,0o040000:2,0o060000:3,0o020000:4,
                         0o120000:5,0o140000:6,0o010000:7}[st.st_mode & 0o170000]
        self.assertEqual(struct.unpack_from('<I', out, cursor)[0], expected_type)
        cursor += 4
        for applebit, off in [(0x200,80),(0x400,112),(0x800,96),(0x1000,64)]:
            if common & applebit:
                sec, nano = struct.unpack_from('<qI', sx, off)
                self.assertEqual(struct.unpack_from('<qq', out, cursor), (sec,nano))
                cursor += 16
        for bit, value in [(0x8000,st.st_uid),(0x10000,st.st_gid),(0x20000,st.st_mode)]:
            if common & bit:
                self.assertEqual(struct.unpack_from('<I', out, cursor)[0], value)
                cursor += 4
        if common & 0x40000:
            self.assertEqual(struct.unpack_from('<I',out,cursor)[0],expected_flags);cursor+=4
        if modern and mask & 0x100:
            self.assertEqual(struct.unpack_from('<Q',out,cursor)[0], st.st_ino)
            cursor += 8
        if dirmask:
            flags = struct.unpack_from('<Q', sx, 8)[0]
            self.assertEqual(struct.unpack_from('<I',out,cursor)[0], bool(flags & 0x2000))
            cursor += 4
        if filemask:
            self.assertEqual(struct.unpack_from('<I',out,cursor)[0], st.st_nlink)
            cursor += 4
        if modern and mask & 0x100:
            self.assertEqual(struct.unpack_from('<Q',out,cursor)[0], st.st_ino)
            cursor += 8
        self.assertEqual(out[cursor:cursor+4], fs.raw[56:60])
        cursor += 4
        self.assertEqual(name_at, (204 if directory else 200) if modern else (172 if directory else 168))
        self.assertEqual(out[cursor:name_at],bytes(name_at-cursor))
        total = (name_at+length+3)&~3
        self.assertEqual(struct.unpack_from('<I',out)[0], total)
        self.assertEqual(out[total:930], b'\xa5'*(930-total))
        return out, total

    def test_flags_translation_and_truthful_errors(self):
        self.lib.fixture_flags_override.argtypes = [C.c_int, C.c_long, C.c_long]
        fd=os.open(self.base/'file',os.O_RDONLY)
        try:
            for raw, error, rc, expected in [(0,0,0,0),(0x10,0,0,0x20000),
                    (0x20,0,0,0x40000),(0x40,0,0,1),(0x80070,0,0,0x60001),
                    (0x10000004,0,0,0),(0,-errno.ENOTTY,0,0),
                    (0,-errno.EOPNOTSUPP,0,0),(0,-errno.EIO,-errno.EIO,0xa5)]:
                with self.subTest(raw=raw,error=error):
                    self.lib.fixture_flags_override(1,raw,error)
                    answer=C.c_uint32(0xa5)
                    self.assertEqual(self.lib.fixture_flags(fd,C.byref(answer)),rc)
                    self.assertEqual(answer.value,expected)
        finally:
            self.lib.fixture_flags_override(0,0,0)
            os.close(fd)

    def test_real_nodump_and_xattr_guard(self):
        import fcntl
        path=self.base/'real-flags'
        path.write_bytes(b'flags')
        fd=os.open(path,os.O_RDONLY)
        original=bytearray(8)
        try:
            try:
                fcntl.ioctl(fd,0x80086601,original,True)
            except OSError as exc:
                if exc.errno in (errno.ENOTTY,errno.EOPNOTSUPP):
                    self.skipTest('filesystem has no settable inode flags')
                raise
            modified=(int.from_bytes(original,'little')|0x40).to_bytes(8,'little')
            fcntl.ioctl(fd,0x40086602,modified)
            answer=C.c_uint32(0xa5)
            self.assertEqual(self.lib.fixture_flags(fd,C.byref(answer)),0)
            self.assertEqual(answer.value&1,1)
            os.setxattr(fd,'user.xsim-flags-guard',b'x')
            answer.value=0xa5
            self.assertEqual(self.lib.fixture_flags(fd,C.byref(answer)),1)
            self.assertEqual(answer.value,0xa5)
            os.removexattr(fd,'user.xsim-flags-guard')
        finally:
            if int.from_bytes(original,'little'):
                fcntl.ioctl(fd,0x40086602,original)
            else:
                try:fcntl.ioctl(fd,0x40086602,bytes(8))
                except OSError:pass
            os.close(fd)
            path.unlink()

    def test_captured_request_directory_and_mount(self):
        self.check_record(self.base/'directory')
        self.check_record('/')
        self.check_record('/proc')

    def test_file_hardlink_and_symlink_selection(self):
        for name in ['file','hardlink','symlink']:
            self.check_record(self.base/name)
        # The followed symlink identifies the selected target's name.
        rc, out = self.call(self.base/'symlink', options=0x24)
        self.assertEqual(rc,0)
        rel,n = struct.unpack_from('<iI',out,24)
        self.assertEqual(out[24+rel:24+rel+n],b'file\0')
        self.assertEqual(self.call(self.base/'dangling')[0],0)
        self.assertEqual(self.call(self.base/'dangling', options=0x24)[0],-2)

    def test_relative_dirfd_namespace_and_absolute_ignore_invalid_fd(self):
        fd = os.open(self.base, os.O_RDONLY|os.O_DIRECTORY)
        try:
            rc, out = self.call('file',fd=fd)
            self.assertEqual(rc,0)
            self.assertEqual(out,self.call(self.base/'file')[1])
            self.assertEqual(self.call('file',fd=99999)[0],-9)
            self.assertEqual(self.call(self.base/'file',fd=99999)[0],0)
            self.assertEqual(self.call('/fixture/file')[1],out)
        finally:
            os.close(fd)
        fd = os.open(self.base/'file',os.O_RDONLY)
        try:
            self.assertEqual(self.call('child',fd=fd)[0],-20)
        finally:
            os.close(fd)

    def test_unsupported_omission_and_pack_invalid_layout(self):
        attrs = Attrs(5,0,RETURNED|0x501c0000,0,1,0,0x200)
        rc,out = self.call(self.base/'directory',attrs)
        self.assertEqual(rc,0)
        self.assertEqual(struct.unpack_from('<6I',out), (68,RETURNED|0x40000,0,0,0,0))
        rc,out = self.call(self.base/'directory',attrs,options=0x2d)
        self.assertEqual(rc,0)
        self.assertEqual(struct.unpack_from('<6I',out),(68,RETURNED|0x40000,0,0,0,0))
        self.assertEqual(out[24:68],bytes(44))
        attrs.common &= ~RETURNED
        self.assertEqual(self.call(self.base/'directory',attrs)[0],-22)
        self.assertEqual(self.call(self.base/'directory',attrs,options=0x2d)[0],-22)

    def test_buffers_errors_and_no_output_on_error(self):
        path=self.base/'file'
        _,full = self.call(path)
        needed=struct.unpack_from('<I',full)[0]
        for size in [0,1,3]:
            rc,out=self.call(path,size=size)
            self.assertEqual(rc,-34)
            self.assertEqual(out[:1024],b'\xa5'*1024)
        for size in [4,23,24,25,needed-1,needed,needed+1]:
            rc,out=self.call(path,size=size)
            self.assertEqual(rc,0)
            self.assertEqual(out[:min(size,needed)],full[:min(size,needed)])
            self.assertEqual(out[min(size,needed):1024],b'\xa5'*(1024-min(size,needed)))
            rc,out=self.call(path,size=size,options=0x21)
            self.assertEqual(rc,0)
            self.assertEqual(struct.unpack_from('<I',out)[0],needed)
        for value, expected in [(None,-14),('',-2),(self.base/'missing',-2),('x'*4096,-63)]:
            rc,out=self.call(value)
            self.assertEqual(rc,expected)
            self.assertEqual(out[:1024],b'\xa5'*1024)
        self.assertEqual(self.call(path,output=C.c_void_p(1))[0],-14)
        a=Attrs(5,0,CAPTURED,0,5,1,0x240)
        for option in [2,0x800,0x1000,0x200,0x40]:
            self.assertEqual(self.call(path,a,options=option)[0],-45)
        for count in [0,4,6]:
            a.count=count
            self.assertEqual(self.call(path,a)[0],-22)
        a.count=5
        self.assertEqual(self.call(path,a,options=5)[0],-22)
        a.fork=1
        self.assertEqual(self.call(path,a)[0],-22)
        a.fork=0x80000000
        self.assertEqual(self.call(path,a)[0],-45)

    def test_truncated_header_reports_xnu_allocation_not_copy_size(self):
        # Independent worked XNU LP64 examples, not a full-reply-derived oracle.
        # vfs_attrlist.c:2948 allocated=fixedsize+varsize; :3051 needed=allocated;
        # :3094 length=min(allocated,needed) without REPORT_FULLSIZE;
        # :3108 only copy_size=min(caller capacity,allocated).
        # Header4+RETURNED_ATTRS20+OBJTYPE4=28. Adding NAME8 plus its
        # rounded "file\0" variable bytes8 gives fixed36+variable8=44.
        cases = [(RETURNED|8, 28), (RETURNED|9, 44)]
        for common, allocated in cases:
            attrs = Attrs(5,0,common,0,0,0,0)
            for options in [0x20,0x24,0x28,0x2c]:
                with self.subTest(common=hex(common),options=hex(options)):
                    rc,full = self.call(self.base/'file',attrs,options=options)
                    self.assertEqual(rc,0)
                    self.assertEqual(struct.unpack_from('<I',full)[0],allocated)
                    for capacity in [4,23,24,allocated-1,allocated,allocated+1]:
                        rc,out = self.call(self.base/'file',attrs,options=options,size=capacity)
                        self.assertEqual(rc,0)
                        self.assertEqual(struct.unpack_from('<I',out)[0],allocated)
                        copied = min(capacity,allocated)
                        self.assertEqual(out[:copied],full[:copied])
                        self.assertEqual(out[copied:1024],b'\xa5'*(1024-copied))

    def test_modern_exact_mask_real_objects(self):
        for name in ['directory','file','hardlink','symlink']:
            self.check_record(self.base/name, modern=True)
        self.check_record('/', modern=True)
        self.check_record('/proc', modern=True)
        # NOFOLLOW selects the symlink inode, follow selects its target.
        ids = Attrs(5,0,RETURNED|0x06000000,0,0,0,0x110)
        for name,follow in [('file',False),('hardlink',False),('symlink',False),('symlink',True)]:
            rc,out=self.call(self.base/name,ids,options=0x24 if follow else 0x25)
            self.assertEqual(rc,0)
            inode=os.stat(self.base/name,follow_symlinks=follow).st_ino
            self.assertEqual(struct.unpack_from('<6I',out),(56,RETURNED|0x02000000,0,0,0,0x10))
            self.assertEqual(struct.unpack_from('<QQ',out,24),(inode,inode))
            self.assertEqual(out[40:56],bytes(16))
        self.assertEqual(self.call(self.base/'file',ids)[1],self.call(self.base/'hardlink',ids)[1])

    def test_modern_missing_inode_pack_invalid_and_capacity(self):
        ids=Attrs(5,0,RETURNED|0x06000000,0,0,0,0x110)
        self.lib.fixture_clear_statx_mask(0x100)
        try:
            for option in [0x25,0x2d]:
                rc,out=self.call(self.base/'file',ids,options=option)
                self.assertEqual(rc,0)
                self.assertEqual(struct.unpack_from('<6I',out),(56,RETURNED,0,0,0,0))
                self.assertEqual(out[24:56],bytes(32))
                self.assertEqual(out[56:1024],b'\xa5'*968)
        finally:
            self.lib.fixture_clear_statx_mask(0)
        rc,out=self.call(self.base/'file',ids,options=0x2d)
        inode=os.stat(self.base/'file').st_ino
        self.assertEqual(struct.unpack_from('<QQQQ',out,24),(inode,0,inode,0))
        for bit,fork in [(0x04000000,0),(0,0x100)]:
            a=Attrs(5,0,bit,0,0,0,fork)
            self.assertEqual(self.call(self.base/'file',a)[0],-22)
        modern=Attrs(5,0,0xd61f9e0d,0,5,1,0x350)
        for option in [0x21,0x25,0x29,0x2d]:
            rc,full=self.call(self.base/'directory',modern,options=option)
            self.assertEqual(rc,0)
            length=struct.unpack_from('<I',full)[0]
            self.assertEqual(length,216) # fixed204 + "directory" NUL padded12
            for capacity in [4,23,24,31,199,203,215,216,217]:
                rc,out=self.call(self.base/'directory',modern,options=option,size=capacity)
                self.assertEqual(rc,0)
                n=min(length,capacity)
                self.assertEqual(out[:n],full[:n])
                self.assertEqual(out[n:1024],b'\xa5'*(1024-n))

    def test_legacy_route_and_fullpath_are_preserved(self):
        before=self.lib.fixture_legacy_calls()
        self.assertEqual(self.call(self.base/'file',Attrs(5,0,0x4010,0,0,0,0))[0],-45)
        self.assertEqual(self.lib.fixture_legacy_calls(),before+1)
        rc,out=self.call(self.base/'file',Attrs(5,0,0x08000000,0,0,0,0))
        self.assertEqual(rc,0)
        offset,n=struct.unpack_from('<iI',out,4)
        self.assertEqual(out[4+offset:4+offset+n],os.fsencode(self.base/'file')+b'\0')

    def decode_modern(self, data, req, options, size=1024):
        returned = struct.unpack_from('<5I', data, 4)
        length = struct.unpack_from('<I', data, 0)[0]
        self.assertEqual(data[length:size], b'\xa5'*(size-length))
        has_ret = bool(req.common & RETURNED)
        pack_inval = bool(options & 8)
        pack_c = req.common if (pack_inval or not has_ret) else returned[0]
        widths = [
            (0x20000000,4),(1,8),(2,4),(4,8),(8,4),(0x200,16),(0x400,16),(0x800,16),(0x1000,16),
            (0x4000,32),(0x8000,4),(0x10000,4),(0x20000,4),(0x40000,4),(0x80000,4),
            (0x100000,4),(0x200000,4),(0x400000,8),(0x800000,16),(0x1000000,16),
            (0x02000000,8),(0x04000000,8),(0x08000000,8),(0x10000000,16),(0x40000000,4),
        ]
        cursor = 24 if has_ret else 4
        fields = {}
        for bit, width in widths:
            if not (pack_c & bit):
                continue
            raw = data[cursor:cursor+width]
            if bit in (1, 0x400000, 0x08000000):
                delta, n = struct.unpack('<iI', raw)
                fields[bit] = (cursor + delta, n)
                if n:
                    self.assertEqual(data[cursor+delta+n-1], 0)
            elif bit in (0x200, 0x400, 0x800, 0x1000, 0x10000000):
                fields[bit] = struct.unpack('<qq', raw)
            elif width == 8:
                fields[bit] = struct.unpack('<Q', raw)[0]
            elif width == 4:
                fields[bit] = struct.unpack('<I', raw)[0]
            else:
                fields[bit] = raw
            cursor += width
        objtype = fields[8] if 8 in fields else None
        if objtype == 2:
            pack_d = req.directory if (pack_inval or not has_ret) else returned[2]
            for bit in (1, 4):
                if pack_d & bit:
                    fields[('d', bit)] = struct.unpack_from('<I', data, cursor)[0]
                    cursor += 4
        elif objtype is not None:
            pack_f = req.file if (pack_inval or not has_ret) else returned[3]
            for bit, w in ((1,4),(0x200,8),(0x400,8),(0x1000,8),(0x2000,8)):
                if pack_f & bit:
                    fields[('f', bit)] = struct.unpack_from('<I' if w == 4 else '<Q', data, cursor)[0]
                    cursor += w
        pack_e = req.fork if (pack_inval or not has_ret) else returned[4]
        for bit, w in ((0x10,8),(0x40,4),(0x100,8),(0x200,8)):
            if pack_e & bit:
                fields[('e', bit)] = struct.unpack_from('<I' if w == 4 else '<Q', data, cursor)[0]
                cursor += w
        fixed = 24 if has_ret else 4
        for bit, width in widths:
            if req.common & bit:
                fixed += width
        if objtype == 2:
            for bit in (1, 4):
                if req.directory & bit:
                    fixed += 4
        elif objtype is not None:
            for bit, w in ((1,4),(0x200,8),(0x400,8),(0x1000,8),(0x2000,8)):
                if req.file & bit:
                    fixed += w
        for bit, w in ((0x10,8),(0x40,4),(0x100,8),(0x200,8)):
            if req.fork & bit:
                fixed += w
        self.assertEqual(data[cursor:fixed], bytes(fixed - cursor))
        return length, returned, fields, fixed

    def test_useraccess_modes_symlinks_pack_inval_and_enosys(self):
        with tempfile.TemporaryDirectory(dir=self.base) as sub:
            d = Path(sub)
            rw = d/'rw'; rw.write_bytes(b'rw'); os.chmod(rw, 0o644)
            ro = d/'ro'; ro.write_bytes(b'ro'); os.chmod(ro, 0o444)
            zero = d/'zero'; zero.write_bytes(b'00'); os.chmod(zero, 0o000)
            rwx = d/'rwx'; rwx.write_bytes(b'x'); os.chmod(rwx, 0o755)
            subd = d/'sub'; subd.mkdir(); os.chmod(subd, 0o755)
            sym_rw = d/'sym_rw'; sym_rw.symlink_to('rw')
            sym_ro = d/'sym_ro'; sym_ro.symlink_to('ro')
            dangling = d/'dangling'; dangling.symlink_to('missing')
            try:
                cases = [
                    (rw, 0x25, 6 if os.geteuid() != 0 else None),
                    (ro, 0x25, 4 if os.geteuid() != 0 else None),
                    (zero, 0x25, 0 if os.geteuid() != 0 else None),
                    (rwx, 0x25, 7),
                    (subd, 0x25, 7),
                    (sym_rw, 0x25, 7),
                    (sym_rw, 0x24, 6 if os.geteuid() != 0 else None),
                    (sym_ro, 0x24, 4 if os.geteuid() != 0 else None),
                    (dangling, 0x25, 7),
                    (rw, 0x28, 6 if os.geteuid() != 0 else None),
                    (ro, 0x2d, 4 if os.geteuid() != 0 else None),
                    (dangling, 0x2d, 7),
                ]
                for path, opts, expected_dac in cases:
                    with self.subTest(path=path.name, opts=hex(opts)):
                        req = Attrs(5, 0, 0xd03f9e0d, 0, 5, 1, 0x240)
                        rc, out = self.call(path, req, options=opts, size=1024)
                        self.assertEqual(rc, 0)
                        length, ret, fields, fixed = self.decode_modern(out, req, opts)
                        self.assertTrue(ret[0] & 0x00200000)
                        self.assertEqual(ret[0] & 0x50180000, 0)
                        if opts & 8:
                            self.assertEqual(ret[0] & 0x20000000, 0)
                            self.assertEqual(fields[0x00080000], 0)
                            self.assertEqual(fields[0x00100000], 0)
                            self.assertEqual(fields[0x10000000], (0, 0))
                            self.assertEqual(fields[0x40000000], 0)
                        else:
                            self.assertEqual(ret[0] & 0x20000000, 0)
                        if path.name == 'zero' and os.geteuid() != 0:
                            self.assertEqual(ret[0] & 0x40000, 0)
                            if opts & 8:
                                self.assertEqual(fields[0x40000], 0)
                        elif path.name in ('sym_rw', 'sym_ro', 'dangling') and (opts & 1):
                            self.assertEqual(ret[0] & 0x40000, 0)
                        else:
                            self.assertTrue(ret[0] & 0x40000)
                        follow = not (opts & 1)
                        fd = os.open(path, os.O_PATH | (0 if follow else os.O_NOFOLLOW))
                        try:
                            real_perms = 0
                            for m in (4, 2, 1):
                                if self.libc.syscall(C.c_long(439), C.c_int(fd), C.c_char_p(b''), C.c_int(m), C.c_int(0x1200)) == 0:
                                    real_perms |= m
                        finally:
                            os.close(fd)
                        self.assertEqual(fields[0x200000], real_perms)
                        if expected_dac is not None:
                            self.assertEqual(fields[0x200000], expected_dac)
                        name_at, name_n = fields[1]
                        self.assertEqual(name_at, fixed)
                        expected_name = (path.resolve().name if follow else path.name).encode() + b'\0'
                        self.assertEqual(out[name_at:name_at+name_n], expected_name)
                        self.assertEqual(length, (name_at + name_n + 3) & ~3)

                # Following a dangling symlink still returns -ENOENT (-2).
                self.assertEqual(self.call(dangling, Attrs(5, 0, 0xd03f9e0d, 0, 5, 1, 0x240), options=0x24)[0], -2)
                self.assertEqual(self.call(dangling, Attrs(5, 0, 0xd03f9e0d, 0, 5, 1, 0x240), options=0x28)[0], -2)

                # Slot ordering between DOCUMENT_ID (0x100000) and EXTENDED_SECURITY (0x400000).
                full_req = Attrs(5, 0, 0xd07f9e0d, 0, 5, 1, 0x240)
                rc, out = self.call(rw, full_req, options=0x2d, size=1024)
                self.assertEqual(rc, 0)
                length, ret, fields, fixed = self.decode_modern(out, full_req, 0x2d)
                self.assertEqual(ret[0] & 0x00600000, 0x00200000)
                if os.geteuid() != 0:
                    self.assertEqual(fields[0x200000], 6)
                sec_at, sec_n = fields[0x400000]
                self.assertEqual((sec_at, sec_n), (length, 0))

                # Real host directories (/ and /proc) with 0xd03f9e0d and 0xf03f9e0d.
                for host_path in ('/', '/proc'):
                    for common_m, opt in ((0xd03f9e0d, 0x25), (0xf03f9e0d, 0x25), (0xf03f9e0d, 0x2d)):
                        hreq = Attrs(5, 0, common_m, 0, 5, 1, 0x240)
                        rc, hout = self.call(host_path, hreq, options=opt, size=1024)
                        self.assertEqual(rc, 0)
                        _, hret, hfields, _ = self.decode_modern(hout, hreq, opt)
                        self.assertTrue(hret[0] & 0x200000)
                        self.assertEqual(bool(hret[0] & 0x20000000), bool((common_m & 0x20000000) and (opt & 8)))
                        self.assertIn(hfields[0x200000], range(8))

                # Without RETURNED_ATTRS when all requested bits are valid.
                no_ret = Attrs(5, 0, 0x00200009, 0, 0, 0, 0)
                rc, out = self.call(ro, no_ret, options=0x25, size=1024)
                self.assertEqual(rc, 0)
                length, _, fields, fixed = self.decode_modern(out, no_ret, 0x25)
                self.assertEqual(fixed, 20)
                self.assertEqual(fields[8], 1)
                self.assertEqual(fields[0x200000], 4 if os.geteuid() != 0 else fields[0x200000])
            finally:
                os.chmod(zero, 0o644)
                os.chmod(ro, 0o644)

        # Build device_identity_fixture to exercise -ENOSYS and -EIO from syscall 439.
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large') as tmp:
            work = Path(tmp)
            subprocess.run(['cc', '-O2', '-fPIC', '-Wall', '-Wextra', '-Werror', '-c',
                            str(ROOT/'tests/device_identity_fixture.c'), '-o', str(work/'f.o')],
                           check=True, capture_output=True)
            subprocess.run(['c++', '-std=c++17', '-O2', '-fPIC', '-shared', '-pthread', '-Wall',
                            '-Wextra', '-Werror', str(ROOT/'tests/device_identity_registry.cpp'),
                            str(work/'f.o'), '-o', str(work/'f.so')],
                           check=True, capture_output=True)
            lib = C.CDLL(str(work/'f.so'))
            lib.fixture_call.argtypes = [C.c_int, C.c_char_p, C.c_void_p, C.c_void_p, C.c_size_t, C.c_ulong]
            lib.fixture_call.restype = C.c_long
            lib.fixture_fail.argtypes = [C.c_int, C.c_int]
            target = work/'target'; target.write_bytes(b'data'); os.chmod(target, 0o644)
            try:
                req = Attrs(5, 0, 0xd03f9e0d, 0, 5, 1, 0x240)
                no_ret = Attrs(5, 0, 0x00200009, 0, 0, 0, 0)
                # Valid faccessat2 without RETURNED_ATTRS succeeds.
                buf = C.create_string_buffer(b'\xa5'*1024)
                self.assertEqual(lib.fixture_call(-2, os.fsencode(target), C.byref(no_ret), buf, 1024, 0x25), 0)
                # -ENOSYS (38): omitted with RETURNED_ATTRS, zero-packed under PACK_INVAL, -EINVAL without RETURNED_ATTRS.
                lib.fixture_fail(439, 38)
                buf = C.create_string_buffer(b'\xa5'*1024)
                self.assertEqual(lib.fixture_call(-2, os.fsencode(target), C.byref(req), buf, 1024, 0x25), 0)
                _, ret, fields, _ = self.decode_modern(buf.raw[:1024], req, 0x25)
                self.assertEqual(ret[0] & 0x200000, 0)
                self.assertNotIn(0x200000, fields)

                buf = C.create_string_buffer(b'\xa5'*1024)
                self.assertEqual(lib.fixture_call(-2, os.fsencode(target), C.byref(req), buf, 1024, 0x2d), 0)
                _, ret, fields, _ = self.decode_modern(buf.raw[:1024], req, 0x2d)
                self.assertEqual(ret[0] & 0x200000, 0)
                self.assertEqual(fields[0x200000], 0)

                buf = C.create_string_buffer(b'\xa5'*1024)
                self.assertEqual(lib.fixture_call(-2, os.fsencode(target), C.byref(no_ret), buf, 1024, 0x25), -22)
                self.assertEqual(buf.raw[:1024], b'\xa5'*1024)

                # Unexpected negative error (-EIO) propagates truthfully without copyout.
                lib.fixture_fail(439, 5)
                buf = C.create_string_buffer(b'\xa5'*1024)
                self.assertEqual(lib.fixture_call(-2, os.fsencode(target), C.byref(req), buf, 1024, 0x25), -5)
                self.assertEqual(buf.raw[:1024], b'\xa5'*1024)
            finally:
                lib.fixture_fail(0, 0)
                lib.fixture_registry_shutdown()

    def test_finderinfo_xattr_round_trip_and_absence(self):
        with tempfile.TemporaryDirectory(dir=self.base) as sub:
            d = Path(sub)
            pkg = d / 'pkg'
            pkg.mkdir()
            req = Attrs(5, 0, RETURNED | 0x4008, 0, 0, 0, 0)

            rc, out = self.call(pkg, req, options=0x25, size=1024)
            self.assertEqual(rc, 0)
            _, ret, fields, _ = self.decode_modern(out, req, 0x25)
            self.assertEqual(ret[0] & 0x4000, 0)
            self.assertNotIn(0x4000, fields)

            fndr = bytearray(32)
            fndr[8:10] = b'\x20\x00'
            fndr_bytes = bytes(fndr)
            try:
                os.setxattr(pkg, 'user.com.apple.FinderInfo', fndr_bytes)
            except OSError as exc:
                if exc.errno in (errno.EOPNOTSUPP, errno.ENOTSUP):
                    self.skipTest('filesystem lacks user xattrs')
                raise

            rc, out = self.call(pkg, req, options=0x25, size=1024)
            self.assertEqual(rc, 0)
            _, ret, fields, _ = self.decode_modern(out, req, 0x25)
            self.assertEqual(ret[0] & 0x4000, 0x4000)
            self.assertEqual(fields[0x4000], fndr_bytes)

            # Wrong-length xattr or symlink omits ATTR_CMN_FNDRINFO with PACK_INVAL zero fill.
            os.setxattr(pkg, 'user.com.apple.FinderInfo', b'short')
            rc, out = self.call(pkg, req, options=0x2d, size=1024)
            self.assertEqual(rc, 0)
            _, ret, fields, _ = self.decode_modern(out, req, 0x2d)
            self.assertEqual(ret[0] & 0x4000, 0)
            self.assertEqual(fields[0x4000], bytes(32))

            os.removexattr(pkg, 'user.com.apple.FinderInfo')
            link = d / 'link'
            link.symlink_to('pkg')
            rc, out = self.call(link, req, options=0x25, size=1024)
            self.assertEqual(rc, 0)
            _, ret, fields, _ = self.decode_modern(out, req, 0x25)
            self.assertEqual(ret[0] & 0x4000, 0)

if __name__=='__main__':
    unittest.main()
