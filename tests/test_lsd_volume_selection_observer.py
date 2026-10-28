import os
import tempfile
import unittest
from tools.observe_lsd_volume_selection import fd_identity, path_identity, table_identity


class VolumeSelectionTests(unittest.TestCase):
    def test_fd_association_uses_open_object(self):
        with tempfile.TemporaryFile() as stream:
            result = fd_identity(os.getpid(), stream.fileno())
            self.assertEqual(result['stat']['inode'], os.fstat(stream.fileno()).st_ino)
            self.assertIn('mnt_id:', result['fdinfo'])
            self.assertEqual(result['fstatfs']['result'], 0)
            self.assertEqual(len(bytes.fromhex(result['fstatfs']['bytes'])),120)

    def test_missing_path_is_not_identity(self):
        self.assertIn('unavailable',path_identity(os.getpid(),'/definitely-absent-xsim-identity'))

    def test_table_keeps_exact_bytes_and_does_not_replace_fsid(self):
        import struct
        raw=bytearray(2168);struct.pack_into('<ii',raw,48,123,-456)
        path=b'/b54p/nonexistent';raw[88:88+len(path)]=path
        rows=table_identity(os.getpid(),dict(bytes=raw.hex()))
        self.assertEqual(rows[0]['bytes'],raw.hex())
        self.assertEqual(rows[0]['fsid'],(123,-456))
        self.assertIn('unavailable',rows[0]['reopened'])
