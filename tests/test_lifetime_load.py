import unittest
from tools.lifetime_load import summarize


class LoadTests(unittest.TestCase):
    def test_weights_and_counter_units(self):
        rows = [dict(monotonic=t, loadavg=[n]*3, sda_busy_ms=t*500,
                     pressure={'cpu': {'some': {'total': t*250000}}})
                for t, n in ((0, 1), (10, 3), (12, 8))]
        result = summarize(rows)
        self.assertAlmostEqual(result['loadavg'][0], 16/12)
        self.assertEqual(result['sda_busy_percent'], 50)
        self.assertEqual(result['pressure_percent']['cpu']['some'], 25)
        self.assertEqual(summarize(rows[:1])['seconds'], 0)
