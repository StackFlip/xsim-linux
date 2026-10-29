"""Exercise the final renderer with ordinary signals, traps, faults and detach."""
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools.observe_native_volume_attributes import render
from unittest.mock import patch

class Qualification(RegistrationObserverTests):
    def setUp(self):
        p=patch('tests.test_lsd_registration_observer.render',render)
        p.start();self.addCleanup(p.stop)

class CensusRaceTests(__import__('unittest').TestCase):
    def test_exited_loader_is_skipped_before_any_attach(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.observe_native_volume_attributes import capture
        controller=SimpleNamespace(save=lambda *args:None,processes=lambda:[dict(comm='mldr',pid=123)])
        with patch('tools.observe_native_volume_attributes.time.monotonic',side_effect=[0,1,500]),patch('tools.observe_native_volume_attributes.time.sleep'),patch('pathlib.Path.read_text',side_effect=FileNotFoundError):
            with self.assertRaisesRegex(RuntimeError,'CoreServices not observed'):capture(controller,threading.Event())


class GetterStageTests(__import__('unittest').TestCase):
    @property
    def config(self):
        import json
        from pathlib import Path
        from tools.observe_native_volume_attributes import configure
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        return configure(original,Path('/mnt/DATA/xsim-linux-cache/native-lsd-volume-attributes-20261028-r1/prepared'))

    def test_getter_stage_reads_statfs_fsid_and_mount_name(self):
        stages=self.config['stages']
        getter=stages['volume_getter']
        self.assertEqual(getter['vm'],0x26a4f)
        self.assertEqual(getter['image'],'csi')
        self.assertTrue(getter['selected_only'])
        self.assertIn('opaque(rdi+0x30,8)',getter['capture']['statfs_fsid'])
        self.assertIn('string(rdi+0x58)',getter['capture']['selected_mount'])
        self.assertEqual(stages['preparation_mount']['static_add'],['volume_getter','preparation_mount_return'])
        self.assertEqual(stages['preparation_mount_return']['capture']['field_before'],'word(rbx+0x70) & 0xffffffff')

    def test_openat_fd_identity_is_observer_owned(self):
        capture=self.config['stages']['lower_linux_return']['capture']
        self.assertIn('fd_identity(pid,saved',capture['fd_identity'])
        self.assertIn("number']==257",capture['openat_identity'])
        self.assertIn('fd_identity(pid,rax)',capture['openat_identity'])

    def simulate(self,stages,sequence,initial):
        """Mirror the engine's transitions; adding a fifth site must fail."""
        sites=set(initial);peak=len(sites);armed=[]
        for kind,resolved in sequence:
            assert kind in sites,(kind,'hit while not armed; sites='+repr(sites))
            spec=stages[kind]
            for name in spec.get('remove',[])+[kind]:
                sites.discard(name)
            for name in spec.get('add',[])+spec.get('static_add',[])+([resolved] if resolved else []):
                assert name not in sites,(kind,'duplicate hardware role '+name)
                assert len(sites)<4,(kind,'would exceed four hardware sites')
                sites.add(name)
            peak=max(peak,len(sites))
            armed.append((kind,sorted(sites)))
        return peak,armed

    def test_success_path_stays_within_four_sites_armed_for_getter(self):
        stages=self.config['stages']
        sequence=['preparation_mount','volume_getter','preparation_mount_return',
                  'preparation_mount_written']
        peak,armed=self.simulate(stages,[(kind,None) for kind in sequence],
            ['volume_producer','resource_return','preparation_mount'])
        self.assertEqual(peak,4)
        window=dict(armed)['preparation_mount']
        self.assertIn('volume_getter',window)
        self.assertEqual(len(window),4)

    def test_prior_failure_path_stays_within_four_sites(self):
        stages=self.config['stages']
        syscall=['lower_linux','lower_linux_return']*3
        failure=['resource_entry','url_entry','preparation_path','preparation_path_return',
                 'preparation_attributes','preparation_attributes_return','preparation_parse',
                 'preparation_branch','preparation_prepare','preparation_table','preparation_table_return',
                 'preparation_table_decision','preparation_mount_attributes','lower_adapter',
                 *syscall,'lower_linux','lower_linux_return','lower_raw',
                 'preparation_mount_attributes_return','preparation_failure','preparation_prepare_return',
                 'resource_return']
        resolutions={'preparation_branch':'preparation_prepare','preparation_prepare_return':None,
                    'url_return':None,'resource_return':None}
        peak,_=self.simulate(stages,[(kind,resolutions.get(kind)) for kind in failure],['resource_entry'])
        self.assertLessEqual(peak,4)

    def test_complete_packed_success_to_null_volume_registration_stays_within_four(self):
        stages=self.config['stages']
        path=['resource_entry','url_entry','preparation_path','preparation_path_return',
              'preparation_attributes','preparation_attributes_return','preparation_parse','preparation_branch',
              'preparation_prepare','preparation_table','preparation_table_return','preparation_table_decision',
              'preparation_mount_attributes','lower_adapter','lower_linux','lower_linux_return',
              'lower_linux','lower_linux_return','lower_raw','preparation_mount_attributes_return',
              'preparation_prepare_return','preparation_mount','volume_getter','preparation_mount_return',
              'preparation_mount_written','volume_producer','volume_producer_return','url_return',
              'missing_value_error','missing_value_error_return','resource_return','error_conversion',
              'error_conversion_return','returned']
        resolved=dict(preparation_branch='preparation_prepare',preparation_prepare_return='preparation_mount',
                      url_return='missing_value_error',resource_return='error_conversion')
        peak,_=self.simulate(stages,[(k,resolved.get(k)) for k in path],['resource_entry'])
        self.assertEqual(peak,4)

    def test_exact_getter_and_openat_expressions_on_signal_trap_fault_host(self):
        import hashlib,json,os,shutil,signal,subprocess,tempfile,time
        from pathlib import Path
        from tests.test_lsd_registration_observer import HELPER
        root=Path(tempfile.mkdtemp(prefix='volume-expressions-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/prctl.h>
static volatile int handled;
static int descriptor;
static unsigned char row[1200];
static void handler(int s){handled++;}
__attribute__((noinline)) long linux_call(long number,long arg,long path){return descriptor;}
__attribute__((noinline)) long getter(void *p){return *(unsigned int*)((char*)p+0x30);}
int main(int argc,char **argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 descriptor=open(argv[0],O_RDONLY);
 *(unsigned int*)(row+0x30)=0x12345678;
 __builtin_memcpy(row+0x58,"/selected/runtime",18);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 linux_call(257,-100,(long)argv[0]);linux_call(332,descriptor,0);getter(row);
 printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;
}
'''
        (root/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-O0','-g','-o',str(root/'fixture'),str(root/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(root/'fixture')],text=True).splitlines() if len(l.split())==3}
        import copy
        stages=copy.deepcopy(self.config['stages'])
        selected={k:stages[k] for k in ('lower_linux','lower_linux_return','volume_getter')}
        selected['lower_linux'].pop('image',None)
        selected['volume_getter'].pop('image',None)
        selected['lower_linux'].update(vm=symbols['linux_call'],selected_only=False)
        selected['lower_linux_return'].update(selected_only=False,remove=['volume_getter'],static_add=['lower_linux','volume_getter'])
        selected['volume_getter'].update(vm=symbols['getter'],selected_only=False)
        config=dict(image=str(root/'fixture'),sha256=hashlib.sha256((root/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['lower_linux'],stages=selected,release_path=str(root/'go'),helper_directory=str(HELPER.parent))
        (root/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(root/'fixture'),str(root/'ready'),str(root/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (root/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((root/'ready').exists())
            result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(root/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (root/'gdb.stdout').write_text(result.stdout);(root/'gdb.stderr').write_text(result.stderr)
            self.assertEqual(result.returncode,0,result.stderr)
            record=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(record['error'],result.stdout+result.stderr)
            self.assertEqual(record['outcome'],'fault');self.assertEqual(len(record['traps']),1)
            events=record['events'];returns=[e for e in events if e['kind']=='lower_linux_return']
            self.assertEqual(len(returns),2)
            for identity in (returns[0]['openat_identity'],returns[1]['fd_identity']):
                self.assertNotIn('unavailable',identity);self.assertEqual(identity['stat']['inode'],(root/'fixture').stat().st_ino)
                self.assertIn('mnt_id:',identity['fdinfo']);self.assertEqual(identity['fstatfs']['result'],0)
            getter=next(e for e in events if e['kind']=='volume_getter')
            self.assertEqual(getter['statfs_fsid']['bytes'],'7856341200000000')
            self.assertEqual(getter['selected_mount'],'/selected/runtime')
            out,err=child.communicate(timeout=3)
            self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
            self.assertIn('detached',record['detach'].lower())
        finally:
            if child.poll() is None:child.kill()
            child.communicate()

class AssociationTests(__import__('unittest').TestCase):
    def test_historical_path_resolves_only_after_executable_mapping(self):
        from tools.observe_native_volume_attributes import associate_images
        config=dict(image='/System/Library/CoreServices',sha256='pinned',images={})
        maps='1000-2000 r--p 0000 00:01 7 /current/RuntimeRoot/System/Library/CoreServices'
        with self.assertRaisesRegex(ValueError,'no authenticated executable'):associate_images(config,123,maps,None)
        with patch('tools.observer_mapped_image.checked_image_site',return_value={'inode':7}) as check:
            result,receipt=associate_images(config,123,maps.replace('r--p','r-xp'),None)
            self.assertEqual(result['image'],'/current/RuntimeRoot/System/Library/CoreServices')
            self.assertEqual(receipt['main']['inode'],7)
            self.assertEqual(config['image'],'/System/Library/CoreServices')
            self.assertEqual(check.call_args.args[4],'pinned')
    def test_matching_name_with_wrong_identity_refuses(self):
        from tools.observe_native_volume_attributes import associate_images
        with patch('tools.observer_mapped_image.checked_image_site',side_effect=ValueError('inode mismatch')):
            with self.assertRaisesRegex(ValueError,'inode mismatch'):
                associate_images(dict(image='/CoreServices',sha256='pinned'),123,'1000-2000 r-xp 0000 00:01 7 /current/CoreServices',None)

class StopTests(__import__('unittest').TestCase):
    def test_stop_event_requests_real_debugger_detach_and_joins_watcher(self):
        import tempfile,threading,time
        from pathlib import Path
        from tools.observe_native_volume_attributes import stop_aware_debugger
        stop=threading.Event();stop.set()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'stop'
            def debugger(*args):
                deadline=time.monotonic()+1
                while not path.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(path.exists());return {'exit_code':0}
            with patch('tools.observe_native_volume_attributes.controlled_debugger',side_effect=debugger):
                self.assertEqual(stop_aware_debugger([],path,1,None,None,stop),{'exit_code':0})
