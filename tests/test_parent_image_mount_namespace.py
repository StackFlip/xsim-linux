"""The mapped descriptor can belong to the Darling target mount namespace."""
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from tools import observe_parent_unload as observer


class ParentImageMountNamespaceTests(unittest.TestCase):
    def exercise(self, target_mount, inode_delta=0):
        with tempfile.TemporaryDirectory() as directory:
            backing = Path(directory) / 'image'
            backing.write_bytes(bytes(range(64)))
            inode = backing.stat().st_ino
            mapping = '1000-1040 r-xp 00000000 00:7b %d /target/image' % (inode + inode_delta)
            original_text, original_open, original_stat = Path.read_text, Path.open, os.fstat
            def read_text(path, *args, **kwargs):
                value = str(path)
                if value == '/proc/123/maps':return mapping
                if value.startswith('/proc/self/fdinfo/'):return 'mnt_id:\t1520\n'
                if value == '/proc/self/mountinfo':return ''
                if value == '/proc/123/mountinfo':return target_mount
                return original_text(path, *args, **kwargs)
            def opened(path, *args, **kwargs):
                if str(path).startswith('/proc/123/'):
                    return original_open(backing, *args, **kwargs)
                return original_open(path, *args, **kwargs)
            def fstat(fd):
                current = original_stat(fd)
                return SimpleNamespace(st_dev=os.makedev(0,126), st_ino=current.st_ino)
            with patch.object(Path, 'read_text', read_text), patch.object(Path, 'open', opened), patch.object(observer, 'identity', return_value={'pid':123}), patch.object(observer, 'image_offset', return_value=16), patch('os.fstat', side_effect=fstat):
                return observer.authenticate(123, '1', dict(address=0x1010,vm_address=16,image='test'),
                    {'test':dict(suffix='/target/image',sha256=hashlib.sha256(backing.read_bytes()).hexdigest())},
                    lambda address,size:backing.read_bytes()[address-0x1000:address-0x1000+size])

    def test_exact_descriptor_mount_in_target_namespace_authenticates(self):
        result = self.exercise('1520 1516 0:123 / /prefix rw - overlay overlay rw\n')
        self.assertTrue(result['map_files_verified'])
        self.assertEqual(result['instruction_bytes'], bytes(range(16,32)).hex())

    def test_absent_descriptor_mount_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'mount absent'):
            self.exercise('1521 1516 0:123 / /prefix rw - overlay overlay rw\n')

    def test_target_mount_does_not_excuse_wrong_inode(self):
        with self.assertRaisesRegex(ValueError, 'device/inode mismatch'):
            self.exercise('1520 1516 0:123 / /prefix rw - overlay overlay rw\n', 1)
