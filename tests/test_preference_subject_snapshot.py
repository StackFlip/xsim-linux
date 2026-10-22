"""Verify thread selection and descriptor binding against real host objects."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.preference_subject_snapshot import fd_snapshot, starttime, subject_snapshot


class PreferenceSubjectSnapshotTests(unittest.TestCase):
    def test_uses_worker_status_and_rejects_wrong_process_lifetime(self):
        code = '''import ctypes,json,os,threading
from pathlib import Path
from tools.preference_subject_snapshot import subject_snapshot,starttime
def worker():
 libc=ctypes.CDLL(None)
 # Raw syscall changes only this synthetic thread's filesystem identity.
 if os.geteuid()==0: libc.syscall(122,1001)
 pid=os.getpid(); tid=threading.get_native_id()
 result=subject_snapshot(pid,tid,starttime(Path('/proc')/str(pid)))
 result['leader_status']=Path('/proc/self/status').read_text()
 print(json.dumps(result))
t=threading.Thread(target=worker);t.start();t.join()
'''
        process = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, timeout=10)
        self.assertEqual(process.returncode, 0, process.stderr)
        result = json.loads(process.stdout)
        self.assertNotEqual(result['pid'], result['tid'])
        self.assertEqual(result['credentials']['NSpid'][0], result['tid'])
        self.assertTrue(result['identity_stable'])
        if os.geteuid() == 0:
            self.assertEqual(result['credentials']['Uid'][3], 1001)
            leader = next(l for l in result['leader_status'].splitlines() if l.startswith('Uid:')).split()[1:]
            self.assertEqual(leader[3], '0')
        with self.assertRaisesRegex(ValueError, 'identity changed'):
            subject_snapshot(os.getpid(), os.getpid(), 'wrong')

    def test_pins_proc_object_after_rename_and_detects_wrong_parent_entry(self):
        base = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', '/mnt/DATA/xsim-linux-cache'))
        with tempfile.TemporaryDirectory(prefix='subject-fd-', dir=base) as directory:
            parent = os.open(directory, os.O_PATH | os.O_DIRECTORY)
            fd = os.open(Path(directory) / 'old', os.O_RDONLY | os.O_CREAT, 0o600)
            try:
                os.rename(Path(directory) / 'old', Path(directory) / 'renamed')
                pid = os.getpid()
                start = starttime(Path('/proc') / str(pid))
                result = fd_snapshot(pid, pid, fd, parent, 'renamed', start)
                self.assertTrue(result['parent_entry_matches_pinned_file'])
                self.assertTrue(result['pins_released'])
                self.assertEqual(result['file']['pinned_stat']['inode'], os.fstat(fd).st_ino)
                self.assertEqual(result['file']['pinned_stat']['inode'], result['entry_relative_to_pinned_parent']['inode'])
                wrong = fd_snapshot(pid, pid, fd, parent, 'old', start)
                self.assertFalse(wrong['parent_entry_matches_pinned_file'])
                self.assertIn('error', wrong['entry_relative_to_pinned_parent'])
            finally:
                os.close(fd)
                os.close(parent)


if __name__ == '__main__':
    unittest.main()
