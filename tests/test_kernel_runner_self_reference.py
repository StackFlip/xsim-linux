"""The temporary kernel-async runner must not pin itself when it terminates."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'native/patches/darlingserver-kernel-runner-self-reference.patch'


class KernelRunnerSelfReferenceTests(unittest.TestCase):
    def test_patch_drops_the_shared_ptr_temporary_before_terminate(self):
        lines = PATCH.read_text().splitlines()
        removed = [l[1:].strip() for l in lines if l.startswith('-') and not l.startswith('---')]
        added = [l[1:].strip() for l in lines if l.startswith('+') and not l.startswith('+++')]
        # terminate() never returns on the current thread, so a temporary
        # shared_ptr in that full expression is never destroyed.
        self.assertEqual(removed, ['DarlingServer::Thread::currentThread()->terminate();'])
        # Once released, the runner is destroyed; it was never entered in the
        # kernel process's thread table, so the destructor must not throw.
        guard = added.index('if (_process.get() == Process::kernelProcess().get()) {')
        self.assertEqual(added[guard + 3], 'return;')
        self.assertIn('auto* current = DarlingServer::Thread::currentThread().get();', added)
        self.assertIn('current->terminate();', added)
        self.assertTrue(any('kernelAsyncRunnerThreadWorker' in l for l in lines if l.startswith('@@')))


if __name__ == '__main__':
    unittest.main()
