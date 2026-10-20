"""Reject namespace aliases that do not identify the actual mapped image."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.observer_mapped_image import checked_image_site


class MappedImageTests(unittest.TestCase):
    def test_missing_descriptor_mount_rejects_alias_then_checks_next(self):
        with tempfile.TemporaryDirectory() as directory:
            backing = Path(directory) / 'loader'
            backing.write_bytes(bytes(range(64)))
            copied = Path(directory) / 'copied'
            copied.write_bytes(backing.read_bytes())
            stat = backing.stat()
            maps = '1000-1040 r-xp 00000000 %02x:%02x %d /darwin/usr/lib/dyld' % (
                os.major(stat.st_dev), os.minor(stat.st_dev), stat.st_ino)
            image_hash = hashlib.sha256(backing.read_bytes()).hexdigest()
            read = lambda address, size: backing.read_bytes()[address-0x1000:address-0x1000+size]
            original_fstat = os.fstat
            original_read_text = Path.read_text
            calls = 0
            def inaccessible_mount_stat(fd):
                nonlocal calls
                calls += 1
                current = original_fstat(fd)
                return (SimpleNamespace(st_dev=os.makedev(4095, 4095), st_ino=current.st_ino)
                        if calls == 1 else current)
            def read_text(path, *args, **kwargs):
                if str(path).startswith('/proc/self/fdinfo/'):
                    return 'mnt_id:\t999999999\n'
                if str(path) == '/proc/self/mountinfo':
                    return ''
                return original_read_text(path, *args, **kwargs)
            with patch('os.fstat', side_effect=inaccessible_mount_stat), patch.object(Path, 'read_text', read_text):
                result = checked_image_site(0, maps, '/usr/lib/dyld', 0x1010,
                                            image_hash, read, [backing, copied, backing])
            self.assertEqual(result['path'], str(backing))
            errors = [entry['error'] for entry in result['rejected_aliases']]
            self.assertIn('backing descriptor mount absent from namespace', errors)
            self.assertIn('backing device/inode mismatch', errors)
            calls = 0
            with patch('os.fstat', side_effect=inaccessible_mount_stat), patch.object(Path, 'read_text', read_text):
                with self.assertRaisesRegex(ValueError, 'mount absent from namespace'):
                    checked_image_site(0, maps, '/usr/lib/dyld', 0x1010,
                                       image_hash, read, [backing, copied])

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
