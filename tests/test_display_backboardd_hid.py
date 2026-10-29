import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import verify_display_backboardd_hid as m
class Lifecycle(unittest.TestCase):
    def test_rebase_keys_and_values(self):
        self.assertEqual(m.rebase({'old':['old/path']},[('old','new')]),{'new':['new/path']})
    def test_private_sockets(self):
        self.assertTrue(str(m.A).startswith('/mnt/DATA/xsim-linux-cache/display-hid-aux-'))

    def test_round_reservation_survives_interrupted_launch(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i in range(3):
                p=root/('attempt'+str(i));p.mkdir();m.reserve_original(p)
            p=root/'attempt4';p.mkdir()
            with self.assertRaisesRegex(RuntimeError,'three-original'):m.reserve_original(p)

    def test_passive_identity_rejects_wrong_argv_before_memory_read(self):
        from unittest.mock import patch
        import observe_display_backboardd_hid as observer
        with patch.object(observer,'identity',side_effect=AssertionError('wrong argv')):
            with self.assertRaisesRegex(AssertionError,'wrong argv'):
                observer.passive_identity(dict(pid=123,birth='456'))

    def test_initialization_command_uses_qualified_signal_loop(self):
        from observe_display_backboardd_hid import initialization_command
        command=initialization_command(123,456)
        self.assertIn('r.selection_trace([(456, \'backboardd_main\')])',command[-1])
        self.assertIn('handle SIGALRM stop print pass',command)

    def test_early_watcher_ready_before_discovery_and_timeout(self):
        from unittest.mock import patch
        import tempfile
        import observe_display_backboardd_hid as observer
        with tempfile.TemporaryDirectory(dir=str(m.A),prefix='loader-identity-r12-test-') as d:
            ready=Path(d)/'ready'
            def rows():
                self.assertEqual(ready.read_text(),'watching\n')
                return [dict(pid=1,birth='2',argv='/usr/libexec/backboardd')]
            with patch.object(observer,'census',side_effect=rows),patch.object(observer,'initialize',return_value=7) as initialize:
                self.assertEqual(observer.watch_initialization(ready),7)
                initialize.assert_called_once_with(1,'2')
            with patch.object(observer.time,'monotonic',side_effect=[0,411]):
                with self.assertRaises(TimeoutError):observer.watch_initialization(ready)
