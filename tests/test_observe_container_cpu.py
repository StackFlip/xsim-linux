import os
from pathlib import Path
import unittest
from tools.observe_container_cpu import stat, scan

class ContainerCPUTests(unittest.TestCase):
    def test_stat_and_real_scoped_scan(self):
        me=stat(Path('/proc/self/stat').read_text())
        self.assertEqual(me['pid'],os.getpid())
        group=Path('/proc/self/cgroup').read_text().strip().split(':',2)[2]
        rows, errors=scan(group)
        self.assertIn(os.getpid(),[row['pid'] for row in rows])
        rows, errors=scan('/no-such-xsim-group')
        self.assertEqual(rows,[])
    def test_parentheses(self):
        fields=['0']*50
        fields[0]='S';fields[11]='250';fields[12]='75';fields[19]='1234';fields[17]='3'
        row=stat('42 (a b) c) '+' '.join(fields))
        self.assertEqual((row['comm'],row['utime'],row['stime'],row['threads']),('a b) c',250,75,3))

    def test_scan_retains_task_identity_and_cpu(self):
        group=Path('/proc/self/cgroup').read_text().strip().split(':',2)[2]
        rows,_=scan(group)
        me=next(row for row in rows if row['pid']==os.getpid())
        task=next(t for t in me['tasks'] if t['pid']==os.getpid())
        self.assertEqual(task['start_ticks'],me['start_ticks'])
        self.assertGreaterEqual(task['utime'],0)
        self.assertGreaterEqual(task['stime'],0)
