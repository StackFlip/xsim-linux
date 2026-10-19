"""Reject namespace aliases that do not identify the actual mapped image."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from tools.observer_mapped_image import checked_image_site


class MappedImageTests(unittest.TestCase):
    def test_missing_root_alias_uses_matching_inode_and_live_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            backing = Path(directory) / 'loader'
            backing.write_bytes(bytes(range(64)))
            copied = Path(directory) / 'same-bytes-different-inode'
            copied.write_bytes(backing.read_bytes())
            stat = backing.stat()
            maps = '1000-1040 r-xp 00000000 %02x:%02x %d /darwin/usr/lib/dyld' % (
                os.major(stat.st_dev), os.minor(stat.st_dev), stat.st_ino)
            image_hash = hashlib.sha256(backing.read_bytes()).hexdigest()
            read = lambda address, size: backing.read_bytes()[address-0x1000:address-0x1000+size]
            result = checked_image_site(0, maps, '/usr/lib/dyld', 0x1010,
                                        image_hash, read, [copied, backing])
            self.assertEqual(result['path'], str(backing))
            self.assertEqual(result['file_offset'], 16)
            self.assertEqual(result['inode'], stat.st_ino)
            self.assertEqual(len(result['rejected_aliases']), 3)
            self.assertIn('device/inode mismatch', result['rejected_aliases'][-1]['error'])
            with self.assertRaisesRegex(ValueError, 'device/inode mismatch'):
                checked_image_site(0, maps, '/usr/lib/dyld', 0x1010, image_hash, read, [copied])
            with self.assertRaisesRegex(ValueError, 'live instruction bytes differ'):
                checked_image_site(0, maps, '/usr/lib/dyld', 0x1010, image_hash,
                                   lambda address, size: bytes(size), [backing])
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                checked_image_site(0, maps, '/usr/lib/dyld', 0x1010, '0'*64, read, [backing])
