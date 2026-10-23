import ctypes
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('trace_reader', ROOT/'tools/read_sandbox_subject_trace.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


class SandboxSubjectTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='sandbox-trace-test-', dir=ROOT/'.cache/large')
        cls.path = Path(cls.tmp.name)
        cls.exe = cls.path/'fixture'
        result = subprocess.run(['c++','-std=c++17','-pthread','-Wall','-Wextra','-Werror',
                        '-I',str(ROOT/'native'),str(ROOT/'tests/sandbox_subject_trace_fixture.cpp'),
                        '-o',str(cls.exe)], capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr.decode('utf-8','replace'))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_fixture(self, name, limit='16', enabled=True):
        path = self.path/name
        env = {k:v for k,v in os.environ.items() if not k.startswith('XSIM_SANDBOX_SUBJECT_')}
        if enabled:
            env.update(XSIM_SANDBOX_SUBJECT_TRACE=str(path), XSIM_SANDBOX_SUBJECT_LIMIT=limit)
        p = subprocess.run([str(self.exe),'32'], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode,0,p.stderr)
        return path,p

    def test_disabled_creates_no_file(self):
        path,p = self.run_fixture('disabled',enabled=False)
        self.assertFalse(path.exists())
        self.assertEqual(p.stderr,'')

    def test_concurrent_bounds_and_failure_publication(self):
        path,p = self.run_fixture('concurrent')
        result = reader.decode(path.read_bytes())
        self.assertIn(f'header_size={ctypes.sizeof(reader.Header)} record_size={ctypes.sizeof(reader.Record)}',p.stdout)
        self.assertEqual(result['header']['attempted'],256)
        self.assertEqual(result['header']['completed'],16)
        self.assertEqual(result['header']['dropped'],240)
        self.assertTrue(result['accounting_consistent'])
        self.assertFalse(result['complete_without_drops'])
        self.assertEqual({r['sequence'] for r in result['records']},set(range(1,17)))
        self.assertTrue(all(r['state']==2 and r['reply_code']==-78 and r['reply_submitted']==1 for r in result['records']))
        self.assertTrue(all(r['failures']==12 and r['subject'] is None and r['payload_hex'] is None for r in result['records']))
        self.assertTrue(all(not r['subject_authenticated'] for r in result['records']))

    def test_existing_file_and_invalid_limit_are_reported(self):
        path = self.path/'existing'
        path.write_bytes(b'keep this evidence')
        _,p = self.run_fixture('existing')
        self.assertEqual(path.read_bytes(),b'keep this evidence')
        self.assertEqual(p.stderr.count('initialization failed:'),1)
        invalid,p = self.run_fixture('invalid',limit='1025')
        self.assertFalse(invalid.exists())
        self.assertIn('Linux errno 22',p.stderr)

    def test_incomplete_and_truncated_files_are_rejected_or_visible(self):
        path,_ = self.run_fixture('incomplete',limit='256')
        raw = bytearray(path.read_bytes())
        record = reader.Record.from_buffer(raw,ctypes.sizeof(reader.Header))
        record.state=1
        result=reader.decode(raw)
        self.assertFalse(result['accounting_consistent'])
        self.assertEqual(result['records'][0]['state'],1)
        self.assertFalse(result['records'][0]['subject_authenticated'])
        with self.assertRaises(ValueError):
            reader.decode(raw[:-1])

    def test_unknown_membership_is_distinct_from_none(self):
        cred=reader.Credentials()
        unknown=reader.credential(cred)
        self.assertIsNone(unknown['groups'])
        self.assertIsNone(unknown['gmuid'])
        self.assertIsNone(unknown['nomemberd'])
        cred.flags=3;cred.gmuid=0xffffff9b;cred.ngroups=1;cred.groups[0]=600
        known=reader.credential(cred)
        self.assertEqual(known['groups'],[600])
        self.assertEqual(known['gmuid'],0xffffff9b)
        self.assertTrue(known['nomemberd'])


if __name__=='__main__':
    unittest.main()
