import unittest
from tools.analyze_boot_waits import stacks


class StackTests(unittest.TestCase):
    def test_associates_multiline_stack_with_wait(self):
        text = 'L 100 9 3 server 50 47\nSTACK 9\n  unix_stream_recvmsg+10\nI 110 9\n'
        self.assertEqual(stacks(text)[(9, 100)]['syscall'], 47)
        self.assertIn('unix_stream_recvmsg', stacks(text)[(9, 100)]['stack'])
        self.assertNotIn('I 110', stacks(text)[(9, 100)]['stack'])
