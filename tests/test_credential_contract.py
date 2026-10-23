"""Original API literals through the owned adapter and server routine.

The host model supplies IPC and registration stand-ins. It does not qualify
Darling or an original process. The live probe separately exercises that path.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / 'tests/credential_model'


def build_contract(program, fixture):
    return subprocess.run([
        shutil.which('clang-19') or 'clang-19', '-std=c11', '-D_GNU_SOURCE',
        '-Wall', '-Wextra', '-g', '-O0', '-I', str(MODEL / 'include'),
        '-I', str(ROOT / 'native'), '-I', str(MODEL), '-include', str(MODEL / 'delta.h'),
        '-DXSIM_BSDTHREAD_CREATE_POINTER_DELTA=((intptr_t)(void*)model_original_bsdthread_create-(intptr_t)(void*)__linux_syscall)',
        *[str(ROOT / 'native' / name) for name in ('credentials.c',
            'darlingserver/thread-credentials.c', 'darlingserver/credential-state.c',
            'darlingserver/proc-short-bsd.c')], str(MODEL / 'model_env.c'),
        str(MODEL / 'model_pthread.c'), str(MODEL / fixture), '-o', str(program),
    ], capture_output=True, text=True, timeout=30)


class CredentialContractTests(unittest.TestCase):
    def test_original_literals_and_notifyd_sequence(self):
        self.run_fixture('original_contract.c')

    def test_fork_registration_transaction(self):
        self.run_fixture('fork_contract.c')

    def run_fixture(self, fixture):
        if not shutil.which('clang-19'):
            self.skipTest('clang-19 is required')
        with tempfile.TemporaryDirectory() as temporary:
            program = Path(temporary) / 'contract'
            built = build_contract(program, fixture)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(program)], capture_output=True, text=True, timeout=20)
            self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)


if __name__ == '__main__':
    unittest.main()
