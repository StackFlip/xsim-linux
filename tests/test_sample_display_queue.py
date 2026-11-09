import ctypes
import mmap
import os
import struct
import unittest
from tools.sample_display_queue import birth, sample

class QueueSampleTests(unittest.TestCase):
    def test_shared_header_and_lifetime_and_bounds(self):
        fd=os.memfd_create('xsim-named-create')
        os.ftruncate(fd,4096)
        mem=mmap.mmap(fd,4096)
        try:
            mem[:12]=struct.pack('<III',4096,0,768)
            cell=ctypes.c_char.from_buffer(mem)
            address=ctypes.addressof(cell)
            r=sample(os.getpid(),birth(os.getpid()),address)
            self.assertEqual((r['capacity'],r['head'],r['tail']),(4096,0,768))
            with self.assertRaisesRegex(ValueError,'lifetime'):sample(os.getpid(),'-1',address)
            with self.assertRaisesRegex(ValueError,'bounded'):sample(os.getpid(),birth(os.getpid()),address+4090)
            del cell
        finally:mem.close();os.close(fd)
