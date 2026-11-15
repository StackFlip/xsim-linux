from pathlib import Path
import tempfile
import unittest
from tools.compare_xsim_builds import difference


class DifferenceTests(unittest.TestCase):
    def test_exact_ranges_include_trailing_data(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a',Path(d)/'b'
            a.write_bytes(b'abcdef');b.write_bytes(b'abXdeYZ')
            self.assertEqual(difference(a,b)['ranges'],[[2,3],[5,7]])
