"""Exercise the actual candidate-start command's emitted identity scan offline."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from tools import replay_ui_snapshot, run_simulator_bootstrap


class CandidateIdentityScan(unittest.TestCase):
    def test_start_candidate_emits_executable_scan_and_authenticates_result(self):
        source = (Path(__file__).resolve().parents[1] /
                  '.cache/evidence/bootstrap-lsd-live-start-20261027-r55/live/'
                  'execution-capsule/run_window3.py').resolve()
        namespace = {'__file__': str(source), '__name__': 'candidate_scan_test'}
        exec(compile(source.read_bytes(), str(source), 'exec'), namespace)
        with tempfile.TemporaryDirectory(prefix='scan-') as temporary:
            root = Path(temporary)
            output = root / 'output'
            output.mkdir()
            proc = root / 'proc'
            target = proc / '101'
            (target / 'fd').mkdir(parents=True)
            image = root / 'darlingserver'
            image.write_bytes(b'synthetic server image')
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            log = output / 'candidate-server.log'
            log.write_text('synthetic log\n')
            (target / 'stat').write_text('101 (darling server) S 1 ' +
                                       ' '.join(['0'] * 17) + ' 123456\n')
            (target / 'cmdline').write_bytes(b'darlingserver\0/synthetic/prefix\x000\x000\x004\x000\0')
            (target / 'environ').write_bytes(b'XSIM_LSD_RUNTIME_ROOT=/synthetic/RuntimeRoot\0DSERVER_LOG_LEVEL=debug\0IGNORED=1\0')
            (target / 'exe').symlink_to(image)
            for fd in ('1', '2'):
                (target / 'fd' / fd).symlink_to(log)
            (root / 'candidate-owned-state.json').write_text(json.dumps(dict(
                source_snapshot=str(root), names=dict(prefix='/synthetic/prefix', overlay='/synthetic/overlay'),
                iokit_power=dict(socket='/synthetic/power.sock'))))
            manifest = dict(files={'darlingserver': digest},
                            receiving_environment=dict(XSIM_LSD_RUNTIME_ROOT='/synthetic/RuntimeRoot', root_certificate='/synthetic/cert'),
                            dependencies=dict(exact_validator_toolchain=dict(directory='/synthetic/toolchain')))
            shim = root / 'shim'
            shim.mkdir()
            (shim / 'sitecustomize.py').write_text(
                "import os,pathlib\nBase=type(pathlib.Path())\n"
                "class FixturePath(Base):\n"
                " def __new__(cls,*a,**kw):return object.__new__(cls)\n"
                " def __init__(self,*a,**kw):\n"
                "  if a and str(a[0])=='/proc':a=(os.environ['SCAN_PROC'],*a[1:])\n"
                "  super().__init__(*a,**kw)\n"
                "pathlib.Path=FixturePath\n")
            calls = []

            def boundary(label, command, timeout=120):
                calls.append((label, command))
                stdout = root / (label + '.stdout')
                stderr = root / (label + '.stderr')
                code = 0
                if label.startswith('candidate-installed-preflight'):
                    stdout.write_text(digest + '  /synthetic/installed\n')
                    stderr.write_text('')
                elif label.startswith('candidate-startup'):
                    self.assertIn('DPREFIX=/synthetic/prefix', command)
                    stdout.write_text('')
                    stderr.write_text('')
                elif label.startswith('candidate-server-identity'):
                    self.assertEqual(command[:5], ['docker', 'exec', '--user', 'root', 'xsim-bootstrap'])
                    code_text = command[command.index('-c') + 1]
                    compile(code_text, '<emitted-candidate-scan>', 'exec')
                    result = subprocess.run([sys.executable, '-B', '-c', code_text],
                                            env={**os.environ, 'PYTHONPATH': str(shim),
                                                 'PYTHONDONTWRITEBYTECODE': '1', 'SCAN_PROC': str(proc)},
                                            capture_output=True, text=True, timeout=10)
                    stdout.write_text(result.stdout)
                    stderr.write_text(result.stderr)
                    code = result.returncode
                    self.assertEqual(code, 0, result.stderr)
                else:
                    self.assertTrue(label.startswith('receiving-verifier-ACCEPT'))
                    stdout.write_text('{"result":"ACCEPT"}\n')
                    stderr.write_text('')
                return dict(exit_code=code, stdout=str(stdout), stderr=str(stderr))

            with patch.dict(sys.modules, {'rec': types.SimpleNamespace(run=boundary, E=output)}), \
                    patch.object(run_simulator_bootstrap, 'verify_snapshot', return_value=manifest), \
                    patch.object(replay_ui_snapshot, 'expected_installed_hashes', return_value={'/synthetic/installed': digest}):
                namespace['start_candidate'](dict(evidence_root=str(root), output=str(output), host_cwd=str(root)), None)
            server = json.loads((output / 'candidate-server.json').read_text())
            self.assertEqual((server['pid'], server['start_ticks'], server['sha256']), (101, '123456', digest))
            self.assertEqual(server['argv'], ['darlingserver', '/synthetic/prefix', '0', '0', '4', '0'])
            self.assertEqual(server['environment'], ['XSIM_LSD_RUNTIME_ROOT=/synthetic/RuntimeRoot', 'DSERVER_LOG_LEVEL=debug'])
            self.assertEqual(len(calls), 4)


if __name__ == '__main__':
    unittest.main()
