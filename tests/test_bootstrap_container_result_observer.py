import unittest
from tools.observe_bootstrap_container_result import compare_samples

class PassiveJoinTests(unittest.TestCase):
    def row(self,pid,when,data,action):
        return dict(pid=pid,start='7',tid=pid,call={'generation':2},line='Successfully '+action,
                    unix_time=when,hex=data.hex(),logged_size=len(data))
    def test_exact_complete_cross_process_payload_is_only_a_byte_match(self):
        body=b'ReplyContainerSet\0'+b'x'*40
        rows=[self.row(1,1,body,'read'),self.row(2,2,b'header'+body+b'trailer','wrote')]
        result=compare_samples(rows)
        self.assertEqual(result['byte_matches'][0]['payload_offset'],6)
        self.assertEqual(result['outer_api_result'],'unmeasured')
    def test_partial_or_stale_or_same_process_cannot_join(self):
        body=b'ReplyContainerSet\0'+b'x'*40
        for pid,when,partial in [(1,2,False),(2,12,False),(2,2,True)]:
            send=self.row(1,1,body,'read')
            if partial:send['logged_size']+=1
            self.assertEqual(compare_samples([send,self.row(pid,when,body,'wrote')])['byte_matches'],[])

    def test_headers_are_joined_only_with_same_thread_generation(self):
        import struct
        body=b'ReplyContainerSet\0'+b'x'*40
        header=struct.pack('<7I',19,len(body)+24,123,456,0,0x40000000,0)
        rows=[self.row(1,0,header,'read'),self.row(1,1,body,'read'),
              self.row(2,2,header[:24]+body,'wrote')]
        result=compare_samples(rows)['byte_matches'][0]
        self.assertEqual(result['sender_header']['local'],456)
        self.assertEqual(result['receiver_header']['id'],0x40000000)
        rows[1]['call']={'generation':3}
        self.assertIsNone(compare_samples(rows)['byte_matches'][0]['sender_header'])


class ControllerTests(unittest.TestCase):
    def test_owner_request_interrupts_only_debugger_child(self):
        import tempfile
        import subprocess
        import sys
        from pathlib import Path
        from tools.observe_bootstrap_container_result import controlled_debugger
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'stop').touch()
            result=controlled_debugger([sys.executable,'-c','import time; time.sleep(30)'],root/'stop',10,root/'out',root/'err')
            self.assertEqual(result['end_reason'],'owner-cleanup')
            self.assertNotIn('forced',result['end_reason'])

    def test_phases_keep_native_outer_return_and_public_error_separate(self):
        import json
        from pathlib import Path
        from tools.observe_bootstrap_container_result import user_resource_config
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        result=user_resource_config(original)
        stages=result['stages']
        self.assertEqual(stages['user_entry']['vm'],0xc15ac)
        self.assertEqual(stages['user_entry']['next_address'],'word(rsp)')
        self.assertEqual(stages['user_path']['vm'],0xc1687)
        self.assertEqual(stages['url_entry']['capture']['error_out'],'rcx')
        self.assertIn("saved['url_entry']['error_out']",stages['url_return']['capture']['error'])
        self.assertEqual(stages['returned']['static_add'] if 'static_add' in stages['returned'] else [],[])
        self.assertTrue(stages['returned']['finish'])
        self.assertNotIn('helper_directory',result)
        self.assertEqual(original['initial'],['path','call','volume_property_call'])


# Exercise the reused staged renderer against real signals, traps, faults,
# dynamic return sites, image refusals, attribute results and bounded detach.
from tests.test_lsd_registration_observer import RegistrationObserverTests

class ImageRefusalTests(unittest.TestCase):
    def test_missing_actual_executable_mapping_refuses(self):
        import os
        from tools.observer_mapped_image import checked_image_site
        with self.assertRaisesRegex(ValueError,'no executable image'):
            checked_image_site(os.getpid(),'','missing',0,'0'*64,lambda a,n:b'')

class VolumeProducerTests(unittest.TestCase):
    def test_selected_key_uses_volume_constructor_and_original_missing_value_error(self):
        import json
        from pathlib import Path
        from tools.observe_bootstrap_container_result import volume_producer_config
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        config=volume_producer_config(original);s=config['stages']
        self.assertEqual(s['volume_producer']['vm'],0x1980b)
        self.assertEqual(s['volume_producer']['next_address'],'word(rsp)')
        self.assertIn('_NSURLVolumeIDKey',s['url_entry']['next_stage'])
        self.assertEqual(s['missing_value_error']['vm'],0xf933)
        self.assertEqual(s['missing_value_error']['capture']['user_info'],'opaque(rdx)')
        self.assertEqual(s['volume_producer_return']['capture']['result_bool'],'rax & 0xff')

    def test_actual_detach_requires_receipt_outcome_and_zero_tracer(self):
        import json
        from tools.observe_bootstrap_container_result import validate_detach
        row=dict(error=None,detach='detached',outcome='following-operation')
        text=lambda r:'XSIM_REGISTRATION_RESULT '+json.dumps(r)
        self.assertTrue(validate_detach(text(row),{'exit_code':0},'TracerPid:\t0')['validated'])
        for changed,code,status in [(dict(row,error='fault'),0,0),(dict(row,detach=''),0,0),
                                    (dict(row,outcome='bounded'),0,0),(row,1,0),(row,0,5)]:
            with self.assertRaises(ValueError):validate_detach(text(changed),{'exit_code':code},'TracerPid:\t%d'%status)

