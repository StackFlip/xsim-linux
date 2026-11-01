"""Real frozen-image authentication and bounded receiving prerequisite checks."""
import errno
import json
from pathlib import Path
import struct
import tempfile
import unittest
from tools import run_native_fullpath_receiving as r


class ReceivingTests(unittest.TestCase):
    def test_full_inventory_and_wrong_pin(self):
        self.assertEqual(len(r.verify_provider()['files']),846)
        with self.assertRaisesRegex(ValueError,'wrong receiving'):
            r.verify_provider(pin='0'*64)

    def test_foreign_owner_refused_before_output(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'never'
            with self.assertRaisesRegex(ValueError,'foreign owner'):
                r.preflight(out,'xsim-native')
            self.assertFalse(out.exists())

    def test_new_prefix_collision_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            first=Path(d)/'fp28p';first.mkdir()
            (first/'owned').write_text('keep')
            self.assertEqual(r.choose_prefix(d),Path(d)/'fp28p-1')
            self.assertEqual((first/'owned').read_text(),'keep')

    def test_real_access_failure_and_success(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'image'
            self.assertEqual(r.runtime_access(path)['errno'],errno.ENOENT)
            path.write_bytes(b'original bytes')
            self.assertTrue(r.runtime_access(path)['usable'])

    def test_accepted_compatibility_rejects_unrelated_and_traced(self):
        manifest=r.verify_provider()
        before=dict(providers={n:dict(sha256=manifest['files'][n]) for n in r.HOST_PATHS},active=[],traced=[])
        r.compatible(before,manifest)
        before['providers']['darlingserver']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'unrelated installed'):
            r.compatible(before,manifest)
        before['providers']['darlingserver']['sha256']=manifest['files']['darlingserver']
        before['traced']=[dict(pid=1,tracer=2)]
        with self.assertRaisesRegex(ValueError,'quiet/untraced'):
            r.compatible(before,manifest)

    def record(self):
        data=bytearray(1084);path=b'/private/var/db/lsd\0'
        length=(40+len(path)+3)&~3
        struct.pack_into('<6I',data,0,length,0x88000008,0,0,0,0)
        struct.pack_into('<IIiI',data,24,0,2,8,len(path))
        data[40:40+len(path)]=path
        return data

    def test_packed_reply_and_refusals(self):
        data=self.record();result=r.decode_packed(data)
        self.assertEqual(result['object_type'],2)
        self.assertEqual(result['fullpath'],'/private/var/db/lsd')
        for offset,value in [(0,1088),(4,0x8800000a),(24,1),(32,9),(36,1084)]:
            bad=bytearray(data);struct.pack_into('<I',bad,offset,value)
            with self.assertRaises(ValueError):r.decode_packed(bad)
        with self.assertRaises(ValueError):r.decode_packed(data[:-1])
        for offset in [40,len(b'/private/var/db/lsd')+40,struct.unpack_from('<I',data)[0]-1]:
            bad=bytearray(data);bad[offset]=255
            with self.assertRaises((ValueError,UnicodeDecodeError)):r.decode_packed(bad)


class TransactionControls(unittest.TestCase):
    def test_real_floor_success_failure_and_cleanup_guard(self):
        import subprocess,sys
        from tools import disk_floor
        calls=[]
        def actual(name,argv,timeout=120,check=True):
            calls.append(name)
            if name.startswith('disk-floor-'):
                argv=[sys.executable,str(r.ROOT/'tools/disk_floor.py'),'--floor-gib',str(floor)]
            return subprocess.run(argv,capture_output=True,timeout=timeout).returncode
        with tempfile.TemporaryDirectory() as d:
            marker=Path(d)/'executed'
            for floor in (50,1e12):
                for name in ('candidate-start','load-original','genuine-start','unload-original','shutdown-candidate'):
                    if marker.exists():marker.unlink()
                    action=[sys.executable,'-c','from pathlib import Path;Path('+repr(str(marker))+').touch()']
                    if floor==50:
                        self.assertEqual(r.guarded_run(actual)(name,action),0)
                        self.assertTrue(marker.exists())
                    else:
                        with self.assertRaisesRegex(RuntimeError,'disk floor refused'):r.guarded_run(actual)(name,action)
                        self.assertFalse(marker.exists())
        self.assertEqual(disk_floor.FLOOR_GIB,50)

    def test_restoration_metadata_mismatch_real_file(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'provider';p.write_bytes(b'accepted')
            before=r.entry(p)
            r.compare_restoration(before,r.entry(p))
            p.chmod(0o400)
            with self.assertRaisesRegex(RuntimeError,'comparison mismatch'):r.compare_restoration(before,r.entry(p))
            os.chmod(p,before['mode'])
            os.utime(p,ns=(p.stat().st_atime_ns,before['mtime_ns']))
            r.compare_restoration(before,r.entry(p))

    def test_wrong_mount_identity_and_writable_refused(self):
        from tools import run_native_lsd_volume_attributes as v
        base=dict(mount_point=v.SELECTED,root='/',options=['ro'],filesystem='fuse',source=v.DMG,super_options=['ro'])
        self.assertEqual(v.selected_row([base]),base)
        for key,value in [('source','/wrong.dmg'),('options',['rw']),('filesystem','ext4')]:
            with self.assertRaises(AssertionError):v.selected_row([dict(base,**{key:value})])

    def test_foreign_daemon_and_stale_birth_real_process(self):
        import os
        from tools.run_native_lsd_resource_identifier import processes
        row=next(x for x in processes() if x['pid']==os.getpid())
        with self.assertRaisesRegex(ValueError,'lifetime'):r.owned_daemon(os.getpid(),'0','/never','0'*64)
        with self.assertRaisesRegex(ValueError,'foreign'):r.owned_daemon(os.getpid(),row['start'],'/never','0'*64)

    def test_outer_lifecycle_success_failure_signal_stops_owned_container(self):
        import os
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);bin=root/'bin';bin.mkdir()
            docker=bin/'docker'
            docker.write_text("#!/usr/bin/env python3\nimport sys,os,json,signal\nfrom pathlib import Path\np=Path(os.environ['RECEIVING_SYNTH_STATE'])\na=sys.argv[1:]\nif a[0]=='inspect':print(json.dumps(dict(Running=p.exists(),Pid=1 if p.exists() else 0)))\nelif a[0]=='start':p.touch()\nelif a[0]=='stop':p.unlink()\nelif a[0]=='exec':\n mode=os.environ['RECEIVING_SYNTH_MODE']\n if mode=='signal':os.kill(os.getpid(),signal.SIGTERM)\n sys.exit(0 if mode=='success' else 7)\nelse:sys.exit(99)\n")
            docker.chmod(0o755)
            for mode,expected in [('success',0),('failure',7),('signal',-15)]:
                env=dict(PATH=str(bin)+os.pathsep+os.environ['PATH'],RECEIVING_SYNTH_STATE=str(root/'live'),RECEIVING_SYNTH_MODE=mode)
                with patch.dict(os.environ,env):
                    out=root/mode
                    self.assertEqual(r.preflight(out),expected)
                self.assertFalse((root/'live').exists())
                self.assertFalse(json.loads((out/'final-state.stdout').read_text())['Running'])

    def test_real_image_bytes_refuse_wrong_dmg(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'image';p.write_bytes(b'owned synthetic DMG control')
            self.assertEqual(r.authenticate_image(p,r.sha(p)),r.sha(p))
            with self.assertRaisesRegex(ValueError,'wrong runtime DMG'):r.authenticate_image(p,'0'*64)

    def test_actual_candidate_prepare_configuration(self):
        from types import SimpleNamespace
        from tools import observe_native_user_container as observer
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'provider').symlink_to(r.PROVIDER)
            overlay=p/'overlay/usr/lib/system';overlay.mkdir(parents=True)
            (overlay/'libxsim_kernel.dylib').symlink_to(r.PROVIDER/'libxsim_kernel_sim.dylib')
            c=SimpleNamespace(DATA=r.DATA,PREPARED=p,FROZEN=p,RT=r.RUNTIME,sha=r.sha,save=lambda *args:None)
            observer.prepare_capture(c,candidate_pin='7f2e377bb69204491763cbc340899f355929dc4f0bb990afde6a0c0775b8754f')
            self.assertEqual(c.USER_CONFIG['directory_derived']['route'],'candidate-direct-returns')
            self.assertIn('post_contents_retain_call',c.USER_CONFIG['stages']['post_default_contents_return']['static_add'])

    def test_private_runtime_symlinks_use_only_selected_owned_root(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);overlay=p/'overlay';overlay.mkdir();runtime=p/'private/RuntimeRoot'
            old=r.DATA/'native-credentials-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
            (overlay/'sbin').symlink_to(old/'sbin');(overlay/'authored').write_bytes(b'adapter')
            changes=r.relocate_runtime_links(overlay,runtime)
            self.assertEqual(len(changes),1)
            self.assertEqual((overlay/'sbin').resolve(),runtime/'sbin')
            self.assertEqual((overlay/'authored').read_bytes(),b'adapter')

    def test_runtime_paths_configures_real_private_mount_without_other_routing(self):
        paths=r.RuntimePaths(r.DATA,'/owned/fp28p/runtime')
        self.assertEqual(paths/'native-credentials-runtime-mount',Path('/owned/fp28p/runtime'))
        self.assertEqual(paths/'bootstrap-container-manager-startup-20261027-r1',r.DATA/'bootstrap-container-manager-startup-20261027-r1')

    def test_exact_exited_daemon_is_stopped_and_reused_birth_refused(self):
        import os,subprocess,sys
        child=subprocess.Popen([sys.executable,'-c','pass'])
        raw=Path('/proc',str(child.pid),'stat').read_text();birth=raw[raw.rindex(')')+2:].split()[19]
        try:
            os.waitid(os.P_PID,child.pid,os.WEXITED|os.WNOWAIT)
            self.assertTrue(r.daemon_stopped(child.pid,birth))
            with self.assertRaisesRegex(ValueError,'lifetime'):r.daemon_stopped(child.pid,'0')
        finally:child.wait()
        self.assertTrue(r.daemon_stopped(child.pid,birth))

    def test_real_log_preservation_keeps_source_and_explicit_gap(self):
        from tools.run_bootstrap_lsd_user_container import preserve_log_windows
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source=p/'source';source.write_bytes(b'0123456789')
            result=preserve_log_windows(source,p/'window',0,3)
            self.assertEqual(source.read_bytes(),b'0123456789')
            self.assertEqual(result['missing'],[[3,7]])
            self.assertFalse(result['complete'])

    def test_receiving_layout_reuses_prefix_and_refuses_foreign_configuration(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            data=Path(d);(data/r.TOPIC).mkdir()
            with patch.object(r,'DATA',data):
                prefix,work=r.receiving_layout(data/'first')
                prefix.mkdir()
                self.assertEqual(r.receiving_layout(data/'second'),(prefix,work))
                config=data/r.TOPIC/'receiving-layout.json';value=json.loads(config.read_text());value['owner']='xsim-display';config.write_text(json.dumps(value))
                with self.assertRaisesRegex(ValueError,'foreign receiving'):r.receiving_layout(data/'third')

    def test_recovery_retains_completed_exposure_after_pending_receipt_removed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);value=dict(target='/owned/private/runtime',created_directories=[])
            (p/'selected-exposure.json').write_text(json.dumps(value))
            self.assertEqual(r.recovery_staging(p),value)
            pending=dict(value,pending=True);(p/'live-staging.json').write_text(json.dumps(pending))
            self.assertEqual(r.recovery_staging(p),pending)
            (p/'live-staging.json').unlink()
            self.assertEqual(r.recovery_staging(p),value)

    def test_command_timeout_retains_outputs(self):
        import sys
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            result=r.command(out,'timeout',[sys.executable,'-u','-c',"import time;print('retained');time.sleep(2)"],.1)
            self.assertEqual(result.returncode,124)
            self.assertIn('retained',(out/'timeout.stdout').read_text())
            self.assertEqual(json.loads((out/'timeout.json').read_text())['exit_code'],124)


class ActualInnerRestoreControls(unittest.TestCase):
    def test_actual_inner_callback_precedes_restore_and_refuses_live_or_traced(self):
        import os, subprocess, sys
        from unittest.mock import patch
        from contextlib import ExitStack
        from tools import run_native_lsd_resource_identifier as inner
        for mode in ('content','metadata','exception','mldr','darlingserver','gdb','traced'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d, ExitStack() as stack:
                p=Path(d);out=p/'out';out.mkdir();stage=p/'stage';stage.mkdir()
                (stage/'device').mkdir();(stage/'configuration').mkdir()
                (stage/'generated-staging.json').write_text('{}')
                prefix=p/'prefix';prefix.mkdir();(stage/'overlay').mkdir()
                provider=p/'provider';provider.mkdir();(provider/'snapshot.json').write_text('{}')
                (provider/'libxsim_kernel.dylib').write_bytes(b'candidate')
                rollback=p/'rollback';rollback.mkdir()
                runtime=p/'runtime'
                for name in ('sbin/launchd_sim','usr/libexec/lsd','usr/lib/system/host/liblaunch_sim.dylib'):
                    q=runtime/name;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b'original')
                target=p/'installed';target.write_bytes(b'accepted');original=r.entry(target)
                bundle=p/'backup';bundle.mkdir();(bundle/'kernel').write_bytes(b'accepted')
                helper=p/'helper';helper.write_bytes(b'helper')
                spec=p/'bootstrap-container-manager-startup-20261027-r1';spec.mkdir()
                (spec/'future-run-spec.json').write_text(json.dumps(dict(helper=str(helper),helper_sha256=r.sha(helper),numeric_wrapper=str(helper),numeric_wrapper_sha256=r.sha(helper))))
                child=None
                if mode in ('mldr','darlingserver','gdb','traced'):
                    code="import ctypes,time,os;ctypes.CDLL(None).prctl(15,"+repr(mode.encode() if mode!='traced' else b'control')+",0,0,0);print('ready',flush=True);time.sleep(20)"
                    child=subprocess.Popen([sys.executable,'-u','-c',code],stdout=subprocess.PIPE)
                    self.assertEqual(child.stdout.readline(),b'ready\n')
                    stack.callback(child.stdout.close)
                    stack.callback(child.wait)
                    stack.callback(child.kill)
                    if mode=='traced':
                        # Real task is traced by its parent through PTRACE_SEIZE.
                        import ctypes
                        libc=ctypes.CDLL(None,use_errno=True)
                        self.assertEqual(libc.ptrace(0x4206,child.pid,0,0),0)
                        stack.callback(lambda:libc.ptrace(17,child.pid,0,0))
                proc=p/'proc';proc.mkdir();(proc/'self').symlink_to('/proc/self')
                (proc/str(os.getpid())).symlink_to(Path('/proc',str(os.getpid())))
                if child:(proc/str(child.pid)).symlink_to(Path('/proc',str(child.pid)))
                census=r.process_census
                stack.enter_context(patch.object(r,'process_census',lambda:census(proc)))
                events=[]
                def barrier():
                    events.append('barrier')
                    r.quiet_barrier()
                callback=r.restoration_callback(inner,lambda:events.append('unwind'),barrier)
                raw_write=Path.write_bytes;raw_read=Path.read_text
                def write_file(path,data):
                    if path==target:
                        events.append('restore' if data==b'accepted' else 'install')
                        if data==b'accepted':self.assertIn('barrier',events)
                    return raw_write(path,data)
                def read_file(path,*args,**kwargs):
                    if str(path)=='/proc/self/mountinfo':return '1 0 0:0 / '+str(p/'native-credentials-runtime-mount')+' ro - fuse source ro\n'
                    return raw_read(path,*args,**kwargs)
                def run(name,*args,**kwargs):
                    if name=='candidate-start':
                        if mode=='metadata':raw_write(target,b'accepted');target.chmod(0o600);os.utime(target,ns=(1,2))
                        raise RuntimeError('synthetic inner exception')
                    return 0
                for name,value in dict(DMG_PIN='synthetic',OUT=out,PREPARED=stage,FROZEN=p,OLD=stage,PREFIX=prefix,RT=runtime,DATA=p,PATHS={'libxsim_kernel.dylib':str(target)},PREPARED_PROVIDER_PIN=r.sha(provider/'snapshot.json'),BEFORE_RESTORE=callback,retained=lambda:{},processes=lambda:[],run=run,verify=lambda *args:{},sha=lambda path:'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1' if str(path).endswith('/usr/libexec/lsd') else r.sha(path)).items():
                    stack.enter_context(patch.object(inner,name,value))
                stack.enter_context(patch.object(Path,'write_bytes',write_file))
                stack.enter_context(patch.object(Path,'read_text',read_file))
                stack.enter_context(patch.object(r.observer,'finish_capture',lambda c:events.append('finish')))
                with self.assertRaises(RuntimeError) as error:inner.inner()
                self.assertIn('install',events)
                if child:
                    self.assertIn('writes refused',str(error.exception));self.assertNotIn('restore',events)
                else:
                    self.assertIn('synthetic inner exception',str(error.exception))
                    self.assertLess(events.index('finish'),events.index('barrier'))
                    self.assertLess(events.index('barrier'),events.index('restore'))
                    # Independent repair also covers metadata-only drift.
                    target.chmod(0o600);os.utime(target,ns=(1,2))
                    with patch.object(r,'HOST_PATHS',{'kernel':str(target)}):
                        r.restore_providers(dict(providers={'kernel':original}),bundle,barrier)
                    self.assertEqual(r.entry(target),original)

if __name__=='__main__':unittest.main()

class SelectedModeTests(unittest.TestCase):
    def test_dual_tracing_refused_before_container(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ,{'XSIM_EXEC_SELECTED_OPEN':'1','XSIM_EXEC_STRACE_SHA256':'pin'}):
            with self.assertRaisesRegex(ValueError,'incompatible dual tracing'):
                r.preflight('/must-not-create')
        with patch.dict(os.environ,{'XSIM_EXEC_SELECTED_OPEN':'1'},clear=True):
            self.assertTrue(r.selected_open_mode(True))
            with self.assertRaises(ValueError):r.selected_open_mode(False)

    def test_selected_load_closes_before_receiving(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        run=Mock(return_value=0);trace=SimpleNamespace(child=Mock(),finish=Mock())
        bounded=r.selected_open_run(run,lambda:trace)
        self.assertEqual(bounded('candidate-start',['authored']),0)
        with self.assertRaisesRegex(RuntimeError,'receiving held'):bounded('load-original',['authored'])
        trace.child.wait.assert_called_once_with(timeout=35);trace.finish.assert_called_once()
        self.assertEqual([c.args[0] for c in run.call_args_list],['candidate-start','load-original'])


class ChildHandoffControllerControls(unittest.TestCase):
    def test_original_missing_handoff_refuses_before_container_or_provider_work(self):
        import os
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'XSIM_EXEC_SELECTED_OPEN':'1'}):
            out=Path(directory)/'must-not-exist'
            with self.assertRaisesRegex(RuntimeError,'missing production pre-open handoff'):
                r.preflight(out,exec_path=True)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(RuntimeError,'missing production pre-open handoff'):
                r.inner(out,exec_path=True)

    def test_consumer_refuses_unpublished_selection(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError,'not ready'):
                r.consume_child_selection(SimpleNamespace(out=Path(directory)),{})

    def test_empty_backing_contract_cannot_attach_or_acknowledge(self):
        from types import SimpleNamespace
        import os,time
        from tools.observe_native_exec_path import ChildOnlyOpenStop,identity
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);target=identity(os.getpid());deadline=time.monotonic()+5
            for index,pins in enumerate((None,{})):
                contract=dict(parent=target,path_hex=b'/selected'.hex(),deadline=deadline)
                if pins is not None:contract['mapped_files']=pins
                with self.subTest(pins=pins),self.assertRaisesRegex(ValueError,'nonempty material backing'):
                    ChildOnlyOpenStop([target],root/('observer'+str(index)),b'/selected',contract,deadline)
                out=root/('consumer'+str(index));out.mkdir();(out/'selection-ready').touch()
                with self.subTest(consumer=pins),self.assertRaisesRegex(ValueError,'nonempty material backing'):
                    r.consume_child_selection(SimpleNamespace(out=out),contract)
                self.assertFalse((out/'selection-consumed').exists())

    def test_failed_consume_retains_exact_supplied_record_and_no_ack(self):
        from types import SimpleNamespace
        import json
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory);(out/'selection-ready').touch();raw='[]\n';(out/'events.json').write_text(raw)
            contract=dict(mapped_files={'/authored':'0'*64})
            with self.assertRaises(StopIteration):r.consume_child_selection(SimpleNamespace(out=out),contract)
            files=list(out.glob('consumer-attempt-*.json'));self.assertEqual(len(files),1)
            receipt=json.loads(files[0].read_text());self.assertEqual(receipt['outcome'],'rejected')
            self.assertEqual(receipt['events_raw'],raw);self.assertEqual(receipt['contract'],contract)
            self.assertEqual(receipt['error_class'],'StopIteration');self.assertFalse(receipt['acknowledged'])
            self.assertFalse((out/'selection-consumed').exists())


