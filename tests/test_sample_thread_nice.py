"""Rule-10 fixture for tools/sample_thread_nice.py.

A synthetic host program raises nice in one thread, creates a child thread
from it, takes SIGRTMIN+1 and a breakpoint trap, writes a 184-byte record
naming a donor thread, then faults. The sampler must report the inherited
nice, the record and the donor, and must not change how the program ends.
With XSIM_OBSERVER_TEST_CONTAINER set, the same fixture also runs inside
that container.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SAMPLER = ROOT / 'tools/sample_thread_nice.py'
PROGRAM = r'''
import ctypes,os,signal,struct,sys,threading,time
libc=ctypes.CDLL(None,use_errno=True)
libc.prctl(0x59616d61,ctypes.c_ulong(-1),0,0,0)  # PR_SET_PTRACER_ANY for a sibling reader
record=ctypes.create_string_buffer(184)
seen=[]
signal.signal(signal.SIGRTMIN+1,lambda n,f:seen.append(n))
signal.signal(signal.SIGTRAP,lambda n,f:seen.append(n))
tids={}
RAISED=min(os.getpriority(os.PRIO_PROCESS,0)+3,19)
go=threading.Event();done=threading.Event()
def child():
    tids['child']=threading.get_native_id();done.wait()
def raiser():
    tids['raiser']=threading.get_native_id()
    os.setpriority(os.PRIO_PROCESS,tids['raiser'],RAISED)
    time.sleep(0.3)
    t=threading.Thread(target=child);t.start();go.set();done.wait();t.join()
r=threading.Thread(target=raiser);r.start()
if not go.wait(10):os._exit(3)
print('%d %d %d %d %d'%(ctypes.addressof(record),tids['raiser'],tids['child'],RAISED-3,RAISED),flush=True)
time.sleep(2.0)
os.kill(os.getpid(),signal.SIGRTMIN+1);os.kill(os.getpid(),signal.SIGTRAP)
image=bytearray(184);struct.pack_into('<IIQii',image,0,0x31637973,2,1,8,45);struct.pack_into('<I',image,60,tids['raiser'])
ctypes.memmove(record,bytes(image),184)
time.sleep(1.5)
assert seen==[signal.SIGRTMIN+1,signal.SIGTRAP],seen
done.set();r.join()
ctypes.string_at(0)
'''


def run_fixture(prefix, program, sampler):
    child = subprocess.Popen(prefix + ['python3', '-B', '-c', program], stdout=subprocess.PIPE, text=True)
    try:
        address, raiser, worker, base, raised = (int(x) for x in child.stdout.readline().split())
        if prefix:
            # docker exec: find the program's PID in the container by its raiser thread
            found = subprocess.run(prefix + ['sh', '-c', 'ls -d /proc/[0-9]*/task/%d' % raiser],
                                   capture_output=True, text=True, check=True).stdout.split('/')
            pid = int(found[2])
        else:
            pid = child.pid
        start = subprocess.run(prefix + ['cat', '/proc/%d/stat' % pid], capture_output=True, text=True,
                               check=True).stdout
        start = start[start.rindex(')') + 2:].split()[19]
        sampled = subprocess.run(prefix + ['python3', '-B', '-c', sampler, str(pid), start, '10', '0.005',
                                           hex(address)], capture_output=True, text=True, timeout=30)
        code = child.wait(timeout=30)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stdout.close()
    events = [json.loads(line) for line in sampled.stdout.splitlines()]
    return code, sampled, events, raiser, worker, base, raised


class SampleThreadNiceTest(unittest.TestCase):
    def check(self, prefix):
        code, sampled, events, raiser, worker, base, raised = run_fixture(prefix, PROGRAM, SAMPLER.read_text())
        self.assertEqual(sampled.returncode, 0, sampled.stderr)
        # docker exec reports a signal death as 128 + signal
        self.assertIn(code, (-signal.SIGSEGV, 128 + signal.SIGSEGV))
        kinds = [e['kind'] for e in events]
        self.assertEqual(kinds[0], 'start')
        self.assertEqual(events[-1], dict(events[-1], kind='end', reason='exit'))
        self.assertEqual(len(events[0]['process']['rlimit_nice']), 2)
        new = {e['tid']: e for e in events if e['kind'] == 'new'}
        # The raiser was seen at the process nice and then raised itself, or
        # first seen already raised (the fixture inherits the host's nice).
        changes = [(e['old'], e['new']) for e in events if e['kind'] == 'nice' and e['tid'] == raiser]
        self.assertTrue(new[raiser]['nice'] == raised or changes == [(base, raised)], (new[raiser], changes))
        self.assertEqual(events[0]['process']['nice'], base)
        # A thread created by the raiser starts at the raiser's nice.
        self.assertEqual(new[worker]['nice'], raised)
        self.assertGreater(new[worker]['start_ticks'], 0)
        records = [e for e in events if e['kind'] == 'record']
        self.assertEqual(len(records), 2, records)
        self.assertEqual(records[0]['bytes'], '00' * 184)
        self.assertIsNone(records[0]['donor'])
        self.assertTrue(records[1]['bytes'].startswith('7379633102000000'))
        self.assertEqual(records[1]['donor']['nice'], raised)
        self.assertIn('record+1s', [e['reason'] for e in events if e['kind'] == 'table'])

    def test_host(self):
        self.check([])

    @unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'), 'no container named')
    def test_container(self):
        self.check(['docker', 'exec', '-i', '--user', 'root', os.environ['XSIM_OBSERVER_TEST_CONTAINER']])


if __name__ == '__main__':
    unittest.main()
