import unittest
from tools import receive_bootstrap_volume_attributes as r
class ReceivingTests(unittest.TestCase):
    def test_complete_handoff_and_pair(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            root=Path(d)/'handoff';root.mkdir()
            for role in ('provider','rollback'):
                directory=root/role;directory.mkdir()
                for name in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib'):
                    (directory/name).write_bytes((role+name).encode())
                r.base.freeze(directory,{})
            provider_pin=r.c.sha(root/'provider/snapshot.json');rollback_pin=r.c.sha(root/'rollback/snapshot.json')
            adapters=json.loads((root/'provider/snapshot.json').read_text())['files']
            (root/'receiving.json').write_text(json.dumps(dict(provider_snapshot_sha256=provider_pin,rollback_snapshot_sha256=rollback_pin,base_composition=rollback_pin,pair_identical=adapters)))
            r.base.freeze(root,{})
            for directory in (root,root/'provider',root/'rollback'):directory.chmod(0o555)
            try:
                with patch.object(r,'OUTER',r.c.sha(root/'snapshot.json')),patch.object(r,'PROVIDER',provider_pin),patch.object(r,'ROLLBACK',rollback_pin),patch.object(r,'ADAPTERS',adapters):
                    _,provider,rollback=r.authenticate(root)
                    self.assertEqual({n:provider['files'][n] for n in adapters},adapters)
                    self.assertNotEqual(provider['files']['libxsim_kernel.dylib'],rollback['files']['libxsim_kernel.dylib'])
                    payload=root/'provider/libxsim_kernel.dylib';payload.chmod(0o644);payload.write_bytes(b'drift');payload.chmod(0o444)
                    with self.assertRaises(AssertionError):r.authenticate(root)
            finally:
                for directory in (root,root/'provider',root/'rollback'):directory.chmod(0o755)
    def test_wrong_composition_refused(self):
        with self.assertRaises((AssertionError,TypeError)):
            r.guard({'names':{'prefix':'/other'}})
    def test_host_and_container_controller_routing_preserves_arguments(self):
        from unittest.mock import patch
        from pathlib import Path
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            r.c.run('host',['python3',str(r.c.ROOT/'tools/run_bootstrap_lsd_user_container.py'),'--verify-restored'])
            self.assertEqual(run.call_args.args[1],['python3',str(Path(r.__file__).resolve()),'--verify-restored'])
            r.c.run('container',['docker','exec','xsim-bootstrap','python3','/workspace/tools/run_bootstrap_lsd_user_container.py','--original'])
            self.assertEqual(run.call_args.args[1][-2:],[r.SELF,'--original'])
    def test_only_completed_capture_publishes_existing_controller_completion(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
            d=Path(directory);(d/'user-resource.stdout').write_text('original result bytes')
            v=d/'observer-detach-validation.json'
            v.write_text(json.dumps(dict(completed=False,validated=True,tracer_pid=0)))
            self.assertFalse(r.publish_completion(d));self.assertFalse((d/'registration-observer.stdout').exists())
            v.write_text(json.dumps(dict(completed=True,validated=True,tracer_pid=0)))
            self.assertTrue(r.publish_completion(d));self.assertEqual((d/'registration-observer.stdout').read_bytes(),(d/'user-resource.stdout').read_bytes())
    def test_retained_marker_scope_keeps_unique_pid_and_prefix(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
            root=Path(directory);prefix=root/'prefix';prefix.mkdir();(prefix/'.init.pid').write_text('123')
            old=root/'bootstrap-volume-attributes-receiving-20261028-r1/artifacts/run5';old.mkdir(parents=True)
            process=dict(pid=123,start='456',state='Z',argv=['darlingserver',str(prefix)])
            (old/'candidate-owner.stdout').write_text(json.dumps(dict(server=[process])))
            with patch.object(r,'DATA',root):
                self.assertEqual(r.candidate_marker_lifetime(root/'new/run1',root/'prepared',str(prefix)),process)
                (prefix/'.init.pid').write_text('124')
                with self.assertRaisesRegex(AssertionError,'unique measured lifetime'):
                    r.candidate_marker_lifetime(root/'new/run1',root/'prepared',str(prefix))

    def test_preceding_zero_fsid_marker_scope(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
            root=Path(directory);prefix=root/'prefix';prefix.mkdir();(prefix/'.init.pid').write_text('123')
            old=root/'bootstrap-zero-fsid-consumer-20261028-r1/artifacts/run3';old.mkdir(parents=True)
            process=dict(pid=123,start='456',state='Z',argv=['darlingserver',str(prefix)])
            (old/'candidate-owner.stdout').write_text(json.dumps(dict(server=[process])))
            with patch.object(r,'DATA',root):
                self.assertEqual(r.candidate_marker_lifetime(root/'new/run1',root/'prepared',str(prefix)),process)

    def test_actual_mount_capture_marker_and_new_route_scope(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        for topic in ('bootstrap-runtime-mount-identity-20261028-r1','bootstrap-filesystem-lifetime-routing-20261029-r1','bootstrap-filesystem-interposition-20261029-r1','bootstrap-file-resource-identifier-20261030-r6','bootstrap-registration-error-origin-20261030-r7','bootstrap-registration-error-producer-20261030-r8'):
            with self.subTest(topic=topic),tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
                root=Path(directory);prefix=root/'prefix';prefix.mkdir();(prefix/'.init.pid').write_text('123')
                old=root/topic/'artifacts/run1';old.mkdir(parents=True)
                process=dict(pid=123,start='456',state='Z',argv=['darlingserver',str(prefix)])
                (old/'candidate-owner.stdout').write_text(json.dumps(dict(server=[process])))
                with patch.object(r,'DATA',root):
                    self.assertEqual(r.candidate_marker_lifetime(root/'new/run1',root/'prepared',str(prefix)),process)
                    duplicate=root/'prepared';duplicate.mkdir();(duplicate/'candidate-owner.stdout').write_text(json.dumps(dict(server=[process])))
                    with self.assertRaisesRegex(AssertionError,'unique measured lifetime'):
                        r.candidate_marker_lifetime(root/'new/run1',duplicate,str(prefix))

class InterposeReceivingTests(unittest.TestCase):
    def test_staged_selection_checks_hash_prefix_and_provider(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
            root=Path(directory);prepared=root/'prepared';prepared.mkdir()
            base=prepared/'candidate-state.json';base.write_text('{}')
            staged=root/'bootstrap-filesystem-interposition-20261029-r1';(staged/'staging5').mkdir(parents=True)
            path=staged/'staging5/candidate-state.json'
            state=dict(names=dict(prefix=str(r.PREFIX)),source_snapshot_sha256=r.PROVIDER,source_snapshot='/provider',providers=r.ADAPTERS)
            path.write_text(json.dumps(state))
            selection=dict(base_state_sha256=r.c.sha(base),staged_state_sha256=r.c.sha(path))
            (staged/'loader-selection.json').write_text(json.dumps(selection))
            with patch.object(r,'DATA',root),patch.object(r,'PREPARED',prepared),patch.object(r.c,'CANDIDATE_STATE',path),patch.object(r.base,'complete'):
                self.assertTrue(r.guard(state))
                wrong=dict(state,names=dict(prefix='/other'))
                with self.assertRaises(AssertionError):r.guard(wrong)
                path.write_text('{}')
                with self.assertRaises(AssertionError):r.guard(state)

class RestartReceivingTests(unittest.TestCase):
    def test_recovery_refuses_existing_mount_before_launch(self):
        from unittest.mock import patch
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            def run(label,*args,**kwargs):
                if label=='mount-precondition':raise RuntimeError('already mounted')
            with patch.object(r,'OUT',Path(d)),patch.object(r.c,'run',side_effect=run) as calls,patch.object(r.c,'start') as start:
                with self.assertRaisesRegex(RuntimeError,'already mounted'):r.recover_owned()
                self.assertEqual([c.args[0] for c in calls.call_args_list],['container-inspect','container-start','mount-precondition'])
                start.assert_not_called()

class DescriptorReceivingTests(unittest.TestCase):
    def test_companion_restore_retains_bytes_metadata_and_absence(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            root=Path(d);path=root/'library';path.write_bytes(b'candidate')
            backup=root/'backup';backup.write_bytes(b'accepted');st=path.stat()
            rows=[dict(path=str(path),existed=True,installed_sha256=r.c.sha(path),backup=str(backup),sha256=r.c.sha(backup),mode=0o640,uid=st.st_uid,gid=st.st_gid)]
            (root/'companions-before.json').write_text(json.dumps(rows))
            with patch.object(r.c,'OUT',root):r.companion_files(reverse=True)
            self.assertEqual(path.read_bytes(),b'accepted');self.assertEqual(path.stat().st_mode & 0o777,0o640)
            rows[0].update(existed=False,installed_sha256=r.c.sha(path))
            (root/'companions-before.json').write_text(json.dumps(rows))
            with patch.object(r.c,'OUT',root):r.companion_files(reverse=True)
            self.assertFalse(path.exists())

    def test_descriptor_controller_flag_propagates(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            r.c.run('container',['docker','exec','xsim-bootstrap','python3',r.SELF,'--original'])
            self.assertEqual(run.call_args.args[1][-1],'--descriptor-identity')

class BindingRepairReceivingTests(unittest.TestCase):
    def test_binding_paths_and_pin_refusal_precede_lifecycle(self):
        from unittest.mock import patch
        from pathlib import Path
        names=('DESCRIPTOR_ROOT','DESCRIPTOR_HANDOFF','OUT','PREPARED','PREFIX','PROVIDER','ADAPTERS')
        saved={n:getattr(r,n) for n in names}
        try:
            r.binding_repair_mode()
            with patch.object(r.sys,'argv',['receiver','--binding-repair','--table-producer']),patch.object(r.c,'run') as run:
                with self.assertRaises(AssertionError):r.prepare_descriptor('0'*64)
                run.assert_not_called()
                self.assertEqual(r.PREFIX.name,'bfr3p')
                self.assertEqual(r.OUT.parent.name,'bootstrap-filesystem-binding-repair-20261030-r3')
        finally:
            for n,v in saved.items():setattr(r,n,v)

    def test_binding_flag_follows_both_controller_and_observer(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--table-producer']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--binding-repair',run.call_args.args[1])
                self.assertIn('--table-producer',run.call_args.args[1])


class CoveredReceivingTests(unittest.TestCase):
    def test_new_pin_and_flag_precede_lifecycle(self):
        from unittest.mock import patch
        names=('DESCRIPTOR_ROOT','DESCRIPTOR_HANDOFF','OUT','PREPARED','PREFIX','PROVIDER','ADAPTERS')
        saved={n:getattr(r,n) for n in names}
        try:
            with patch.object(r.sys,'argv',['receiver','--binding-repair','--covered-mounts','--table-producer']),patch.object(r.c,'run') as run:
                r.binding_repair_mode()
                with self.assertRaises(AssertionError):r.prepare_descriptor('0'*64)
                run.assert_not_called()
                self.assertEqual(r.PREFIX.name,'bcr5p')
                self.assertEqual(r.DESCRIPTOR_HANDOFF.name,'snapshot')
                self.assertEqual(r.DESCRIPTOR_HANDOFF.parent.name,'kernel-filesystem-visible-mounts-20261030-r44')
        finally:
            for n,v in saved.items():setattr(r,n,v)

    def test_covered_flag_follows_controller_and_observer(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--covered-mounts','--table-producer']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--covered-mounts',run.call_args.args[1])


class ColdPrefixCloneTests(unittest.TestCase):
    def test_runtime_and_metadata_preserved_logs_remain_at_source(self):
        import tempfile,subprocess,os
        from pathlib import Path
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            src=Path(d)/'source';dst=Path(d)/'destination'
            (src/'private/var/log').mkdir(parents=True)
            (src/'private/etc').mkdir()
            (src/'private/var/log/dserver.log').write_bytes(b'cold evidence')
            (src/'private/etc/passwd').write_bytes(b'accounts');(src/'private/etc/passwd').chmod(0o640)
            (src/'private/etc/link').symlink_to('passwd')
            command=r.cold_prefix_clone_command(src,dst)[len(r.c.DOCKER):]
            subprocess.run(command,check=True,capture_output=True)
            self.assertEqual((dst/'private/etc/passwd').read_bytes(),b'accounts')
            self.assertEqual((dst/'private/etc/passwd').stat().st_mode & 0o777,0o640)
            self.assertEqual(os.readlink(dst/'private/etc/link'),'passwd')
            self.assertTrue((dst/'private/var/log').is_dir())
            self.assertFalse((dst/'private/var/log/dserver.log').exists())
            self.assertEqual((src/'private/var/log/dserver.log').read_bytes(),b'cold evidence')


class FileResourceReceivingTests(unittest.TestCase):
    def test_focused_flag_propagates_without_preparation(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--covered-mounts','--file-resource']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--file-resource',run.call_args.args[1])
                self.assertNotIn('--prepare',run.call_args.args[1])

    def test_registration_origin_flag_follows_owned_controller(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--covered-mounts','--registration-origin']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--registration-origin',run.call_args.args[1])
                self.assertNotIn('--prepare',run.call_args.args[1])


class RegistrationProducerReceivingTests(unittest.TestCase):
    def test_focused_flag_follows_controller_without_preparation(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--covered-mounts','--registration-producer']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--registration-producer',run.call_args.args[1])
                self.assertNotIn('--prepare',run.call_args.args[1])


class RegistrationDataReceivingTests(unittest.TestCase):
    def test_focused_flag_follows_controller_without_preparation(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--covered-mounts','--registration-data']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--registration-data',run.call_args.args[1])
                self.assertNotIn('--prepare',run.call_args.args[1])

class CanonicalReceivingTests(unittest.TestCase):
    def test_mixed_exact_snapshot_and_current_roles(self):
        from unittest.mock import patch
        import json,plistlib
        from pathlib import Path
        names=('DESCRIPTOR_ROOT','DESCRIPTOR_HANDOFF','OUT','PREPARED','PREFIX','PROVIDER','ADAPTERS')
        saved={n:getattr(r,n) for n in names}
        try:
            with patch.object(r.sys,'argv',['receiver','--binding-repair','--covered-mounts','--canonical-receiving','--mixed-fullpath']):
                r.binding_repair_mode();manifest=r.descriptor_mode()
                self.assertEqual(r.PREFIX.name,'bcr12p')
                state=json.loads((r.PREPARED/'candidate-state.json').read_text())
                self.assertEqual(state['providers'],{n:manifest['files'][n] for n in state['providers']})
                self.assertEqual(r.ADAPTERS['libsystem_sim_kernel.dylib'],'7a2941c505969d694b8d59f9d78fda4c6f2ce35deb2a0a82f1a129d45ba18d99')
                env=plistlib.loads((r.PREPARED/'configuration/jobs/com.apple.lsd.plist').read_bytes())['EnvironmentVariables']
                self.assertEqual(env['SIMULATOR_ROOT'],'/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-covered-mount-repair-receiving-20261030-r5/prepared/overlay')
                self.assertEqual(env['DYLD_ROOT_PATH'],'/Volumes/SystemRoot'+str(r.PREPARED/'overlay'))
                with patch.object(r.c,'run') as run:
                    with self.assertRaises(AssertionError):r.prepare_descriptor('0'*64)
                    run.assert_not_called()
        finally:
            for n,v in saved.items():setattr(r,n,v)

    def test_sealed_pin_refuses_before_lifecycle_and_uses_new_prefix(self):
        from unittest.mock import patch
        names=('DESCRIPTOR_ROOT','DESCRIPTOR_HANDOFF','OUT','PREPARED','PREFIX','PROVIDER','ADAPTERS')
        saved={n:getattr(r,n) for n in names}
        try:
            with patch.object(r.sys,'argv',['receiver','--binding-repair','--covered-mounts','--canonical-receiving']),patch.object(r.c,'run') as run:
                r.binding_repair_mode()
                with self.assertRaises(AssertionError):r.prepare_descriptor('0'*64)
                run.assert_not_called();self.assertEqual(r.PREFIX.name,'bcr11p')
                self.assertEqual(r.DESCRIPTOR_HANDOFF.parent.name,'kernel-truthful-device-identity-20261030-r50')
        finally:
            for n,v in saved.items():setattr(r,n,v)

    def test_candidate_derived_roles_and_exact_selected_root(self):
        import json,plistlib
        from pathlib import Path
        data=Path('/mnt/DATA/xsim-linux-cache');new=data/'bootstrap-canonical-resource-receiving-20261030-r11/prepared';old=data/'bootstrap-covered-mount-repair-receiving-20261030-r5/prepared'
        a=json.loads((old/'candidate-state.json').read_text());b=json.loads((new/'candidate-state.json').read_text())
        self.assertEqual({k for k in a['providers'] if a['providers'][k]!=b['providers'][k]},{'libxsim_kernel.dylib','libxsim_kernel_sim.dylib'})
        self.assertEqual(b['names']['prefix'],str(data/'bcr11p'))
        env=plistlib.loads((new/'configuration/jobs/com.apple.lsd.plist').read_bytes())['EnvironmentVariables']
        self.assertEqual(env['SIMULATOR_ROOT'],'/Volumes/SystemRoot'+str(old/'overlay'))
        self.assertEqual(env['DYLD_ROOT_PATH'],'/Volumes/SystemRoot'+str(new/'overlay'))
        bootstrap=plistlib.loads((new/'configuration/launchd_bootstrap.plist').read_bytes())['Bootstrap']
        self.assertEqual(bootstrap['SimulatorRuntimeRoot'],'/Volumes/SystemRoot'+str(old/'overlay'))
        for role in ('Self','Child'):
            self.assertEqual(bootstrap[role]['SIMULATOR_ROOT'],'/Volumes/SystemRoot'+str(old/'overlay'))
            self.assertEqual(bootstrap[role]['DYLD_ROOT_PATH'],'/Volumes/SystemRoot'+str(new/'overlay'))

        marker=json.loads((new.parent/'artifacts/clone-source-marker.json').read_text())
        self.assertEqual(marker['source_prefix'],str(data/'bcr5p'));self.assertEqual(marker['process']['argv'][1],marker['source_prefix'])
        self.assertEqual(marker['new_prefix'],str(data/'bcr11p'))

    def test_new_flag_reaches_both_controller_and_observer(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--canonical-receiving']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--canonical-receiving',run.call_args.args[1])

    def test_post_canonical_reuses_r12_composition_prefix_and_marker_lifetime(self):
        from unittest.mock import patch
        import json
        names=('DESCRIPTOR_ROOT','DESCRIPTOR_HANDOFF','OUT','PREPARED','PREFIX','PROVIDER','ADAPTERS')
        saved={n:getattr(r,n) for n in names}
        flags=['--binding-repair','--covered-mounts','--canonical-receiving','--mixed-fullpath']
        try:
            with patch.object(r.sys,'argv',['receiver',*flags,'--post-canonical']):
                r.binding_repair_mode();r.descriptor_mode()
                self.assertEqual((r.PREFIX.name,r.PREPARED,r.OUT),('bcr12p',r.DATA/'bootstrap-mixed-fullpath-repair-receiving-20261030-r12/prepared',r.POST_CANONICAL_OUT))
                self.assertEqual(r.PROVIDER,json.loads((r.PREPARED/'receiving.json').read_text())['provider'])
                # The retained marker's only measured lifetime is R12 run1.
                receipt=r.DESCRIPTOR_ROOT/'artifacts/run1/candidate-owner.stdout'
                process=json.loads(receipt.read_text())['server'][0]
                self.assertEqual((process['pid'],process['start'],process['argv'][1]),(37457,'12238351',str(r.DATA/'bcr12p')))
            with patch.object(r.sys,'argv',['receiver','--binding-repair','--covered-mounts','--canonical-receiving','--post-canonical']):
                r.binding_repair_mode()
                with self.assertRaises(AssertionError):r.descriptor_mode()
        finally:
            for n,v in saved.items():setattr(r,n,v)

    def test_post_canonical_flag_reaches_controller_and_observer(self):
        from unittest.mock import patch
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.sys,'argv',['receiver','--descriptor-identity','--binding-repair','--canonical-receiving','--mixed-fullpath','--post-canonical']),patch.object(r.c,'container_action'),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            for target in (r.SELF,'/workspace/tools/observe_bootstrap_stat_route.py'):
                r.c.run('container',['docker','exec','xsim-bootstrap','python3',target,'--original'])
                self.assertIn('--post-canonical',run.call_args.args[1]);self.assertIn('--mixed-fullpath',run.call_args.args[1])

    def test_root_identity_correction_recurses_defaults_without_changing_loader(self):
        from pathlib import Path
        previous=Path('/old');prepared=Path('/new')
        value={'Bootstrap':{'Self':{'SIMULATOR_ROOT':'/new/overlay','DYLD_ROOT_PATH':'/new/overlay'},'Child':{'IPHONE_SIMULATOR_ROOT':'/new/overlay'},'SimulatorRuntimeRoot':'/new/overlay','Paths':['/new/configuration/jobs']}}
        result=r.canonical_roots(value,previous,prepared)
        self.assertEqual(result['Bootstrap']['SimulatorRuntimeRoot'],'/old/overlay')
        self.assertEqual(result['Bootstrap']['Self']['SIMULATOR_ROOT'],'/old/overlay')
        self.assertEqual(result['Bootstrap']['Self']['DYLD_ROOT_PATH'],'/new/overlay')
        self.assertEqual(result['Bootstrap']['Paths'],value['Bootstrap']['Paths'])
        self.assertEqual(value['Bootstrap']['Self']['SIMULATOR_ROOT'],'/new/overlay')
