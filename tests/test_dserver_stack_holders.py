import struct
import unittest

from tools import dserver_stack_holders as h


class StackHoldersTest(unittest.TestCase):
    def test_parse_maps_separates_stacks_heap_and_image(self):
        text = "\n".join([
            "5629da100000-5629da200000 r-xp 00000000 00:00 1 /usr/bin/darlingserver",
            "5629da300000-5629da310000 rw-p 00200000 00:00 1 /usr/bin/darlingserver",
            "5629e6000000-5629e7000000 rw-p 00000000 00:00 0 [heap]",
            "770000000000-770000002000 ---p 00000000 00:00 0",
            "770000002000-770000012000 rw-p 00000000 00:00 0",
            "770000012000-770000014000 ---p 00000000 00:00 0",
            "770100000000-770104000000 rw-p 00000000 00:00 0",
            "770200000000-770200010000 rw-p 00000000 00:00 9 /lib/libc.so.6",
        ])
        m = h.parse_maps(text)
        self.assertEqual(m["stacks"], [0x770000002000])
        self.assertEqual(len(m["image"]), 2)
        self.assertIn((0x5629e6000000, 0x5629e7000000), m["anon"])
        self.assertIn((0x770100000000, 0x770104000000), m["anon"])
        self.assertNotIn((0x770200000000, 0x770200010000), m["anon"])

    def test_find_aligned_ignores_unaligned_matches(self):
        value = 0x770000002000
        pat = struct.pack("<Q", value)
        data = b"\0" * 16 + pat + b"\0" * 3 + pat + b"\0" * 5
        hits = h.find_aligned(data, 0x1000, {pat: value})
        self.assertEqual(hits, [(0x1010, value)])

    def test_find_object_base_uses_self_pointer_pair(self):
        window_addr = 0x5000
        obj = 0x5100
        words = [0] * 128
        words[(obj - window_addr) // 8 + 1] = obj        # weak_this pointer
        words[(obj - window_addr) // 8 + 2] = obj - 16   # weak_this control block
        window = struct.pack("<128Q", *words)
        self.assertEqual(h.find_object_base(window, window_addr, obj + 0x200), obj)
        self.assertIsNone(h.find_object_base(b"\0" * 1024, window_addr, obj + 0x200))

    def test_growth_reason_thresholds(self):
        kw = dict(max_data_kb=100, max_rss_swap_kb=50, max_seconds=10)
        self.assertIsNone(h.growth_reason(99, 49, 9, **kw))
        self.assertEqual(h.growth_reason(100, 0, 0, **kw), "vm-data")
        self.assertEqual(h.growth_reason(0, 50, 0, **kw), "rss-plus-swap")
        self.assertEqual(h.growth_reason(0, 0, 10, **kw), "timeout")


if __name__ == "__main__":
    unittest.main()
