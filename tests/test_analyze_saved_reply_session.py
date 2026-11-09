"""Offline test for the saved-reply dserver.log session analyzer."""
from pathlib import Path
import tempfile
import unittest

from tools.analyze_saved_reply_session import parse_log, summarize

SESSION_A = """[1794167161.652819](dtape, Debug) -1(-1):-1(-1): dtape_processor_init
[1794167163.777516](calls, Debug) Received call #14 (dserver_callnum_interrupt_enter) from PID 6265 (9), TID 6265 (9)
[1794167163.811003](replies, Debug)[P:6265(9)][T:6265(9)] Replying to call #14 (dserver_callnum_interrupt_enter) from PID 9, TID 9 with result code 0
[1794167163.829955](calls, Debug) Received call #15 (dserver_callnum_interrupt_exit) from PID 6265 (9), TID 6265 (9)
[1794167165.401968](calls, Debug)[P:6271(15)][T:6271(15)] [T:6271(15)]: Going to send saved reply
[1794167165.402087](kprintf, Info)[P:6271(15)][T:6271(15)] sigexc: have RIP 0x727599304F49
[1794167165.602087](kprintf, Info)[P:6271(15)][T:6271(15)] sigexc: have RIP 0x727599304F49
[1794167166.000000](process, Info)[P:-1(0)][T:-1(4194304)] [P:6271(15)]: process being destroyed
"""

SESSION_B = """[1794212016.373562](dtape, Debug) -1(-1):-1(-1): dtape_processor_init
[1794212019.831331](calls, Debug) Received call #60 (dserver_callnum_semaphore_wait) from PID 6423 (15), TID 6424 (16)
[1794212019.838565](calls, Debug) Received call #14 (dserver_callnum_interrupt_enter) from PID 6423 (15), TID 6424 (16)
[1794212019.840000](calls, Debug) Received call #12 (dserver_callnum_sigprocess) from PID 6423 (15), TID 6424 (16)
[1794212019.850000](calls, Debug) Received call #35 (dserver_callnum_thread_self_trap) from PID 6423 (15), TID 6424 (16)
[1794212019.860000](calls, Warning) call.cpp: Client-pushed reply overwriting existing saved reply
[1794212019.990000](kprintf, Info)[P:6423(15)][T:6424(16)] sigexc: have RIP 0x7E8F58687F49
[1794212019.991000](kprintf, Info)[P:6423(15)][T:6424(16)] sigexc: have RIP 0x7E8F58687F4B
[1794212019.992000](kprintf, Info)[P:6423(15)][T:6424(16)] sigexc: have RIP 0x7E8F58687F4B
[1794212020.792696](process, Info)[P:-1(0)][T:-1(4194308)] [P:6423(15)]: process being destroyed
"""


class AnalyzeSavedReplySessionTests(unittest.TestCase):
    def test_two_sessions_split_with_counts(self):
        summary = summarize(parse_log(SESSION_A + SESSION_B))
        self.assertEqual(len(summary), 2)
        first, second = summary
        self.assertEqual(first['session_index'], 0)
        self.assertAlmostEqual(first['duration_seconds'], 4.347181)
        by_pid = {p['pid']: p for p in first['processes']}
        self.assertEqual(by_pid['6265']['interrupt_enter'], 1)
        self.assertEqual(by_pid['6265']['interrupt_exit'], 1)
        self.assertEqual(by_pid['6265']['interrupt_rounds_completed'], 1)
        self.assertEqual(by_pid['6271']['saved_reply_sends'], 1)
        self.assertEqual(by_pid['6271']['sigexc_fault_captures'], {'0x727599304F49': 2})
        self.assertIn('6271', first['processes_destroyed'])

    def test_fault_distribution_and_collision_marker(self):
        summary = summarize(parse_log(SESSION_B))
        (second,) = summary
        by_pid = {p['pid']: p for p in second['processes']}
        probe = by_pid['6423']
        self.assertEqual(probe['interrupt_enter'], 1)
        self.assertEqual(probe['interrupt_exit'], 0)
        self.assertEqual(probe['interrupt_rounds_completed'], 0)
        self.assertEqual(probe['semaphore_wait'], 1)
        self.assertEqual(probe['thread_self_trap'], 1)
        self.assertEqual(probe['sigexc_fault_captures'],
                         {'0x7E8F58687F4B': 2, '0x7E8F58687F49': 1})
        self.assertEqual(second['collision_markers'],
                         {'Client-pushed reply overwriting': 1})

    def test_text_before_any_session_is_ignored(self):
        summary = summarize(parse_log('noise line\n' + SESSION_A))
        self.assertEqual(len(summary), 1)

    def test_cli_writes_json_file(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'log'
            log.write_text(SESSION_A)
            out = Path(d) / 'out.json'
            subprocess.run([sys.executable, '-m',
                            'tools.analyze_saved_reply_session', str(log),
                            '--json', str(out)],
                           check=True, capture_output=True, cwd=str(Path(__file__).resolve().parents[1]))
            data = json.loads(out.read_text()) if (json := __import__('json')) else None
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]['processes'][0]['pid'], '6265')


if __name__ == '__main__':
    unittest.main()
