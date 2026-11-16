"""Exercise the clock stages, signal forwarding and pending-fault detach."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from tools import run_display_minutetimer as clock
from tests import test_lsd_registration_observer as engine

SOURCE = engine.SOURCE[:engine.SOURCE.index('extern void registration')] + r'''
unsigned long timer[5]={777,2,3,4,5}, deadline=12345678, wall=9;
unsigned long aggregator[1200]={0};
extern void exercise(void);
__asm__(".text\n.global exercise\nexercise:\npush %rbp\nmov %rsp,%rbp\npush %r12\npush %r14\nsub $256,%rsp\nmov $wall,%r12\nmov $deadline,%r14\nmovq $60,-176(%rbp)\nmovq $10,-168(%rbp)\nmovq $12345,-136(%rbp)\n.global fixture_deadline\nfixture_deadline:\nnop\nmov $timer,%rdi\nmov $3,%rsi\nmov deadline,%rdx\nxor %rcx,%rcx\ncall fixture_arm\n.global fixture_arm_return\nfixture_arm_return:\nnop\nmov $timer,%rsi\nmov $40,%rdx\nmov $timer,%rcx\ncall fixture_cf_delivery\nmov $timer,%rdi\ncall fixture_on_timer\nmov $aggregator,%rdi\nmov $wall,%rdx\ncall fixture_update_items\nadd $256,%rsp\npop %r14\npop %r12\nleave\nret\n.global fixture_arm\nfixture_arm:\nnop\nxor %rax,%rax\nret\n.global fixture_cf_delivery\nfixture_cf_delivery:\nnop\nret\n.global fixture_on_timer\nfixture_on_timer:\nnop\nret\n.global fixture_update_items\nfixture_update_items:\nnop\nret\n");
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");exercise();
 printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;
}
'''

class MinuteTimerTests(unittest.TestCase):
    def test_existing_container_stop_marker_is_not_retouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'application-followup').mkdir()
            marker=root/'application-followup/observer-stop';marker.touch()
            with patch.object(Path,'touch',side_effect=PermissionError('container-owned')) as touch:
                clock.request_observer_stop(root)
                touch.assert_not_called()
            marker.unlink()
            clock.request_observer_stop(root)
            self.assertTrue(marker.exists())

    def test_exact_renderer_clock_stages_and_pending_fault(self):
        root = Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT','/mnt/DATA/xsim-linux-cache/minutetimer-fixtures'))
        root.mkdir(exist_ok=True,parents=True)
        d = Path(tempfile.mkdtemp(dir=root))
        (d/'fixture.c').write_text(SOURCE)
        subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        syms = {p[2]:int(p[0],16) for line in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(p:=line.split())==3}
        cfg = clock.configuration(dict(pid=1,start='0'))
        image = dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
        cfg.update(image,images={'sb':image},release_path=str(d/'go'),sample_interval=.1,profile_seconds=10)
        for name,s in cfg['stages'].items():
            s['vm']=syms['fixture_'+name]
        cfg['stages']['deadline']['capture']['timebase']='opaque('+str(syms['wall'])+',8)'
        child = subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            cfg['pid']=child.pid
            cfg.pop('start_ticks')
            (d/'observer.gdb').write_text(clock.render(cfg))
            argv=['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')]
            result=subprocess.run(argv,capture_output=True,text=True,timeout=15)
            (d/'stdout').write_text(result.stdout);(d/'stderr').write_text(result.stderr)
            self.assertEqual(result.returncode,0,result.stderr)
            row=json.loads(next(l.split(' ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(row['error'],result.stdout)
            self.assertEqual(row['outcome'],'fault')
            self.assertEqual(len(row['traps']),1)
            events={e['kind']:e for e in row['events']}
            self.assertEqual(events['deadline']['continuous'],12345)
            self.assertEqual(events['deadline']['deadline'],12345678)
            self.assertEqual(events['arm']['port'],777)
            self.assertEqual(events['arm']['flags'],3)
            self.assertEqual(events['arm_return']['raw_return'],0)
            self.assertIn('cf_delivery',events);self.assertIn('on_timer',events);self.assertIn('update_items',events)
            self.assertGreater(events['deadline']['clocks']['realtime_ns'],events['deadline']['clocks']['monotonic_ns'])
            out,_=child.communicate(timeout=3)
            self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,b'handled=2\n')
            self.assertIn('detached',row['detach'].lower())
            (d/'receipt.json').write_text(json.dumps(dict(command=argv,exit_code=result.returncode,child_exit=child.returncode)))
        finally:
            if child.poll() is None:child.kill();child.wait()

    def test_stage_rotation_never_exceeds_four_slots(self):
        cfg=clock.configuration(dict(pid=1,start='2'))
        active=set(cfg['initial'])
        for name in ('deadline','arm','arm_return','cf_delivery','on_timer','deadline','arm','arm_return','update_items'):
            s=cfg['stages'][name]
            if s.get('once',True):active.discard(name)
            active.difference_update(s.get('remove',[]))
            active.update(s.get('static_add',[]));active.update(s.get('add',[]))
            self.assertLessEqual(len(active),4)

    def test_snapshot_flag_reaches_container_observer(self):
        with patch.dict(os.environ, {'XSIM_DISPLAY_DATA_SNAPSHOTS':'1'}), patch.object(clock.display, 'select_lifecycle', lambda: None), patch.object(clock.display.lifecycle, 'D', []), patch.object(clock.display.lifecycle, 'SERVICE_LABELS', ()), patch.object(clock.display.lifecycle, 'ORIGINAL_SERVICE_LABELS', ()):
            clock.select_composition()
            clock.display.select_lifecycle()
            self.assertIn('XSIM_DISPLAY_DATA_SNAPSHOTS=1',clock.display.lifecycle.D)


class CaptureStopTests(unittest.TestCase):
    def test_missing_delivery_does_not_stop_before_thirty_minutes(self):
        events = [dict(kind='arm', clocks=dict(monotonic_ns=100)),
                  dict(kind='arm_return', raw_return=0, arm=dict(deadline=1000))]
        self.assertIsNone(clock.capture_stop(events, 20_000_000_000, None, 0))
        self.assertEqual(clock.capture_stop(events, 1800_000_000_100, None, 0),
                         '30-minutes-after-first-arm-without-home')
        self.assertIsNone(clock.capture_stop(events, 1800_000_000_100, 61, 62))

    def test_five_boundaries(self):
        self.assertIsNone(clock.capture_stop([], 0, 61, 300, 5))
        self.assertEqual(clock.capture_stop([], 0, 61, 360, 5), 'minute-boundaries-after-home')

class PrivateInstallTests(unittest.TestCase):
    def test_install_copy_runs_in_container(self):
        from types import SimpleNamespace
        calls=[]
        def execute():
            clock.display.lifecycle.command('install-provider', ['docker','cp','/source','xsim-clean-fs-r2:/dest'])
        lifecycle=SimpleNamespace(command=lambda *args:calls.append(args))
        with patch.object(clock,'select_composition'), patch.object(clock.display,'execute_passive',side_effect=execute), patch.object(clock.display,'lifecycle',lifecycle), patch.dict(os.environ,{'XSIM_DISPLAY_CONTAINER':'xsim-clean-fs-r2'}):
            clock.execute()
        self.assertEqual(calls[0][1],['docker','exec','--user','root','xsim-clean-fs-r2','cp','/source','/dest'])
