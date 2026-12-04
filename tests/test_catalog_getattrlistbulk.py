"""Compile the actual native probe and compare its production bulk records."""
import ctypes as C
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from tests.test_getattrlist_common import Attrs
from tools import catalog_getattrlistbulk as catalog

ROOT = Path(__file__).resolve().parents[1]


class CatalogBulkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'.cache/large')
        cls.work=Path(cls.temp.name);cls.program=cls.work/'probe'
        subprocess.run(['cc','-O2','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/catalog_bulk_fixture.c'),'-o',str(cls.work/'probe.o')],check=True,capture_output=True)
        subprocess.run(['c++','-std=c++17','-O2','-pthread',str(ROOT/'tests/device_identity_registry.cpp'),str(cls.work/'probe.o'),'-o',str(cls.program)],check=True,capture_output=True)
        subprocess.run(['cc','-O2','-fPIC','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/device_identity_fixture.c'),'-o',str(cls.work/'identity_fixture.o')],check=True,capture_output=True)
        subprocess.run(['c++','-std=c++17','-O2','-fPIC','-shared','-pthread','-Wall','-Wextra','-Werror',str(ROOT/'tests/device_identity_registry.cpp'),str(cls.work/'identity_fixture.o'),'-o',str(cls.work/'bulk_fixture.so')],check=True,capture_output=True)
        cls.lib = C.CDLL(str(cls.work/'bulk_fixture.so'))
        cls.lib.getattrlistbulk.argtypes = [C.c_int, C.c_void_p, C.c_void_p, C.c_size_t, C.c_uint64]
        cls.lib.getattrlistbulk.restype = C.c_int
        cls.lib.xsim_sys_getattrlistbulk.argtypes = [C.c_int, C.c_void_p, C.c_void_p, C.c_size_t, C.c_uint64]
        cls.lib.xsim_sys_getattrlistbulk.restype = C.c_long
        cls.lib.fixture_pair.argtypes = [C.c_int, C.c_void_p]
        cls.lib.fixture_pair.restype = C.c_int
        cls.lib.fixture_fail.argtypes = [C.c_int, C.c_int]
        cls.lib.fixture_override.argtypes = [C.c_int, C.c_uint]
        cls.libc = C.CDLL(None, use_errno=True)

    @classmethod
    def tearDownClass(cls):
        cls.lib.fixture_registry_shutdown()
        cls.temp.cleanup()

    def bulk(self, fd, attrs, options=0x20, size=16384):
        buf = C.create_string_buffer(b'\xa5'*size, size)
        rc = self.lib.getattrlistbulk(fd, C.byref(attrs), buf, size, options)
        return rc, self.lib.fixture_error_value(), buf.raw

    def decode_bulk(self, data, count, req, options):
        widths = [
            (0x20000000,4),(1,8),(2,4),(4,8),(8,4),(0x200,16),(0x400,16),(0x800,16),(0x1000,16),
            (0x4000,32),(0x8000,4),(0x10000,4),(0x20000,4),(0x40000,4),(0x80000,4),
            (0x100000,4),(0x200000,4),(0x400000,8),(0x800000,16),(0x1000000,16),
            (0x02000000,8),(0x04000000,8),(0x10000000,16),(0x40000000,4),
        ]
        rows = []
        pos = 0
        pack_inval = bool(options & 8)
        for _ in range(count):
            rec_len, common, vol, dirs, files, ext = struct.unpack_from('<6I', data, pos)
            self.assertGreater(rec_len, 32)
            self.assertLessEqual(pos + rec_len, len(data))
            self.assertEqual(vol, 0)
            if common == 0xa0000001 and dirs == 0 and files == 0 and ext == 0:
                err, delta, n = struct.unpack_from('<IiI', data, pos + 24)
                self.assertEqual(delta, 8)
                self.assertGreater(n, 1)
                name_at = pos + 28 + delta
                self.assertEqual(name_at - pos, 36)
                self.assertEqual(data[name_at+n-1], 0)
                rows.append(dict(error_row=True, error=err, common=common,
                                 name=os.fsdecode(data[name_at:name_at+n-1]), length=rec_len))
                pos += rec_len
                continue
            self.assertTrue(common & 0x80000001)
            self.assertEqual(common & ~req.common, 0)
            self.assertEqual(dirs & ~req.directory, 0)
            self.assertEqual(files & ~req.file, 0)
            self.assertEqual(ext & ~req.fork, 0)
            self.assertEqual(common & 0x50180000, 0)
            if pack_inval and (req.common & 0x20000000):
                self.assertTrue(common & 0x20000000)
            else:
                self.assertEqual(common & 0x20000000, 0)
            pack_c = req.common if pack_inval else common
            cursor = pos + 24
            fields = {}
            for bit, w in widths:
                if not (pack_c & bit):
                    continue
                raw = data[cursor:cursor+w]
                if bit in (1, 0x400000):
                    delta, n = struct.unpack('<iI', raw)
                    fields[bit] = (cursor + delta - pos, n)
                    if n:
                        self.assertEqual(data[cursor+delta+n-1], 0)
                elif bit in (0x200, 0x400, 0x800, 0x1000, 0x10000000):
                    fields[bit] = struct.unpack('<qq', raw)
                elif w == 8:
                    fields[bit] = struct.unpack('<Q', raw)[0]
                elif w == 4:
                    fields[bit] = struct.unpack('<I', raw)[0]
                else:
                    fields[bit] = raw
                cursor += w
            objtype = fields[8] if 8 in fields else None
            if objtype == 2:
                self.assertEqual(files, 0)
                pack_d = req.directory if pack_inval else dirs
                for bit in (1, 2, 4):
                    if pack_d & bit:
                        fields[('d', bit)] = struct.unpack_from('<I', data, cursor)[0]
                        cursor += 4
            elif objtype is not None:
                self.assertEqual(dirs, 0)
                pack_f = req.file if pack_inval else files
                for bit, w in ((1,4),(0x200,8),(0x400,8),(0x1000,8),(0x2000,8)):
                    if pack_f & bit:
                        fields[('f', bit)] = struct.unpack_from('<I' if w == 4 else '<Q', data, cursor)[0]
                        cursor += w
            pack_e = req.fork if pack_inval else ext
            for bit, w in ((0x10,8),(0x40,4),(0x100,8),(0x200,8)):
                if pack_e & bit:
                    fields[('e', bit)] = struct.unpack_from('<I' if w == 4 else '<Q', data, cursor)[0]
                    cursor += w
            fixed = 24 + sum(w for bit, w in widths if req.common & bit)
            if objtype == 2:
                fixed += sum(4 for bit in (1, 2, 4) if req.directory & bit)
            elif objtype is not None:
                fixed += sum(w for bit, w in ((1,4),(0x200,8),(0x400,8),(0x1000,8),(0x2000,8)) if req.file & bit)
            fixed += sum(w for bit, w in ((0x10,8),(0x40,4),(0x100,8),(0x200,8)) if req.fork & bit)
            self.assertEqual(data[cursor:pos+fixed], bytes((pos + fixed) - cursor))
            name_at, name_n = fields[1]
            self.assertEqual(name_at, fixed)
            name = os.fsdecode(data[pos+name_at:pos+name_at+name_n-1])
            unpadded = (fixed + name_n + 3) & ~3
            self.assertEqual(data[pos+name_at+name_n:pos+unpadded], bytes(unpadded - (name_at + name_n)))
            self.assertIn(rec_len, (unpadded, (unpadded + 7) & ~7))
            self.assertEqual(data[pos+unpadded:pos+rec_len], bytes(rec_len - unpadded))
            rows.append(dict(error_row=False, name=name, returned=(common, vol, dirs, files, ext),
                             fields=fields, fixed=fixed, unpadded=unpadded, length=rec_len))
            pos += rec_len
        self.assertEqual(data[pos:], b'\xa5'*(len(data) - pos))
        return rows

    def statx(self, path):
        raw = C.create_string_buffer(256)
        rc = self.libc.syscall(C.c_long(332), C.c_int(-100), C.c_char_p(os.fsencode(path)),
                               C.c_int(0x100), C.c_uint(0x1fff), C.byref(raw))
        self.assertEqual(rc, 0)
        return raw.raw

    def test_csi_enumerator_tuples_and_field_decoding(self):
        with tempfile.TemporaryDirectory(dir=self.work) as temp:
            d = Path(temp)
            (d/'rw').write_bytes(b'writable'); os.chmod(d/'rw', 0o644)
            (d/'rwx').write_bytes(b'exec'); os.chmod(d/'rwx', 0o755)
            (d/'ro').write_bytes(b'readonly'); os.chmod(d/'ro', 0o444)
            (d/'zero').write_bytes(b'secret'); os.chmod(d/'zero', 0o000)
            os.link(d/'rw', d/'hard')
            (d/'subdir').mkdir(); os.chmod(d/'subdir', 0o755)
            (d/'subdir'/'inner').write_bytes(b'inside')
            (d/'sym').symlink_to('rw')
            (d/'dangling').symlink_to('absent')
            fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
            try:
                pair = (C.c_uint*2)()
                self.assertEqual(self.lib.fixture_pair(fd, pair), 0)
                pair_t = tuple(pair)
                for common in (0xf01f9e0d, 0xf03f9e0d):
                    for opts in (0x20, 0x28):
                        with self.subTest(common=hex(common), options=hex(opts)):
                            os.lseek(fd, 0, 0)
                            req = Attrs(5, 0, common, 0, 5, 1, 0x240)
                            rc, err, raw = self.bulk(fd, req, options=opts)
                            self.assertEqual(rc, 8, f'rc={rc} errno={err}')
                            rows = self.decode_bulk(raw, rc, req, opts)
                            self.assertEqual(self.bulk(fd, req, options=opts)[0], 0)
                            by_name = {r['name']: r for r in rows}
                            self.assertEqual(set(by_name), {'rw','rwx','ro','zero','hard','subdir','sym','dangling'})
                            for name, row in by_name.items():
                                self.assertFalse(row['error_row'])
                                f = row['fields']
                                sx = self.statx(d/name)
                                mask = struct.unpack_from('<I', sx)[0]
                                st = os.lstat(d/name)
                                kind = {0o100000:1, 0o040000:2, 0o120000:5}[st.st_mode & 0o170000]
                                self.assertEqual(f[8], kind)
                                self.assertEqual((f[4] & 0xffffffff, f[4] >> 32), pair_t)
                                self.assertEqual(f[('e', 0x40)], pair_t[0])
                                if mask & 0x800:
                                    self.assertTrue(row['returned'][0] & 0x200)
                                    self.assertEqual(f[0x200], struct.unpack_from('<qI', sx, 80))
                                for bit, off in ((0x400,112), (0x800,96), (0x1000,64)):
                                    self.assertTrue(row['returned'][0] & bit)
                                    self.assertEqual(f[bit], struct.unpack_from('<qI', sx, off))
                                self.assertEqual(f[0x8000], st.st_uid)
                                self.assertEqual(f[0x10000], st.st_gid)
                                self.assertEqual(f[0x20000], st.st_mode)
                                if kind in (1, 2) and not (name == 'zero' and os.geteuid() != 0):
                                    self.assertTrue(row['returned'][0] & 0x40000)
                                else:
                                    self.assertEqual(row['returned'][0] & 0x40000, 0)
                                    if opts & 8:
                                        self.assertEqual(f[0x40000], 0)
                                if kind == 2:
                                    self.assertEqual(row['returned'][2], 4)
                                    self.assertEqual(f[('d', 4)], 0)
                                    if opts & 8:
                                        self.assertEqual(f[('d', 1)], 0)
                                else:
                                    self.assertEqual(row['returned'][3], 1)
                                    self.assertEqual(f[('f', 1)], st.st_nlink)
                                if common & 0x200000:
                                    self.assertTrue(row['returned'][0] & 0x200000)
                                    if os.geteuid() != 0:
                                        expected_u = {'rw':6, 'hard':6, 'rwx':7, 'ro':4, 'zero':0,
                                                      'subdir':7, 'sym':7, 'dangling':7}[name]
                                        self.assertEqual(f[0x200000], expected_u)
                                else:
                                    self.assertEqual(row['returned'][0] & 0x200000, 0)
                                if opts & 8:
                                    self.assertEqual(f[0x20000000], 0)
                                    self.assertEqual(f[0x80000], 0)
                                    self.assertEqual(f[0x100000], 0)
                                    self.assertEqual(f[0x10000000], (0, 0))
                                    self.assertEqual(f[0x40000000], 0)
                                    self.assertEqual(f[('e', 0x200)], 0)
            finally:
                os.chmod(d/'zero', 0o644)
                os.chmod(d/'ro', 0o644)
                os.close(fd)

    def test_bulk_extended_fields_errors_enosys_and_negative_controls(self):
        with tempfile.TemporaryDirectory(dir=self.work) as temp:
            d = Path(temp)
            (d/'file').write_bytes(b'bulk payload')
            (d/'sub').mkdir(); (d/'sub'/'child').write_bytes(b'x')
            (d/'sym').symlink_to('file')
            fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
            try:
                pair = (C.c_uint*2)()
                self.assertEqual(self.lib.fixture_pair(fd, pair), 0)
                # Request DEVID, FILEID, EXTENDED_SECURITY, dir=7, file=0x601, fork=0x250.
                req = Attrs(5, 0, 0xe27f9e0f, 0, 7, 0x601, 0x250)
                for opts in (0x20, 0x28):
                    os.lseek(fd, 0, 0)
                    rc, err, raw = self.bulk(fd, req, options=opts)
                    self.assertEqual(rc, 3, f'rc={rc} errno={err}')
                    rows = {r['name']: r for r in self.decode_bulk(raw, rc, req, opts)}
                    for name, row in rows.items():
                        st = os.lstat(d/name)
                        f = row['fields']
                        self.assertEqual(f[2], pair[0])
                        self.assertEqual(f[0x02000000], st.st_ino)
                        self.assertEqual(f[('e', 0x10)], st.st_ino)
                        if opts & 8:
                            self.assertEqual(f[0x400000], (row['unpadded'], 0))
                        if name == 'sub':
                            self.assertEqual(row['returned'][2], 6)
                            self.assertEqual(f[('d', 2)], 1)
                        elif name == 'file':
                            self.assertEqual(row['returned'][3], 0x601)
                            self.assertEqual(f[('f', 0x200)], st.st_size)
                            self.assertEqual(f[('f', 0x400)], st.st_blocks * 512)
                        elif name == 'sym':
                            self.assertEqual(row['returned'][3], 1)

                # DEVID == UINT32_MAX (NODEV) produces named error=84 row.
                self.lib.fixture_override(1, 0xffffffff)
                try:
                    os.lseek(fd, 0, 0)
                    rc, _, raw = self.bulk(fd, Attrs(5, 0, 0xa000000b, 0, 4, 0, 0), options=0x20)
                    self.assertEqual(rc, 3)
                    rows = self.decode_bulk(raw, rc, Attrs(5, 0, 0xa000000b, 0, 4, 0, 0), 0x20)
                    self.assertTrue(all(r['error_row'] and r['error'] == 84 for r in rows))
                finally:
                    self.lib.fixture_override(0, 0)

                # USERACCESS -ENOSYS (38) omits 0x200000 in 0x20 and zero-packs in 0x28.
                self.lib.fixture_fail(439, 38)
                try:
                    csi_req = Attrs(5, 0, 0xf03f9e0d, 0, 5, 1, 0x240)
                    for opts in (0x20, 0x28):
                        os.lseek(fd, 0, 0)
                        rc, _, raw = self.bulk(fd, csi_req, options=opts)
                        self.assertEqual(rc, 3)
                        for row in self.decode_bulk(raw, rc, csi_req, opts):
                            self.assertFalse(row['error_row'])
                            self.assertEqual(row['returned'][0] & 0x200000, 0)
                            if opts & 8:
                                self.assertEqual(row['fields'][0x200000], 0)
                finally:
                    self.lib.fixture_fail(0, 0)

                # Unexpected faccessat2 error (-EIO) becomes named error=5 row.
                self.lib.fixture_fail(439, 5)
                try:
                    os.lseek(fd, 0, 0)
                    csi_req = Attrs(5, 0, 0xf03f9e0d, 0, 5, 1, 0x240)
                    rc, _, raw = self.bulk(fd, csi_req, options=0x28)
                    self.assertEqual(rc, 3)
                    for row in self.decode_bulk(raw, rc, csi_req, 0x28):
                        self.assertTrue(row['error_row'] and row['error'] == 5)
                finally:
                    self.lib.fixture_fail(0, 0)

                # Small capacity returns -ERANGE (34) without advancing, and multi-batch iterates all entries.
                os.lseek(fd, 0, 0)
                csi_req = Attrs(5, 0, 0xf03f9e0d, 0, 5, 1, 0x240)
                rc, err, raw = self.bulk(fd, csi_req, options=0x20, size=64)
                self.assertEqual((rc, err), (-1, 34))
                self.assertEqual(raw, b'\xa5'*64)
                seen = []
                for _ in range(5):
                    rc, err, raw = self.bulk(fd, csi_req, options=0x28, size=220)
                    if rc == 0:
                        break
                    self.assertEqual(rc, 1, f'rc={rc} err={err}')
                    seen.extend(r['name'] for r in self.decode_bulk(raw, rc, csi_req, 0x28))
                self.assertEqual(sorted(seen), ['file', 'sub', 'sym'])
                self.assertEqual(self.bulk(fd, csi_req, options=0x28, size=220)[0], 0)

                # Negative controls: unsupported attributes/options -> -45, bad shape -> -22.
                for bad_attrs, bad_opt, expected in [
                    (Attrs(5, 0, 0xf01f9e1d, 0, 5, 1, 0x240), 0x20, 45),
                    (Attrs(5, 0, 0xf01f9e0d, 0, 5, 1, 0x80000000), 0x20, 45),
                    (Attrs(5, 0, 0xf01f9e0d, 0, 5, 1, 0x240), 0x40, 45),
                    (Attrs(5, 0, 0xf81f9e0d, 0, 5, 1, 0x240), 0x20, 45),
                    (Attrs(5, 0, 0xf01f9e0d, 0, 8, 1, 0x240), 0x20, 45),
                    (Attrs(5, 0, 0xf01f9e0d, 0, 5, 2, 0x240), 0x20, 45),
                    (Attrs(5, 0, 0xf01f9e0d, 0, 5, 1, 1), 0x20, 22),
                    (Attrs(5, 0, 0xf01f9e0c, 0, 5, 1, 0x240), 0x20, 22),
                    (Attrs(5, 0, 0x701f9e0d, 0, 5, 1, 0x240), 0x20, 22),
                    (Attrs(5, 0, 0xf01f9e0d, 1, 5, 1, 0x240), 0x20, 22),
                    (Attrs(4, 0, 0xf01f9e0d, 0, 5, 1, 0x240), 0x20, 22),
                    (Attrs(5, 1, 0xf01f9e0d, 0, 5, 1, 0x240), 0x20, 22),
                ]:
                    os.lseek(fd, 0, 0)
                    buf = C.create_string_buffer(b'\xa5'*512, 512)
                    self.assertEqual(self.lib.xsim_sys_getattrlistbulk(fd, C.byref(bad_attrs), buf, 512, bad_opt), -expected)
                    self.assertEqual(buf.raw[:512], b'\xa5'*512)
                    rc, err, raw = self.bulk(fd, bad_attrs, options=bad_opt, size=512)
                    self.assertEqual((rc, err), (-1, expected))
                    self.assertEqual(raw, b'\xa5'*512)
            finally:
                os.close(fd)

    def test_native_probe_matches_real_listing_metadata_and_child_counts(self):
        with tempfile.TemporaryDirectory(dir=self.work) as temp:
            root=Path(temp)
            for relative in catalog.DIRECTORIES:
                d=root/relative;d.mkdir(parents=True)
                (d/'real.app').mkdir();(d/'real.app'/'Info.plist').write_bytes(b'actual data')
                (d/'ordinary').write_bytes(b'ordinary');(d/'link').symlink_to('ordinary')
                (d/'quote"line\n').write_bytes(b'quoted name')
            result=subprocess.run([str(self.program),*[str(root/p) for p in catalog.DIRECTORIES]],capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr+result.stdout)
            value=catalog.compare(result.stdout,root)
            self.assertTrue(value['component_pass'])
            self.assertEqual([d['records'] for d in value['directories']],[4,4])
            lines=result.stdout.splitlines();first=json.loads(lines[0]);first['stat_fileid']+=1
            with self.assertRaisesRegex(ValueError,'inode'):catalog.compare('\n'.join([json.dumps(first),*lines[1:]]),root)
            with self.assertRaisesRegex(ValueError,'incomplete'):catalog.compare('\n'.join(lines[:-1]),root)
            with self.assertRaisesRegex(ValueError,'mismatch'):catalog.compare('\n'.join([lines[0],*lines]),root)

    def test_probe_real_open_error_does_not_claim_eof(self):
        result=subprocess.run([str(self.program),str(self.work/'absent')],capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,1)
        value=json.loads(result.stdout);self.assertEqual(value['kind'],'open-error');self.assertEqual(value['errno'],2)

    def test_production_probe_cross_compiles(self):
        subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-std=c11','-O2','-ffreestanding','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(ROOT/'native/catalog_bulk_probe.c'),'-o',str(self.work/'sim.o')],check=True,capture_output=True)

    def test_receipt_command_and_exit_streams(self):
        result=catalog.record(self.work,'negative-control',['python3','-c','import sys;print("retained");sys.exit(7)'])
        self.assertEqual(result.returncode,7)
        receipt=json.loads((self.work/'negative-control.json').read_text())
        self.assertEqual(receipt['exit_code'],7);self.assertGreaterEqual(receipt['elapsed_seconds'],0)
        self.assertEqual(receipt['stdout_sha256'],catalog.sha(self.work/'negative-control.stdout'))

if __name__=='__main__':unittest.main()
