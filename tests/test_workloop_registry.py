"""Exercise dynamic registry identity, retirement and real allocation failure."""
from pathlib import Path
import subprocess
import os
import tempfile
import unittest
from tests.test_workloop_lifecycle import ROOT, FLAGS

class WorkloopRegistryTests(unittest.TestCase):
    def test_registry_lifetime_and_allocation_failure(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            tmp=Path(tmp)
            subprocess.run(['clang-19','-std=c11','-ffreestanding',*FLAGS,
                *os.environ.get('XSIM_WORKLOOP_TEST_FLAGS','').split(), '-DXSIM_SYNC_IPC_VALIDATION','-DXSIM_SYNC_IPC_BACKEND',
                '-Dcalloc=xsim_fixture_calloc','-c',str(ROOT/'native/workloop.c'),
                '-o',str(tmp/'workloop.o')],check=True)
            subprocess.run(['clang-19','-std=gnu11',*FLAGS,
                str(ROOT/'tests/workloop_registry_fixture.c'),str(tmp/'workloop.o'),
                '-lpthread','-o',str(tmp/'fixture')],check=True)
            result=subprocess.run([str(tmp/'fixture')],capture_output=True,text=True,timeout=90)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('slab_notes_passed notes=100 churn=50',result.stdout)
            self.assertIn('workloop_ctl_cpupercent_enforced=1',result.stdout)
            self.assertIn('workloop_ctl_flags_policies=1',result.stdout)
            self.assertIn('workloop_ctl_cpupercent_eperm=1',result.stdout)
            self.assertIn('workloop_ctl_missing_outside_qos_eperm=1',result.stdout)
            self.assertIn('registry_passed simultaneous=160 reused=1000 allocation_failure=ENOMEM idle_retirement=1',result.stdout)
