"""Qualify the existing image guard against actual mmap backing and tampering."""
import ctypes
import hashlib
import mmap
import os
from pathlib import Path
import tempfile
import unittest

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
