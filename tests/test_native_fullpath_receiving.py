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

if __name__=='__main__':unittest.main()
