"""Buffered diagnostics preserve operation order, signals and actual fault."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest


class ArmingDiagnosisTests(unittest.TestCase):
    def test_buffered_operations_do_not_write_until_close(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
        from diagnose_fixture_arming import Recorder
        with tempfile.TemporaryDirectory() as tmp:
            recorder = Recorder(Path(tmp)/'out')
            scope = {}
            exec(compile('def publish():\n import os\n os.fsync(fd)\n', 'controller.py', 'exec'), scope)
            with open(os.devnull, 'wb') as stream:
                scope['fd'] = stream.fileno()
                sys.setprofile(recorder.profile)
                try:
                    with self.assertRaises(OSError):
                        scope['publish']()
                finally:
                    sys.setprofile(None)
            self.assertFalse(recorder.output.exists())
            recorder.close()
            rows = json.loads(next(recorder.output.glob('*.json')).read_text())['rows']
            self.assertTrue(any(r.get('operation') == 'fsync' and r['event']=='c_exception' for r in rows))
            self.assertEqual([r['event'] for r in rows if r['function']=='publish' and 'operation' not in r], ['call','return'])

    def test_signals_trap_and_fault_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, XSIM_FIXTURE_ARMING_DIAGNOSTICS=tmp,
                       PYTHONPATH=str(Path(__file__).resolve().parents[1]/'tools'))
            program = '''import signal,os,resource
from diagnose_fixture_arming import install_from_environment
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
recorder=install_from_environment()
import sys
assert sys.gettrace() is None
for sig in (signal.SIGRTMIN+1,signal.SIGTRAP):
 signal.signal(sig,lambda s,f:print(s,flush=True))
 os.kill(os.getpid(),sig)
recorder.close()
os.kill(os.getpid(),signal.SIGSEGV)
'''
            ran = subprocess.run([sys.executable,'-B','-c',program],env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(ran.returncode,-signal.SIGSEGV,ran.stderr)
            self.assertEqual(ran.stdout, f'{signal.SIGRTMIN+1}\n{signal.SIGTRAP}\n')
            self.assertEqual(len(list(Path(tmp).glob('operations-*.json'))),1)


class HookReplayTests(unittest.TestCase):
    def test_retained_workload_exit_and_parent_pins_survive_profiled_replay(self):
        from tools.diagnose_fixture_arming import replay_hook_export
        import shutil
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
            parent=Path(tmp)/'parent';parent.mkdir()
            (parent/'tree/tools').mkdir(parents=True)
            (parent/'tree/tests').mkdir()
            (parent/'bin').mkdir()
            shutil.copyfile(root/'tools/observe_synthetic_fixture_progress.py',parent/'tree/tools/observe_synthetic_fixture_progress.py')
            (parent/'tree/tools/check_observers.py').write_text(
                'import sys\nassert sys.argv[1:]==["--run","unchanged_workload"]\nraise SystemExit(7)\n')
            (parent/'tree/tools/diagnose_fixture_arming.py').write_text('# parent profiler\n')
            (parent/'receipt.json').write_text(json.dumps(dict(environment=dict(os.environ),modules=['unchanged_workload'])))
            work=Path(tmp)/'derived'
            self.assertEqual(replay_hook_export(parent,work,checkpoint_observer=True,profile=False),7)
            self.assertEqual((work/'tree/tools/observe_parent_startup.py').read_bytes(),(root/'tools/observe_parent_startup.py').read_bytes())
            self.assertNotIn('XSIM_FIXTURE_ARMING_DIAGNOSTICS',json.loads((work/'receipt.json').read_text())['environment'])
            import stat
            self.assertEqual(stat.S_IMODE((work/'operations').stat().st_mode),0o1777)
            integrity=json.loads((work/'integrity.json').read_text())
            self.assertEqual(integrity,dict(derived_changed=[],parent_changed=[]))
            self.assertEqual(json.loads((work/'sampler/receipt.json').read_text())['exit_code'],7)
            self.assertEqual(json.loads((work/'receipt.json').read_text())['apple_image_sha256'],None)
