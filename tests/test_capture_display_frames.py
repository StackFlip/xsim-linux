import struct
import unittest
from tools.capture_display_frames import HEADER, Schedule, decode


class FrameCaptureTests(unittest.TestCase):
    def test_padding_and_channel_order(self):
        header = HEADER.pack(0x46535358, 1, 48, 0, 37, 1, 2, 8, 0x42475241, 16)
        image, meta = decode(header, bytes([3, 2, 1, 255, 99, 99, 99, 99, 6, 5, 4, 255, 98, 98, 98, 98]))
        self.assertEqual(list(image.getdata()), [(1, 2, 3, 255), (4, 5, 6, 255)])
        self.assertEqual(meta['sequence'], 37)

    def test_reject_truncated_payload(self):
        with self.assertRaises(ValueError):
            decode(HEADER.pack(0x46535358, 1, 48, 0, 37, 1, 1, 4, 0x52474241, 4), b'abc')

    def test_periodic_and_milestone_windows(self):
        schedule = Schedule()
        self.assertTrue(schedule.due(0, False))
        self.assertFalse(schedule.due(59, False))
        self.assertTrue(schedule.due(60, False))
        self.assertTrue(schedule.trigger('migration', 62))
        self.assertFalse(schedule.trigger('migration', 68))
        self.assertTrue(schedule.due(71, True))
        self.assertFalse(schedule.due(73, True))
