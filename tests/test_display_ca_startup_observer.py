"""Rule-10 qualification of the display CA sites on a synthetic host program."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DisplayCAStartupObserverTests(unittest.TestCase):
    def test_checkin_success_failure_signals_fault_and_detach(self):
        from tools.observe_display_ca_startup import SITES
        from tools.observe_logger_reader import render_script
        self.assertIsNotNone(shutil.which('gcc'))
        # Explicit selection permits the owner to run the exact fixture in its
        # live container, independently of whether the host has gdb installed.
        container = os.environ.get('XSIM_DISPLAY_CA_TEST_CONTAINER') or os.environ.get('XSIM_OBSERVER_TEST_CONTAINER')
        prefix = ['docker', 'exec', '--user', 'root', container] if container else []
        if not prefix and not shutil.which('gdb'):
            prefix = ['docker', 'exec', '--user', 'root', 'xsim-display']
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='display-ca-observer-') as tmp:
            directory = Path(tmp).resolve()
            source, binary = directory / 'fixture.c', directory / 'fixture'
            ready, go, script = directory / 'ready', directory / 'go', directory / 'observer.gdb'
            ordinary = [name for name in SITES if name not in ('ca_checkin_entry', 'ca_checkin_result')]
            markers = ''.join('__asm__(".text\\n.globl fixture_%s\\nfixture_%s:\\nmov $%d, %%eax\\n.globl marker_%s\\nmarker_%s:\\nnop\\nret\\n");\nint fixture_%s(void);\n' % (name, name, i + 1, name, name, name)
                              for i, name in enumerate(ordinary))
            source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int value) { handled++; }
__asm__(".text\n.globl fixture_checkin\nfixture_checkin:\n"
        ".globl marker_ca_checkin_entry\nmarker_ca_checkin_entry:\nnop\n"
        "test %ecx,%ecx\njz 1f\nmovl $0,(%rdx)\nmov $1102,%eax\njmp 2f\n"
        "1: movl $1799,(%rdx)\nxor %eax,%eax\n"
        "2: .globl marker_ca_checkin_result\nmarker_ca_checkin_result:\nnop\nret\n");
int fixture_checkin(unsigned, const char *, unsigned *, unsigned);
''' + markers + r'''
int main(int argc,char **argv) {
    prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
    signal(SIGRTMIN+1,handler); signal(SIGUSR1,handler);
    FILE *f=fopen(argv[1],"w"); fprintf(f,"%d",getpid()); fclose(f);
    while(access(argv[2],F_OK)) usleep(10000);
    raise(SIGRTMIN+1); raise(SIGUSR1); __asm__ volatile("int3");
    puts("survived-int3");
    unsigned port=0;
    fixture_checkin(84,"com.example.synthetic.render",&port,1);
    fixture_checkin(84,"com.example.synthetic.render",&port,0);
''' + ''.join('fixture_%s();\n' % name for name in ordinary) + r'''
    printf("handled=%d\n",handled); fflush(stdout);
    if(argc>3) raise(SIGINT);
    *(volatile int *)0=1;
}
''')
            built = subprocess.run(['gcc', '-static', '-g', '-O0', '-o', str(binary), str(source)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            target = dict(original_path=str(binary), original_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          text_vm=0, text_file_offset=0, fat_offset=0)
            fixture_sites = {name: [['sym', 'marker_' + name], row[1]] for name, row in SITES.items()}
            render_script(script, fixture_sites, {}, target)
            for bounded in (False, True):
                ready.unlink(missing_ok=True)
                go.unlink(missing_ok=True)
                process = subprocess.Popen(prefix + [str(binary), str(ready), str(go)] + (['interrupt'] if bounded else []),
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    deadline = time.monotonic() + 10
                    while not ready.exists() and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertTrue(ready.exists(), 'fixture did not start')
                    observed = subprocess.run(prefix + ['gdb', '-q', '-nx', '-batch', '-p', ready.read_text(),
                                                       '-ex', 'shell touch ' + str(go), '-x', str(script)],
                                              capture_output=True, text=True, timeout=30)
                    self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                    records = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT ')) for line in observed.stdout.splitlines()
                               if line.startswith('XSIM_LOGGER_RESULT ')]
                    self.assertEqual(len(records), 1, observed.stdout)
                    result = records[0]
                    self.assertEqual(result['outcome'], 'stall-observed' if bounded else 'fault-observed', observed.stdout)
                    self.assertEqual(result['signal'], 'SIGINT' if bounded else 'SIGSEGV')
                    self.assertNotIn('arm_errors', result)
                    self.assertIn('detached', result['detach'].lower())
                    self.assertEqual(set(row['name'] for row in result['sites']), set(SITES))
                    returns = [row['server_lookup'] for row in result['sites'] if row['name'] == 'ca_checkin_result']
                    self.assertEqual([row['result'] for row in returns], [1102, 0])
                    self.assertEqual([row['service_port'] for row in returns], [0, 1799])
                    self.assertTrue(all(row['bootstrap_port'] == 84 and row['service_name'] == 'com.example.synthetic.render' for row in returns))
                    for i, name in enumerate(ordinary):
                        event = next(row for row in result['sites'] if row['name'] == name)
                        self.assertEqual(event['registers']['rax'], i + 1)
                    out, error = process.communicate(timeout=10)
                    self.assertIn('survived-int3', out)
                    self.assertIn('handled=2', out)
                    if os.environ.get('XSIM_DISPLAY_CA_TEST_TRACE'):
                        print(observed.stdout + observed.stderr + out + error)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()


if __name__ == '__main__':
    unittest.main()
