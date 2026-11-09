import struct
import unittest
from tools.analyze_display_clock_timing import footer, distribution


class TimingFooterTests(unittest.TestCase):
    def test_deadline_footer(self):
        raw = b'\0'*44 + b'\x20\x01\0\0\0\0'
        raw += b'\x1d'+struct.pack('<d', 100.25)+b'\x22'+struct.pack('<d', 100.5)
        raw += b'\x1e'+struct.pack('<d', 0.02)+b'\0'*3
        self.assertEqual(footer(raw), {'0x1d':100.25, '0x22':100.5, '0x1e':0.02})

    def test_no_deadline(self):
        raw = b'\0'*44+b'\x1d'+struct.pack('<d', 99)+b'\x1e'+struct.pack('<d', 4)+b'\0'
        self.assertEqual(footer(raw), {'0x1d':99, '0x1e':4})
        self.assertIsNone(footer(raw[:-2]))
        self.assertIsNone(footer(raw+b'\x07'))

    def test_reject_nan(self):
        raw=b'\0'*44+b'\x1d'+struct.pack('<d', float('nan'))+b'\x1e'+struct.pack('<d', 4)+b'\0'
        self.assertIsNone(footer(raw))

    def test_optional_transaction_flag(self):
        raw=b'\0'*44+b'\x1d'+struct.pack('<d', 20)+b'\x1b\x01'
        raw+=b'\x22'+struct.pack('<d', 21)+b'\x1e'+struct.pack('<d', 2)+b'\0'
        self.assertEqual(footer(raw), {'0x1d':20, '0x22':21, '0x1e':2})

    def test_distribution(self):
        self.assertIsNone(distribution([]))
        self.assertEqual(distribution([3,1,2])['median'],2)
