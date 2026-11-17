import unittest
from tools.reduce_boot_waits import reduce


class ReduceBootWaitsTests(unittest.TestCase):
    def test_partition_clipped_and_waker(self):
        r=reduce('I 0 10\nO 2000000000 10 1\nW 5000000000 10 20 writer\nI 6000000000 10\nO 9000000000 10 256',1,10)
        self.assertEqual(r['threads'][10],dict(running=4,asleep=3,runnable=2))
        self.assertEqual(r['waits'][0]['waker_tid'],20)
        self.assertEqual(r['waits'][0]['seconds'],3)

    def test_exit_not_sleep_and_unobserved_not_fabricated(self):
        r=reduce('I 1000000000 10\nE 2000000000 10\nO 2100000000 10 16',0,4)
        self.assertEqual(r['threads'][10],dict(running=1,exited=2))
