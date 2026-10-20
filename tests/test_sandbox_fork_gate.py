"""Run the real fork-origin gate against real Linux fork and socket lifetimes."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SandboxForkGateTests(unittest.TestCase):
    def test_success_refusal_unknown_parent_fork_failure_and_eof(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='sandbox-gate-') as directory:
            program = Path(directory) / 'gate'
            subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                            '-pthread', '-I', str(ROOT / 'native'),
                            str(ROOT / 'native/sandbox.c'),
                            str(ROOT / 'tests/sandbox_fork_gate_fixture.c'),
                            '-o', str(program)], check=True)
            for mode in ('success', 'refused', 'unsupported', 'prepare-failed', 'fork-failed', 'eof', 'concurrent'):
                with self.subTest(mode=mode):
                    result = subprocess.run([str(program), mode], capture_output=True,
                                            text=True, timeout=8)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
