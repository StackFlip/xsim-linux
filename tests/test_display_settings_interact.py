import unittest
from tools.display_settings_interact import row_point


class RowPointTests(unittest.TestCase):
    def test_native_pixels_map_through_letterboxed_qt_content(self):
        tsv = 'text\tleft\ttop\twidth\theight\nGeneral\t100\t500\t200\t40\n'
        row = row_point(tsv, 'General', (1000, 2000))
        self.assertEqual(row['source_point'], [200, 520])
        self.assertEqual(row['point'], [120, 208])
        self.assertEqual(row['offset'], [40, 0])

    def test_missing_and_duplicate_rows_refuse_input(self):
        tsv = 'text\tleft\ttop\twidth\theight\nGeneral\t1\t2\t3\t4\n'
        with self.assertRaises(ValueError):
            row_point(tsv, 'About', (1000, 2000))
        with self.assertRaises(ValueError):
            row_point(tsv + 'General\t1\t2\t3\t4\n', 'General', (1000, 2000))
