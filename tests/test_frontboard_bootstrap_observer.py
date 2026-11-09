"""Host-only qualification of the exact rotating observer and renderer."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

from tools import observe_frontboard_bootstrap as observer
from tools import run_frontboard_bootstrap_observer as launcher

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
static unsigned char manager[256], process[512], block_data[64], request_data[64];
static volatile sig_atomic_t handled, early, block_started, resume_worker;
static char *release;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned char decoy[64];
unsigned char buckets[480]; unsigned int pool=2, constrained=1;
void handler(int s) { handled++; }
#define STAGE(n,body) __asm__(".text\n.global " #n "_fn\n" #n "_fn:\n push %rbx\n push %r12\n push %r14\n" body "\n.global " #n "\n" #n ":\n nop\n pop %r14\n pop %r12\n pop %rbx\n ret\n"); extern void n##_fn(void*,void*,void*);
STAGE(constructor,"mov %rdi,%rbx\n mov %rsi,%rax")
STAGE(enqueue,"mov %rdx,%r12")
STAGE(enqueue_return,"nop")
STAGE(wq_entry,"nop")
STAGE(wq_return,"mov %rdi,%rbx\n mov %rsi,%r14\n xor %eax,%eax")
STAGE(block,"nop")
STAGE(manager_return,"mov %rdi,%rbx")
STAGE(bootstrap,"nop")
STAGE(recursive_return,"mov %rdi,%r14")
STAGE(body,"nop")
STAGE(request,"nop")
STAGE(execute_call,"nop")
STAGE(rbs_execute,"nop")
STAGE(rbs_connection,"mov %rdi,%rdx")
static void *worker(void *arg) {
  block_fn(decoy,0,0);
  block_fn(block_data,0,0);
  if(early){block_started=1;while(!resume_worker)usleep(1000);}
  pthread_mutex_lock(&lock);pthread_mutex_unlock(&lock);
  manager_return_fn(block_data,0,0);bootstrap_fn(process,0,0);
  recursive_return_fn(process,0,0);body_fn(process,0,0);
  request_fn(request_data,0,0);execute_call_fn(request_data,0,0);
  rbs_execute_fn(request_data,0,0);rbs_connection_fn(request_data,0,0);
  return 0;
}
int main(int argc,char **argv) {
  alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
  signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
  *(void**)(block_data+0x20)=manager;*(void**)(block_data+0x28)=process;
  *(void**)(block_data+0x10)=block_fn;
  release=argv[3];FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
  while(access(argv[2],F_OK))usleep(10000);
  raise(SIGRTMIN+1);__asm__("int3");
  printf("handled=%d\n",handled);fflush(stdout);
  if(argv[4][0]=='f')*(volatile int*)0=1;
  constructor_fn(manager,process,0);enqueue_fn(manager,process,block_data);
  if(argv[4][0]=='e'){early=1;pthread_t t;pthread_create(&t,0,worker,0);while(!block_started)usleep(1000);enqueue_return_fn(manager,process,block_data);resume_worker=1;pthread_join(t,0);goto finished;}
  enqueue_return_fn(manager,process,block_data);
  wq_entry_fn((void*)1,(void*)0x80000015,0);wq_return_fn((void*)1,(void*)0x80000015,0);
  int held=argv[4][0]=='h';if(held)pthread_mutex_lock(&lock);
  if(argv[4][0]=='s')while(access(release,F_OK))usleep(10000);
  else { pthread_t thread;pthread_create(&thread,0,worker,&held);if(held){while(access(release,F_OK))usleep(10000);pthread_mutex_unlock(&lock);}pthread_join(thread,0); }
finished:
  puts("continued");fflush(stdout);*(volatile int*)0=1;
}
'''


class FrontboardBootstrapTests(unittest.TestCase):
    def test_launcher_rejects_missing_receipt_before_handoff(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError): launcher.capture(d, str(Path(d)/'absent.json'))
            self.assertEqual(list(Path(d).iterdir()), [])
        self.assertIn(str(ROOT/'tools/observe_frontboard_bootstrap.py'), launcher.inputs()['observers'])

    def test_portable_receipt_checks_hashes_and_complete_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); receipt=root/'receipt.json'
            for suffix, text in [('stdout',''),('stderr','Ran 1 test in 0.010s\n\nOK\n')]:
                receipt.with_suffix('.'+suffix).write_text(text)
            inputs={role:{p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}
                    for role,paths in launcher.inputs().items()}
            finished=time.time()
            record=dict(contract='suite-v1',completed=True,successful=True,inputs=inputs,
                        used_inputs=sorted(p for group in inputs.values() for p in group),
                        tests_run=1,failures=0,errors=0,skips=0,unexpected_successes=0,exit_code=0,
                        started_unix_time=finished-.01,finished_unix_time=finished,elapsed_seconds=.01,
                        command=['python3','-m','unittest','test_frontboard_bootstrap_observer'])
            for name in ('stdout','stderr'):
                record[name]='/old/mount/'+name
                record[name+'_sha256']=hashlib.sha256(receipt.with_suffix('.'+name).read_bytes()).hexdigest()
            receipt.write_text(json.dumps(record));launcher.validate_portable(receipt)
            record['skips']=1;receipt.write_text(json.dumps(record))
            with self.assertRaises(ValueError):launcher.validate_portable(receipt)
            record['skips']=0
            key=next(iter(record['inputs']['observers']))
            record['inputs']['observers'][key]='0'*64;receipt.write_text(json.dumps(record))
            with self.assertRaises(ValueError):launcher.validate_portable(receipt)

    def test_full_chain_new_thread_and_signals(self): self.qualify('chain')
    def test_block_before_enqueue_return(self): self.qualify('early')
    def test_workqueue_capture(self): self.qualify('queue')
    def test_held_lock_bound(self): self.qualify('held')
    def test_skipped_callback_bound(self): self.qualify('skipped')
    def test_fault_before_stages(self): self.qualify('fault')
    def test_wrong_hash_refused(self): self.qualify('wrong')

    def qualify(self, mode):
        base=Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE',ROOT/'.cache/large'))
        base.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(prefix='bootstrap-'+mode+'-',dir=base)).resolve()
        src,binary=d/'fixture.c',d/'fixture'
        src.write_text(SOURCE)
        # PIE deliberately exercises relocation. No container fallback permitted.
        build=['gcc','-pthread','-g','-O0','-fno-omit-frame-pointer','-fPIE','-pie',str(src),'-o',str(binary)]
        built=subprocess.run(build,capture_output=True,text=True)
        self.assertEqual(built.returncode,0,built.stderr)
        symbols={r.split()[2]:int(r.split()[0],16) for r in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(r.split())==3}
        ready,go,release=d/'ready',d/'go',d/'release'
        target=subprocess.Popen([str(binary),str(ready),str(go),str(release),mode],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        start=time.monotonic()
        try:
            while not ready.exists() and time.monotonic()-start<5: time.sleep(.01)
            self.assertTrue(ready.exists())
            root=Path('/proc')/str(target.pid)
            cfg=dict(pid=target.pid,starttime=(root/'stat').read_text().rsplit(')',1)[1].split()[19],
                cmdline_hex=(root/'cmdline').read_bytes().hex(),go=str(go),bracket_seconds=2,total_seconds=8,
                images={'fixture':dict(suffix=str(binary),sha256='0'*64 if mode=='wrong' else hashlib.sha256(binary.read_bytes()).hexdigest())},
                sites={name:dict(image='fixture',vm=symbols[name]) for name in observer.SITES})
            if mode=='queue':
                cfg['sites'].update({n:dict(image='fixture',vm=symbols[n]) for n in ('wq_entry','wq_return')})
                cfg['workqueue']=dict(image='fixture',buckets=symbols['buckets'],pool=symbols['pool'],constrained=symbols['constrained'])
            script=d/'observer.gdb';script.write_text(observer.render(cfg))
            cmd=['gdb','-q','-nx','-batch','-p',str(target.pid),'-x',str(script)]
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
            (d/'stdout').write_text(result.stdout);(d/'stderr').write_text(result.stderr)
            row=json.loads(next(l.split(' ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_BOOTSTRAP_RESULT ')))
            (d/'receipt.json').write_text(json.dumps(dict(command=cmd,exit_code=result.returncode,elapsed_seconds=time.monotonic()-start,fixture_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                input_sha256={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for paths in launcher.inputs().values() for p in paths},result=row),indent=2))
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('detach',row)
            self.assertEqual((root/'status').read_text().split('TracerPid:')[1].split()[0],'0') if root.exists() else None
            release.touch();go.touch()
            out,err=target.communicate(timeout=5)
            (d/'target.stdout').write_text(out);(d/'target.stderr').write_text(err)
            (d/'target-exit.json').write_text(json.dumps(dict(exit_code=target.returncode)))
            self.assertEqual(target.returncode,-signal.SIGSEGV)
            self.assertIn('handled=2',out)
            if mode=='wrong':
                self.assertEqual(row['outcome'],'observer-error');self.assertFalse(row['events'])
                return
            if mode=='fault':
                self.assertEqual(row['outcome'],'fault-observed');self.assertEqual(row['detach_signal'],'SIGSEGV')
                return
            self.assertEqual(row['max_active'],4)
            stages=[r for r in row['events'] if r.get('joined') and not r['name'].startswith('wq_')]
            if mode=='queue':
                calls=[r for r in row['events'] if r['name'].startswith('wq_')]
                self.assertEqual([r['name'] for r in calls],['wq_entry','wq_return'])
                self.assertEqual(calls[1]['result'],0)
                self.assertEqual(calls[1]['priority'],0x80000015)
                self.assertEqual(calls[1]['fields']['workqueue']['pool'],2)
            self.assertEqual(stages[0]['name'],'constructor')
            self.assertNotEqual(row['validations']['constructor']['slide'],0)
            enqueue=stages[1]
            self.assertEqual(enqueue['block_process'],enqueue['fields']['process'])
            self.assertEqual(enqueue['block_manager'],enqueue['fields']['manager'])
            self.assertEqual(enqueue['fields']['recursive_lock_raw'],'00'*8)
            self.assertTrue(all(r['success'] for r in row['coverage']))
            if mode in ('chain','queue','early'):
                self.assertEqual(row['outcome'],'rbs-connection-reached',row)
                expected=list(observer.SITES)
                if mode=='early': expected[2:4]=['block','enqueue_return']
                self.assertEqual([r['name'] for r in stages],expected)
                self.assertGreater(len({r['tid'] for r in row['coverage']}),1)
            else:
                self.assertEqual(row['outcome'],'bounded-interrupt',row)
                self.assertLess(row['elapsed_seconds'],7)
                self.assertEqual(stages[-1]['name'],'block' if mode=='held' else 'enqueue_return')
                self.assertTrue(row['snapshot']['threads']);self.assertFalse(row['snapshot']['truncated'])
                self.assertTrue(all(len(t['frames'])<=24 for t in row['snapshot']['threads']))
            self.assertIn('continued',out)
        finally:
            if target.poll() is None:target.kill()
            target.communicate()