class PreparationTests(unittest.TestCase):
    def test_preparation_sequence_on_signals_trap_fault_and_actual_dynamic_return(self):
        self.capture_preparation(False)

    def test_mount_preparation_failure_and_initial_zero_on_signals_trap_fault(self):
        self.capture_preparation(True)

    def test_lower_errno_chain_on_signals_trap_fault_and_detach(self):
        self.capture_preparation(True, True)

    def capture_preparation(self, mount, lower=False):
        import hashlib,json,os,signal,subprocess,tempfile,time,shutil
        from pathlib import Path
        from tools.observe_bootstrap_container_result import volume_preparation_config
        from tools.observe_lsd_registration import render
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        config=volume_preparation_config(original)
        if lower:
            from tools.observe_bootstrap_container_result import mount_attributes_config
            config=mount_attributes_config(original,Path('/mnt/DATA/xsim-linux-cache/bootstrap-platform-return-20261028-r1/prepared'))
        config.pop('pid',None);config.pop('start_ticks',None);config.pop('main_image',None)
        self.assertIn('preparation_path',config['stages']['url_entry']['static_add'])
        self.assertIn('preparation_init',config['stages']['url_entry']['static_add'])
        self.assertTrue(all(config['stages'][n].get('image')!='csi' for n in config['initial']))
        base=Path('/mnt/DATA/xsim-linux-cache/bootstrap-preparation-fixtures');base.mkdir(exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=base))
        source=r'''
#define _GNU_SOURCE
#include <stdio.h>
#include <signal.h>
#include <unistd.h>
#include <sys/prctl.h>
char path[1024]="/selected/original";char attrs[512];char raw[512];long output;
int masks[6]={5,0x80000200,0,0,0,0};
static int handled;static void handler(int s){handled++;}
extern void sequence(void);
__asm__(".text\n.global sequence\nsequence:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %r12\n"
"lea path(%rip),%rdi\nmov %rdi,%rdx\nmov $1024,%rcx\nmov $1,%rsi\n"
".global preparation_path\npreparation_path:\nnop\nmov $1,%rax\n"
".global preparation_path_return\npreparation_path_return:\nnop\n"
"lea path(%rip),%rdi\nlea masks(%rip),%rsi\nlea raw(%rip),%rdx\nmov $512,%rcx\nmov $37,%r8\n"
".global preparation_attributes\npreparation_attributes:\nnop\nxor %rax,%rax\n"
".global preparation_attributes_return\npreparation_attributes_return:\nnop\n"
"lea path(%rip),%rsi\nlea masks(%rip),%rdx\nlea raw(%rip),%rcx\nlea attrs(%rip),%r9\nxor %r8,%r8\n"
".global preparation_parse\npreparation_parse:\nnop\nlea attrs(%rip),%rbx\nmov $0x4000,%eax\n"
".global preparation_branch\npreparation_branch:\nnop\n"
".global preparation_zero\npreparation_zero:\nmovl $0,0x70(%rbx)\n"
".global preparation_zero_written\npreparation_zero_written:\nnop\n"
"lea path(%rip),%rdi\nlea attrs(%rip),%rsi\nlea output(%rip),%rdx\ncall volume_producer\npop %r12\npop %rbx\nleave\nret\n"
".global volume_producer\nvolume_producer:\nmovq $0,(%rdx)\nmov $1,%eax\nret\n");
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");sequence();printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
'''
        if mount:
            source=source.replace('long output;', 'long output;long slot;char table[2168];long table_slot=(long)table;')
            source=source.replace('"lea path(%rip),%rdi\\nmov %rdi,%rdx',
                '"lea attrs(%rip),%rdi\\nmov $272,%rdx\\nxor %rsi,%rsi\\ncall preparation_init\\nlea path(%rip),%rdi\\nmov %rdi,%rdx')
            start=source.index('".global preparation_zero\\n')
            end=source.index('"lea path(%rip),%rdi\\nlea attrs',start)
            source=source[:start]+r'''"lea slot(%rip),%rdi\nlea table(%rip),%rcx\nxor %rsi,%rsi\nxor %rdx,%rdx\nxor %r8,%r8\nxor %r9,%r9\n"
".global preparation_prepare\npreparation_prepare:\nnop\nlea table_slot(%rip),%rdi\nmov $2,%rsi\nxor %r15,%r15\n"
".global preparation_table\npreparation_table:\nnop\nmov $1,%rax\n"
".global preparation_table_return\npreparation_table_return:\nnop\nxor %r12,%r12\n"
".global preparation_table_decision\npreparation_table_decision:\nnop\nlea path(%rip),%rdi\nlea masks(%rip),%rsi\nlea raw(%rip),%rdx\nmov $512,%rcx\nmov $9,%r8\n"
".global preparation_mount_attributes\npreparation_mount_attributes:\nnop\nmov $45,%rax\n"
".global preparation_mount_attributes_return\npreparation_mount_attributes_return:\nnop\nmov $45,%r12\nmov %rcx,-0x6c8(%rbp)\n"
".global preparation_failure\npreparation_failure:\nnop\nxor %rax,%rax\n"
".global preparation_prepare_return\npreparation_prepare_return:\nnop\n"
'''+source[end:]
            source=source.replace('mov $0x4000,%eax', 'xor %eax,%eax')
            source=source.replace('".global volume_producer\\n',
                '".global preparation_init\\npreparation_init:\\nmovq $0,0x70(%rdi)\\nret\\n.global volume_producer\\n')
        if lower:
            source=source.replace('long output;', 'long output;int errslot;')
            source=source.replace('preparation_mount_attributes:\\nnop\\nmov $45,%rax',
                'preparation_mount_attributes:\\nnop\\nmov %r8,%r9\\nmov %rcx,%r8\\nmov %rdx,%rcx\\nmov %rsi,%rdx\\nmov %rdi,%rsi\\nmov $-2,%rdi\\n.global lower_adapter\\nlower_adapter:\\nnop\\ncall lower_linux\\nmov $-45,%rax\\n.global lower_raw\\nlower_raw:\\nnop\\nmov $45,%rdi\\n.global lower_cerror\\nlower_cerror:\\nnop\\nmovl $45,errslot(%rip)\\n.global lower_errno_global\\nlower_errno_global:\\nnop\\nlea errslot(%rip),%rax\\nmov %rax,-0x28(%rsp)\\n.global lower_errno_tls\\nlower_errno_tls:\\nnop\\nmovl $45,(%rax)\\n.global lower_errno_done\\nlower_errno_done:\\nnop\\nmov $-1,%rax')
            source=source.replace('".global preparation_init\\n',
                '".global lower_linux\\nlower_linux:\\nmov $0,%rax\\nret\\n.global preparation_init\\n')
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-g','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
        config.update(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,images={},initial=(['preparation_init','preparation_path','volume_producer'] if mount else ['preparation_path','volume_producer']),release_path=str(d/'go'))
        names=[n for n in config['stages'] if n.startswith('preparation_') or (lower and n.startswith('lower_'))]+['volume_producer','volume_producer_return']
        config['stages']={n:config['stages'][n] for n in names}
        for name,spec in config['stages'].items():
            spec.pop('image',None)
            if name in symbols:spec['vm']=symbols[name]
        if lower:config['stages']['lower_errno_global']['capture']['global_storage']='opaque(%d,4)'%symbols['errslot']
        if lower:
            config['stages']['resource_return']=dict(vm=symbols['volume_producer']+1,capture={})
            config['initial'].append('resource_return')
            config['stages']['preparation_prepare_return']['next_address']=str(symbols['volume_producer']+1)
        config['stages']['preparation_path'].pop('selected_only',None)
        config['stages']['preparation_path']['select_thread']=True
        config['stages']['volume_producer_return']['finish']=True
        config['stages']['volume_producer_return']['static_add']=[]
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(result.stdout);(d/'gdb.stderr').write_text(result.stderr)
            record=json.loads(next(l.split(' ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(record['error'],result.stdout+result.stderr)
            self.assertEqual(record['outcome'],'following-operation');self.assertEqual(len(record['traps']),1)
            events={e['kind']:e for e in record['events']}
            self.assertEqual(events['preparation_path_return']['path'],'/selected/original')
            self.assertEqual(events['preparation_attributes']['request']['options'],37)
            self.assertEqual(events['preparation_branch']['bit14'],0 if mount else 1)
            if mount:
                self.assertEqual(events['preparation_prepare_return']['result_bool'],0)
                self.assertEqual(events['preparation_table_decision']['internal_error'],0)
                self.assertEqual(events['preparation_table_return']['count'],1)
                self.assertEqual(events['preparation_mount_attributes_return']['response']['raw_result_signed64'],-1 if lower else 45)
                if lower:
                    self.assertEqual(events['lower_raw']['response']['raw_result_signed64'],-45)
                    self.assertEqual(events['lower_cerror']['errno_argument'],45)
                    self.assertEqual(events['lower_errno_done']['tls_storage']['bytes'],'2d000000')
                    self.assertIn('lower_linux_return',events)
                self.assertEqual(events['preparation_failure']['internal_error'],45)
                self.assertEqual(events['preparation_init_return']['attributes']['address'],events['preparation_parse']['attributes']['address'])
                self.assertEqual(bytes.fromhex(events['preparation_init_return']['attributes']['bytes'])[112:116],b'\0'*4)
            else:self.assertEqual(events['preparation_zero_written']['field_after'],0)
            self.assertEqual(events['preparation_parse']['attributes']['address'],events['volume_producer']['attributes']['address'])
            self.assertIn('detached',record['detach'].lower())
            out,err=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
        finally:
            if child.poll() is None:child.kill()
            child.communicate()
