import tempfile, struct, unittest
from pathlib import Path
from tools.run_call_timing_lifetime import complete
class TimingLifetimeTests(unittest.TestCase):
    def test_complete_requires_full_header_and_records(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'record'
            self.assertFalse(complete(p))
            p.write_bytes(struct.pack('<9Q',0x31544d49534d4958,1,13,1,2,1,0,0,3))
            self.assertFalse(complete(p))
            p.write_bytes(p.read_bytes()+bytes(104))
            self.assertTrue(complete(p))
            p.write_bytes(p.read_bytes()+b'x')
            self.assertFalse(complete(p))