class RequestMappingControllerTests(unittest.TestCase):
    def test_start_failure_restores_real_provider_and_shuts_down(self):
        from unittest.mock import patch
        from tools import observe_native_launchctl_request as request
        from tools import run_native_lsd_resource_identifier as commands
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'fp28p').mkdir()
            provider=root/'provider';provider.mkdir()
            (provider/'libxsim_kernel.dylib').write_bytes(b'frozen candidate')
            installed=root/'installed';installed.write_bytes(b'accepted bytes')
            before=dict(providers={'libxsim_kernel.dylib':r.entry(installed)},trees={},mounts='',active=[],traced=[])
            manifest={'files':{'libxsim_kernel.dylib':r.sha(provider/'libxsim_kernel.dylib')}}
            calls=[]
            def run(name,argv,*args):
                calls.append((name,argv))
                if name=='candidate-start':
                    self.assertEqual(installed.read_bytes(),b'frozen candidate')
                    raise RuntimeError('synthetic start failure')
                return 0
            with patch.object(r,'DATA',root),patch.object(r,'PROVIDER',provider),patch.object(r,'HOST_PATHS',{'libxsim_kernel.dylib':str(installed)}),patch.object(r,'verify_provider',return_value=manifest),patch.object(r,'state',return_value=before),patch.object(r,'compatible'),patch.object(r,'quiet_barrier',return_value={'namespace':'authored'}),patch.object(request,'semantic_request_preflight',return_value={}),patch.object(commands,'run',side_effect=run),patch.object(r,'guarded_run',side_effect=lambda run:run):
                with self.assertRaisesRegex(RuntimeError,'synthetic start failure'):
                    r.request_mapping_probe(root/'evidence')
            self.assertEqual(installed.read_bytes(),b'accepted bytes')
            self.assertEqual(r.entry(installed),before['providers']['libxsim_kernel.dylib'])
            self.assertEqual([c[0] for c in calls],['candidate-start','shutdown-candidate'])
            self.assertTrue(all('DPREFIX='+str(root/'fp28p') in c[1] for c in calls))

    def test_recovery_refuses_wrong_backup_then_restores_metadata(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);installed=root/'installed';installed.write_bytes(b'accepted')
            before=dict(providers={'libxsim_kernel.dylib':r.entry(installed)},trees={},mounts='',active=[],traced=[])
            (root/'accepted-before.json').write_text(json.dumps(before))
            backup=root/'backup';backup.write_bytes(b'wrong')
            installed.write_bytes(b'candidate')
            with patch.object(r,'HOST_PATHS',{'libxsim_kernel.dylib':str(installed)}),patch.object(r,'state',return_value=before),patch.object(r,'quiet_barrier') as quiet:
                with self.assertRaisesRegex(ValueError,'backup hash differs'):
                    r.recover_request_mapping(root,backup)
                quiet.assert_not_called()
                self.assertEqual(installed.read_bytes(),b'candidate')
                backup.write_bytes(b'accepted')
                r.recover_request_mapping(root,backup)
                self.assertEqual(r.entry(installed),before['providers']['libxsim_kernel.dylib'])
                quiet.assert_called_once()
