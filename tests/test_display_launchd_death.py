import unittest
import tempfile
from pathlib import Path
from tools.display_launchd_death import stat_fields, stop_after_tap


class DeathStatTests(unittest.TestCase):
    def test_wait_signal_and_exit(self):
        for status, result in ((11, -11), (6 | 128, -6), (7 << 8, 7)):
            fields = ['0']*50
            fields[0], fields[1], fields[19], fields[49] = 'Z', '42', '123', str(status)
            row = stat_fields('123 (name with ) paren) '+ ' '.join(fields))
            self.assertEqual(row['decoded_exit'], result)
            self.assertEqual(row['ppid'], 42)
            self.assertEqual(row['start_ticks'], '123')

    def test_live_is_not_an_exit(self):
        fields = ['0']*50
        fields[0] = 'S'
        self.assertIsNone(stat_fields('1 (live) '+' '.join(fields))['decoded_exit'])

    def test_tap_stops_without_second_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'tap.json').write_text('{}')
            stop_after_tap(root)
            self.assertTrue((root/'finish').exists())
