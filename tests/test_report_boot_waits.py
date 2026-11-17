"""Report is offline; validate its module without invoking any lifetime."""
import unittest
from pathlib import Path


class ReportTests(unittest.TestCase):
    def test_report_is_offline(self):
        source = (Path(__file__).parents[1]/'tools/report_boot_waits.py').read_text()
        compile(source, 'report_boot_waits.py', 'exec')
        self.assertNotIn('subprocess', source)
