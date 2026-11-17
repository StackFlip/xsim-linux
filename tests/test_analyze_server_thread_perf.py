from pathlib import Path
import tempfile
import unittest
from tools.analyze_server_thread_perf import initializers

class InitializerTests(unittest.TestCase):
    def test_requires_each_named_process(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'SpringBoard.log').write_text('ready_mask=7\n')
            rows=initializers(root)
            self.assertTrue(rows['SpringBoard'])
            self.assertFalse(rows['backboardd'])
            self.assertFalse(rows['runningboardd'])
