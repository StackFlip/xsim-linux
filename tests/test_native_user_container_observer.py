"""Qualify the exact renderer on synthetic signal, breakpoint and fault paths."""
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools.observe_native_user_container import render
from tools.observe_native_trampoline import packet
from unittest.mock import patch
import struct

class Qualification(RegistrationObserverTests):
    def setUp(self):
        p=patch('tests.test_lsd_registration_observer.render',render)
        p.start();self.addCleanup(p.stop)
    def test_packet_keeps_body_and_port_names(self):
        raw=struct.pack('<IIIIIi',0x80001513,92,100,200,0,704)+bytes(68)
        result=packet(lambda a,n:raw[:n],0x1234,92)
        self.assertEqual(result['id'],704)
        self.assertEqual(result['remote'],100)
        self.assertEqual(result['hex'],raw.hex())
        self.assertIsNone(packet(None,0,92))

    def test_actual_transport_handler_and_bounded_ool_expressions(self):
        import hashlib,json,subprocess,shutil,os,signal,tempfile,time
        from pathlib import Path
        from tools.observe_native_trampoline import capture_stages
        root=Path('/mnt/DATA/xsim-linux-cache/port-join-qualification');root.mkdir(exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=root))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/prctl.h>
static void signal_handler(int s){}
static unsigned char body[3039]="representative trampoline OOL";
struct __attribute__((packed)) packet {uint32_t bits,size,remote,local,voucher;int32_t id;uint32_t count;uint64_t address;uint8_t dealloc,copy,pad,type;uint32_t length;unsigned char tail[48];};
struct __attribute__((packed,aligned(4))) aux {uint32_t h[8];uint64_t message;uint32_t options,send,receive,port,timeout,priority;uint64_t receive_message,send_aux;uint32_t send_aux_size;uint64_t receive_aux;uint32_t receive_aux_size;};
static struct aux aux;
static struct packet p={0x80001513,92,5123,1543,0,704,1,0,0,1,0,1,3039};
__attribute__((noinline)) long transport(void*a,long options,long send,long receive,long port,long timeout,long priority,void*out){uint32_t*q=a;if(q[5]==716207){q[1]=40;q[5]=716307;q[8]=q[9]=0;}return 0;}
__attribute__((noinline)) long demux(void*a,void*b){return 1;}
struct rpc_record {uint32_t call,pid,tid,two;void*message;uint32_t options,send,receive,port,timeout,priority;void*out;};
struct vector {void*base;uint64_t length;};
struct header {uint64_t name,namelen;struct vector*iov;uint64_t count,control,controllen,flags;};
__attribute__((noinline)) long r21_send(int fd,struct header*h){return -5;}
__attribute__((noinline)) long r21_explicit(int fd,void*m,uint32_t o,uint32_t n,uint32_t z,uint32_t p,uint32_t t,uint32_t q,void*out){struct rpc_record rec={0x26,1,2,2,m,o,n,z,p,t,q,out};struct vector v={&rec,56};struct header h={0,0,&v,1,0,0,0};r21_send(fd,&h);return 0;}
__attribute__((noinline)) long r21_higher(void*m,long o,long n,long z,long p,long t,long q,void*out){r21_explicit(9,m,o,n,z,p,t,q,out);return 32;}
__attribute__((noinline)) long r21_system(void*m,long o,long n,long z,long p,long t,long q,void*out){r21_higher(m,o,n,z,p,t,q,out);return 0;}
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);alarm(15);signal(SIGRTMIN+1,signal_handler);signal(SIGTRAP,signal_handler);p.address=(uintptr_t)body;
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");demux(&p,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,2,0,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);transport(&p,3,92,48,1543,0,0,&p);aux.h[1]=96;aux.h[5]=716207;aux.message=(uintptr_t)&p;aux.options=3;aux.send=92;aux.receive=92;aux.port=1543;aux.receive_message=(uintptr_t)&p;transport(&p,3,92,48,1543,0,0,&p);transport(&aux,3,96,128,1543,0,0,&aux);p.size=31048;r21_system(&p,3,40,48,1539,0,0,&p);*(volatile int*)0=1;}
'''
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        disassembly=subprocess.check_output(['objdump','-d',str(d/'fixture')],text=True)
        call_line=next(l for l in disassembly.splitlines() if 'call' in l and '<transport>' in l)
        call_pc=int(call_line.split(':')[0],16)
        continuation_pc=int([l for l in disassembly.splitlines() if 'call' in l and '<transport>' in l][1].split(':')[0],16)
        system_pc=int([l for l in disassembly.splitlines() if 'call' in l and '<transport>' in l][2].split(':')[0],16)
        transport_body=disassembly.split('<transport>:',1)[1].split('\n\n',1)[0]
        ret_line=next(l for l in transport_body.splitlines() if '\tret' in l)
        transport_ret=int(ret_line.split(':')[0],16)
        stages=dict(lsd_entry=dict(vm=symbols['demux'],static_add=['entry','owner_call'],capture=dict(backtrace='user_wait()')),
                    owner_call=dict(vm=call_pc,select_thread=True,capture=dict(owner='owner_begin(r)'),static_add=['owner_return']),
                    owner_return=dict(vm=call_pc+5,selected_only=True,capture=dict(owner='owner_end(r)'),static_add=['continuation_call']),
                    continuation_call=dict(vm=continuation_pc,select_thread=True,capture=dict(owner='owner_begin(r)',argument_bytes='opaque(rdi,128)'),static_add=['continuation_return']),
                    continuation_return=dict(vm=continuation_pc+5,selected_only=True,capture=dict(owner='owner_end(r)'),static_add=['system_path_call']),
                    system_path_call=dict(vm=system_pc,select_thread=True,capture=dict(owner='owner_begin(r)'),static_add=['system_path_return']),
                    system_path_return=dict(vm=system_pc+5,selected_only=True,capture=dict(owner='owner_end(r)'),next_stage="'system_path_error' if rax else 'system_path_done'"),
                    system_path_done=dict(vm=symbols['demux'],capture={}),
                    system_path_error=dict(vm=symbols['transport'],capture={}),
                    entry=dict(vm=symbols['transport'],once=False,capture=dict(transport='user_enter(r)'),static_add=['return']),
                    **{'return':dict(vm=transport_ret,capture=dict(transport='user_leave(r)'))})
        # Run production consumer expressions/transitions on the signal/trap/fault host.
        from tools.observe_native_user_container import stage_url_consumer
        runtime=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/System/Library/Frameworks/CoreServices.framework/CoreServices')
        production=stage_url_consumer(dict(stages=dict(url_object_return={},user_entry={})),runtime)['stages']
        for stem in ['post_default_message','post_default_array','post_default_contents']:
            self.assertEqual(eval(production[stem+'_call']['capture']['target'], {'__builtins__':{}}, dict(word=lambda a:a,rip=100)),106+{'post_default_message':0x102fec,'post_default_array':0x102fcd,'post_default_contents':0x102f97}[stem])
        calls=[int(l.split(':')[0],16) for l in disassembly.splitlines() if 'call' in l and '<transport>' in l]
        stages['system_path_call']['capture']['outer']="outer_begin({**r,'rsi':rdi})"
        stages['system_path_return'].pop('next_stage')
        stages['system_path_return']['static_add']=['url_object_return']
        stages['url_object_return']=dict(vm=calls[3]+5,remember=True,capture={},static_add=['base_url_consumer'])
        for role,address in [('base_url_consumer',calls[4]),('append_url_call',calls[5]),('append_url_return',calls[5]+5),('directory_call',calls[6]),('directory_return',calls[6]+5),('defaults_system_return',calls[7]+5)]:
            stages[role]=dict(production[role],vm=address);stages[role].pop('image')
        stages['append_url_call']['capture']['owner']='owner_begin(r)'
        stages['directory_call']['capture']['owner']='owner_begin(r)'
        for role in ['append_url_call','directory_call']:
            stages[role]['capture']['selector']='string(rdi)'
        for role,address in [('actual_path_call',calls[8]),('actual_path_return',calls[8]+5),('actual_exists_call',calls[9]),('actual_exists_return',calls[9]+5)]:
            stages[role]=dict(production[role],vm=address);stages[role].pop('image')
            if role.endswith('call'):
                stages[role]['capture']['owner']='owner_begin(r)'
                stages[role]['capture']['selector']='string(rdi)'
        for role,address in [('after_exists_call',calls[10]),('after_exists_return',calls[10]+5),('after_true_call',calls[11]),('after_true_return',calls[11]+5)]:
            stages[role]=dict(production[role],vm=address);stages[role].pop('image')
            if role.endswith('call'):stages[role]['capture']['owner']='owner_begin(r)'
        stages['after_exists_call']['capture']['target']='rdi'
        stages['after_true_call']['capture']['selector']='string(rdi)'
        for index,stem in enumerate(['post_default_retain','shared_defaults','post_default_message','post_default_array','post_default_contents','post_contents_retain'],12):
            for suffix,offset in [('call',0),('return',5)]:
                role=stem+'_'+suffix
                stages[role]=dict(production[role],vm=calls[index]+offset);stages[role].pop('image')
                if suffix=='call':
                    stages[role]['capture'].update(owner='owner_begin(r)',selector='string(rdi)',target='rdi')
        stages['post_contents_retain_return']['static_add']=[]
        # Execute every new production expression and transition in the real fixture.
        from tools.observe_native_user_container import stage_selected_issuer,stage_explicit_send
        from tools import run_native_lsd_volume_attributes as controller
        kernel=controller.BUILD/'provider/libsystem_kernel.dylib'
        prod=stage_explicit_send(stage_selected_issuer(dict(stages={'system_path_call':{},'system_path_return':{}}),kernel),kernel)['stages']
        def call_to(name):
            return int(next(l for l in disassembly.splitlines() if 'call' in l and '<'+name+'>' in l).split(':')[0],16)
        def return_of(name):
            return int(next(l for l in disassembly.split('<'+name+'>:',1)[1].split('\n\n',1)[0].splitlines() if '\tret' in l).split(':')[0],16)
        stages['post_contents_retain_return']['static_add']=['r21_system_call']
        stages['r21_system_call']=dict(vm=call_to('r21_system'),select_thread=True,remove=['return'],capture=dict(owner='system_begin(r)'),static_add=['r21_system_return','higher_entry'])
        stages['r21_system_return']=dict(vm=call_to('r21_system')+5,capture=dict(owner='system_end(r)'),remove=['higher_entry'])
        addresses=dict(higher_entry=symbols['r21_higher'],higher_return=return_of('r21_higher'),explicit_entry=symbols['r21_explicit'],explicit_send=call_to('r21_send'),explicit_send_return=call_to('r21_send')+5,explicit_return=call_to('r21_explicit')+5)
        for role,address in addresses.items():
            stages[role]=dict(prod[role],vm=address);stages[role].pop('image')
        stages['higher_entry']['static_add']=['higher_return','explicit_entry']
        active={'user_entry','readiness_rpc_entry','readiness_rpc_return','system_path_call'}
        for role in ['system_path_call','higher_entry','issuer_call','explicit_entry','explicit_send','explicit_send_return','explicit_return','issuer_raw_return','issuer_public_return','higher_return','system_path_return']:
            spec=prod[role];active.difference_update(spec.get('remove',[])+[role]);active.update(spec.get('static_add',[]));self.assertLessEqual(len(active),4,(role,active))
        stages['explicit_return']['static_add']=[]
        config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['lsd_entry'],stages=stages,release_path=str(d/'go'))
        checks=r"""
def fixture_checks(r):
    global user_key,memory
    key=user_key();entry=explicit_pending[key];passed=[]
    def refuses(name,fn):
        try:fn()
        except ValueError:passed.append(name)
        else:raise ValueError('synthetic refusal missing: '+name)
    refuses('reused',lambda:explicit_begin(r))
    refuses('truncated_msghdr',lambda:explicit_send(dict(r,rsi=0)))
    refuses('stale_RPC_stack',lambda:explicit_return(dict(r,rsp=entry['rsp'])))
    refuses('higher_stale',lambda:higher_return(dict(r,rsp=r['rsp']+1)))
    old_key=user_key
    user_key=lambda:(0,'0',0,'0')
    try:
        refuses('sibling',lambda:explicit_send(r))
        refuses('higher_missing',lambda:higher_return(r))
    finally:user_key=old_key
    owner=system_owners.pop(key)
    try:refuses('missing_owner',lambda:explicit_send(r))
    finally:system_owners[key]=owner
    h=memory(r['rsi'],56);iov=int.from_bytes(h[16:24],'little');v=memory(iov,16);base=int.from_bytes(v[:8],'little')
    original=memory
    for name,address,offset,value in [('iov_count',r['rsi'],24,2),('iov_length',iov,8,57),('record_mismatch',base,24,99)]:
        def altered(a,n):
            raw=bytearray(original(a,n))
            if a==address:raw[offset:offset+4]=value.to_bytes(4,'little')
            return bytes(raw)
        memory=altered
        try:refuses(name,lambda:explicit_send(r))
        finally:memory=original
    explicit_send(r)
    refuses('send_PC',lambda:explicit_send_return(dict(r,rip=r['rip']+6)))
    entry.pop('send_rsp');entry.pop('send_pc')
    if bounded_explicit(0,31048)['captured']!=0:raise ValueError('unreadable bound')
    passed.append('unreadable_bound')
    return passed
"""
        stages['explicit_send']['capture']={'refusals':'fixture_checks(r)',**stages['explicit_send']['capture']}
        script=render(config).replace('def memory(a, n):',checks+'\ndef memory(a, n):').replace('higher_return=higher_return,','higher_return=higher_return, fixture_checks=fixture_checks,')
        (d/'observer.gdb').write_text(script)
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            deadline=time.monotonic()+4
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'stdout').write_text(result.stdout);(d/'stderr').write_text(result.stderr)
            rows=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            self.assertEqual(len(rows),1,result.stdout+result.stderr);record=rows[0]
            self.assertIsNone(record['error'],result.stdout+result.stderr)
            self.assertEqual(record['outcome'],'fault');self.assertEqual(len(record['traps']),1)
            event={e['kind']:e for e in record['events']}
            self.assertEqual(len(event['explicit_send']['refusals']),12)
            sent=event['explicit_send']['explicit']
            self.assertEqual(sent['envelope']['captured'],56)
            self.assertEqual(sent['mach']['captured'],40)
            self.assertEqual(int.from_bytes(bytes.fromhex(sent['mach']['hex'])[4:8],'little'),31048)
            self.assertTrue(sent['mach_equals_entry'])
            self.assertNotEqual(sent['envelope']['address'],sent['mach']['address'])
            self.assertEqual(event['explicit_send_return']['explicit']['linux_send_signed64'],-5)
            self.assertEqual(event['explicit_return']['explicit']['rpc_status32'],0)
            self.assertEqual(event['higher_return']['higher']['higher_api_status32'],32)
            self.assertEqual(event['r21_system_return']['owner']['raw_result'],0)
            self.assertEqual(record['events'][0]['kind'],'lsd_entry')
            self.assertTrue(all(len(e['lifetime'])==4 for e in record['events']))
            entry=next(e for e in record['events'] if e['kind']=='entry')['transport']
            returned=next(e for e in record['events'] if e['kind']=='return')['transport']
            owner_call=next(e for e in record['events'] if e['kind']=='owner_call')['owner']
            owner_return=next(e for e in record['events'] if e['kind']=='owner_return')['owner']
            continuation=next(e for e in record['events'] if e['kind']=='continuation_return')['owner']
            self.assertTrue(continuation['lifetime_matches']);self.assertTrue(continuation['stack_matches'])
            self.assertEqual(continuation['raw_result'],0)
            system=next(e for e in record['events'] if e['kind']=='system_path_return')['owner']
            self.assertTrue(system['lifetime_matches']);self.assertTrue(system['stack_matches'])
            self.assertEqual(system['raw_result'],0)
            self.assertEqual(entry['original_call'],owner_call)
            self.assertEqual(owner_return['entry'],owner_call)
            self.assertTrue(owner_return['lifetime_matches'])
            self.assertTrue(owner_return['stack_matches'])
            self.assertEqual(owner_return['raw_result'],0)
            self.assertEqual(entry['packet']['id'],704)
            self.assertEqual(entry['packet']['ool'][0]['size'],3039)
            self.assertEqual(returned['entry']['packet'],entry['packet'])
            self.assertEqual(returned['response']['id'],704)
            self.assertEqual(returned['raw_result'],0)
            self.assertEqual(len(entry['lifetime']),4)
            for stem in ['post_default_retain','shared_defaults','post_default_message','post_default_array','post_default_contents','post_contents_retain']:
                call=next(e for e in record['events'] if e['kind']==stem+'_call')
                returned=next(e for e in record['events'] if e['kind']==stem+'_return')['owner']
                self.assertEqual(returned['entry'],call['owner'])
                self.assertTrue(returned['lifetime_matches']);self.assertTrue(returned['stack_matches'])
                self.assertEqual(returned['raw_result'],0)
            self.assertEqual(record['user_pending'],[])
            aux_entry=next(e['transport'] for e in record['events'] if e['kind']=='entry' and e['transport']['auxiliary'])
            self.assertEqual(aux_entry['auxiliary']['packet']['id'],704)
            aux_return=next(e['transport'] for e in record['events'] if e['kind']=='return' and e['transport']['auxiliary_response'])
            self.assertEqual(aux_return['auxiliary_response']['id'],704)
            receive=next(e['transport'] for e in record['events'] if e['kind']=='entry' and e['transport']['options']==2)
            self.assertIsNone(receive['packet'])
            self.assertEqual(receive['preceding_send']['packet']['id'],704)
            self.assertLess(receive['preceding_send']['sequence'],receive['sequence'])
            self.assertEqual(receive['preceding_return']['raw_result'],0)
            self.assertIn('outer_call',receive)
            self.assertTrue(any(e['transport']['outer_call'] for e in record['events'] if e['kind']=='entry'))
            directory=next(e for e in record['events'] if e['kind']=='directory_return')
            self.assertTrue(directory['owner']['lifetime_matches']);self.assertTrue(directory['owner']['stack_matches'])
            self.assertEqual(directory['boolean'],0)
            exists=next(e for e in record['events'] if e['kind']=='actual_exists_return')
            self.assertTrue(next(e for e in record['events'] if e['kind']=='after_true_return')['owner']['stack_matches']);self.assertTrue(exists['owner']['stack_matches']);self.assertTrue(exists['owner']['lifetime_matches'])
            outer=next(e for e in record['events'] if e['kind']=='defaults_system_return')['outer']
            self.assertTrue(outer['lifetime_matches']);self.assertTrue(outer['stack_matches'])
            self.assertEqual(outer['entry']['site'],system_pc)
            self.assertIn('backtrace',record['final_user_wait'])
            task=next(t for t in record['final_user_wait']['tasks'] if t['tid']==child.pid)
            self.assertIn('stat',task)
            self.assertEqual(task['stat'].split(')')[-1].split()[19],record['events'][0]['lifetime'][3])
            self.assertTrue(entry['frame_pointers']['candidates'])
            self.assertTrue(entry['frame_pointers']['candidates'][0]['return_mapping'])
            self.assertTrue(entry['frames']['candidates'])
            self.assertIn('unvalidated',entry['frames']['interpretation'])
            self.assertIn('detached',record['detach'].lower())
            child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV)
        finally:
            if child.poll() is None:child.kill()
            child.communicate()

class StagingTests(__import__('unittest').TestCase):
    def test_user_call_uses_four_sites_and_restores_volume_continuation(self):
        import json
        from pathlib import Path
        from tools.observe_native_user_container import configure
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/native-launchctl-start-reply-20261029-r1/run/attempt3/volume-config.json').read_text())
        config=configure(original,Path('/mnt/DATA/xsim-linux-cache/native-lsd-volume-attributes-20261028-r1/build-attempt1/provider/libsystem_kernel.dylib'))
        self.assertEqual(config['initial'],['user_entry'])
        for name in ('readiness_rpc_entry','readiness_rpc_return'):
            self.assertFalse(config['stages'][name]['selected_only'])
            self.assertFalse(config['stages'][name]['once'])
            self.assertIn(name,config['stages']['user_entry']['remove'])
        entry=config['stages']['user_entry']
        self.assertEqual(len(entry['add']+entry['static_add']),4)
        for role in ('user_rpc_entry','user_rpc_return'):
            self.assertTrue(config['stages'][role]['selected_only'])
        ret=config['stages']['user_outer_return']
        self.assertEqual(set(ret['remove']),{'user_path','user_rpc_entry','user_rpc_return'})
        self.assertEqual(ret['static_add'],['call'])

    def test_readiness_uses_real_lsd_entry_and_defers_core_services(self):
        from pathlib import Path
        import json
        from tools.observe_native_user_container import stage_readiness
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/native-parent-entry-readiness-20261029-r1/run/attempt1/volume-config.json').read_text())
        image=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/libexec/lsd')
        from types import SimpleNamespace
        raw=bytearray(64);struct.pack_into('<Q',raw,8,0x1234)
        fake=SimpleNamespace(data=bytes(raw),commands=[(0x80000028,0,24)],segments=[SimpleNamespace(name='__TEXT',address=0x100000000)])
        with patch('pathlib.Path.read_bytes',return_value=bytes(raw)),patch('xsim.macho.MachO',return_value=fake),patch('tools.observe_native_user_container.stage_system_path',side_effect=lambda c,p:c):
            config=stage_readiness(original,image)
        self.assertEqual(config['stages']['lsd_entry']['vm'],0x100001234)
        self.assertEqual(config['initial'],['lsd_entry'])
        self.assertEqual(config['stages']['lsd_entry']['static_add'],['user_entry','readiness_rpc_entry','readiness_rpc_return'])
        self.assertEqual(config['stages']['user_entry']['image'],'user_core_services')
        self.assertEqual(config['images']['user_core_services']['image'],'/System/Library/Frameworks/CoreServices.framework/CoreServices')

    def test_raw_zero_return_candidate_does_not_read_negative_address(self):
        from tools.observe_native_user_container import HELPERS
        from types import SimpleNamespace
        ns=dict(pathlib=SimpleNamespace(Path=lambda p:SimpleNamespace(read_text=lambda:'1000-2000 rw-p 0000 00:00 0')),pid=1,
                memory=lambda a,n:bytes(n),opaque=lambda a,n:(_ for _ in ()).throw(AssertionError('unexpected instruction read')))
        exec(HELPERS,ns)
        result=ns['user_chain'](dict(rbp=0x1100,rsp=0x1000))
        self.assertEqual(result['candidates'][0]['return_pc'],0)
        self.assertIsNone(result['candidates'][0]['preceding_bytes'])

    def test_executed_original_call_pairs_only_matching_transport_lifetime(self):
        from tools.observe_native_user_container import HELPERS
        ns={};exec(HELPERS,ns);ns['user_chain']=lambda r:dict(candidates=[])
        key=(17,'100',18,'101');ns['user_key']=lambda:key
        r=dict(rsp=0x1000,rip=0x2000,rdi=0x3000,rsi=3,rdx=44,rcx=128,rax=0)
        entry=ns['owner_begin'](r)
        self.assertEqual(entry['return_pc'],0x2005)
        self.assertEqual(entry['arguments']['rdi'],0x3000)
        result=ns['owner_end'](r)
        self.assertTrue(result['lifetime_matches']);self.assertTrue(result['stack_matches'])
        self.assertIsNone(ns['user_owner'])
        ns['owner_begin'](r);ns['user_key']=lambda:(17,'100',18,'102')
        self.assertFalse(ns['owner_end'](dict(r,rsp=0x1008))['lifetime_matches'])

    def test_original_call_staging_checks_bytes_and_keeps_four_sites(self):
        from tools.observe_native_user_container import stage_current_owner
        from types import SimpleNamespace
        from pathlib import Path
        config=dict(images={},stages=dict(lsd_entry=dict(static_add=['user_entry','readiness_rpc_entry','readiness_rpc_return'])))
        raw=bytes.fromhex('e8cc040000')+bytes(32)
        fake=SimpleNamespace(data=raw,file_offset=lambda vm:0,segments=[SimpleNamespace(name='__TEXT',address=0)])
        with patch('pathlib.Path.read_bytes',return_value=raw),patch('xsim.macho.MachO',return_value=fake),patch('tools.observe_native_user_container.stage_continuation',side_effect=lambda c,p:c):
            c=stage_current_owner(config,Path('/runtime/usr/lib/system/libxpc.dylib'))
        self.assertEqual(len(c['stages']['lsd_entry']['static_add']),4)
        self.assertEqual(c['stages']['owner_return']['vm'],0x289f4)
        self.assertEqual(c['stages']['owner_call']['static_add'],['owner_return'])
        self.assertTrue(c['stages']['owner_return']['selected_only'])
        with patch('pathlib.Path.read_bytes',return_value=bytes(32)),patch('xsim.macho.MachO',return_value=SimpleNamespace(data=bytes(32),file_offset=lambda vm:0)):
            with self.assertRaisesRegex(ValueError,'call bytes differ'):stage_current_owner(config,Path('/runtime/usr/lib/system/libxpc.dylib'))

    def test_continuation_replaces_owner_site_without_filtering_actual_caller(self):
        from tools.observe_native_user_container import stage_continuation
        from types import SimpleNamespace
        from pathlib import Path
        raw=bytes.fromhex('e8860a0000')+bytes(32)
        fake=SimpleNamespace(data=raw,file_offset=lambda vm:0)
        c=dict(images={},stages=dict(owner_return=dict(static_add=['owner_call'])))
        with patch('pathlib.Path.read_bytes',return_value=raw),patch('xsim.macho.MachO',return_value=fake):
            stage_continuation(c,Path('/fixture'))
        self.assertEqual(c['stages']['owner_return']['static_add'],['continuation_call'])
        self.assertNotIn('selected_only',c['stages']['continuation_call'])
        self.assertTrue(c['stages']['continuation_call']['select_thread'])
        self.assertTrue(c['stages']['continuation_return']['selected_only'])
        self.assertEqual(c['stages']['continuation_return']['vm'],0x237f4)

    def test_system_path_authenticates_calls_and_conditional_consumers(self):
        from tools.observe_native_user_container import stage_system_path
        from pathlib import Path
        import json
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/native-parent-entry-readiness-20261029-r1/run/attempt1/volume-config.json').read_text())
        original['stages']['lsd_entry']=dict(static_add=['user_entry','readiness_rpc_entry','readiness_rpc_return'])
        image=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/System/Library/Frameworks/CoreServices.framework/CoreServices')
        c=stage_system_path(original,image)
        self.assertEqual(len(c['stages']['lsd_entry']['static_add']),2)
        self.assertNotIn('readiness_rpc_entry',c['stages']['lsd_entry']['static_add'])
        self.assertFalse(c['stages']['system_path_call']['selected_only'])
        self.assertEqual(c['stages']['system_path_call']['vm'],0xc0f99)
        self.assertIn('defaults_system_call',c['stages']['lsd_entry']['static_add'])
        self.assertEqual(c['stages']['defaults_system_call']['vm'],0x16ff9b)
        self.assertEqual(c['stages']['defaults_system_call']['static_add'],['system_path_call','readiness_rpc_entry','readiness_rpc_return'])
        self.assertEqual(c['stages']['system_path_return']['vm'],0xc0f9e)
        expression=c['stages']['url_object_call']['capture']['owner']
        self.assertEqual(expression,'owner_begin(r,6)')
        from tools.observe_native_user_container import HELPERS
        ns={};exec(HELPERS,ns)
        ns.update(user_key=lambda:(1,2,3,4),user_chain=lambda r:[])
        registers=dict(rip=0xc0feb,rsp=8192,rdi=1,rsi=2,rdx=3,rcx=4)
        entry=eval(expression,ns,dict(r=registers))
        self.assertEqual(entry['return_pc'],c['stages']['url_object_return']['vm'])
        returned=ns['owner_end'](dict(registers,rip=0xc0ff1,rax=7))
        self.assertEqual(returned['entry'],entry)
        self.assertTrue(returned['lifetime_matches']);self.assertTrue(returned['stack_matches'])
        self.assertEqual(c['stages']['post_default_contents_return']['static_add'],['post_contents_retain_call'])
        self.assertEqual(c['stages']['post_contents_retain_return']['vm']-c['stages']['post_contents_retain_call']['vm'],5)
        self.assertEqual(eval(c['stages']['system_path_return']['next_stage'],dict(rax=0)),'system_path_error')
        self.assertEqual(eval(c['stages']['system_path_return']['next_stage'],dict(rax=1)),'path_copy_call')
        self.assertIn('url_object_return',c['stages']['user_entry']['remove'])
        with patch('pathlib.Path.read_bytes',return_value=b'bad'),patch('xsim.macho.MachO') as macho:
            macho.return_value.file_offset.return_value=0;macho.return_value.data=b'bad'
            with self.assertRaisesRegex(ValueError,'site bytes differ'):stage_system_path(original,image)

    def test_running_sibling_backtrace_preserves_operation_diagnostic(self):
        from tools.observe_native_user_container import HELPERS
        from types import SimpleNamespace
        ns={};exec(HELPERS,ns)
        ns.update(gdb=SimpleNamespace(error=RuntimeError,execute=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('Selected thread is running.'))),user_tasks=lambda:[dict(tid=7)],user_frames=lambda:dict(candidates=[]))
        result=ns['user_wait']()
        self.assertEqual(result['backtrace'],dict(unavailable='Selected thread is running.'))
        self.assertEqual(result['tasks'],[dict(tid=7)])
        self.assertEqual(result['pending'],[])

    def test_interleaved_call_owners_keep_thread_births_separate(self):
        from tools.observe_native_user_container import HELPERS
        ns={};exec(HELPERS,ns);ns['user_chain']=lambda r:dict(candidates=[])
        key=[(1,'10',2,'20')];ns['user_key']=lambda:key[0]
        r=dict(rsp=4096,rip=8192,rdi=1,rsi=2,rdx=3,rcx=4,rax=0)
        a=ns['owner_begin'](r,6);key[0]=(1,'10',3,'30')
        b=ns['owner_begin'](dict(r,rsp=8192),3)
        key[0]=(1,'10',2,'20');self.assertEqual(ns['owner_end'](r)['entry'],a)
        key[0]=(1,'10',3,'30');self.assertEqual(ns['owner_end'](dict(r,rsp=8192))['entry'],b)
        self.assertEqual(a['return_pc'],8198);self.assertEqual(b['return_pc'],8195)


class EarlyPreparationTests(__import__('unittest').TestCase):
    def test_missing_attachment_preserves_births_and_never_claims_detach(self):
        import tempfile,threading
        from pathlib import Path
        from types import SimpleNamespace
        from tools.observe_native_user_container import capture_prepared
        records={};stop=threading.Event();stop.set()
        process=dict(pid=9,start='123',comm='mldr',argv='parent helper')
        c=SimpleNamespace(save=lambda n,v:records.update({n:v}),processes=lambda:[process])
        with self.assertRaisesRegex(RuntimeError,'not observed'):capture_prepared(c,stop)
        self.assertEqual(records['missing-attachment']['processes'],[process])
        self.assertFalse(records['missing-attachment']['ptrace_attached'])
        self.assertNotIn('detach-validation',records)

    def test_all_task_detach_checks_birth_and_every_tracer(self):
        import os
        from pathlib import Path
        from tools.observe_native_user_container import detached_tasks
        raw=Path('/proc/self/stat').read_text();birth=raw[raw.rindex(')')+2:].split()[19]
        self.assertTrue(detached_tasks(os.getpid(),birth)['all_tracer_pid_zero'])
        with self.assertRaisesRegex(ValueError,'lifetime changed'):detached_tasks(os.getpid(),'wrong')

class EarlyWatcherTests(__import__('unittest').TestCase):
    def test_armed_before_caller_proceeds_and_stops_on_helper_completion(self):
        import threading
        from types import SimpleNamespace
        from tools import observe_native_user_container as o
        calls=[]
        controller=SimpleNamespace(save=lambda name,value:calls.append((name,value)))
        def capture(r,stop,ready):
            calls.append(('armed',None));ready.set();stop.wait(2)
            calls.append(('stopped',None))
        with patch.object(o,'_capture_prepared',capture):
            o.start_capture(controller)
            self.assertEqual(calls[0][0],'armed')
            with self.assertRaisesRegex(RuntimeError,'duplicate'):o.start_capture(controller)
            stop=threading.Event();stop.set();o.capture_prepared(controller,stop)
        self.assertFalse(controller.USER_WATCH_THREAD.is_alive())
        self.assertIn(('stopped',None),calls)
        self.assertFalse(calls[-1][1]['alive'])

    def test_early_failure_refuses_readiness(self):
        from types import SimpleNamespace
        from tools import observe_native_user_container as o
        controller=SimpleNamespace(save=lambda *args:None)
        with patch.object(o,'_capture_prepared',side_effect=ValueError('synthetic failure')):
            with self.assertRaisesRegex(RuntimeError,'synthetic failure'):o.start_capture(controller)
        self.assertFalse(controller.USER_WATCH_THREAD.is_alive())

    def test_attachment_birth_rejects_reused_pid(self):
        from tools import observe_native_user_container as o
        from pathlib import Path
        stat='123 (mldr) '+' '.join(['S']+['0']*18+['991'])
        with patch.object(Path,'read_text',return_value=stat):
            o.authenticate_birth(123,'991')
            with self.assertRaisesRegex(ValueError,'lifetime changed'):o.authenticate_birth(123,'990')


class PhaseAccountingTests(__import__('unittest').TestCase):
    def test_armed_marker_carries_watcher_clock_and_refuses_missing_anchor(self):
        from tools import observe_native_user_container as o
        armed="    print('XSIM_REGISTRATION_ARMED '+json.dumps(dict(pid=pid,start_ticks=start,initial=CONFIG['initial'])),flush=True)\n"
        with patch('tools.observe_native_volume_attributes.render',return_value='def memory(a, n):\n'+armed):
            script=o.render({})
        self.assertIn("initial=CONFIG['initial'],unix=time.time(),monotonic_ns=time.monotonic_ns()))",script)
        with patch('tools.observe_native_volume_attributes.render',return_value='def memory(a, n):\n'):
            with self.assertRaisesRegex(ValueError,'anchor missing'):o.render({})

    def test_negative_scans_and_pending_association_are_stamped_in_order(self):
        import threading
        from pathlib import Path
        from types import SimpleNamespace
        from tools import observe_native_user_container as o
        records={};stop=threading.Event();calls=[0]
        process=dict(pid=9,start='123',comm='mldr',argv='lsd')
        def processes():
            calls[0]+=1
            if calls[0]>=3:stop.set()
            return [process] if calls[0]>=2 else [dict(process,comm='bash')]
        c=SimpleNamespace(save=lambda n,v:records.update({n:v}),processes=processes,USER_CONFIG={},USER_CONTAINER=True)
        with patch.object(o,'authenticate_birth'),\
             patch.object(Path,'read_text',return_value='1-2 r-xp 0 0:0 1 /x/RuntimeRoot/usr/libexec/lsd'),\
             patch('tools.observe_native_volume_attributes.associate_images',side_effect=ValueError('pending image')):
            with self.assertRaisesRegex(RuntimeError,'not observed'):o._capture_prepared(c,stop)
        phases=records['lsd-watcher-phases']
        self.assertEqual(records['volume-association-pending']['error'],'pending image')
        self.assertEqual((phases['first_match']['pid'],phases['first_match']['birth']),(9,'123'))
        self.assertEqual(phases['associations'][0]['error'],'pending image')
        order=[phases['ready'],phases['first_scan'],phases['first_match'],phases['associations'][0]['begin'],phases['associations'][0]['end'],phases['last_negative_scan']]
        self.assertEqual([s['monotonic_ns'] for s in order],sorted(s['monotonic_ns'] for s in order))
        self.assertGreaterEqual(phases['scans'],2)
        self.assertNotIn('debugger_popen',phases)
        self.assertFalse(records['missing-attachment']['ptrace_attached'])

class DirectoryProducerTests(__import__('unittest').TestCase):
    def production(self):
        import json
        from pathlib import Path
        from tools.observe_native_user_container import stage_directory_producer
        old=Path('/mnt/DATA/xsim-linux-cache/native-post-directory-null-20261029-r18/claude-continuation/run/attempt2/volume-config.json')
        return stage_directory_producer(json.loads(old.read_text()),Path('/mnt/DATA/xsim-linux-cache/native-lsd-volume-attributes-20261028-r1/build-attempt1/provider'))

    def test_frozen_sites_and_four_slot_schedule(self):
        c=self.production();s=c['stages'];d=c['directory_derived']
        self.assertEqual((d['sim'],d['at'],d['branch'],d['taken']),(0x43f0,0x2330,0x2626,0x29cb))
        self.assertEqual(c['images']['directory_sim']['image'],c['images']['adapter']['image'])
        self.assertEqual(d['adapter_sha256'],'94f59b4fdca8e96c1d07f373b7e97aa899cda417d81fa4d02668cfc71ca8b7b5')
        active={'user_entry','readiness_rpc_entry','readiness_rpc_return','post_default_contents_call'}
        for name in ['post_default_contents_call','directory_public','directory_sim','directory_at','directory_branch','directory_taken','directory_raw','directory_cerror','directory_errno_tls','directory_errno_done','directory_public_return','post_default_contents_return']:
            self.assertIn(name,active)
            for n in [name]+s[name].get('remove',[]):active.discard(n)
            active.update(s[name].get('static_add',[])+s[name].get('add',[]))
            self.assertLessEqual(len(active),4)
            if name.startswith('directory_'):self.assertTrue(s[name]['selected_only'])
        self.assertEqual(active,{'user_entry'})

    def test_exact_capture_expressions_widths_outputs_and_refusals(self):
        from tools.observe_native_user_container import HELPERS
        from tools.observe_lsd_registration import BODY
        from types import SimpleNamespace
        # Execute production memory helpers and every new capture expression.
        ns=dict(state=dict(events=[]),pathlib=__import__('pathlib'),struct=struct,gdb=SimpleNamespace(error=RuntimeError),CONFIG={'max_attribute_bytes':65536},selected_scope={'directory':True},pid=9)
        exec(BODY[BODY.index('def memory('):BODY.index('def emit(')],ns)
        exec(HELPERS,ns)
        owner=dict(rsp=1000);key=(9,'10',11,'12')
        ns.update(user_key=lambda:key,user_chain=lambda r:dict(candidates=[]),user_owners={key:owner},string=lambda a:'/actual/directory',memory=lambda a,n:bytes([45 if a==600 else 0])*n)
        r=dict(rsp=900,rip=200,rdi=1,rsi=2,rdx=3,rcx=1084,r8=0x29,r9=0,r14=(1<<64)-45,rbx=0x29,rax=(1<<64)-45)
        request=ns['directory_request']('getattrlist',r)
        self.assertEqual(request['capacity'],1084);self.assertEqual(request['options'],0x29)
        self.assertEqual(len(bytes.fromhex(request['attributes']['bytes'])),24)
        self.assertEqual(len(bytes.fromhex(request['buffer_before']['bytes'])),1084)
        at=ns['directory_request']('getattrlistat',dict(r,rdi=0xfffffffe,rcx=3,r8=1084,r9=0x29))
        self.assertEqual(at['dirfd'],-2);self.assertEqual(at['capacity'],1084)
        saved={'directory_public':dict(request=request),'directory_at':dict(request=at),'directory_errno_tls':dict(pointer=600)}
        env=dict(ns,r=r,saved=saved,**r)
        for role,spec in self.production()['stages'].items():
            if role.startswith('directory_') and role not in ('directory_call','directory_return'):
                for field,expr in spec.get('capture',{}).items():
                    value=eval(expr,{'__builtins__':{}},env)
                    if field=='response':
                        self.assertEqual(value['raw_result_signed64'],-45)
                        self.assertTrue(value['buffer_unchanged'])
                    if field=='signed32':self.assertEqual(value,-45)
                    if field=='tls_storage':self.assertEqual(value['bytes'],'2d2d2d2d')
        ns['user_key']=lambda:(9,'10',11,'13')
        with self.assertRaisesRegex(ValueError,'lifetime/stack'):ns['directory_request']('getattrlist',r)
        ns['user_key']=lambda:key
        with self.assertRaisesRegex(ValueError,'lifetime/stack'):ns['directory_request']('getattrlist',dict(r,rsp=1000))
        ns['memory']=lambda a,n:(_ for _ in ()).throw(RuntimeError('unreadable'))
        self.assertIn('unavailable',ns['attrlist'](3))
        self.assertIn('unavailable',ns['bounded_buffer'](3,1084))
        with self.assertRaisesRegex(ValueError,'negative'):ns['bounded_buffer'](3,-1)

class SelectedIssuerTests(__import__('unittest').TestCase):
    def fixture(self):
        from tools.observe_native_user_container import HELPERS
        key=[(7,'11',9,'13')];words={100:0xffffffff00000002,108:500,208:999}
        ns=dict(user_key=lambda:key[0],word=lambda a:words.get(a,0),packet=lambda *a:dict(size=29822,hex=bytes(40).hex()),memory=None)
        exec(HELPERS,ns)
        ns['user_key']=lambda:key[0]
        ns['system_owners'][key[0]]=dict(rsp=300,return_pc=77)
        r=dict(rsp=100,rbp=200,rip=50,rax=0,rdi=500,rsi=0x100000003,rdx=40,rcx=48,r8=1539,r9=0)
        return ns,key,r
    def test_effective_widths_malformed_and_separate_returns(self):
        ns,key,r=self.fixture();entry=ns['issuer_begin'](r)
        self.assertEqual(entry['request']['options'],3)
        self.assertEqual(entry['request']['priority'],2)
        self.assertFalse(entry['complete_header_extent'])
        raw=ns['issuer_return'](dict(r,rip=55,rax=0xffffffff))
        self.assertEqual(raw['signed32'],-1)
        public=ns['issuer_return'](dict(r,rsp=208,rax=0x10004005),True)
        self.assertEqual(public['entry']['raw_return'],0xffffffff)
        self.assertEqual(public['raw_result'],0x10004005)
        self.assertFalse(ns['issuer_pending'])
        self.assertTrue(ns['system_owners'])
    def test_lifetime_owner_and_reused_stack_refusals(self):
        ns,key,r=self.fixture()
        with self.assertRaisesRegex(ValueError,'outside'):ns['issuer_begin'](dict(r,rsp=300))
        ns['issuer_begin'](r)
        with self.assertRaisesRegex(ValueError,'reused'):ns['issuer_begin'](r)
        with self.assertRaisesRegex(ValueError,'stale'):ns['issuer_return'](dict(r,rsp=101,rip=55))
        with self.assertRaisesRegex(ValueError,'PC'):ns['issuer_return'](dict(r,rip=56))
        key[0]=(7,'11',10,'13')
        with self.assertRaisesRegex(ValueError,'missing'):ns['issuer_return'](r)
        key[0]=(7,'12',9,'13')
        with self.assertRaisesRegex(ValueError,'outside'):ns['issuer_begin'](r)
    def test_truncated_header_refuses_complete_extent(self):
        ns,key,r=self.fixture();ns['packet']=lambda *a:dict(size=40,hex=bytes(24).hex())
        self.assertFalse(ns['issuer_begin'](r)['complete_header_extent'])
    def test_installed_site_and_four_slot_rotation(self):
        from tools.observe_native_user_container import stage_selected_issuer
        from tools import run_native_lsd_volume_attributes as c
        config=dict(stages={'system_path_call':{},'system_path_return':{}})
        out=stage_selected_issuer(config,c.BUILD/'provider/libsystem_kernel.dylib')
        stages=out['stages'];active={'user_entry','readiness_rpc_entry','readiness_rpc_return','system_path_call'}
        for name in ['system_path_call','issuer_call','issuer_raw_return','issuer_public_return','system_path_return']:
            active.discard(name);active.difference_update(stages[name].get('remove',[]));active.update(stages[name].get('static_add',[]))
            self.assertLessEqual(len(active),4)

class CandidateDirectoryTests(DirectoryProducerTests):
    def production(self):
        import json
        from pathlib import Path
        from tools.observe_native_user_container import stage_directory_producer
        old=Path('/mnt/DATA/xsim-linux-cache/native-post-directory-null-20261029-r18/claude-continuation/run/attempt2/volume-config.json')
        return stage_directory_producer(json.loads(old.read_text()),Path('/mnt/DATA/xsim-linux-cache/native-fullpath-complete-comparison-20261030-r27/provider'),candidate_pin='7f2e377bb69204491763cbc340899f355929dc4f0bb990afde6a0c0775b8754f')

    def test_frozen_sites_and_four_slot_schedule(self):
        c=self.production();s=c['stages'];d=c['directory_derived']
        self.assertEqual((d['sim'],d['at']),(0x3f20,0x2330))
        self.assertEqual(d['route'],'candidate-direct-returns')
        active={'user_entry','readiness_rpc_entry','readiness_rpc_return','post_default_contents_call'}
        for name in ['post_default_contents_call','directory_public','directory_sim','directory_at','directory_raw','directory_public_return','post_default_contents_return']:
            self.assertIn(name,active)
            spec=s[name];active.difference_update([name]+spec.get('remove',[]));active.update(spec.get('static_add',[])+spec.get('add',[]))
            self.assertLessEqual(len(active),4)
        self.assertIn('post_contents_retain_call',active)
        self.assertNotIn('directory_cerror',active)

    def test_exact_capture_expressions_widths_outputs_and_refusals(self):
        from tools.observe_native_user_container import HELPERS
        ns={};exec(HELPERS,ns)
        key=(9,'10',11,'12');request=dict(lifetime=key,entry_rsp=100,return_address=200)
        ns.update(user_key=lambda:key,attr_result=lambda req,rax:dict(raw=rax))
        self.assertEqual(ns['directory_response'](request,dict(rsp=100,rip=99,rax=0),False)['raw'],0)
        self.assertEqual(ns['directory_response'](request,dict(rsp=108,rip=200,rax=0),True)['public_signed32'],0)
        self.assertEqual(ns['directory_response'](request,dict(rsp=108,rip=200,rax=0xffffffff),True)['public_signed32'],-1)
        for registers in [dict(rsp=109,rip=200,rax=0),dict(rsp=108,rip=201,rax=0)]:
            with self.assertRaises(ValueError):ns['directory_response'](request,registers,True)
        ns['user_key']=lambda:(9,'10',11,'13')
        with self.assertRaises(ValueError):ns['directory_response'](request,dict(rsp=100,rip=99,rax=0),False)

    def test_wrong_candidate_pin(self):
        import json
        from pathlib import Path
        from tools.observe_native_user_container import stage_directory_producer
        old=Path('/mnt/DATA/xsim-linux-cache/native-post-directory-null-20261029-r18/claude-continuation/run/attempt2/volume-config.json')
        with self.assertRaisesRegex(ValueError,'wrong candidate'):
            stage_directory_producer(json.loads(old.read_text()),Path('/mnt/DATA/xsim-linux-cache/native-fullpath-complete-comparison-20261030-r27/provider'),candidate_pin='0'*64)

    def test_candidate_direct_return_route_on_signal_trap_fault_host(self):
        import hashlib,json,os,shutil,subprocess,tempfile,time
        from pathlib import Path
        from tools.observe_native_user_container import render
        root=Path('/mnt/DATA/xsim-linux-cache/native-fullpath-receiving-20261030-r28/prepared/qualification');root.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=root))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/prctl.h>
static void handler(int n){}
static uint32_t attr[6]={5,0x8800000a,0,0,0,0};
static unsigned char output[1084];
static int failure;
__attribute__((noinline)) long lower(int fd,const char*p,void*a,void*b,long n,long o){uint32_t*q=b;q[0]=44;q[1]=0x88000008;q[2]=q[3]=q[4]=q[5]=q[6]=0;q[7]=2;q[8]=8;q[9]=3;((char*)b)[40]='/';((char*)b)[41]='x';return failure?-45:0;}
__attribute__((noinline)) long simulator(const char*p,void*a,void*b,long n,long o){return lower(-2,p,a,b,n,o);}
__attribute__((naked,noinline)) long wrapper(const char*p,void*a,void*b,long n,long o){asm volatile("call simulator; test %rax,%rax; jns 1f; mov $-1,%rax; 1: ret");}
__attribute__((noinline)) void* directory(void){long r=wrapper("/x",attr,output,1084,0x29);return r?(void*)0:(void*)output;}
__attribute__((noinline)) void continuation(void*p){asm volatile(""::"r"(p):"memory");}
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);alarm(15);failure=argc>3;signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);asm volatile("int3");void*p=directory();continuation(p);*(volatile int*)0=1;}
'''
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],capture_output=True,check=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        dis=subprocess.check_output(['objdump','-d',str(d/'fixture')],text=True)
        def call(name):return int(next(l for l in dis.splitlines() if '\tcall' in l and '<'+name+'>' in l).split(':')[0],16)
        production=self.production()['stages']
        names=dict(post_default_contents_call=call('directory'),post_default_contents_return=call('directory')+5,
                   directory_public=symbols['wrapper'],directory_sim=symbols['simulator'],directory_at=symbols['lower'],
                   directory_raw=call('simulator')+5,directory_public_return=0,post_contents_retain_call=call('continuation'))
        stages={name:dict(production[name],vm=vm) for name,vm in names.items()}
        for spec in stages.values():spec.pop('image',None)
        stages['post_default_contents_call']['capture']=dict(owner='owner_begin(r)',error_slot='0')
        stages['post_default_contents_call']['remove']=[]
        stages['post_default_contents_return']['capture']=dict(owner='owner_end(r)',value='rax')
        stages['post_contents_retain_call'].update(capture=dict(value='rdi'),static_add=[],once=False)
        for failed in (False,True):
            run=d/str(failed);run.mkdir()
            config=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,
                        initial=['post_default_contents_call'],stages=stages,release_path=str(run/'go'))
            (run/'observer.gdb').write_text(render(config))
            child=subprocess.Popen([str(d/'fixture'),str(run/'ready'),str(run/'go')]+(['fail'] if failed else []),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                end=time.monotonic()+4
                while not (run/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(run/'observer.gdb')],capture_output=True,text=True,timeout=20)
                (run/'stdout').write_text(result.stdout);(run/'stderr').write_text(result.stderr)
                records=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
                self.assertEqual(len(records),1,result.stdout+result.stderr)
                record=records[0];self.assertIsNone(record['error'],result.stdout+result.stderr)
                self.assertEqual(record['outcome'],'fault');self.assertEqual(len(record['traps']),1)
                events={e['kind']:e for e in record['events']}
                self.assertEqual(events['directory_raw']['response']['raw_result_signed64'],-45 if failed else 0)
                self.assertEqual(events['directory_public_return']['response']['public_signed32'],-1 if failed else 0)
                self.assertEqual(events['post_default_contents_return']['value'],0 if failed else symbols['output'])
                self.assertEqual(events['post_contents_retain_call']['value'],events['post_default_contents_return']['value'])
                owner=events['post_default_contents_return']['owner']
                self.assertTrue(owner['stack_matches']);self.assertTrue(owner['lifetime_matches'])
                if not failed:
                    from tools.run_native_fullpath_receiving import decode_packed
                    self.assertEqual(decode_packed(bytes.fromhex(events['directory_raw']['response']['buffer_after']['bytes']))['fullpath'],'/x')
            finally:
                if child.poll() is None:child.kill()
                child.communicate(timeout=3)
