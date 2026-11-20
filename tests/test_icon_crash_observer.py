"""Rule 10 qualification of the icon crash observer on a synthetic host program.

The fixture raises the run's ordinary signals (SIGRTMIN+1 and a breakpoint
trap), reaches the observer's breakpoint, then faults twice: its own SIGSEGV
handler absorbs the first fault (as Darling's handler may) and the repeated
access kills it. The observer must record the throw and both faults with the
faulting address, deliver every signal, and leave the natural SIGSEGV exit.
"""
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import tempfile
import time
import unittest

from tools import icon_crash_launch_observer as launch
from tools.icon_crash_observer import frame_chain, mapping_of
from observer_fixture import observer_prefix, observer_path, signal_status, disable_fixture_core_reports

FIXTURE = r'''
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile int handled;
static void handler(int s) {handled++;}
static void segv(int s) {static const char m[]="segv-handled\n"; write(1,m,sizeof m-1); signal(SIGSEGV,SIG_DFL);}
__attribute__((noinline)) void fixture_throw(void *obj) {asm volatile("" : : "r"(obj));}
__attribute__((noinline)) void fixture_fault(void) {*(volatile int *)0x10=1;}
static char probe_buffer[64];
__attribute__((noinline)) long fixture_probe(void *p, long n) {asm volatile("" : : "r"(p), "r"(n)); return n+1;}
int main(int argc,char **argv) {
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler); signal(SIGTRAP,handler); signal(SIGSEGV,segv);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK)) usleep(10000);
 raise(SIGRTMIN+1); asm volatile("int3"); fixture_probe(probe_buffer,77); fixture_throw(0);
 printf("handled=%d\n",handled);fflush(stdout);
 fixture_fault();
 return 0;
}
'''


class UnitTests(unittest.TestCase):
    def test_frame_chain_and_mapping(self):
        raw = bytearray(0x400)
        base = 0x1000
        memory = lambda p, n: bytes(raw[p - base:p - base + n])
        struct.pack_into('<Q', raw, 0x00, 0xaaaa)            # [rsp] return candidate
        struct.pack_into('<QQ', raw, 0x40, base + 0x80, 0xbbbb)
        struct.pack_into('<QQ', raw, 0x80, 0, 0xcccc)         # outermost: prev 0 stops
        frames = frame_chain(memory, 0x5555, base, base + 0x40)
        self.assertEqual([f.get('pc') for f in frames], [0x5555, 0xaaaa, 0xbbbb, 0xcccc])
        maps = '1000-2000 r-xp 00004000 00:00 1 /x/libfoo.dylib\n3000-4000 rw-p 00000000 00:00 0 '
        self.assertEqual(mapping_of(maps, 0x1010)['file_offset'], 0x4010)
        self.assertEqual(mapping_of(maps, 0x3000)['path'], '')
        self.assertIsNone(mapping_of(maps, 0x9000))

    def test_pick_skips_seen_traced_and_unmapped(self):
        rows = [dict(pid=1, starttime='5', tracer_pid=0), dict(pid=2, starttime='6', tracer_pid=9),
                dict(pid=3, starttime='7', tracer_pid=0), dict(pid=4, starttime='8', tracer_pid=0)]
        maps = {1: '', 3: 'x', 4: '100000-130000 r-xp 00004000 00:00 1 /r/libobjc.A.dylib'}
        def read(pid):
            if pid == 3:
                raise OSError('gone')
            return maps[pid]
        self.assertEqual(launch.pick(set(), rows, read)[0]['pid'], 4)
        self.assertIsNone(launch.pick({(4, '8')}, rows, read))
        probe = [dict(name='p', module='/libxpc.dylib', vm=0x10)]
        self.assertIsNone(launch.pick(set(), rows, read, probe))   # module not mapped
        maps[4] += '\n200000-210000 r-xp 00004000 00:00 1 /r/usr/lib/system/libxpc.dylib'
        row, address, resolved = launch.pick(set(), rows, read, probe)
        self.assertEqual((row['pid'], resolved[0]['address'], resolved[0]['name']), (4, 0x200010, 'p'))

    def test_module_address(self):
        maps = ('100000-101000 r--p 00000000 00:00 1 /r/libxpc.dylib\n'
                '101000-130000 r-xp 00005000 00:00 1 /r/libxpc.dylib')
        self.assertEqual(launch.module_address(maps, '/libxpc.dylib', 0x18c86), 0x101000 + 0x18c86 + 0x4000 - 0x5000)
        self.assertIsNone(launch.module_address(maps, '/libxpc.dylib', 0x40000))
        self.assertEqual(len(launch.PROBES), 4)


