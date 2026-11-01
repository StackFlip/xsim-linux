"""Qualify the exact signals-only observer and its mapping-based selector."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix, observer_path, signal_status
from tools.bootstrap_signal_target import targets

ROOT = Path(__file__).resolve().parents[1]


class BootstrapSignalObserverTests(unittest.TestCase):
    def test_selector_ignores_its_own_command_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for pid, mapping in ((1, '/usr/bin/python3'), (2, '/RuntimeRoot/usr/libexec/backboardd')):
                p = root / str(pid)
                p.mkdir()
                (p / 'stat').write_text(str(pid) + ' (fixture) S ' + ' '.join(['0'] * 18 + ['123']))
                (p / 'status').write_text('TracerPid:\t0\n')
                (p / 'cmdline').write_bytes(b'python3\0-c\0find /RuntimeRoot/usr/libexec/backboardd')
                (p / 'maps').write_text('400000-401000 r-xp 00000000 00:01 2 ' + mapping + '\n')
            self.assertEqual([r['pid'] for r in targets('/RuntimeRoot/usr/libexec/backboardd', root)], [2])

    def test_signals_int3_fault_and_detach(self):
        self.qualify('fault')

    def test_unhandled_int3_detaches(self):
        self.qualify('trap')

    def test_bounded_interrupt_with_thread_churn(self):
        self.qualify('interrupt')

    def qualify(self, case):
        base = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large')).resolve()
        saved = Path(tempfile.mkdtemp(prefix='signal-' + case + '-', dir=base))
        source, binary, ready, go = [saved / n for n in ('fixture.c', 'fixture', 'ready', 'go')]
        source.write_text(r'''
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int s) { handled++; }
static void *empty(void *p) { return p; }
__attribute__((noinline)) void fault(void) { *(volatile int *)0 = 1; }
int main(int argc, char **argv) {
 prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
 signal(SIGRTMIN+1, handler);
 if (strcmp(argv[3],"trap")) signal(SIGTRAP, handler);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK)) usleep(10000);
 raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
 printf("handled=%d\n",handled);fflush(stdout);
 if (!strcmp(argv[3],"interrupt")) {
  for(int i=0;i<10;i++){pthread_t t;pthread_create(&t,0,empty,0);pthread_join(t,0);}
  raise(SIGINT);usleep(300000);
 }
 fault();
}
''')
        build = ['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer', '-o', str(binary), str(source)]
        compiled = subprocess.run(build, capture_output=True, text=True, timeout=20)
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        prefix = observer_prefix()
        command = prefix + [str(binary), str(ready), str(go), case]
        with (saved / 'fixture.stdout').open('w') as out, (saved / 'fixture.stderr').open('w') as err:
            process = subprocess.Popen(command, stdout=out, stderr=err)
        try:
            until = time.monotonic() + 8
            while not ready.exists() and time.monotonic() < until:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            pid = ready.read_text().strip()
            start = subprocess.check_output(prefix + ['python3', '-c',
                "from pathlib import Path;s=Path('/proc/%s/stat').read_text();print(s[s.rindex(')')+2:].split()[19])" % pid], text=True).strip()
            config = dict(starttime=start)
            observe = observer_prefix(environment={'XSIM_SIGNAL_CONFIG':json.dumps(config)}) + [
                'gdb', '-q', '-nx', '-batch', '-p', pid, '-ex', 'shell touch ' + str(go),
                '-x', observer_path('tools/bootstrap_signal_observer.py')]
            tick = time.monotonic()
            result = subprocess.run(observe, capture_output=True, text=True, timeout=25)
            (saved / 'gdb.stdout').write_text(result.stdout)
            (saved / 'gdb.stderr').write_text(result.stderr)
            row = json.loads(next(l.removeprefix('XSIM_SIGNAL_RESULT ') for l in result.stdout.splitlines()
                                  if l.startswith('XSIM_SIGNAL_RESULT ')))
            record = dict(command=observe, exit_code=result.returncode, elapsed_seconds=time.monotonic()-tick,
                          build=dict(command=build,exit_code=compiled.returncode,stdout=compiled.stdout,stderr=compiled.stderr),
                          observer_sha256=hashlib.sha256((ROOT/'tools/bootstrap_signal_observer.py').read_bytes()).hexdigest(),
                          fixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), result=row)
            (saved / 'record.json').write_text(json.dumps(record,indent=2)+'\n')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(row['armed_breakpoint_count'], 0)
            self.assertEqual(row['outcome'], 'bounded-interrupt' if case == 'interrupt' else 'fault-observed', row)
            self.assertIn('detached', row['detach'].lower())
            self.assertEqual([r['signal'] for r in row['signals']],
                             ['SIGTRAP','SIGSEGV'] if case == 'fault' else ['SIGTRAP'])
            for snapshot in row['signals']:
                self.assertEqual(snapshot['thread'][0], int(pid))
                self.assertEqual(snapshot['image']['sha256'], hashlib.sha256(binary.read_bytes()).hexdigest())
                # map_files needs host privileges; the helper also authenticates the
                # same mapped inode through the target's /proc/<pid>/root view.
                self.assertTrue(any(snapshot['image']['hash_source'].startswith(f'/proc/{pid}/{route}/')
                                    for route in ('map_files', 'root')), snapshot['image'])
                self.assertIn('#0', snapshot['backtrace'])
            process.wait(timeout=5)
            self.assertEqual(process.returncode, signal_status(signal.SIGTRAP if case == 'trap' else signal.SIGSEGV))
            if case != 'trap':
                self.assertIn('handled=3', (saved/'fixture.stdout').read_text())
            (saved/'qualification.json').write_text(json.dumps(dict(passed=True,**record),indent=2)+'\n')
            print('SIGNAL_QUALIFICATION '+str(saved),flush=True)
        finally:
            if process.poll() is None:
                if ready.exists():
                    subprocess.run(prefix+['kill','-KILL',ready.read_text().strip()],capture_output=True,timeout=5)
                process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
