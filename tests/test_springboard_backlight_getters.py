"""Qualify four hardware call/return sites without changing code or signals."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix
from test_startup_trap_observer import stop_fixture
from tools.springboard_backlight_getters import render

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static long object[16];
static void handler(int s) { handled++; }
__attribute__((noinline)) void *getter(void *p, const char *selector) { return p; }
__attribute__((noinline)) void chain(void) {
  asm volatile(".global main_call\nmain_call:");
  void *display=getter(object,"mainDisplay");
  asm volatile(".global main_return\nmain_return:");
  asm volatile(".global state_call\nstate_call:");
  void *state=getter(0,"stateControl");
  asm volatile(".global state_return\nstate_return:");
  printf("values=%d,%d\n",display==object,state==0); fflush(stdout);
}
int main(int argc,char **argv) {
  alarm(20); prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
  signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
  FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
  while(access(argv[2],F_OK))usleep(10000);
  raise(SIGRTMIN+1);asm volatile("int3");
  if(argv[3][0]=='s')while(1)pause();
  if(argv[3][0]=='f')*(volatile int*)0=1;
  chain();printf("handled=%d\n",handled);fflush(stdout);
  *(volatile int*)0=1;
}
'''


class SpringBoardBacklightGetterTests(unittest.TestCase):
    def test_hardware_sites_preserve_signals_values_and_fault(self):
        self.qualify('chain')

    def test_fault_before_getters_is_delivered(self):
        self.qualify('fault')

    def test_bound_detaches_live_process(self):
        self.qualify('stall')

    def test_mapped_backing_works_when_host_verification_path_is_unavailable(self):
        self.qualify('mapped-only')

    def test_setup_failure_is_retained_and_detaches(self):
        self.qualify('bad-image')

    def qualify(self, mode):
        prefix = observer_prefix()
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large', prefix='backlight-getters-') as tmp:
            d=Path(tmp).resolve(); source=d/'signals.c'; binary=d/'signals'; source.write_text(SOURCE)
            result=subprocess.run(['gcc','-static','-g','-O0','-fno-omit-frame-pointer','-o',str(binary),str(source)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            nm=subprocess.check_output(['nm',str(binary)],text=True)
            symbols={line.split()[2]:int(line.split()[0],16) for line in nm.splitlines() if len(line.split())==3}
            # Labels surround the original compiler's calls. Test the real
            # instruction boundaries, rather than assuming a call's length.
            dis=subprocess.check_output(['objdump','-d',str(binary)],text=True)
            lines=dis.splitlines(); calls=[]
            in_chain=False
            for i,line in enumerate(lines):
                if '<chain>:' in line:in_chain=True
                elif in_chain and '<getter>' in line and 'call' in line:
                    calls.append((int(line.split(':')[0],16),int(lines[i+1].split(':')[0],16)))
                    if len(calls)==2:break
            self.assertEqual(len(calls),2)
            sites=dict(zip(('mainDisplay_call','mainDisplay_return','stateControl_call','stateControl_return'),[v for pair in calls for v in pair]))
            script=d/'observe.gdb';digest=hashlib.sha256(binary.read_bytes()).hexdigest()
            original = d/'unavailable-host-path' if mode=='mapped-only' else binary
            render(script,str(binary),'0'*64 if mode=='bad-image' else digest,original,sites,text_vm=0x400000,fat_offset=0)
            ready,go=d/'ready',d/'go'
            saved=None
            if os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE'):
                evidence_root=Path(os.environ['XSIM_OBSERVER_FIXTURE_EVIDENCE'])
                evidence_root.mkdir(parents=True,exist_ok=True)
                saved=Path(tempfile.mkdtemp(dir=evidence_root,prefix=f'backlight-getters-{self.id()}-{mode}-'))
                for p in (source,script):shutil.copyfile(p,saved/p.name)
            process=subprocess.Popen(prefix+[str(binary),str(ready),str(go),mode],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+10
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                bound=['timeout','--signal=INT','--kill-after=5','3'] if mode=='stall' else []
                cmd=prefix+bound+['gdb','-q','-nx','-batch','-p',ready.read_text(),'-ex','shell touch '+str(go),'-x',str(script)]
                start=time.monotonic();observed=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
                if saved:
                    (saved/'gdb.stdout').write_text(observed.stdout);(saved/'gdb.stderr').write_text(observed.stderr)
                    (saved/'command.json').write_text(json.dumps(dict(command=cmd,exit_code=observed.returncode,elapsed_seconds=time.monotonic()-start,fixture_sha256=digest,observer_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),template_sha256=hashlib.sha256((ROOT/'tools/bootstrap_logger_observer.gdb.in').read_bytes()).hexdigest()),indent=2)+'\n')
                self.assertEqual(observed.returncode,124 if mode=='stall' else 0,observed.stdout+observed.stderr)
                result=json.loads(next(line.removeprefix('XSIM_LOGGER_RESULT ') for line in observed.stdout.splitlines() if line.startswith('XSIM_LOGGER_RESULT ')))
                self.assertEqual(result.get('armed_breakpoint_count',0),0 if mode=='bad-image' else 4)
                self.assertEqual(len(result['trap_observations']),0 if mode=='bad-image' else 1)
                self.assertTrue(result['preserves_sigtrap'])
                self.assertEqual(len(result.get('mapped_site_validations',{})),0 if mode=='bad-image' else 4)
                if mode in ('chain','mapped-only'):
                    self.assertEqual([x['name'] for x in result['sites']],list(sites))
                    rows=result['sites'];self.assertNotEqual(rows[1]['registers']['rax'],0)
                    self.assertEqual(rows[3]['registers']['rax'],0)
                    self.assertEqual(rows[0]['selector'],'mainDisplay');self.assertEqual(rows[2]['selector'],'stateControl')
                    self.assertEqual(result['outcome'],'sites-observed')
                elif mode=='bad-image':
                    self.assertEqual(result['outcome'],'incomplete')
                    self.assertIn('original image hash mismatch',result['reason'])
                    self.assertIsNone(result['signal'])
                    self.assertIn('detach',result)
                elif mode=='fault':
                    self.assertEqual(result['outcome'],'fault-observed');self.assertEqual(result['signal_delivery_on_detach'],'SIGSEGV')
                else:
                    self.assertEqual(result['outcome'],'stall-observed');self.assertIsNone(process.poll())
                    stop_fixture(process,ready,binary,prefix)
                out,err=process.communicate(timeout=5)
                if saved:
                    (saved/'fixture.stdout').write_text(out);(saved/'fixture.stderr').write_text(err)
                    (saved/'fixture-exit.json').write_text(json.dumps(dict(exit_code=process.returncode))+'\n')
                if mode in ('chain','mapped-only','bad-image'):self.assertIn('values=1,1\nhandled=2',out)
                if mode!='stall':self.assertEqual(process.returncode,128+signal.SIGSEGV if prefix else -signal.SIGSEGV)
            finally:
                if saved:
                    from tools.observe_synthetic_fixture_progress import context
                    (saved/'fixture-before-cleanup.json').write_text(json.dumps(context(process.pid),indent=2)+'\n')
                stop_fixture(process,ready,binary,prefix);cleanup_out,cleanup_err=process.communicate()
                if saved:
                    (saved/'cleanup.stdout').write_text(cleanup_out);(saved/'cleanup.stderr').write_text(cleanup_err)
                    (saved/'cleanup-exit.json').write_text(json.dumps(dict(exit_code=process.returncode))+'\n')