class SyntheticAttachTests(unittest.TestCase):
    """XSIM_CRASH_QUALIFY_CONTAINER/ROOT run fixture, gdb and a frozen observer
    copy inside the lifetime container (its own gdb), from a directory the
    container shares with the host; otherwise the host backend is used."""
    def test_throw_then_absorbed_and_fatal_faults(self):
        container = os.environ.get('XSIM_CRASH_QUALIFY_CONTAINER')
        staged = os.environ.get('XSIM_CRASH_QUALIFY_ROOT')
        if container:
            work = Path(staged) / 'qualify'
            work.mkdir(exist_ok=True)
            saved = Path(tempfile.mkdtemp(prefix='icon-crash-', dir=work))
            def prefix_for(env=None):
                args = ['docker', 'exec', '--user', 'root']
                for key, value in dict(PYTHONPATH=staged, **(env or {})).items():
                    args += ['--env', key + '=' + value]
                return args + [container]
            script = str(Path(staged) / 'tools/icon_crash_observer.py')
            status = 128 + signal.SIGSEGV
        else:
            saved = Path(tempfile.mkdtemp(prefix='icon-crash-'))
            prefix_for = lambda env=None: observer_prefix(environment=env)
            script = observer_path('tools/icon_crash_observer.py')
            status = signal_status(signal.SIGSEGV)
        source, binary = saved / 'fixture.c', saved / 'fixture'
        ready, go = saved / 'ready', saved / 'go'
        source.write_text(FIXTURE)
        subprocess.run(['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer', '-no-pie',
                        '-o', str(binary), str(source)], check=True)
        nm = subprocess.check_output(['nm', str(binary)], text=True)
        addr = int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' fixture_throw')), 16)
        probe_at = int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' fixture_probe')), 16)
        buffer = int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' probe_buffer')), 16)
        fault = int(next(l.split()[0] for l in nm.splitlines() if l.endswith(' fixture_fault')), 16)
        prefix = prefix_for()
        with (saved / 'stdout').open('w') as out:
            p = subprocess.Popen(prefix + [str(binary), str(ready), str(go)], stdout=out,
                                 preexec_fn=disable_fixture_core_reports)
        try:
            end = time.monotonic() + 8
            while not ready.exists() and time.monotonic() < end:
                time.sleep(.02)
            pid = ready.read_text()
            stat = subprocess.check_output(prefix + ['cat', '/proc/%s/stat' % pid], text=True)
            cfg = dict(starttime=stat[stat.rindex(')') + 2:].split()[19], breakpoint=addr,
                       fixture_go=str(go), output=str(saved / 'capture.json'), max_events=12,
                       probes=[dict(name='entry', address=probe_at, map_register='rdi',
                                    qwords={'return_address': '$rsp'})])
            argv = prefix_for({'XSIM_CRASH_CONFIG': json.dumps(cfg)}) + \
                ['gdb', '-q', '-nx', '-batch', '-p', pid, '-x', script]
            result = subprocess.run(argv, capture_output=True, text=True, timeout=40)
            (saved / 'gdb.stdout').write_text(result.stdout)
            (saved / 'gdb.stderr').write_text(result.stderr)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads((saved / 'capture.json').read_text())
            kinds = [e['kind'] for e in data['events']]
            self.assertEqual(kinds, ['throw', 'SIGSEGV', 'SIGSEGV'], data.get('error'))
            self.assertEqual(data['passed_traps'], 1)
            hits = data['probe_hits']
            self.assertEqual([h['name'] for h in hits], ['entry'])
            self.assertEqual((hits[0]['registers']['rdi'], hits[0]['registers']['rsi']), (buffer, 77))
            self.assertTrue(hits[0]['mapping']['path'].endswith('/fixture') and 'w' in hits[0]['mapping']['perms'])
            self.assertTrue(isinstance(hits[0]['return_address'], int) and hits[0]['return_address'] > 0x400000)
            for event in data['events'][1:]:
                self.assertEqual(event['signal']['addr'], 0x10)
                self.assertEqual(event['signal']['code'], 1)   # SEGV_MAPERR
                self.assertTrue(fault <= event['registers']['rip'] < fault + 64)
                self.assertTrue(any(f.get('mapping') and f['mapping']['path'].endswith('/fixture')
                                    for f in event['frames'][1:]))
            self.assertEqual(data['end'], 'exited')
            self.assertRegex(data['exit_signal'], 'SIGSEGV|= 11')
            p.wait(timeout=5)
            self.assertEqual(p.returncode, status)
            text = (saved / 'stdout').read_text()
            self.assertIn('handled=2', text)
            self.assertIn('segv-handled', text)
            print('ICON_CRASH_QUALIFICATION ' + str(saved), flush=True)
        finally:
            if p.poll() is None:
                subprocess.run(prefix + ['kill', '-KILL', pid], check=False)
                p.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
