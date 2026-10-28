"""Qualify the exact observer on real host signals before an Apple attach."""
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


class DaemonShutdownObserverTests(unittest.TestCase):
    def test_signals_int3_fault_and_detach(self):
        self.qualify(False)

    def test_bounded_pending_detaches(self):
        self.qualify(True)

    def qualify(self, bounded):
        repo = Path(__file__).resolve().parents[1]
        base = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', repo / '.cache/large'))
        work = Path(tempfile.mkdtemp(prefix='daemon-shutdown-', dir=base)).resolve()
        source, binary = work / 'fixture.c', work / 'fixture'
        source.write_text(r'''
#include <signal.h>
#include <pthread.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t count;
static void handler(int s) { count++; }
static void *worker(void *unused) { for(;;)usleep(10000); return 0; }
int main(int argc, char **argv) {
 prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
 signal(SIGRTMIN+1,handler); signal(SIGTRAP,handler); signal(SIGTERM,handler);
 pthread_t thread;pthread_create(&thread,0,worker,0);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(10000);
 raise(SIGRTMIN+1); __asm__ volatile("int3"); raise(SIGTERM);
 printf("handled=%d\n",count);fflush(stdout);
 if(argc>3){raise(SIGINT);usleep(100000);}
 *(volatile int *)0=1;
}
''')
        build = ['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer', str(source), '-o', str(binary)]
        compiled = subprocess.run(build, capture_output=True, text=True, timeout=20)
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        prefix = observer_prefix()
        started, ready = work / 'started', work / 'ready'
        with (work / 'fixture.stdout').open('w') as out, (work / 'fixture.stderr').open('w') as err:
            process = subprocess.Popen(prefix + [str(binary), str(started), str(ready)] +
                                       (['bounded'] if bounded else []), stdout=out, stderr=err)
        try:
            deadline = time.monotonic() + 8
            while not started.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(started.exists())
            pid = started.read_text().strip()
            raw = subprocess.check_output(prefix + ['cat', '/proc/' + pid + '/stat'], text=True)
            config = dict(start_ticks=raw[raw.rindex(')') + 2:].split()[19],
                          output=str(work / 'observation.json'), ready=str(ready))
            command = observer_prefix(environment={'XSIM_DAEMON_OBSERVER': json.dumps(config)}) + [
                'gdb', '-nx', '-q', '-batch', '-p', pid, '-x', observer_path('tools/observe_daemon_shutdown.py')]
            tick = time.monotonic()
            observed = subprocess.run(command, capture_output=True, text=True, timeout=20)
            receipt = dict(command=command, exit_code=observed.returncode,
                           stdout=observed.stdout, stderr=observed.stderr,
                           elapsed_seconds=time.monotonic()-tick,
                           build=dict(command=build, exit_code=compiled.returncode,
                                      stdout=compiled.stdout, stderr=compiled.stderr),
                           observer_sha256=hashlib.sha256((repo/'tools/observe_daemon_shutdown.py').read_bytes()).hexdigest())
            (work / 'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
            self.assertEqual(observed.returncode, 0, observed.stderr)
            record = json.loads((work / 'observation.json').read_text())
            self.assertEqual(len(record['initial']['threads']), 2)
            self.assertEqual(record['outcome'], 'bounded-pending' if bounded else 'fault-observed')
            self.assertEqual([r['signal'] for r in record['signals']],
                             ['SIGTRAP', 'SIGTERM', 'SIGINT' if bounded else 'SIGSEGV'])
            self.assertIn('detached', record['detach'].lower())
            process.wait(timeout=5)
            self.assertEqual(process.returncode, signal_status(signal.SIGSEGV))
            self.assertIn('handled=3', (work / 'fixture.stdout').read_text())
            print('DAEMON_OBSERVER_QUALIFIED ' + str(work), flush=True)
        finally:
            if process.poll() is None:
                subprocess.run(prefix + ['kill', '-KILL', started.read_text().strip()],
                               capture_output=True, timeout=5)
                process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
