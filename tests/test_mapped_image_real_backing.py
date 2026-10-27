"""Qualify the existing image guard against actual mmap backing and tampering."""
import ctypes
import hashlib
import mmap
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.observer_mapped_image import checked_image_site

ROOT = Path(__file__).resolve().parents[1]


class RealMappedImageTests(unittest.TestCase):
    def test_actual_backing_wrong_hash_inode_and_live_bytes(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='mapped-guard-') as temporary:
            backing = Path(temporary).resolve() / 'synthetic-image'
            backing.write_bytes(bytes(range(256)) * 16)
            with backing.open('r+b') as stream:
                image = mmap.mmap(stream.fileno(), 4096, flags=mmap.MAP_PRIVATE,
                                  prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)
                try:
                    address = ctypes.addressof(ctypes.c_char.from_buffer(image))
                    maps = Path('/proc/self/maps').read_text()
                    digest = hashlib.sha256(backing.read_bytes()).hexdigest()
                    read = lambda where, count: ctypes.string_at(where, count)
                    result = checked_image_site(os.getpid(), maps, str(backing), address,
                                                digest, read, [backing])
                    self.assertEqual(result['inode'], backing.stat().st_ino)
                    self.assertEqual(result['instruction_bytes'], bytes(range(16)).hex())
                    # Keep real maps, fstat, inode, file and live bytes. Only
                    # mountinfo is injected to make the ID collision deterministic.
                    fields = next(line.split(maxsplit=5) for line in maps.splitlines()
                                  if line.endswith(str(backing)))
                    if result['stat_device'] != result['device']:
                        info = Path('/proc/self/fdinfo/%d' % stream.fileno()).read_text()
                        mount_id = next(line.split()[1] for line in info.splitlines()
                                        if line.startswith('mnt_id:'))
                        actual_read = Path.read_text
                        def conflicting(path, *args, **kwargs):
                            if str(path) == '/proc/self/mountinfo':
                                device = ':'.join(str(int(p, 16)) for p in fields[3].split(':'))
                                return (mount_id + ' 1 ' + device + ' / /synthetic rw - btrfs synthetic rw\n' +
                                        mount_id + ' 1 0:987 / /collision rw - tmpfs tmpfs rw\n')
                            return actual_read(path, *args, **kwargs)
                        with patch.object(Path, 'read_text', conflicting):
                            with self.assertRaisesRegex(ValueError, 'inconsistent across namespaces'):
                                checked_image_site(os.getpid(), maps, str(backing), address,
                                                   digest, read, [backing])
                    with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                        checked_image_site(os.getpid(), maps, str(backing), address,
                                           '0' * 64, read, [backing])
                    row = next(line for line in maps.splitlines() if line.endswith(str(backing)))
                    fields = row.split(maxsplit=5)
                    fields[4] = str(int(fields[4]) + 1)
                    tampered = maps.replace(row, ' '.join(fields))
                    with self.assertRaisesRegex(ValueError, 'device/inode mismatch'):
                        checked_image_site(os.getpid(), tampered, str(backing), address,
                                           digest, read, [backing])
                    with self.assertRaisesRegex(ValueError, 'live instruction bytes differ'):
                        checked_image_site(os.getpid(), maps, str(backing), address,
                                           digest, lambda where, count: bytes(count), [backing])
                finally:
                    image.close()
