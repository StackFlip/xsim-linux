import unittest
from tools.report_call_timing import kind
class KindTests(unittest.TestCase):
    def test_mixed_waits_stay_mixed_and_timer_is_not_exclusive(self):
        self.assertEqual(kind((1<<2)|(1<<6)|(1<<32)),'message receive+semaphore+finite timer')
        self.assertEqual(kind(1),'unknown')
        self.assertEqual(kind(1<<11),'lock/condition')

    def test_send_wait_is_not_labeled_receive(self):
        self.assertEqual(kind(1<<4),'message send')
