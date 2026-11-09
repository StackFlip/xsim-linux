from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from tools.symbolize_perf_stacks import mapped_offset
class MappingTests(unittest.TestCase):
 def test_mapping_offset_and_spaces(self):
  maps='1000-2000 r-xp 00004000 00:00 1 /path with spaces/a\n2000-3000 rw-p 00005000 00:00 1 /path with spaces/a'
  self.assertEqual(mapped_offset(0x1123,maps)['offset'],0x4123)
  self.assertEqual(mapped_offset(0x1123,maps)['path'],'/path with spaces/a')
  self.assertEqual(mapped_offset(0x2000,maps)['offset'],0x5000)
  self.assertIsNone(mapped_offset(0x3000,maps)['offset'])
