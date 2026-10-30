"""Real frozen-image authentication and bounded receiving prerequisite checks."""
import errno
import json
from pathlib import Path
import struct
import tempfile
import unittest
from tools import run_native_fullpath_receiving as r


class ReceivingTests(unittest.TestCase):
    def test_full_inventory_and_wrong_pin(self):
        self.assertEqual(len(r.verify_provider()['files']),846)
        with self.assertRaisesRegex(ValueError,'wrong receiving'):
            r.verify_provider(pin='0'*64)

    def test_foreign_owner_refused_before_output(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'never'
            with self.assertRaisesRegex(ValueError,'foreign owner'):
                r.preflight(out,'xsim-native')
            self.assertFalse(out.exists())

    def test_new_prefix_collision_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            first=Path(d)/'fp28p';first.mkdir()
            (first/'owned').write_text('keep')
            self.assertEqual(r.choose_prefix(d),Path(d)/'fp28p-1')
            self.assertEqual((first/'owned').read_text(),'keep')

    def test_real_access_failure_and_success(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'image'
            self.assertEqual(r.runtime_access(path)['errno'],errno.ENOENT)
            path.write_bytes(b'original bytes')
            self.assertTrue(r.runtime_access(path)['usable'])

    def test_accepted_compatibility_rejects_unrelated_and_traced(self):
        manifest=r.verify_provider()
        before=dict(providers={n:dict(sha256=manifest['files'][n]) for n in r.HOST_PATHS},active=[],traced=[])
        r.compatible(before,manifest)
        before['providers']['darlingserver']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'unrelated installed'):
            r.compatible(before,manifest)
        before['providers']['darlingserver']['sha256']=manifest['files']['darlingserver']
        before['traced']=[dict(pid=1,tracer=2)]
        with self.assertRaisesRegex(ValueError,'quiet/untraced'):
            r.compatible(before,manifest)

    def record(self):
        data=bytearray(1084);path=b'/private/var/db/lsd\0'
        length=(40+len(path)+3)&~3
        struct.pack_into('<6I',data,0,length,0x88000008,0,0,0,0)
        struct.pack_into('<IIiI',data,24,0,2,8,len(path))
        data[40:40+len(path)]=path
        return data

    def test_packed_reply_and_refusals(self):
        data=self.record();result=r.decode_packed(data)
        self.assertEqual(result['object_type'],2)
        self.assertEqual(result['fullpath'],'/private/var/db/lsd')
        for offset,value in [(0,1088),(4,0x8800000a),(24,1),(32,9),(36,1084)]:
            bad=bytearray(data);struct.pack_into('<I',bad,offset,value)
            with self.assertRaises(ValueError):r.decode_packed(bad)
        with self.assertRaises(ValueError):r.decode_packed(data[:-1])
        for offset in [40,len(b'/private/var/db/lsd')+40,struct.unpack_from('<I',data)[0]-1]:
            bad=bytearray(data);bad[offset]=255
            with self.assertRaises((ValueError,UnicodeDecodeError)):r.decode_packed(bad)


if __name__=='__main__':unittest.main()
