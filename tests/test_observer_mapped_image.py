"""Reject namespace aliases that do not identify the actual mapped image."""
import hashlib
import inspect
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.observer_mapped_image import checked_image_site


class MappedImageTests(unittest.TestCase):
    def resolve_mount(self):
        # Exercise the resolver through the actual public adapter. Force only
        # the fstat/maps discrepancy and descriptor ID in this synthetic case.
        with tempfile.TemporaryDirectory() as directory:
            backing = Path(directory) / 'image'
            data = bytes(range(64))
            backing.write_bytes(data)
            stat = backing.stat()
            maps = '1000-1040 r-xp 00000000 00:2a %d /synthetic/image' % stat.st_ino
            with patch('os.fstat', return_value=SimpleNamespace(st_dev=os.makedev(4095, 4095), st_ino=stat.st_ino)):
                result = checked_image_site(123, maps, '/synthetic/image', 0x1010,
                    hashlib.sha256(data).hexdigest(), lambda address, size: data[16:16+size], [backing])
            return tuple(int(part, 16) for part in result['device'].split(':'))

    def test_embedded_callable_includes_its_descriptor_resolver(self):
        namespace = dict(hashlib=hashlib, os=os, Path=Path)
        exec(inspect.getsource(checked_image_site), namespace)
        def read_text(path, *args, **kwargs):
            if 'fdinfo' in path.parts:
                return 'mnt_id:\t73\n'
            return '73 1 0:42 / /synthetic rw - btrfs synthetic rw\n'
        with patch(__name__ + '.checked_image_site', namespace['checked_image_site']):
            with patch.object(Path, 'read_text', read_text):
                self.assertEqual(self.resolve_mount(), (0, 42))
            with patch.object(Path, 'read_text', lambda path: read_text(path).replace(
                    '0:42', '0:987') if str(path) == '/proc/123/mountinfo' else read_text(path)):
                with self.assertRaisesRegex(ValueError, 'inconsistent across namespaces'):
                    self.resolve_mount()

    def test_descriptor_mount_resolution_requires_all_namespace_matches_to_agree(self):
        def row(device):
            return '73 1 %s / /synthetic rw - btrfs synthetic rw\n' % device
        cases = [
            ('', row('0:42'), (0, 42)),
            (row('0:42'), '', (0, 42)),
            (row('0:42'), row('0:42'), (0, 42)),
            (row('0:42'), row('0:99'), 'inconsistent'),
            (row('0:99'), row('0:42'), 'inconsistent'),
            (row('0:42') + row('0:99'), '', 'inconsistent'),
            ('', row('0:42') + row('0:99'), 'inconsistent'),
            ('', '', 'mount absent from namespace'),
        ]
        for observer, target, expected in cases:
            with self.subTest(observer=observer, target=target):
                reads = []
                def read_text(path, *args, **kwargs):
                    if str(path).startswith('/proc/self/fdinfo/'):
                        return 'mnt_id:\t73\n'
                    reads.append(str(path))
                    return {'/proc/self/mountinfo': observer,
                            '/proc/123/mountinfo': target}[str(path)]
                with patch.object(Path, 'read_text', read_text):
                    if isinstance(expected, tuple):
                        self.assertEqual(self.resolve_mount(), expected)
                    else:
                        with self.assertRaisesRegex(ValueError, expected):
                            self.resolve_mount()
                self.assertEqual(reads, ['/proc/self/mountinfo', '/proc/123/mountinfo'])

    def test_mountinfo_read_errors_and_malformed_matches_cannot_hide_behind_first_match(self):
        for unavailable in ('/proc/self/mountinfo', '/proc/123/mountinfo'):
            with self.subTest(unavailable=unavailable):
                def read_text(path, *args, **kwargs):
                    if str(path).startswith('/proc/self/fdinfo/'):
                        return 'mnt_id:\t73\n'
                    if str(path) == unavailable:
                        raise PermissionError('synthetic mountinfo unreadable')
                    return '73 1 0:42 / /synthetic rw - btrfs synthetic rw\n'
                with patch.object(Path, 'read_text', read_text):
                    with self.assertRaisesRegex(ValueError, 'unreadable'):
                        self.resolve_mount()
        with patch.object(Path, 'read_text', lambda path: 'mnt_id:\t73\n' if 'fdinfo' in path.parts else '\n73 1 broken\n'):
            with self.assertRaises(ValueError):
                self.resolve_mount()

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
                if str(path) in ('/proc/self/mountinfo', '/proc/0/mountinfo'):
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
