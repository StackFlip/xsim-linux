"""Offline qualification of the display send-dead observer."""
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

ROOT = Path(__file__).resolve().parents[1]


class DisplaySendDeadObserverTests(unittest.TestCase):
    def test_signals_int3_fault_and_detach(self):
        self.qualify('fault')

    def test_unhandled_int3_detaches(self):
        self.qualify('trap')

    def test_named_shared_library_hardware_sites(self):
        self.qualify('library')

    def qualify(self, case):
        base = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large')).resolve()
        saved = Path(tempfile.mkdtemp(prefix='senddead-' + case + '-', dir=base))
        source, binary, ready, go = [saved / n for n in ('fixture.c', 'fixture', 'ready', 'go')]
        source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>
#ifdef SHARED_FIXTURE
extern void registration(void), senddead_handler(void);
#endif
static volatile sig_atomic_t handled;
static void handler(int s) { handled++; }
__attribute__((noinline)) void fault(void) { *(volatile int *)0 = 1; }
int main(int argc, char **argv) {
 prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
 signal(SIGRTMIN+1, handler);
 if (strcmp(argv[3],"trap")) signal(SIGTRAP, handler);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK)) usleep(10000);
 raise(SIGRTMIN+1);raise(SIGRTMIN+1);
#ifdef SHARED_FIXTURE
 registration();senddead_handler();
#endif
 __asm__ volatile("int3");
 printf("handled=%d\n",handled);fflush(stdout);
 fault();
}
''')
        build = ['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer', '-o', str(binary), str(source)]
        library = saved / 'libsenddead.so'
        if case == 'library':
            libsource = saved / 'library.c'
            libsource.write_text('void registration(void) { __asm__("nop"); }\nvoid senddead_handler(void) { __asm__("nop"); }\n')
            subprocess.run(['gcc','-shared','-fPIC','-g','-o',str(library),str(libsource)],check=True)
            build = ['gcc','-g','-O0','-DSHARED_FIXTURE','-o',str(binary),str(source),'-L'+str(saved),'-lsenddead','-Wl,-rpath,'+str(saved)]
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
            if case == 'library':
                config.update(image=str(library), image_sha256=hashlib.sha256(library.read_bytes()).hexdigest(),
                              sites=[dict(name=n, symbol=n) for n in ('registration','senddead_handler')])
            observe = observer_prefix(environment={'XSIM_SIGNAL_CONFIG': json.dumps(config)}) + [
                'gdb', '-q', '-nx', '-batch', '-p', pid, '-ex', 'shell touch ' + str(go),
                '-x', observer_path('tools/display_senddead_observer.py')]
            tick = time.monotonic()
            result = subprocess.run(observe, capture_output=True, text=True, timeout=25)
            (saved / 'gdb.stdout').write_text(result.stdout)
            (saved / 'gdb.stderr').write_text(result.stderr)
            row = json.loads(next(l.removeprefix('XSIM_SIGNAL_RESULT ') for l in result.stdout.splitlines()
                                  if l.startswith('XSIM_SIGNAL_RESULT ')))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(row['armed_breakpoint_count'], 2 if case == 'library' else 0)
            if case == 'library':
                self.assertEqual([h['name'] for h in row['hits']], ['registration','senddead_handler'])
                self.assertEqual([r['signal'] for r in row['signals']], ['SIGTRAP','SIGSEGV'])
                self.assertIn('handled=3', (saved / 'fixture.stdout').read_text())
            self.assertIn('detached', row['detach'].lower())
            process.wait(timeout=5)
            self.assertEqual(process.returncode, signal_status(signal.SIGTRAP if case == 'trap' else signal.SIGSEGV))
            (saved / 'qualification.json').write_text(json.dumps(dict(passed=True), indent=2) + '\n')
        finally:
            if process.poll() is None:
                if ready.exists():
                    subprocess.run(prefix + ['kill', '-KILL', ready.read_text().strip()], capture_output=True, timeout=5)


if __name__ == '__main__':
    unittest.main()