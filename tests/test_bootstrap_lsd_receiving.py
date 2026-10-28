"""Qualify r52's evidence-local observer before any original attachment."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import test_containermanager_reply_observer as original

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'.cache/large/bootstrap-lsd-user-manager-20261026-r52/evidence/observer.py'
spec=importlib.util.spec_from_file_location('bootstrap_r52_observer',SOURCE)
observer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)
helper_spec=importlib.util.spec_from_file_location('r52_mapped_image',SOURCE.with_name('mapped_image.py'))
helper=importlib.util.module_from_spec(helper_spec)
helper_spec.loader.exec_module(helper)

class BootstrapLsdObserverTests(original.ContainermanagerReplyObserverTests):
    def qualify(self,mode):
        with patch.object(original,'render',observer.render):
            return super().qualify(mode)

class BootstrapLsdExtendedTests(unittest.TestCase):
    def test_direct_incoming_message_and_targeted_reply(self):
        self.capture('targeted')

    def test_wait_wrapper_records_the_actual_fixture_terminal_wait(self):
        self.assertEqual(subprocess.run([str(SOURCE.parent/'strace-runtime'),'-V'],capture_output=True).returncode,0)
        wrapper=SOURCE.parent/'wait-bin/gdb';env=dict(os.environ)
        with patch.dict(os.environ,dict(PATH=str(wrapper.parent)+':'+os.environ['PATH'])):
            self.capture('chain',verify_wait=True)

    def test_exact_descriptor_mount_id_in_target_namespace(self):
        def content(path,*args,**kw):
            if str(path)=='/proc/self/mountinfo':return '1 0 0:10 / / rw - tmpfs x rw\n'
            if str(path)=='/proc/123/mountinfo':return '77 1 0:90 / /target rw - btrfs x rw\n'
            raise AssertionError(str(path))
        with patch.object(Path,'read_text',content):
            self.assertEqual(helper.descriptor_mount_device('77',123),(0,90))
            with self.assertRaisesRegex(ValueError,'absent from observer and target'):
                helper.descriptor_mount_device('78',123)

    def test_endpoint_noise_is_counted_without_consuming_event_bound(self):
        self.capture('filtered')

    def test_real_fault_terminal_wait_and_switched_path_sites(self):
        self.capture('chain')

    def test_actual_rpc_send_receive_buffers_and_failed_return(self):
        self.capture('rpc')

    def capture(self,mode,verify_wait=False):
        base=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT',str(ROOT/'.cache/large'))).resolve()
        base.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=base,prefix='r52-'+mode+'-'))
        source=original.SOURCE.replace('#include <sys/prctl.h>','#include <sys/prctl.h>\n#include <sys/socket.h>')
        added=r'''
extern void user_round(const char*);
__asm__(".text\n.global user_round\nuser_round:\npush %rbx\npush %r14\nmov %rdi,%rax\n.global fixture_query_result\nfixture_query_result:\nnop\n.global fixture_user_path\nfixture_user_path:\nnop\n.global fixture_sandbox_token\nfixture_sandbox_token:\nnop\nmov %rsp,%rbx\nmov $1,%rax\n.global fixture_user_mkdir\nfixture_user_mkdir:\nnop\nmov $42,%r14\n.global fixture_user_accept\nfixture_user_accept:\nnop\npop %r14\npop %rbx\nret\n");
extern void rpc_send(int,struct msghdr*),rpc_receive(struct msghdr*,long);
extern void manager_receive(void*,void*);
__asm__(".text\n.global manager_receive\nmanager_receive:\nnop\nret\n");
__asm__(".text\n.global rpc_send\nrpc_send:\nnop\nret\n.global rpc_receive\nrpc_receive:\npush %rbp\nmov %rsp,%rbp\nsub $32,%rsp\nmov %rdi,-24(%rbp)\nmov %rsi,%rax\n.global rpc_recv\nrpc_recv:\nnop\nleave\nret\n");
struct request {unsigned n;int pid,tid;unsigned arch;unsigned long msg;int option;unsigned send_size,rcv_size,rcv_name,timeout,priority;unsigned long rcv_msg;}__attribute__((packed));
static void rpc_round(void){
 unsigned wire[6]={19,24,123,456,0,99};
 manager_receive(0,wire);
 struct request req={38,123,456,2,(unsigned long)wire,3,24,24,456,0,0,(unsigned long)wire};
 struct iovec iov={&req,sizeof(req)};struct msghdr msg={.msg_iov=&iov,.msg_iovlen=1};
 rpc_send(9,&msg);int reply[2]={38,0};iov.iov_base=reply;iov.iov_len=sizeof(reply);rpc_receive(&msg,8);
 iov.iov_base=&req;iov.iov_len=sizeof(req);rpc_send(9,&msg);reply[1]=0x10004006;iov.iov_base=reply;iov.iov_len=sizeof(reply);rpc_receive(&msg,8);
}
'''
        source=source.replace('int main(int argc,char**argv){',added+'\nint main(int argc,char**argv){')
        source=source.replace('printf("handled=%d\\n",handled);','user_round("/authored/user/container");rpc_round();printf("handled=%d\\n",handled);')
        if mode=='targeted':source=source.replace('(unsigned long)wire,3,24,24','(unsigned long)wire,1,24,24')
        (d/'fixture.c').write_text(source)
        result=subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        image=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0)
        config=dict(image,release_path=str(d/'go'),terminal_wait=True,images=dict(mcm=image,core=image),constants=dict(connection_invalid=symbols['invalid_reply']))
        if mode in ('chain','filtered'):
            config['sites']={role:symbols['fixture_'+role] for role in ('serialized','endpoint_result','sync_result','system_result')}
            if mode=='chain':config['chain']=[dict(role=role,image='core',vm=symbols['fixture_'+role]) for role in ('query_result','user_path','sandbox_token','user_mkdir','user_accept')]
            else:config['endpoint_names']=['com.apple.other']
        else:
            config['sites']={role:symbols[role] for role in ('rpc_send','rpc_recv')}
            if mode=='targeted':
                config.update(targeted_rpc=True,reply_ids=[99],incoming_ids=[99]);config['sites']['manager_receive']=symbols['manager_receive']
        (d/'observer.gdb').write_text(observer.render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'fault'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(result.stdout);(d/'gdb.stderr').write_text(result.stderr)
            rows=[json.loads(l.removeprefix('XSIM_CONTAINER_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_CONTAINER_RESULT ')]
            self.assertEqual(len(rows),1,result.stdout+result.stderr);record=rows[0]
            self.assertEqual(result.returncode,0,result.stderr);self.assertIsNone(record['error'])
            self.assertEqual(record['outcome'],'exited');self.assertEqual(record['terminal_wait']['gdb_exitsignal'],signal.SIGSEGV)
            self.assertEqual(len(record['traps']),1)
            if mode=='chain':
                self.assertEqual([r['kind'] for r in record['events']],['serialized','endpoint_result','sync_result','system_result','query_result','user_path','sandbox_token','user_mkdir','user_accept','fault_delivery','terminal_wait'])
                self.assertEqual(record['events'][5]['path'],'/authored/user/container')
                self.assertEqual(record['events'][7]['result_bool'],1)
                self.assertEqual(record['events'][8]['accepted_url'],42)
            elif mode=='filtered':
                self.assertEqual(record['suppressed_endpoint_results'],1)
                self.assertEqual([r['kind'] for r in record['events']],['serialized','sync_result','system_result','fault_delivery','terminal_wait'])
            else:
                events=record['events']
                if mode=='targeted':
                    self.assertEqual(events[0]['kind'],'manager_receive');self.assertEqual(events[0]['message']['remote'],123);events=events[1:]
                self.assertEqual([e['kind'] for e in events],['rpc_send','rpc_recv','rpc_send','rpc_recv','fault_delivery','terminal_wait'])
                self.assertEqual(events[0]['sent']['remote'],123)
                if mode=='targeted':self.assertNotIn('received',events[1])
                else:self.assertEqual(events[1]['received']['local'],456)
                self.assertEqual(events[1]['request']['raw'],events[0]['raw'])
                self.assertEqual(events[3]['code'],0x10004006)
                self.assertNotIn('received',events[3])
            out,err=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
            if verify_wait:
                logs=list((SOURCE.parent/'qualification-waits').glob('*target-%d.wait4.log'%child.pid));self.assertEqual(len(logs),1)
                terminal=[l for l in logs[0].read_text().splitlines() if 'WIFSIGNALED' in l and 'SIGSEGV' in l and l.rstrip().endswith('= '+str(child.pid))]
                self.assertTrue(terminal,logs[0].read_text()[-2000:])
        finally:
            if child.poll() is None:child.kill()
            out,err=child.communicate()
            (d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
            (d/'fixture-wait.json').write_text(json.dumps(dict(returncode=child.returncode,source_sha256=hashlib.sha256((d/'fixture.c').read_bytes()).hexdigest()),indent=2)+'\n')

if __name__=='__main__':unittest.main()
