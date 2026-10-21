"""Rule-10 fixture for tools/sample_workloop_notes.py.

A synthetic host program holds a 64-pointer loop table and two 9088-byte
loops laid out as native/workloop.c. It registers a sync-IPC note on the
first loop, takes SIGRTMIN+1 and a breakpoint trap, registers the same ident
on the second loop, removes the first note, clears the second slot, then
faults. The reader must report both loops, the ident on two loops, the
registered flags and the cleared slot, ignore an ordinary note, and must not
change how the program ends. With XSIM_OBSERVER_TEST_CONTAINER set, the same
fixture also runs inside that container.
"""
import json
import os
from pathlib import Path
import signal
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / 'tools/sample_workloop_notes.py'
PROGRAM = r'''
import ctypes,os,signal,struct,time
libc=ctypes.CDLL(None,use_errno=True)
libc.prctl(0x59616d61,ctypes.c_ulong(-1),0,0,0)  # PR_SET_PTRACER_ANY for a sibling reader
table=(ctypes.c_uint64*64)()
loops=[ctypes.create_string_buffer(9088) for _ in range(2)]
seen=[]
signal.signal(signal.SIGRTMIN+1,lambda n,f:seen.append(n))
signal.signal(signal.SIGTRAP,lambda n,f:seen.append(n))
def put(buf,offset,fmt,*values):
    data=struct.pack(fmt,*values);ctypes.memmove(ctypes.addressof(buf)+offset,data,len(data))
def note(buf,slot,used,ident,filt,fflags):
    base=56+slot*104;put(buf,base,'<i',used);put(buf,base+32,'<QhH',ident,filt,0x9);put(buf,base+56,'<I',fflags)
for n,buf in enumerate(loops):put(buf,0,'<Q',0xabc1+n);put(buf,20,'<i',1);put(buf,32,'<II',0,0x500+n)
print('%d %d'%(ctypes.addressof(table),os.getpid()),flush=True)  # PID in the caller's namespace
time.sleep(0.5)
table[0]=ctypes.addressof(loops[0]);table[3]=ctypes.addressof(loops[1])
time.sleep(0.3)
note(loops[0],5,1,99,-8,0)                     # ordinary Mach-port note: ignored
note(loops[0],0,1,77,-17,0x80000100);put(loops[0],0x2378,'<ii',1,4242)
time.sleep(0.3)
os.kill(os.getpid(),signal.SIGRTMIN+1);os.kill(os.getpid(),signal.SIGTRAP)
note(loops[1],2,1,77,-17,0x80000100);put(loops[1],0x2378,'<ii',1,4343)
time.sleep(0.3)
note(loops[0],0,0,0,0,0)
time.sleep(0.3)
table[3]=0
time.sleep(0.3)
assert seen==[signal.SIGRTMIN+1,signal.SIGTRAP],seen
ctypes.string_at(0)
'''


def run_fixture(prefix):
    child = subprocess.Popen(prefix + ['python3', '-B', '-c', PROGRAM], stdout=subprocess.PIPE, text=True)
    try:
        address, pid = (int(x) for x in child.stdout.readline().split())
        start = subprocess.run(prefix + ['cat', '/proc/%d/stat' % pid], capture_output=True, text=True,
                               check=True).stdout
        start = start[start.rindex(')') + 2:].split()[19]
        sampled = subprocess.run(prefix + ['python3', '-B', '-c', READER.read_text(), str(pid), start,
                                           '10', '0.005', hex(address)], capture_output=True, text=True, timeout=30)
        code = child.wait(timeout=30)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stdout.close()
    return code, sampled, [json.loads(line) for line in sampled.stdout.splitlines()]


class SampleWorkloopNotesTest(unittest.TestCase):
    def check(self, prefix):
        code, sampled, events = run_fixture(prefix)
        self.assertEqual(sampled.returncode, 0, sampled.stderr)
        # docker exec reports a signal death as 128 + signal
        self.assertIn(code, (-signal.SIGSEGV, 128 + signal.SIGSEGV))
        self.assertEqual(events[0]['kind'], 'start')
        end = events[-1]
        self.assertEqual((end['kind'], end['reason'], end['errors']), ('end', 'exit', 0))
        self.assertEqual(end['idents_on_several_loops'], {'77': ['0xabc1', '0xabc2']})
        self.assertEqual(sorted(end['registered_loops']), ['0xabc1', '0xabc2'])
        self.assertEqual(sorted((n['loop'], n['ident']) for n in end['sync_notes']), [('0xabc1', 77), ('0xabc2', 77)])
        first = {n['loop']: n['first'] for n in end['sync_notes']}
        self.assertLess(first['0xabc1'], first['0xabc2'])
        loops = [e for e in events if e['kind'] == 'loop']
        self.assertEqual({(e['slot'], e['id']) for e in loops}, {(0, '0xabc1'), (3, '0xabc2')})
        self.assertTrue(any(e['id'] == '0xabc2' and e['servicer_tid'] == 4343 and e['sync_notes'] == [dict(slot=2, ident=77, flags=9, fflags='0x80000100')] for e in loops))
        self.assertTrue(any(e['id'] == '0xabc1' and e['sync_ipc_registered'] == 1 and e['sync_notes'] == [] for e in loops))
        self.assertEqual([(e['slot'], e['last']['id']) for e in events if e['kind'] == 'gone'], [(3, '0xabc2')])

    def test_host(self):
        self.check([])

    @unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER'), 'no container named')
    def test_container(self):
        self.check(['docker', 'exec', '-i', '--user', 'root', os.environ['XSIM_OBSERVER_TEST_CONTAINER']])


if __name__ == '__main__':
    unittest.main()
