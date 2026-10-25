import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import struct
import unittest
from tools import bootstrap_mapdb_carrier_consume as consume


class ConsumeTests(unittest.TestCase):
    def test_qos_offsets_and_signed_fields(self):
        raw = struct.pack('<QhHiQIIq4Q', 123, -8, 0x181, -2, 0x345, 0x8000, 7, -9, 11, 22, 33, 44)
        row = consume.events_qos(raw)[0]
        self.assertEqual((row['udata'], row['fflags'], row['xflags'], row['data'], row['ext']),
                         (0x345, 0x8000, 7, -9, [11, 22, 33, 44]))
        self.assertTrue(consume.selected([row], 123))
        self.assertFalse(consume.selected([row], 124))
        self.assertEqual(bytes.fromhex(row['raw_hex']), raw)

    def test_partial_array_refuses(self):
        with self.assertRaises(ValueError):
            consume.events_qos(b'x' * 71)

    def test_fresh_join_refuses_historical_or_absent_requests(self):
        with self.assertRaisesRegex(ValueError, 'one current'):
            consume.fresh_join([], dict(pid=1, start_ticks=1), dict(pid=2, start_ticks=2))
