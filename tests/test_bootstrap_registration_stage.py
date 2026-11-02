"""Exercise R4's exact schedule on the retained R9 signal/trap/fault program."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import signal
import subprocess
import time
import tempfile
import unittest
from unittest.mock import patch
from tools.observe_bootstrap_registration_stage import configuration, render
from tools import measure_bootstrap_registration_stage as controller
from tests import test_bootstrap_stat_route_observer as retained_fixture
from tests import test_lsd_registration_observer as engine_fixture


LOWER_C = r'''
struct attrs {unsigned short count,reserved;unsigned common,volume,directory,file,fork;};
static struct attrs attributes={5,0,0xd81f9e0d,0,5,1,0x240};
static char packet[256],statx_bytes[256];
__attribute__((noinline)) long fixture_linux(long nr,long a,long b,long c,long d,long e,long f){
 if(nr==332){((char*)e)[0]=23;return -13;} return 14;
}
__attribute__((noinline)) long fixture_attr(int fd,const char*p,struct attrs*a,char*b,unsigned long n,unsigned long o){
 fixture_linux(332,14,(long)"",0x1100,0x1fff,(long)statx_bytes,0);return -45;
}
__attribute__((noinline)) long fixture_bulk(int fd,struct attrs*a,char*b,unsigned long n,unsigned long o){return -45;}
extern int access_mode;
char fixture_policy[]="Sandbox";
__attribute__((noinline)) long fixture_rpc(long o,long p,long n,long a,long t,long pid,long*out){*out=0;return access_mode==7?-78:0;}
__attribute__((noinline)) long fixture_sandbox(const char*p,int n,void*a){long value;return fixture_rpc(0,(long)p,n,(long)a,0,0,&value)<0?-1:0;}
static void lower_calls(void){fixture_attr(-2,"/fixture/MobileCoreTypes.bundle",&attributes,packet,256,0x25);fixture_bulk(-2,&attributes,packet,256,0);}
'''


class RegistrationStageTests(unittest.TestCase):
    def fixture(self, access_mode, bundle_mode=6, wrong_image=False):
        def source(c,asm):
            c=c.replace('void *node_init(',LOWER_C+'\nvoid *node_init(')
            c=c.replace('{return mode==4?0:node;}','{lower_calls();return mode==4?0:node;}')
            # NSURL's frame sits between canAccessURL and the CF entry in the
            # original. This distinguishes pointer/caller matching from an
            # invalid assumption that CF inherits the access-check frame.
            asm=asm.replace('call access_cf\nmov %eax,%r15d','call access_nsurl\nmov %eax,%r15d')
            asm+='\naccess_nsurl: push %rbp\nmov %rsp,%rbp\nsub $16,%rsp\ncall access_cf\nleave\nret\n'
            start=asm.index('access_lower:');end=asm.index('lower_done: ret',start)+len('lower_done: ret')
            asm=asm[:start]+'access_lower: push %rbp\nmov %rsp,%rbp\nmov %rdx,%rcx\nlea fixture_policy(%rip),%rdi\nmov $2,%esi\nmov %rcx,%rdx\ncall fixture_sandbox\nleave\nret\n'+asm[end:]
            return c,asm
        def capture(directory,symbols,retained):
            cfg=configuration(dict(pid=0,start='0'))
            cfg.pop('pid');cfg.pop('start_ticks')
            cfg.update(image=retained['image'],sha256=retained['sha256'],text_vm=0x400000,fat_offset=0,
                       images={},release_path=str(directory/'go'),helper_directory=retained['helper_directory'])
            stages=cfg['stages']
            for name,spec in stages.items():
                spec.pop('image',None)
                if name in retained['stages'] and retained['stages'][name]['vm']:
                    spec['vm']=retained['stages'][name]['vm']
            direct=dict(registration='outer',d_node_return='node_result',d_predicate_return='predicate_result',
                        d_url_return='url_result',d_dir_return='dir_result',attribute_entry='fixture_attr',
                        bulk_entry='fixture_bulk',linux_entry='fixture_linux',sandbox_entry='fixture_sandbox',sandbox_rpc_entry='fixture_rpc')
            for name,symbol in direct.items():stages[name]['vm']=symbols[symbol]
            for name,call,size in [('b_check_return','check_call',6),('b_url_return','url_get_call',6),('b_create_return','create_call',5)]:
                stages[name]['vm']=symbols[call]+size
            stages['a_resource']['next_address']=str(symbols['access_cf'])
            cfg['access_return_abi']=deepcopy(retained['access_return_abi'])
            # Follow the complete operation, then let the fixture deliver its
            # fatal signal so qualification checks real signal transparency.
            stages['registration_return'].pop('finish')
            stages['registration_return']['static_add']=['fault_anchor']
            stages['fault_anchor']=dict(vm=symbols['main'],capture={},once=False)
            if wrong_image:cfg['sha256']='0'*64
            (directory/'stage.gdb').write_text(render(cfg))
            child=subprocess.Popen([str(directory/'fixture'),str(directory/'ready'),str(directory/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not (directory/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                self.assertTrue((directory/'ready').exists())
                result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(directory/'stage.gdb')],capture_output=True,text=True,timeout=15)
                (directory/'stage.stdout').write_text(result.stdout)
                (directory/'stage.stderr').write_text(result.stderr)
                self.assertEqual(result.returncode,0,result.stderr)
                record=json.loads(next(line.split('XSIM_REGISTRATION_RESULT ',1)[1] for line in result.stdout.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')))
                if wrong_image:
                    self.assertEqual(record['outcome'],'observer-error')
                    self.assertFalse((directory/'go').exists())
                    self.assertIn('TracerPid:\t0',Path('/proc',str(child.pid),'status').read_text())
                    return
                self.assertIsNone(record['error'],result.stdout+result.stderr)
                self.assertEqual(record['outcome'],'fault',str(directory))
                self.assertEqual(len(record['traps']),1)
                rows={event['kind']:event for event in record['events']}
                self.assertEqual(rows['attribute_entry']['request']['attributes']['common'],0xd81f9e0d)
                self.assertEqual(rows['attribute_return']['result'],-45)
                self.assertEqual(rows['bulk_return']['result'],-45)
                self.assertEqual(rows['linux_return']['result'],-13)
                self.assertEqual(rows['a_cf_return']['result_bool'],int(access_mode!=2))
                self.assertEqual(rows['d_operation']['data']['address'],rows['d_data_return']['data']['address'])
                if access_mode in (7,8):
                    self.assertEqual(rows['sandbox_entry']['policy'],'Sandbox')
                    self.assertEqual(rows['sandbox_rpc_entry']['operation'],0)
                    self.assertEqual(rows['sandbox_rpc_entry']['request'],2)
                    self.assertEqual(rows['sandbox_rpc_return']['result'],-78 if access_mode==7 else 0)
                    self.assertEqual(rows['sandbox_return']['result'],-1 if access_mode==7 else 0)
                if access_mode==7:self.assertEqual(rows['a_lower_result']['signed_result'],-1)
                if access_mode==4:self.assertEqual(rows['a_real_result']['result'],0)
                if access_mode==8:
                    self.assertEqual(rows['b_check_return']['result_bool'],1)
                    self.assertEqual(rows['b_create_return']['bundle']['address'],symbols['bundle_object'] if bundle_mode==1 else 0)
                self.assertEqual(rows['d_operation_return']['status'],0 if bundle_mode==1 else -10817)
                self.assertTrue(record['detach'])
                out,err=child.communicate(timeout=5)
                self.assertEqual(child.returncode,-signal.SIGSEGV)
                self.assertIn('handled=2',out)
            finally:
                if child.poll() is None:child.kill();child.wait()
                child.communicate()
        retained_fixture.RegistrationDataTests().fixture(bundle_mode,access_mode,fixture_capture=capture,fixture_source=source)

    def test_resource_false_raw_attributes_and_signals(self):self.fixture(2)
    def test_realpath_null_and_signals(self):self.fixture(4)
    def test_sandbox_false_and_signals(self):self.fixture(7)
    def test_bundle_null_after_successful_access(self):self.fixture(8)
    def test_registration_accepts_nonnull_data(self):self.fixture(8,1)
    def test_wrong_image_refuses_and_detaches(self):self.fixture(2,wrong_image=True)

    def test_all_schedules_fit_four_hardware_slots(self):
        cfg=configuration(dict(pid=1,start='2'))
        for name,spec in cfg['stages'].items():
            if name=='registration':
                self.assertEqual(len(spec['static_add']),4)
            elif name=='a_lower':
                self.assertEqual(len(spec['remove']),2)
                self.assertEqual(len(spec['static_add']),3)
            elif name=='a_lower_result':
                self.assertEqual(len(spec['static_add']),3)
            else:
                self.assertLessEqual(len(spec.get('static_add',[]))+len(spec.get('add',[]))+int('next_stage' in spec),1,name)
        self.assertIn('bounded_buffer=bounded_buffer',render(cfg))
        self.assertEqual(controller.ROOT.name,'bootstrap-lsd-registration-stage-20261102-r4')

    def test_engine_fault_and_detach_fixture_reused(self):
        with patch.object(engine_fixture,'render',render):
            engine_fixture.RegistrationObserverTests().capture('fault')

    def test_marker_requires_unique_prefix_and_pid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);prefix=root/'prefix';prefix.mkdir()
            (prefix/'.init.pid').write_text('42')
            output=root/'artifacts/run1';output.mkdir(parents=True)
            prepared=root/'prepared';prepared.mkdir()
            receipt=prepared/'candidate-owner.stdout'
            with patch.object(controller.prior.c,'LARGE',root):
                with self.assertRaises(ValueError):controller.marker_lifetime(output,prepared,str(prefix))
                row=dict(pid=42,start='4',argv=['darlingserver',str(prefix)])
                receipt.write_text(json.dumps(dict(server=[row])))
                self.assertEqual(controller.marker_lifetime(output,prepared,str(prefix)),row)
                (output/'candidate-owner.stdout').write_text(receipt.read_text())
                with self.assertRaises(ValueError):controller.marker_lifetime(output,prepared,str(prefix))


if __name__=='__main__':unittest.main()
