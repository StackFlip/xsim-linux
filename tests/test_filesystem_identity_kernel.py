import json
from pathlib import Path
import tempfile
import unittest
from tools import run_filesystem_identity_kernel as runner
class EvidenceRunnerTests(unittest.TestCase):
    def test_direct_original_selects_real_image_observes_fault_and_detaches(self):
        import hashlib,subprocess
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work);runtime=root/'RuntimeRoot';image=runtime/'usr/libexec/lsd'
            image.parent.mkdir(parents=True)
            source=root/'fixture.c';source.write_text(r'''
#include <signal.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <stdio.h>
#include <string.h>
volatile sig_atomic_t count;
void handler(int s){count++;}
int main(){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);alarm(20);
/* Wait for the real observer, instead of faulting after a two-second race. */
int tracer=0;char line[256];
while(!tracer){FILE*f=fopen("/proc/self/status","r");if(!f)return 20;
while(fgets(line,sizeof(line),f))if(!strncmp(line,"TracerPid:",10))sscanf(line+10,"%d",&tracer);
fclose(f);if(!tracer)usleep(1000);}
raise(SIGRTMIN+1);__asm__ volatile("int3");
printf("handled=%d\n",count);fflush(stdout);*(volatile int*)0=1;}
''')
            subprocess.run(['gcc','-g','-O0','-fno-omit-frame-pointer',str(source),'-o',str(image)],check=True,capture_output=True)
            observer=Path(runner.__file__).with_name('observe_filesystem_identity_parent.py')
            receipt=root/'qualified.json';receipt.write_text(json.dumps(dict(successful=True,inputs=dict(observers={str(observer):hashlib.sha256(observer.read_bytes()).hexdigest()}))))
            def census():
                rows=[]
                for p in Path('/proc').iterdir():
                    if not p.name.isdigit():continue
                    try:
                        if p.joinpath('exe').resolve()!=image:continue
                        raw=p.joinpath('stat').read_text()
                        rows.append(dict(comm='mldr',pid=int(p.name),start=raw[raw.rindex(')')+2:].split()[19]))
                    except (FileNotFoundError,ProcessLookupError,PermissionError):continue
                return rows
            with patch.object(runner,'DATA',root),patch.object(runner,'DIRECT_ORIGINAL_QUALIFICATION',receipt),patch.object(runner,'direct_loader_command',return_value=['env',str(image)]),patch.object(runner,'checked_reverse') as floor,patch('tools.run_bootstrap_lsd_user_container.census',side_effect=census):
                runner.measure_direct_original(runtime,root/'prefix',[],['TEST_ENV=value'])
            floor.assert_called_once()
            selected=json.loads((root/'direct-original-selected.json').read_text())
            self.assertEqual(selected['config']['image'],str(image))
            self.assertEqual(json.loads((root/'direct-original/receipt.json').read_text())['exit_code'],-11)
            self.assertIn('handled=2',(root/'direct-original/stdout').read_text())
            output=(root/'direct-original-observer/stdout').read_text()
            observer_receipt=json.loads((root/'direct-original-observer/receipt.json').read_text())
            self.assertEqual(observer_receipt['exit_code'],0,repr(observer_receipt)+'\n'+output+'\n'+(root/'direct-original-observer/stderr').read_text())
            state=json.loads(next(l.split(' ',1)[1] for l in output.splitlines() if l.startswith('XSIM_PARENT_RESULT ')))
            self.assertEqual(state['signals'],['SIGTRAP','SIGSEGV'])
            self.assertIn('detached',state['detach'])
            self.assertEqual(json.loads((root/'direct-original-observer/receipt.json').read_text())['exit_code'],0)

    def test_live_disk_floor_nonzero_stops_controller(self):
        old=runner.DATA
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            try:
                runner.DATA=Path(work)
                command=['python3',str(Path(__file__).resolve().parents[1]/'tools/disk_floor.py'),'--floor-gib','1000000000000']
                with self.assertRaisesRegex(RuntimeError,'owned reversal failed'):
                    runner.checked_reverse('floor-refusal',command)
                receipt=json.loads((Path(work)/'floor-refusal/receipt.json').read_text())
                self.assertEqual(receipt['exit_code'],1)
                self.assertIn('BELOW FLOOR',(Path(work)/'floor-refusal/stderr').read_text())
            finally:runner.DATA=old

    def test_exit_streams_and_exact_command(self):
        old=runner.DATA
        with tempfile.TemporaryDirectory(dir=old.parent) as work:
            try:
                runner.DATA=Path(work)
                command=['python3','-c','import sys;print("result");sys.stderr.write("error");sys.exit(7)']
                self.assertEqual(runner.record('failed',command),7)
                p=Path(work)/'failed'
                self.assertEqual((p/'stdout').read_text(),'result\n')
                self.assertEqual((p/'stderr').read_text(),'error')
                self.assertEqual(json.loads((p/'receipt.json').read_text())['command'],command)
                with self.assertRaises(FileExistsError):runner.record('failed',command)
            finally:runner.DATA=old
    def test_server_log_tail_has_finite_extent(self):
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d:
            p=Path(d);(p/'source').write_bytes(b'old-prefix-and-new-tail')
            runner.capture_server_log(p/'source',p/'tail',8)
            self.assertEqual((p/'tail').read_bytes(),b'new-tail')
            receipt=json.loads((p/'tail.extent.json').read_text())
            self.assertEqual(receipt['length'],8);self.assertFalse(receipt['complete'])

    def test_direct_loader_is_explicit_and_has_no_other_owner(self):
        command=runner.direct_loader_command(Path('/original/lsd'),Path('/owned/overlay'),Path('/owned/prefix'))
        self.assertEqual(command[-1],'/Volumes/SystemRoot/original/lsd')
        self.assertIn('__mldr_sockpath=/owned/prefix/.darlingserver.sock',command)
        self.assertIn('__mldr_DYLD_ROOT_PATH=/usr/libexec/darling',command)
        self.assertNotIn('darling',command)
        self.assertLess(command.index('/usr/bin/env'),command.index('DYLD_ROOT_PATH=/Volumes/SystemRoot/owned/overlay'))

    def test_owner_authentication_refuses_namesakes_and_wrong_mounts(self):
        baseline=dict(Id=runner.OWNER_ID,Name='/xsim-native',State=dict(Running=False),HostConfig=dict(PidMode='',Privileged=False),Mounts=[dict(Destination='/workspace',Source='/home/sal/dev/xsim-linux',RW=True),dict(Destination='/mnt/DATA/xsim-linux-cache',Source=runner.CACHE_SOURCE,RW=True),dict(Destination='/runtime-image.dmg',Source='/original',RW=False)])
        runner.validate_owner(baseline,False)
        import copy
        for change in ['id','running','mount','isolation','runtime']:
            candidate=copy.deepcopy(baseline)
            if change=='id':candidate['Id']='f'*64
            if change=='running':candidate['State']['Running']=True
            if change=='mount':candidate['Mounts'][0]['Source']='/other'
            if change=='isolation':candidate['HostConfig']['PidMode']='host'
            if change=='runtime':candidate['Mounts'][2]['RW']=True
            with self.subTest(change=change),self.assertRaises(RuntimeError):runner.validate_owner(candidate,False)

    def test_recreated_owner_keeps_legacy_receipts_out_of_live_authorization(self):
        import copy
        current=dict(Id=runner.OWNER_ID,Name='/xsim-native',State=dict(Running=False),Config=dict(Hostname=runner.OWNER_HOSTNAME),HostConfig=dict(PidMode='',Privileged=False),Mounts=[dict(Destination='/workspace',Source='/home/sal/dev/xsim-linux',RW=True),dict(Destination=str(runner.LARGE),Source=runner.CACHE_SOURCE,RW=True),dict(Destination='/runtime-image.dmg',Source='/original',RW=False)])
        # Use only identity/config data; no container lifecycle in this test.
        current['State']['Running']=False
        runner.validate_owner(current,False)
        old=copy.deepcopy(current);old['Id']=runner.LEGACY_OWNER_ID
        next(m for m in old['Mounts'] if m['Destination']==str(runner.LARGE))['Source']=str(runner.LARGE)
        with self.assertRaisesRegex(RuntimeError,'wrong owner'):runner.validate_owner(old,False)
        runner.validate_owner(old,False,retained=True)
        old['State']['Running']=True
        with self.assertRaisesRegex(RuntimeError,'must be stopped'):runner.validate_owner(old,True,retained=True)
        self.assertEqual(current['Config']['Hostname'],runner.OWNER_HOSTNAME)

    def test_durable_baseline_is_exclusive_and_reverse_failure_is_fatal(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.DATA.parent) as work:
            p=Path(work)/'baseline.json'
            runner.durable_json(p,dict(value=1))
            self.assertEqual(json.loads(p.read_text()),dict(value=1))
            with self.assertRaises(FileExistsError):runner.durable_json(p,dict(value=2))
        with patch.object(runner,'record',return_value=1):
            with self.assertRaises(RuntimeError):runner.checked_reverse('failed',['umount','/owned'])

    def test_replacement_transaction_restores_existing_and_removes_new_targets(self):
        import os
        with tempfile.TemporaryDirectory(dir=runner.DATA.parent) as work:
            root=Path(work);old=root/'old';new=root/'new';source=root/'candidate'
            old.write_bytes(b'accepted');old.chmod(0o640);source.write_bytes(b'candidate')
            baseline=old.stat()
            rows=runner.backup_targets({old:source,new:source},root/'backup')
            self.assertTrue((root/'backup/baseline.json').exists())
            old.write_bytes(source.read_bytes());new.write_bytes(source.read_bytes())
            runner.restore_targets(root/'backup')
            self.assertEqual(old.read_bytes(),b'accepted');self.assertFalse(new.exists())
            self.assertEqual(old.stat().st_mode,baseline.st_mode)
            self.assertEqual(old.stat().st_mtime_ns,baseline.st_mtime_ns)
            (root/'backup/0').write_bytes(b'corrupt')
            with self.assertRaises(RuntimeError):runner.restore_targets(root/'backup')

    def test_launch_data_is_confined_and_matches_existing_producer(self):
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work)
            warning,parent=runner.prepare_launch_data(root,root/'prefix','org.test.launchd_sim')
            self.assertEqual(warning.read_bytes(),b'')
            self.assertEqual(warning.stat().st_mode&0o777,0o644)
            self.assertEqual(parent.stat().st_mode&0o777,0o700)
            with self.assertRaises(ValueError):runner.prepare_launch_data(root,root.parent/'other','test')
            with self.assertRaises(ValueError):runner.prepare_launch_data(root,root/'prefix','../other')

    def test_prefix_socket_length_refuses_before_install(self):
        runner.validate_prefix_length(Path('/mnt/DATA/xsim-linux-cache/fir2/prefix'))
        with self.assertRaises(ValueError):runner.validate_prefix_length(Path('/mnt/DATA/xsim-linux-cache/filesystem-identity-recipient-route-20261029-r2/route2/prefix'))

    def test_reuse_authenticates_prior_snapshot_and_prefix(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work);prefix=root/'prefix';prefix.mkdir()
            (root/'original-pins.json').write_text(json.dumps(dict(provider_snapshot_sha256=runner.CANDIDATE_PIN)))
            (root/'server-identity.json').write_text(json.dumps(dict(process=dict(argv=['darlingserver',str(prefix)]))))
            with patch.object(runner,'REUSE_RECEIPT',root),patch.object(runner,'DATA',root):
                runner.prepare_run_prefix(prefix)
                self.assertFalse(json.loads((root/'prefix-reuse.json').read_text())['new_prefix'])
                with self.assertRaises(RuntimeError):runner.prepare_run_prefix(root/'other')
            continuation=root/'continuation';continuation.mkdir()
            with self.assertRaises(ValueError):runner.prepare_launch_data(continuation,prefix,'org.test.reused')
            with patch.object(runner,'REUSE_RECEIPT',root),patch.object(runner,'DATA',continuation):
                runner.prepare_run_prefix(prefix)
                _,parent=runner.prepare_launch_data(continuation,prefix,'org.test.reused')
                self.assertEqual(parent,prefix/'private/var/tmp/org.test.reused')
            with patch.object(runner,'REUSE_RECEIPT',None):
                with self.assertRaises(RuntimeError):runner.prepare_run_prefix(prefix)

    def test_staging_requires_observer_readiness(self):
        from concurrent.futures import Future
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d:
            p=Path(d)/'armed';f=Future();f.set_result(0)
            with self.assertRaisesRegex(RuntimeError,'before arming'):runner.wait_observer_ready(p,f,1)
            p.touch();runner.wait_observer_ready(p,f,1)

    def test_bootstrap_boundary_requires_executable_parent_and_transport(self):
        suffixes=['/RuntimeRoot/sbin/launchd_sim','/RuntimeRoot/usr/lib/system/libxpc.dylib','/usr/lib/system/libsystem_kernel.dylib']
        rows=['1000-2000 r-xp 0000 00:01 1 '+s for s in suffixes]
        self.assertTrue(runner.bootstrap_maps_ready('\n'.join(rows)))
        self.assertFalse(runner.bootstrap_maps_ready('\n'.join(rows[:2])))
        self.assertFalse(runner.bootstrap_maps_ready('\n'.join(rows).replace('r-xp','r--p')))

    def test_helper_launch_preserves_original_command(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d:
            root=Path(d);receipt=root/'qualified.json';receipt.write_text(json.dumps(dict(successful=True,inputs=dict(observers=dict(helper='pin')))))
            (root/'bootstrap').mkdir();(root/'bootstrap/armed').touch()
            command=['env','DPREFIX=/owned','darling','shell','unchanged-helper']
            with patch.object(runner,'DATA',root),patch.object(runner,'BOOTSTRAP_QUALIFICATION',receipt),patch('tools.build_filesystem_identity.sha',return_value='pin'),patch('tools.run_bootstrap_lsd_user_container.census',return_value=[dict(pid=__import__('os').getpid(),argv=['/usr/libexec/shellspawn'],state='S')]),patch.object(runner,'observe_host_launchd',return_value=0) as host,patch.object(runner,'observe_bootstrap_receiver',return_value=0),patch.object(runner,'wait_observer_ready'),patch.object(runner,'record',return_value=0) as record:
                runner.launch_bootstrap_helper(dict(helper='/owned/helper',helper_sha256='pin'),command,root/'prefix',[],root/'runtime')
            host.assert_not_called()
            self.assertIn(('original-request',command,150),[c.args for c in record.call_args_list])

    def test_live_identity_has_independent_namespace_and_mapped_bytes(self):
        import os
        result=runner.capture_process_identity(Path('/proc')/str(os.getpid()))
        self.assertEqual(result['pid_namespace'],os.readlink('/proc/self/ns/pid'))
        self.assertTrue(any(row.get('equal') for row in result['mapped_samples']))


class LookupOwnerTests(unittest.TestCase):
    def test_selection_and_identity_refusals(self):
        import os, copy
        from unittest.mock import patch
        proc=Path('/proc',str(os.getpid()));raw=(proc/'stat').read_text()
        row=dict(kind='send',entry=dict(id=404,copyin=dict(task=dict(process=dict(cmdline=b'/owned/bootstrap-runtime-launch\0'.hex()))),receiver=dict(linux_pid=os.getpid(),process=dict(stat=raw,pid_namespace=os.readlink(proc/'ns/pid')))))
        selected=runner.lookup_owner(row)
        with patch('pathlib.Path.read_text',lambda p:'TracerPid: 0\n' if p.name=='status' else raw):
            runner.validate_lookup_owner(selected,proc)
            for field in ['pid','birth','namespace']:
                bad=copy.deepcopy(selected);bad[field]=0 if field=='pid' else 'mismatch'
                with self.assertRaisesRegex(RuntimeError,'identity mismatch'):runner.validate_lookup_owner(bad,proc)
        with patch('pathlib.Path.read_text',lambda p:'TracerPid: 123\n' if p.name=='status' else raw):
            with self.assertRaisesRegex(RuntimeError,'already traced'):runner.validate_lookup_owner(selected,proc)
        row['entry']['id']=504;self.assertIsNone(runner.lookup_owner(row))
        row['entry']['id']=404;row['entry']['copyin']['task']['process']['cmdline']=b'/unrelated'.hex();self.assertIsNone(runner.lookup_owner(row))

    def test_missing_receiver_exits_without_attach(self):
        import threading,time
        from unittest.mock import patch
        stop=threading.Event();stop.set()
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d,patch.object(runner,'DATA',Path(d)),patch.object(runner,'record') as record:
            runner.observe_lookup_owner(stop,time.monotonic())
            self.assertTrue((Path(d)/'lookup-owner/missing.json').exists());record.assert_not_called()


    def test_selected_owner_attaches_once_and_bounds_capture(self):
        import os,time,threading
        from unittest.mock import patch
        proc=Path('/proc',str(os.getpid()));raw=(proc/'stat').read_text()
        row=dict(kind='send',entry=dict(id=404,copyin=dict(task=dict(process=dict(cmdline=b'/owned/bootstrap-runtime-launch\0'.hex()))),receiver=dict(linux_pid=os.getpid(),process=dict(stat=raw,pid_namespace=os.readlink(proc/'ns/pid')))))
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d:
            root=Path(d);(root/'receiver').mkdir();(root/'receiver/events.jsonl').write_text((json.dumps(row)+'\n')*2)
            receipt=root/'qualified.json';receipt.write_text(json.dumps(dict(successful=True,inputs=dict(observers=dict(bootstrap='pin')))))
            config=dict(images={'host':dict(sha256='pin')},sites=[dict(name='transport'),dict(name='handler')])
            with patch.object(runner,'DATA',root),patch.object(runner,'BOOTSTRAP_QUALIFICATION',receipt),patch.object(runner,'validate_lookup_owner'),patch('pathlib.Path.read_bytes',return_value=b'/sbin/launchd\0'),patch('tools.build_filesystem_identity.sha',return_value='pin'),patch('tools.observe_filesystem_identity_bootstrap.configure',return_value=config),patch.object(runner,'record',return_value=0) as record:
                runner.observe_lookup_owner(threading.Event(),time.monotonic()-30)
                record.assert_called_once()
                self.assertLessEqual(config['seconds']+30+10,145)
                self.assertEqual(config['sites'],[dict(name='transport')])
            self.assertTrue((root/'lookup-owner/selection.json').exists())

class CacheProjectionTests(unittest.TestCase):
    def entry(self,root,extra='',shared=''):
        (root/'projection-entry').mkdir()
        (root/'projection-entry/stdout').write_text('7 1 0:3 / '+str(runner.LARGE)+' rw '+shared+' - btrfs none rw\n'+extra)
    def test_initial_private_projection_is_nonrecursive(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as tmp:
            root=Path(tmp);self.entry(root)
            with patch.object(runner,'DATA',root),patch.object(runner,'checked_reverse') as call:runner.project_owned_cache()
            self.assertEqual([c.args[1] for c in call.call_args_list],[['cat','/proc/self/mountinfo'],['mount','--bind',str(runner.LARGE),str(runner.LARGE)],['cat','/proc/self/mountinfo']])
    def test_shared_projection_refused_before_mount(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as tmp:
            root=Path(tmp);self.entry(root,shared='shared:5')
            with patch.object(runner,'DATA',root),patch.object(runner,'checked_reverse') as call:
                with self.assertRaisesRegex(RuntimeError,'private inherited mount'):runner.project_owned_cache()
                self.assertEqual(call.call_count,1)
    def test_late_projection_refused_before_mount(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as tmp:
            root=Path(tmp);self.entry(root,extra='8 7 0:4 / /v rw - overlay none rw\n')
            with patch.object(runner,'DATA',root),patch.object(runner,'checked_reverse') as call:
                with self.assertRaisesRegex(RuntimeError,'precede the prefix overlay'):runner.project_owned_cache()
                self.assertEqual(call.call_count,1)

class NonemptyStagingTests(unittest.TestCase):
    def test_real_two_entries_and_no_store_or_runtime_fabrication(self):
        import hashlib,os
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work)
            with patch.object(runner,'DATA',root):directory=runner.stage_enumeration_fixture(root)
            receipt=json.loads((root/'enumeration-fixture.json').read_text())
            self.assertTrue(receipt['authored']);self.assertFalse(receipt['runtime_content'])
            self.assertEqual(set(p.name for p in directory.iterdir()),set(receipt['names']))
            self.assertTrue((directory/'xsim-r55-observed-file.txt').is_file());self.assertTrue((directory/'xsim-r55-observed-directory').is_dir())
            for path,row in receipt['rows'].items():
                st=Path(path).stat();self.assertEqual((st.st_ino,st.st_dev),(row['inode'],row['device']))
                if row['sha256']:self.assertEqual(hashlib.sha256(Path(path).read_bytes()).hexdigest(),row['sha256'])
            with self.assertRaisesRegex(ValueError,'fresh owned'):runner.stage_enumeration_fixture(root)
    def test_links_existing_objects_and_occupied_directory_refuse(self):
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work);outside=root/'untouched';outside.mkdir();(root/'device').symlink_to(outside)
            with self.assertRaisesRegex(ValueError,'redirected'):runner.stage_enumeration_fixture(root)
            self.assertEqual(list(outside.iterdir()),[])
            (root/'device').unlink();(root/'device').write_bytes(b'file')
            with self.assertRaisesRegex(ValueError,'not a directory'):runner.stage_enumeration_fixture(root)

class RuntimeProjectionTests(unittest.TestCase):
    def test_plan_uses_actual_readonly_runtime_objects_and_refuses_bad_inputs(self):
        import os
        from types import SimpleNamespace
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work);runtime=root/'RuntimeRoot';source=runtime/runner.RUNTIME_BUNDLE_RELATIVE;source.mkdir(parents=True)
            (source/'Info.plist').write_bytes(b'real test backing');(source/'_CodeSignature').mkdir()
            with patch.object(runner.os,'statvfs',return_value=SimpleNamespace(f_flag=os.ST_RDONLY)):
                plan=runner.runtime_bundle_plan(root,runtime)
                self.assertEqual(plan['source'],str(source));self.assertFalse(plan['authored']);self.assertTrue(plan['runtime_content']);self.assertTrue(plan['diagnostic_projection'])
                self.assertEqual(plan['rows']['Info.plist']['inode'],(source/'Info.plist').stat().st_ino)
                self.assertEqual(plan['target'],str(root/'device/data/var/db/lsd'))
                (source/'link').symlink_to('Info.plist')
                with self.assertRaisesRegex(ValueError,'source object'):runner.runtime_bundle_plan(root,runtime)
                (source/'link').unlink();(root/'device').symlink_to(runtime)
                with self.assertRaisesRegex(ValueError,'target redirected'):runner.runtime_bundle_plan(root,runtime)
            with patch.object(runner.os,'statvfs',return_value=SimpleNamespace(f_flag=0)):
                with self.assertRaisesRegex(ValueError,'not read-only'):runner.runtime_bundle_plan(root,runtime)
    def test_real_runtime_plan_hashes_are_readonly_content(self):
        runtime=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            plan=runner.runtime_bundle_plan(Path(work),runtime)
            self.assertEqual({Path(p).name for p in plan['rows'] if '/' not in p and p!='.'},{'_CodeSignature','SystemIntents','Info.plist','PkgInfo'})
            self.assertTrue(plan['rows']['SystemIntents']['sha256']);self.assertTrue(plan['rows']['Info.plist']['sha256'])
            facts=runner.runtime_projection_facts(plan['source']);self.assertEqual(facts['inode'],plan['rows']['.']['inode']);self.assertIn('mnt_id:',facts['fdinfo'])
    def test_owned_marker_is_exact_before_archive_without_signalling(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work);prior=root/'prior';prior.mkdir();current=root/'current';current.mkdir();prefix=root/'prefix';prefix.mkdir()
            (prior/'original-pins.json').write_text(json.dumps(dict(provider_snapshot_sha256=runner.CANDIDATE_PIN)))
            (prior/'server-identity.json').write_text(json.dumps(dict(process=dict(pid=77,start='123',argv=['darlingserver',str(prefix)]))))
            (prior/'owner-namespace.json').write_text(json.dumps(dict(container_id=runner.OWNER_ID)))
            final=dict(Id=runner.OWNER_ID,Name='/xsim-native',State=dict(Running=False),HostConfig=dict(PidMode='',Privileged=False),Mounts=[dict(Destination='/workspace',Source='/home/sal/dev/xsim-linux',RW=True),dict(Destination='/mnt/DATA/xsim-linux-cache',Source=runner.CACHE_SOURCE,RW=True),dict(Destination='/runtime-image.dmg',Source='/original',RW=False)])
            (prior/'controller-final.json').write_text(json.dumps(final));marker=prefix/'.init.pid';marker.write_bytes(b'88')
            with patch.object(runner,'REUSE_RECEIPT',prior),patch.object(runner,'DATA',current),patch.object(runner,'RUNTIME_DIRECTORY_PROJECTION',False),patch.object(runner,'UNPROJECTED_CATALOG',True):
                with self.assertRaisesRegex(RuntimeError,'retained owned server'):runner.prepare_run_prefix(prefix)
                self.assertEqual(marker.read_bytes(),b'88');marker.write_bytes(b'77');runner.prepare_run_prefix(prefix)
                proof=json.loads((current/'reuse-marker-authenticated.json').read_text());self.assertEqual(proof['retained_pid'],77);self.assertEqual(proof['retained_birth'],'123');self.assertFalse(marker.exists());self.assertEqual(Path(proof['archive']).read_bytes(),b'77')
    def test_projection_reverse_checks_both_owned_views(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work);proc=root/'proc';proc.mkdir();target=str(root/'device/data/var/db/lsd')
            base='1 0 0:1 / / rw - overlay none rw\n';mounted=base+'2 1 0:2 /SystemIntents.app '+target+' ro - fuse image ro\n';(proc/'mountinfo').write_text(mounted)
            original=Path.read_text
            def read(p,*a,**k):return base if str(p)=='/proc/self/mountinfo' else original(p,*a,**k)
            calls=[]
            def reverse(name,command):
                calls.append(command)
                if name=='runtime-projection-server-reverse':(proc/'mountinfo').write_text(base)
            with patch.object(runner,'DATA',root),patch.object(runner,'checked_reverse',side_effect=reverse),patch.object(Path,'read_text',read):
                runner.reverse_runtime_bundle(dict(target=target,parent_mountinfo=base),['nsenter','--target','77','--mount','--'],mounted,proc)
            self.assertEqual(calls[0][-2:],['umount',target]);self.assertEqual(calls[1],['umount',target]);self.assertTrue(json.loads((root/'runtime-projection-restored.json').read_text())['passed'])

class ActualInputPinTests(unittest.TestCase):
    def test_real_readonly_bind_and_fail_closed_inputs(self):
        import subprocess
        result=subprocess.run(['unshare','--user','--map-root-user','--mount','python3','-c',
            'from tests.test_filesystem_identity_kernel import exercise_actual_input_pin;exercise_actual_input_pin()'],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('actual-input cases passed: 7',result.stdout)


def exercise_actual_input_pin():
    """Real small file/bind tests in a disposable private mount namespace."""
    import hashlib,os,subprocess
    from unittest.mock import patch
    subprocess.run(['mount','--make-rprivate','/'],check=True,capture_output=True)
    with tempfile.TemporaryDirectory() as work:
        root=Path(work);source=root/'source';target=root/'input';source.write_bytes(b'original small input');target.touch()
        expected=hashlib.sha256(source.read_bytes()).hexdigest();length=source.stat().st_size
        subprocess.run(['mount','--bind',str(source),str(target)],check=True,capture_output=True)
        subprocess.run(['mount','-o','remount,bind,ro',str(target)],check=True,capture_output=True)
        try:
            with runner.HeldRuntimeInput(target,root/'good.json',expected,length) as image:
                assert subprocess.check_output(['cat',image.fd_path])==source.read_bytes()
                alias=image.apfs_path(root)
                assert alias.endswith('.dmg') and os.readlink(alias)==image.fd_path
                assert subprocess.check_output(['cat',alias])==source.read_bytes()
                try:image.apfs_path(root)
                except FileExistsError:pass
                else:raise AssertionError('occupied alias accepted')
                image.check();fd=image.fd
            try:os.fstat(fd)
            except OSError:pass
            else:raise AssertionError('held descriptor leaked')
            assert json.loads((root/'good.json').read_text())['hashed_bytes']==length
            for name,digest,size in [('digest','0'*64,length),('short',expected,length+1),('long',expected,length-1)]:
                try:runner.HeldRuntimeInput(target,root/(name+'.json'),digest,size)
                except RuntimeError:pass
                else:raise AssertionError(name+' accepted')
                assert not json.loads((root/(name+'.json')).read_text())['passed']
            try:runner.HeldRuntimeInput(source,root/'writable.json',expected,length)
            except RuntimeError as error:assert 'read-only' in str(error)
            else:raise AssertionError('writable input accepted')
            read=os.read
            def mutate(fd,count):
                data=read(fd,count)
                if data:
                    source.write_bytes(b'changed small input!')
                return data
            with patch.object(runner.os,'read',mutate):
                try:runner.HeldRuntimeInput(target,root/'changed.json',expected,length)
                except RuntimeError as error:assert 'changed' in str(error)
                else:raise AssertionError('changed input accepted')
            source.write_bytes(b'original small input')
            with runner.HeldRuntimeInput(target,root/'later.json',expected,length) as image:
                source.write_bytes(b'changed small input!')
                try:image.check()
                except RuntimeError as error:assert 'changed' in str(error)
                else:raise AssertionError('post-pin drift accepted')
            print('actual-input cases passed: 7')
        finally:subprocess.run(['umount',str(target)],check=True,capture_output=True)


class MigrationStagingTests(unittest.TestCase):
    def test_original_policy_and_environment_preserved_without_forced_migration(self):
        import plistlib
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as tmp:
            root=Path(tmp);runtime=root/'runtime';configuration=root/'configuration'
            source=runtime/'System/Library/LaunchDaemons/com.apple.SpringBoard.plist'
            source.parent.mkdir(parents=True);(configuration/'jobs').mkdir(parents=True)
            original=dict(Label='com.apple.SpringBoard',ProgramArguments=['/System/Library/CoreServices/SpringBoard.app/SpringBoard'],UserName='mobile',RunAtLoad=True,KeepAlive=True,MachServices={'real.service':True},EnvironmentVariables={'CA_ASSERT_MAIN_THREAD_TRANSACTIONS':'1'})
            raw=plistlib.dumps(original);source.write_bytes(raw)
            (configuration/'launchd_bootstrap.plist').write_bytes(plistlib.dumps(dict(Bootstrap=dict(Child={'SIMULATOR_ROOT':'/owned/overlay'}))))
            runner.stage_migration_caller(configuration,runtime,root/'overlay',root/'data')
            job=plistlib.loads((configuration/'jobs/com.apple.SpringBoard.plist').read_bytes())
            for key in ['UserName','RunAtLoad','KeepAlive','MachServices']:self.assertEqual(job[key],original[key])
            self.assertEqual(len(job['ProgramArguments']),1)
            self.assertEqual(job['EnvironmentVariables'],{'CA_ASSERT_MAIN_THREAD_TRANSACTIONS':'1','SIMULATOR_ROOT':'/owned/overlay'})
            self.assertEqual(source.read_bytes(),raw)
            self.assertFalse(json.loads((configuration/'migration-caller-staging.json').read_text())['forced_predicate'])


class PendingMachInputTests(unittest.TestCase):
 def test_header_refusals_do_not_read_receive_storage(self):
  from tools.observe_filesystem_enumeration import mach_header
  def refuse(*args):raise AssertionError('receive storage read')
  for ptr,opt,size in [(123,2,100),(123,1,23),(0,1,24)]:
   self.assertIn('absent',mach_header(ptr,opt,size,refuse))
  self.assertIn('unavailable',mach_header(123,1,24,lambda *a:b'x'))
 def test_header_retains_distinct_sizes_and_signed_id(self):
  import struct
  from tools.observe_filesystem_enumeration import mach_header
  calls=[]
  def read(p,n):
   calls.append((p,n));return struct.pack('<5Ii',19,32,71,72,0,-99)
  h=mach_header(123,3,24,read)
  self.assertEqual(calls,[(123,24)]);self.assertFalse(h['size_matches']);self.assertEqual(h['id'],-99)
 def test_pending_mach_flag_survives_controller_boundary(self):
  from tools import run_filesystem_identity_kernel as r
  import inspect
  self.assertIn("';r.PENDING_MACH='+repr(PENDING_MACH)",inspect.getsource(r.recipient_round))
