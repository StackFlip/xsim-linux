"""One-case supervisor ordering with all subprocesses and pipe reads mocked."""
import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from tools import run_signal_control_case as runner


class SignalSupervisorTests(unittest.TestCase):
    def scenario(self, bad_hash=False, lines=None, timeout_guard=None):
        events = []
        class Input(io.BytesIO):
            def write(self, data):
                events.append(('release', data))
                return super().write(data)
        class Stream:
            def __init__(self, fd): self.fd = fd
            def fileno(self): return self.fd
        proc = SimpleNamespace(stdin=Input(), stdout=Stream(10), stderr=Stream(11),
                               wait=lambda **kw: 0, communicate=lambda **kw:(b'',b''), returncode=0, poll=lambda:0)
        class Selector:
            def __init__(self): self.active = {}
            def register(self, stream, _event, label):
                self.active[stream] = SimpleNamespace(fileobj=stream, data=label)
            def unregister(self, stream): del self.active[stream]
            def get_map(self): return self.active
            def select(self, _timeout): return [(k, 1) for k in list(self.active.values())]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); bundle = root/'bundle'; output = root/'output'
            bundle.mkdir(); output.mkdir()
            hashes = {'darlingserver':'server', **{str(i):'hash' for i in range(9)}}
            case = dict(case='host-term', command=['launch-never-executed'],
                        program_sha256='probe', wall_deadline_seconds=100,
                        guards={p:['guard',p] for p in ('baseline','group','children','recover','inventory')})
            plan = dict(cases=[case], new_prefix='/owned/new', provider_snapshot='/frozen/provider',
                        provider_hashes=hashes, installed_hash_command=['hashcheck'],
                        installed_hash_order=list(hashes), original_apple_libc_sha256='libc',container_python=['python3'],interpreter_snapshot='/frozen/python',interpreter_snapshot_sha256='controls',interpreter_dependency_hash_command=['pycheck'],interpreter_dependency_hash_lines=['hash path'],interpreter_cache_check_command=['pycheck'],interpreter_cache_check_lines=['hash path'])
            (bundle/'commands-plan.json').write_text(json.dumps(plan))
            (output/'session.json').write_text(json.dumps(dict(container='xsim-native-aux',
                prefix='/owned/new', provider_snapshot_sha256=runner.PROVIDER_SHA,
                server_pid=12, server_starttime=34,control_snapshot_sha256='controls',interpreter_snapshot_sha256='controls')))
            def command(argv, **kwargs):
                if argv == ['hashcheck']:
                    text = '\n'.join(('bad' if bad_hash else h)+' path' for h in hashes.values())
                elif argv==['pycheck']:text='hash path'
                elif argv[:1] == ['guard']:
                    events.append(('guard',argv[1]))
                    if argv[1]==timeout_guard:raise runner.subprocess.TimeoutExpired(argv,4)
                    text = json.dumps({'cleanup_verified':True})
                elif argv[:1] == ['docker']:
                    text = json.dumps(dict(starttime=34,state='S',sha256='server',argv=['darlingserver','/owned/new']))
                else: raise AssertionError('unexpected mocked command')
                return SimpleNamespace(returncode=0,stdout=text,stderr='')
            data = iter([lines if lines is not None else b'group_ready parent=1\nisolation_ready target=2\nsignal_case mode=term result=0 cleanup=0 parent=1\n', b''])
            with patch.object(runner,'BUNDLE',bundle),patch.object(runner,'OUTPUT',output), \
                 patch.object(runner,'verify_snapshot',side_effect=lambda p: runner.PROVIDER_SHA if str(p)=='/frozen/provider' else 'controls'), \
                 patch.object(runner,'digest',return_value='probe'), \
                 patch.object(runner.subprocess,'run',side_effect=command), \
                 patch.object(runner.subprocess,'Popen',return_value=proc) as launched, \
                 patch.object(runner.selectors,'DefaultSelector',Selector), \
                 patch.object(runner.os,'read',side_effect=lambda fd,n:next(data) if fd==10 else b''), \
                 patch('sys.argv',['supervisor','--case','host-term','--execute']), \
                 contextlib.redirect_stdout(io.StringIO()):
                result=runner.main()
            record=json.loads((output/'host-term-supervisor.json').read_text())
        return result,events,launched.call_count,record

    def test_campaign_order_concurrency_and_incomplete_latch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);session={'provider':'frozen'}
            with self.assertRaises(RuntimeError):runner.Campaign(root,session,['a','b'],'b')
            first=runner.Campaign(root,session,['a','b'],'a')
            with self.assertRaises(BlockingIOError):runner.Campaign(root,session,['a','b'],'a')
            first.close()  # interruption leaves active case durably latched
            with self.assertRaises(RuntimeError):runner.Campaign(root,session,['a','b'],'b')

    def test_campaign_failure_latches_next_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);first=runner.Campaign(root,{},['a','b'],'a')
            first.finish(False,root/'unused');first.close()
            with self.assertRaises(RuntimeError):runner.Campaign(root,{},['a','b'],'b')

    def test_each_release_follows_its_guard_in_one_case(self):
        result,events,count,record=self.scenario()
        self.assertEqual(result,0)
        self.assertEqual(count,1)
        self.assertEqual(events[1:5],[('guard','group'),('release',b'G'),('guard','children'),('release',b'H')])
        self.assertTrue(record['passed'])
        self.assertEqual(record['outer_exit_code'],0)
        self.assertFalse(record['public_wait_status_claimed'])

    def test_missing_and_duplicate_ready_fail(self):
        for lines in [b'signal_case mode=term result=0 cleanup=0 parent=1\n',
                      b'group_ready parent=1\ngroup_ready parent=1\n']:
            result,events,count,record=self.scenario(lines=lines)
            self.assertEqual(result,1)
            self.assertFalse(record['passed'])
            self.assertNotIn(('release',b'H'),events)

    def test_guard_timeout_is_unresolved_not_cleanup(self):
        result,events,count,record=self.scenario(timeout_guard='children')
        self.assertEqual(result,1)
        self.assertTrue(record['unresolved_container_command'])
        self.assertFalse(record['recovery_attempted'])
        self.assertNotIn(('release',b'H'),events)

    def test_changed_installed_bytes_refuse_before_launch(self):
        result,events,count,record=self.scenario(bad_hash=True)
        self.assertEqual(result,1)
        self.assertEqual(count,0)
        self.assertFalse(any(kind=='release' for kind,_ in events))
        self.assertFalse(record['passed'])


if __name__ == '__main__':
    unittest.main()
