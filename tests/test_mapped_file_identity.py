import os
from pathlib import Path
import tempfile
import unittest
from tools.mapped_file_identity import mapped_file_identity


class MappingIdentityTests(unittest.TestCase):
    def test_mapping_handle_accepts_btrfs_device_difference(self):
        with tempfile.TemporaryDirectory() as d:
            proc = Path(d)/'proc'
            mapped = proc/'map_files'/'1-2'
            mapped.parent.mkdir(parents=True)
            mapped.write_bytes(b'mapped bytes')
            stat = mapped.stat()
            fields = ['1-2', 'r-xp', '0', '00:43', str(stat.st_ino), '/missing-library']
            result = mapped_file_identity(proc, fields)
            self.assertEqual(result['identity_source'], str(mapped))
            self.assertEqual(result['opened_device'], stat.st_dev)
            self.assertEqual(result['mapped_device'], os.makedev(0, 0x43))
            self.assertIn('sha256', result)
            fields[4] = str(stat.st_ino + 1)
            self.assertIn('identity_error', mapped_file_identity(proc, fields))

    def test_alias_hash_comes_from_process_view(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            host = root/'library'; host.write_bytes(b'old host bytes')
            proc = root/'proc'; view = proc/'root'/str(host).lstrip('/')
            view.parent.mkdir(parents=True); view.write_bytes(b'new mapped bytes')
            st = view.stat()
            fields = ['1-2','r-xp','0',f'{os.major(st.st_dev):x}:{os.minor(st.st_dev):x}',str(st.st_ino),str(host)]
            result = mapped_file_identity(proc, fields)
            self.assertTrue(result['alias'])
            self.assertEqual(result['mapped_inode'], st.st_ino)
            import hashlib
            self.assertEqual(result['sha256'], hashlib.sha256(b'new mapped bytes').hexdigest())
            view.unlink()
            result = mapped_file_identity(proc, fields)
            self.assertNotIn('sha256', result)
            self.assertIn('identity_error', result)
