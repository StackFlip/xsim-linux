import tempfile
import unittest
from pathlib import Path
from tools.build_csops_binding_probe import build
class BindingProbeTests(unittest.TestCase):
    def test_both_platforms_link(self):
        with tempfile.TemporaryDirectory() as directory:
            build(directory)
            for name in ('host','sim'):
                self.assertEqual(Path(directory,name).read_bytes()[:4],b'\xcf\xfa\xed\xfe')
