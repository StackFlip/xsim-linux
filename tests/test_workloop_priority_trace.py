"""Qualify the strace wrapper before observing original Apple code."""
from contextlib import nullcontext
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from observer_fixture import observer_prefix
from tools.trace_workloop_priority import attach_command, command
ROOT = Path(__file__).resolve().parents[1]
SIGNALS = '''#include <sys/prctl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int sig){(void)sig;handled++;}
static int traced(void){char line[256];FILE *f=fopen("/proc/self/status","r");int t=0;
while(f && fgets(line,sizeof line,f))if(!strncmp(line,"TracerPid:",10))t=atoi(line+10);
if(f)fclose(f);return t;}
int main(int argc,char **argv){(void)argv;
if(prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0))return 20;
if(argc>1){FILE *ready=fopen(argv[2],"w");if(!ready)return 21;fclose(ready);}
if(argc>1)for(int i=0;i<1000 && !traced();i++)usleep(10000);
signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
raise(SIGRTMIN+1);raise(SIGTRAP);if(handled!=2)return 19;
setpriority(PRIO_PROCESS,0,19);__builtin_trap();}
'''


class PriorityTraceTests(unittest.TestCase):
    def build(self, directory):
        source = directory / 'fixture.c'
        source.write_text('#include <stdlib.h>\n' + SIGNALS)
        binary = directory / 'fixture'
        subprocess.run(['cc', '-static', str(source), '-o', str(binary)], check=True)
        return binary

    def check(self, trace):
        text = trace.read_text()
        for item in ['SIGRT', 'SIGTRAP', 'SIGILL', 'setpriority(PRIO_PROCESS, 0, 19)']:
            self.assertIn(item, text)

    def test_ordinary_signals_then_fault(self):
        with nullcontext(tempfile.mkdtemp(prefix='priority-', dir=Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large')).resolve())) as tmp:
            directory = Path(tmp).resolve()
            binary = self.build(directory)
            trace = directory / 'trace'
            result = subprocess.run([*observer_prefix(), *command(trace, [str(binary)])], capture_output=True, timeout=10)
            self.assertIn(result.returncode, [-4, 132])
            self.check(trace)

    def test_attach_ordinary_signals_then_fault(self):
        with nullcontext(tempfile.mkdtemp(prefix='priority-', dir=Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large')).resolve())) as tmp:
            directory = Path(tmp).resolve()
            binary = self.build(directory)
            trace = directory / 'trace'
            attach = shlex.join(attach_command(trace, '"$child"', 10)).replace("'\"$child\"'", '"$child"')
            script = f'{shlex.quote(str(binary))} wait {shlex.quote(str(directory / 'ready'))} & child=$!; while ! test -f {shlex.quote(str(directory / 'ready'))}; do sleep .01; done; {attach}; wait "$child"; echo child=$?'
            result = subprocess.run([*observer_prefix(), 'sh', '-c', script], capture_output=True, text=True, timeout=20)
            (directory / 'attach.stderr').write_text(result.stderr)
            (directory / 'attach.stdout').write_text(result.stdout)
            self.assertNotIn('Operation not permitted', result.stderr)
            self.assertIn('child=132', result.stdout, result.stderr)
            self.check(trace)
