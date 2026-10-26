"""Exercise the exact observer against signals, a decoy thread and real returns."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix
from test_startup_trap_observer import stop_fixture

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static long object[16];
static void handler(int s) { handled++; }
__attribute__((noinline)) void *getter(void *p, const char *s) { return p; }
__attribute__((noinline)) void *target(void *p, const char *s, void *keys) { return p; }
__attribute__((noinline)) void *following(void *p, const char *s) { return 0; }
static void *decoy(void *p) { return target(object,"allObjectsForKeys:",object); }
__attribute__((noinline)) static void chain(int stall) {
  void *a=getter(object,"stateControl");
  if(stall)while(1)pause();
  pthread_t t;pthread_create(&t,0,decoy,0);pthread_join(t,0);
  void *b=target(a,"allObjectsForKeys:",object);
  void *c=following(b,"installedApplicationWithBundleIdentifier:");
  printf("values=%d,%d\n",b==object,c==0);fflush(stdout);
}
int main(int argc,char **argv) {
  alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
  signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
  FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
  while(access(argv[2],F_OK))usleep(10000);
  raise(SIGRTMIN+1);asm volatile("int3");
  if(argv[3][0]=='f')*(volatile int*)0=1;
  chain(argv[3][0]=='s');printf("handled=%d\n",handled);fflush(stdout);
  *(volatile int*)0=1;
}
'''


class DisplayFrontBoardReturnTests(unittest.TestCase):
    def test_pairing_ignores_decoy_thread_and_preserves_fault(self):
        self.qualify('chain')

    def test_fault_before_getter_is_delivered(self):
        self.qualify('fault')

    def test_bound_detaches_without_inventing_return(self):
        self.qualify('stall')

    def test_wrong_image_refuses_before_arming(self):
        self.qualify('bad-image')

    def qualify(self, mode):
        evidence = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large'))
        evidence.mkdir(parents=True, exist_ok=True)
        d = Path(tempfile.mkdtemp(dir=evidence, prefix='frontboard-return-')).resolve()
        source, binary = d / 'fixture.c', d / 'fixture'
        source.write_text(SOURCE)
        command = ['gcc', '-static', '-pthread', '-g', '-O0', '-fno-omit-frame-pointer',
                   '-no-pie', '-o', str(binary), str(source)]
        built = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(built.returncode, 0, built.stderr)
        symbols = {r.split()[2]: int(r.split()[0], 16) for r in
                   subprocess.check_output(['nm', str(binary)], text=True).splitlines() if len(r.split()) == 3}
        dis = subprocess.check_output(['objdump', '-d', str(binary)], text=True).splitlines()
        calls = {}
        in_chain = False
        for i, line in enumerate(dis):
            if '<chain>:' in line:
                in_chain = True
            elif in_chain and line and not line[0].isspace() and '>:' in line:
                break
            if in_chain and 'call' in line:
                for name in ('getter', 'following'):
                    if '<' + name + '>' in line:
                        calls[name] = (int(line.split(':')[0], 16), int(dis[i + 1].split(':')[0], 16))
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        spec = dict(suffix=str(binary), sha256='0' * 64 if mode == 'bad-image' else digest)
        sites = {name: dict(spec, address=address) for name, address in
                 [('getter_call', calls['getter'][0]), ('getter_return', calls['getter'][1]),
                  ('target_entry', symbols['target']), ('following_call', calls['following'][0]),
                  ('following_return', calls['following'][1])]}
        ready, go = d / 'ready', d / 'go'
        prefix = observer_prefix()
        process = subprocess.Popen(prefix + [str(binary), str(ready), str(go), mode],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            limit = time.monotonic() + 10
            while not ready.exists() and time.monotonic() < limit:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            pid = ready.read_text()
            identity_code = "import pathlib,json; p=pathlib.Path('/proc/" + pid + "');print(json.dumps(dict(starttime=(p/'stat').read_text().rsplit(')',1)[1].split()[19],cmdline_hex=(p/'cmdline').read_bytes().hex())))"
            identity = json.loads(subprocess.check_output(prefix + ['python3', '-c', identity_code], text=True))
            config = dict(identity, sites=sites, return_image=spec, target_selector='allObjectsForKeys:', go=str(go))
            script = ROOT / 'tools/observe_display_frontboard_return.py'
            staged = d / 'tools'
            staged.mkdir()
            for name in ('observe_display_frontboard_return.py', 'observer_mapped_image.py'):
                (staged / name).write_bytes((ROOT / 'tools' / name).read_bytes())
            command = observer_prefix(environment={'XSIM_FRONTBOARD_CONFIG': json.dumps(config)})
            env = dict(os.environ, XSIM_FRONTBOARD_CONFIG=json.dumps(config))
            bound = ['timeout', '--signal=INT', '--kill-after=5', '3'] if mode == 'stall' else []
            locator = str(staged / script.name)
            command += bound + ['gdb', '-q', '-nx', '-batch', '-p', pid, '-x', locator]
            if mode == 'bad-image':
                command += ['-ex', 'shell touch ' + str(go)]
            start = time.monotonic()
            observed = subprocess.run(command, env=env, capture_output=True, text=True, timeout=15)
            (d / 'gdb.stdout').write_text(observed.stdout)
            (d / 'gdb.stderr').write_text(observed.stderr)
            result = json.loads(next(l.split(' ', 1)[1] for l in observed.stdout.splitlines()
                                     if l.startswith('XSIM_FRONTBOARD_RESULT ')))
            (d / 'record.json').write_text(json.dumps(dict(command=command, exit_code=observed.returncode,
                elapsed_seconds=time.monotonic() - start, observer_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),
                fixture_sha256=digest, result=result), indent=2) + '\n')
            self.assertEqual(observed.returncode, 124 if mode == 'stall' else 0, observed.stdout + observed.stderr)
            events = result['events']
            if mode == 'chain':
                self.assertEqual([r['name'] for r in events], ['SIGTRAP', 'getter_call', 'getter_return',
                                 'target_entry', 'target_return', 'following_call', 'following_return'])
                self.assertEqual(result['outcome'], 'following-returned')
                entry, returned = events[3:5]
                self.assertEqual(entry['thread'][1], int(pid))
                self.assertEqual(entry['receiver'], returned['result'])
                self.assertEqual(returned['call'], entry)
                self.assertEqual(events[6]['result'], 0)
                self.assertEqual(events[5]['selector'], 'installedApplicationWithBundleIdentifier:')
                self.assertEqual(len(result['validations']), 6)
            elif mode == 'fault':
                self.assertEqual(result['outcome'], 'fault-observed')
                self.assertEqual(result['detach_signal'], 'SIGSEGV')
                self.assertEqual([r['name'] for r in events], ['SIGTRAP', 'SIGSEGV'])
            elif mode == 'stall':
                self.assertEqual(result['outcome'], 'bounded-interrupt')
                self.assertTrue(result['getter_returned'])
                self.assertNotIn('target_returned', result)
                stop_fixture(process, ready, binary, prefix)
            else:
                self.assertEqual(result['outcome'], 'observer-error')
                self.assertIn('no verified mapped image alias', result['error'])
                self.assertEqual(result['events'], [])
            out, err = process.communicate(timeout=5)
            (d / 'fixture.stdout').write_text(out)
            (d / 'fixture.stderr').write_text(err)
            (d / 'fixture-exit.json').write_text(json.dumps(dict(exit_code=process.returncode)) + '\n')
            if mode in ('chain', 'bad-image'):
                self.assertIn('values=1,1\nhandled=2', out)
            if mode != 'stall':
                self.assertEqual(process.returncode, 128 + signal.SIGSEGV if prefix else -signal.SIGSEGV)
        finally:
            stop_fixture(process, ready, binary, prefix)
            process.communicate()
