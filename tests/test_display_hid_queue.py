"""Production queue capture with synthetic connection, ordinary signals and fault."""
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from tools.display_hid_queue import configuration
from tools.run_display_home_input import clock
from tests.test_lsd_registration_observer import SOURCE

class QueueTests(unittest.TestCase):
    def test_sites(self):
        cfg=configuration(dict(pid=1,start_ticks='2'))
        self.assertEqual([s['vm'] for s in cfg['stages'].values()],[0x8a358,0x8a3a2,0x8a440,0x7d7d])
        self.assertEqual(len(cfg['initial']),4)
        self.assertTrue(cfg['image'].endswith('/IOKit.framework/Versions/A/IOKit'))

    def test_queue_and_caller_join_signals_fault(self):
        base=Path('/mnt/DATA/xsim-linux-cache/hid-queue-fixtures');base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            d=Path(tmp)
            src=SOURCE[:SOURCE.index('extern void registration')]+r'''
unsigned long connection[57], queue[20], event[16];
extern void exercise(void);
__asm__(".text\n.global exercise\nexercise:\npush %rbx\npush %r12\npush %r14\nmov $connection,%rdi\nmov $event,%rsi\n.global fixture_dispatch\nfixture_dispatch:\nnop\nmov %rdi,%r14\nmov %rsi,%r12\nmov $queue,%rax\n.global fixture_queue\nfixture_queue:\nnop\nxor %rax,%rax\n.global fixture_enqueue\nfixture_enqueue:\nnop\nmov $connection,%rbx\nmov $event,%r14\n.global fixture_caller\nfixture_caller:\nnop\npop %r14\npop %r12\npop %rbx\nret\n");
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 connection[3]=(unsigned long)queue;
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");exercise();
 printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;
}
'''
            (d/'f.c').write_text(src)
            subprocess.run(['cc','-static','-g','-O0','-o',str(d/'f'),str(d/'f.c')],check=True,capture_output=True)
            syms={p[2]:int(p[0],16) for l in subprocess.check_output(['nm',str(d/'f')],text=True).splitlines() if len(p:=l.split())==3}
            cfg=configuration(dict(pid=1,start_ticks='2'))
            image=dict(image=str(d/'f'),sha256=hashlib.sha256((d/'f').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
            cfg.update(image,images={'bk':image},release_path=str(d/'go'))
            for name,s in cfg['stages'].items():s['vm']=syms['fixture_'+name]
            child=subprocess.Popen([str(d/'f'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE)
            try:
                end=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                cfg['pid']=child.pid;cfg.pop('start_ticks')
                (d/'gdb').write_text(clock.engine.render(cfg))
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],capture_output=True,text=True,timeout=15)
                self.assertEqual(r.returncode,0,r.stderr)
                row=json.loads(next(l.split(' ',1)[1] for l in r.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(row['error'],r.stdout);self.assertEqual(row['outcome'],'fault')
                self.assertEqual(len(row['traps']),1);self.assertIn('detached',row['detach'].lower())
                a,b,c,e=row['events'][:4]
                self.assertEqual(a['connection'],b['connection']);self.assertEqual(b['connection'],e['connection'])
                self.assertEqual(a['event'],b['event']);self.assertEqual(b['event'],e['event'])
                self.assertEqual(b['queue'],syms['queue']);self.assertEqual(e['result'],0)
                self.assertEqual(len(bytes.fromhex(a['fields']['bytes'])),456)
                self.assertEqual(len(bytes.fromhex(b['queue_fields']['bytes'])),160)
                out,_=child.communicate(timeout=3);self.assertEqual(out,b'handled=2\n');self.assertEqual(child.returncode,-signal.SIGSEGV)
            finally:
                if child.poll() is None:child.kill();child.wait()
