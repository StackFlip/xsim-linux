import unittest
from tools.resolve_fault_snapshot import mapped_pc

class ResolveFaultTests(unittest.TestCase):
    def test_offsets_and_exclusive_end(self):
        maps='1000-2000 r-xp 00004000 00:00 1 /original file\n'
        row=mapped_pc(0x1234,maps)
        self.assertEqual(row['module'],'/original file')
        self.assertEqual(row['file_offset'],'0x4234')
        self.assertEqual(mapped_pc(0x2000,maps)['module'],'[unmapped]')
