import unittest
from tools.analyze_saved_reply_log import analyze, PUSH


def call(n, tid=2):
    return f'[1](calls, Debug) Received call #{n} (call) from PID 1 (10), TID {tid} (20)\n'


def reply(n, code=0, tid=2):
    return f'[1](replies, Debug)[P:1(10)][T:{tid}(20)] Replying to call #{n} (call) from PID 10, TID 20 with result code {code}\n'


class SavedReplyLogTests(unittest.TestCase):
    def test_aborted_wait_and_push_retained_without_payload_inference(self):
        result = analyze([call(60), call(14), reply(60, 14), reply(14), call(PUSH)])
        self.assertEqual(result['counts']['aborted_wait_in_episode'], 1)
        self.assertEqual(result['counts']['push_in_wait_episode'], 1)
        self.assertFalse(result['episodes'][0]['closed'])
        self.assertEqual(len(result['episodes'][0]['events']), 4)
        self.assertNotIn('saved_reply', result['episodes'][0])

    def test_normal_exit_and_interleaving(self):
        result = analyze([call(60), call(14, 3), reply(14, tid=3), call(14),
                          reply(60, 14), reply(14), call(15), reply(15)])
        self.assertEqual(result['counts']['interrupt_enter'], 2)
        self.assertEqual(result['counts']['enter_with_wait_outstanding'], 1)
        self.assertTrue(result['episodes'][0]['closed'])
        self.assertNotIn('push_in_wait_episode', result['counts'])

    def test_completed_wait_is_not_outstanding(self):
        result = analyze([call(60), reply(60), call(14), reply(14)])
        self.assertEqual(result['episodes'], [])

    def test_namespace_identity_does_not_join_reused_linux_tid(self):
        result = analyze([call(60), call(14).replace('(20)', '(21)')])
        self.assertEqual(result['episodes'], [])


if __name__ == '__main__':
    unittest.main()
