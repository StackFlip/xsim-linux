import tempfile
from pathlib import Path
import unittest
from tools.observe_bootstrap_parent_start import cursor, delta

class PassiveParentTests(unittest.TestCase):
    def test_only_current_append_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'log';p.write_text('historical\n');c=cursor(p)
            with p.open('a') as f:f.write('exec\nexit 2\n')
            self.assertEqual(delta(c)['text'],'exec\nexit 2\n')
    def test_replacement_and_truncation_refuse(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'log';p.write_text('old log');c=cursor(p)
            p.rename(Path(d)/'old');p.write_text('new log')
            with self.assertRaises(ValueError):delta(c)
            c=cursor(p);p.write_text('')
            with self.assertRaises(ValueError):delta(c)
    def test_absent_log_is_entirely_new(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'log';c=cursor(p);p.write_text('new')
            self.assertEqual(delta(c)['text'],'new')
