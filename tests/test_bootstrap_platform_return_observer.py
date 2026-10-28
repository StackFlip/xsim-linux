import unittest
from tools.observe_bootstrap_platform_return import pair_events,parse_line

class PlatformObserverTests(unittest.TestCase):
    def line(self,phase='entry',**changes):
        fields=dict(phase=phase,seq=1,host_pid=20,host_tid=21,clock_result=0,mono_sec=3,mono_nsec=4,caller_pc='abcd',call=2,pid=91,flavor=30,arg='0',buffer='fff',size=4)
        if phase=='exit':fields['result']=-45
        fields.update(changes)
        return 'XSIM_PROC_PLATFORM '+' '.join(f'{k}={v}' for k,v in fields.items())
    def test_pairs_preserve_raw_arguments_and_negative_return(self):
        r=pair_events([self.line(),self.line('exit')]);self.assertEqual(r['pairs'][0]['exit']['result'],-45)
        self.assertEqual(r['pairs'][0]['entry']['caller_pc'],0xabcd)
        self.assertEqual(r['unmatched_entries'],[])
    def test_same_sequence_on_other_threads_stays_separate(self):
        r=pair_events([self.line(),self.line(host_tid=22),self.line('exit',host_tid=22),self.line('exit')])
        self.assertEqual(len(r['pairs']),2)
    def test_mismatched_pointer_refuses(self):
        with self.assertRaises(AssertionError):pair_events([self.line(),self.line('exit',buffer='eee')])
    def test_partial_and_unrelated_lines(self):
        self.assertIsNone(parse_line('ordinary log'))
        self.assertEqual(len(pair_events([self.line()])['unmatched_entries']),1)

    def test_refresh_rejects_reused_pid_before_reading_maps(self):
        from unittest.mock import patch
        import tempfile,json
        from pathlib import Path
        from tools.observe_bootstrap_platform_return import refresh
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'state').write_text('{}')
            (root/'identity-1.json').write_text(json.dumps({'process':{'pid':1,'start':'old','argv':[]}}))
            with patch('tools.run_bootstrap_lsd_user_container.census',return_value=[dict(pid=1,start='new',argv=[],state='S')]):
                self.assertEqual(refresh(root,root/'state')[0]['refusal'],'lifetime or argv changed')
