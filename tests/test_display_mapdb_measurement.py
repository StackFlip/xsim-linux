import json
from pathlib import Path
import tempfile
import unittest
import plistlib
from unittest.mock import patch
from tools import measure_display_mapdb as m
from tools.receive_bootstrap_stat_family import verify
from tests.test_bootstrap_springboard_mapdb import SpringBoardMapdbTests


class DisplayMapdbTests(unittest.TestCase):
    def test_applications_bind_follows_scanner_root_after_clone(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            old = dict(kind='read-only-directory-bind', options=['bind', 'ro'],
                       source='/original/Applications', target='/old/overlay/Applications')
            (config/'manifest.json').write_text(json.dumps(dict(runtime_applications=old)))
            (config/'environment.json').write_text(json.dumps(dict(
                IPHONE_SIMULATOR_ROOT='/Volumes/SystemRoot/new/overlay')))
            bind, configured = m.applications_binding(config)
            self.assertEqual(bind['target'], '/new/overlay/Applications')
            self.assertEqual(configured, Path('/new/overlay/Applications'))
            self.assertEqual(bind['source'], '/original/Applications')
            self.assertEqual(json.loads((config/'manifest.json').read_text())['runtime_applications'], old)
            (config/'environment.json').write_text(json.dumps(dict(IPHONE_SIMULATOR_ROOT='/tmp/unknown')))
            with self.assertRaises(ValueError):
                m.applications_binding(config)

    def test_migration_complete_reuses_v87_and_stages_installd(self):
        import os
        result=m.subprocess.run([m.sys.executable,'-c',
            'from tools import measure_display_mapdb as m; print(m.ROOT); print(m.PREFIX); print(m.SERVICE_LABELS); print(m.D)'],
            env={**os.environ,'XSIM_MIGRATION_COMPLETE_R6':'1'},capture_output=True,text=True,check=True)
        self.assertIn('display-migration-complete-20261103-r6',result.stdout)
        self.assertIn('display-datamigration-v87-prefix',result.stdout)
        self.assertIn('com.apple.mobile.installd',result.stdout)
        self.assertIn('XSIM_MIGRATION_COMPLETE_R6=1',result.stdout)

    def test_v86_mode_selects_frozen_provider_and_new_owned_prefix(self):
        import os
        result=m.subprocess.run([m.sys.executable,'-c',
            'from tools import measure_display_mapdb as m; import json; print(json.dumps([m.V85_MODE,str(m.ROOT),str(m.PREFIX),str(m.V84),m.VPIN,m.D]))'],
            env={**os.environ,'XSIM_CATALOG_V86':'1','XSIM_ENUMERATION_R4':'0'},capture_output=True,text=True,check=True)
        mode,root,prefix,snapshot,pin,command=json.loads(result.stdout)
        self.assertTrue(mode)
        self.assertTrue(root.endswith('display-catalog-populated-20261103-r3'))
        self.assertTrue(prefix.endswith('display-catalog-v86-prefix'))
        self.assertTrue(snapshot.endswith('native-catalog-bulk-v86/snapshot'))
        self.assertEqual(pin,'bbbbf3c254f1434ad6d8a83c8820df76eb3e1c4139a7ae25304a61d6521c305c')
        self.assertIn('XSIM_CATALOG_V86=1',command)

    def test_enumeration_reuses_v86_prefix_and_separate_evidence(self):
        import os
        result=m.subprocess.run([m.sys.executable,'-c',
            'from tools import measure_display_mapdb as m; print(m.ROOT); print(m.PREFIX); print(m.D)'],
            env={**os.environ,'XSIM_CATALOG_V86':'1','XSIM_ENUMERATION_R4':'1'},capture_output=True,text=True,check=True)
        self.assertIn('display-springboard-enumeration-20261103-r4',result.stdout)
        self.assertIn('display-catalog-v86-prefix',result.stdout)
        self.assertIn('XSIM_ENUMERATION_R4=1',result.stdout)

    def test_migration_sites_rotate_with_store_and_ca_within_four_slots(self):
        with patch.object(m.sys,'argv',['observer','--migration']),patch.object(m,'V85_MODE',True),patch.object(m,'sha',return_value='a'*64):
            cfg=m.wire_configuration(dict(pid=1,start='2'),migration=True)
        active=set(cfg['initial'])
        for name in ['migration_endpoint','migration_endpoint_return','migration_send','client_receive','vm_mapped','completion','migration_reply']:
            stage=cfg['stages'][name]
            if stage.get('once',True):active.discard(name)
            active.difference_update(stage.get('remove',[]))
            active.update(stage.get('static_add',[]))
            self.assertLessEqual(len(active),4)
        self.assertEqual(cfg['stages']['migration_send']['vm'],0x51320)
        self.assertEqual(cfg['stages']['migration_reply']['vm'],0x5163b)

    def test_ca_site_uses_original_quartzcore(self):
        cfg=m.ca_configuration(dict(pid=1,start='2'))
        self.assertEqual(cfg['initial'],['ca_commit'])
        self.assertEqual(cfg['stages']['ca_commit']['vm'],0x11adee)
        self.assertEqual(cfg['images']['ca']['sha256'],'548b9d4ae89c727c43d76d24d3c902fa502545d449984ba66d6534f7eab9561b')

    def test_v85_store_sites_keep_four_hardware_slots(self):
        with patch.object(m,'V85_MODE',True):
            cfg=m.configuration(dict(pid=1,start='2'),'lsd')
            active=set(cfg['initial'])
            for name in ['registration','registration_return','listener','listener_return','read_request','handler_return','reply_bridge','server_completion','make_entry_return','reply_wire','reply_sent']:
                if name not in active:continue
                stage=cfg['stages'][name]
                if stage.get('once',True):active.discard(name)
                active.difference_update(stage.get('remove',[]))
                active.update(stage.get('add',[]));active.update(stage.get('static_add',[]))
                self.assertLessEqual(len(active),4,(name,active))
            client=m.wire_configuration(dict(pid=1,start='2'))
            self.assertEqual(len(client['initial']),4)
            # A second store completion must not arm the same hardware role twice.
            self.assertTrue(client['stages']['completion']['once'])
            self.assertEqual(client['stages']['completion']['static_add'],['ca_commit'])
            self.assertEqual(client['stages']['vm_mapped']['vm'],0x10b61)
            self.assertEqual(cfg['stages']['make_entry_return']['vm'],0x30d0e)

    def test_service_staging_preserves_original_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);config=root/'configuration';config.mkdir()
            runtime=root/'runtime';jobs=runtime/'System/Library/LaunchDaemons';jobs.mkdir(parents=True)
            labels=('com.apple.notifyd','com.apple.cfprefsd.xpc.daemon','com.apple.cfprefsd.xpc.daemon.system','com.apple.containermanagerd.system','com.apple.containermanagerd','com.apple.lsd')
            for label in labels:
                (jobs/(label+'.plist')).write_bytes(plistlib.dumps(dict(Label=label,ProgramArguments=['/daemon'],MachServices={label:True},UserName='mobile',KeepAlive=True)))
            m.save(config/'environment.json',dict(DYLD_INSERT_LIBRARIES='/adapter',XSIM_RUNTIME_HOST_INIT='1'))
            m.save(config/'manifest.json',dict(tool='xsim-linux-isolated-bootstrap-v1',prefix=str(m.PREFIX),runtime_root=str(runtime),darwin_runtime_root='/overlay',source_files=[],generated_files={'environment.json':m.sha(config/'environment.json')}))
            before={p.name:p.read_bytes() for p in jobs.iterdir()}
            with patch.object(m,'ROOT',root):m.stage_services()
            for label in labels:
                job=plistlib.loads((root/'services/jobs'/(label+'.plist')).read_bytes())
                self.assertEqual(job['MachServices'],{label:True})
                self.assertTrue(job['KeepAlive'])
                self.assertEqual(job['UserName'],'mobile')
                self.assertNotIn('RunAtLoad',job)
                self.assertEqual(job['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT'],'0')
            self.assertEqual(before,{p.name:p.read_bytes() for p in jobs.iterdir()})

    def test_lookup_before_sync_keeps_four_hardware_sites(self):
        cfg=m.configuration(dict(pid=1,start='2'),'springboard')
        for sequence in (
            ['copy_store','lookup','lookup_request','pipe','lookup_mach','lookup_mach_return','pipe_return','lookup_api_return','endpoint_return'],
            ['copy_store','sync','serialized','send','sent','receive','received','xpc_return','completion']):
            active=set(cfg['initial'])
            for name in sequence:
                stage=cfg['stages'][name]
                if stage.get('once',True):active.discard(name)
                active.difference_update(stage.get('remove',[]))
                active.update(stage.get('add',[]));active.update(stage.get('static_add',[]))
                self.assertLessEqual(len(active),4,(name,active))

    def test_wire_client_rotation_has_four_hardware_sites(self):
        cfg=m.wire_configuration(dict(pid=1,start='2'))
        active=set(cfg['initial'])
        for name in (['client_wire','client_receive','vm_mapped','completion'] if m.V85_MODE else ['lookup','lookup_done','client_wire','client_receive','completion']):
            stage=cfg['stages'][name]
            if stage.get('once',True):active.discard(name)
            active.difference_update(stage.get('remove',[]))
            active.update(stage.get('add',[]));active.update(stage.get('static_add',[]))
            self.assertLessEqual(len(active),4,(name,active))
        self.assertNotIn('selected_only',cfg['stages']['client_wire'])

    def test_extra_runtime_alias_cover_stays_on_display(self):
        from tools import measure_bootstrap_bundle_node as view
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            m.save(root/'candidate-installed.stdout',dict(server=[dict(pid=123,argv='darlingserver '+str(m.PREFIX)+' 0')]))
            with patch.object(m,'ROOT',root),patch.object(m,'command') as run,patch.object(view,'ANALYSIS_MOUNT',view.ANALYSIS_MOUNT):
                m.repair_runtime_alias()
            calls=[c.args[1] for c in run.call_args_list]
            self.assertTrue(all(c[:len(m.D)]==m.D for c in calls))
            self.assertEqual(calls[0][-1],str(m.BASE/'runtime26-mount'))
            self.assertIn('remount,bind,ro',calls[2])

    def test_handler_saves_invoke_before_stack_block_expires(self):
        cfg=m.configuration(dict(pid=1,start='2'),'lsd')
        self.assertEqual(cfg['stages']['read_request']['capture']['completion_invoke'],'word(rdx+16)')
        self.assertEqual(cfg['stages']['reply_bridge']['next_address'],"saved['read_request']['completion_invoke']")

    def test_composition_guard_refuses_missing_services_with_valid_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,labels in [('configuration',m.SERVICE_LABELS),('ui-configuration',m.UI_LABELS)]:
                config=root/name;(config/'jobs').mkdir(parents=True)
                for label in labels:
                    (config/'jobs'/(label+'.plist')).write_bytes(plistlib.dumps(dict(EnvironmentVariables=dict(ACTIVITY_LOG_STDERR='1',DYLD_INSERT_LIBRARIES='/adapter',XSIM_RUNTIME_HOST_INIT='0' if name=='configuration' else '1'))))
                m.save(config/'manifest.json',dict(generated_files={str(p.relative_to(config)):m.sha(p) for p in (config/'jobs').iterdir()}))
            with patch.object(m,'ROOT',root):m.validate_composition()
            p=root/'configuration/jobs/com.apple.lsd.plist';p.unlink()
            manifest=root/'configuration/manifest.json';data=json.loads(manifest.read_text());del data['generated_files']['jobs/com.apple.lsd.plist'];m.save(manifest,data)
            with patch.object(m,'ROOT',root),self.assertRaises(AssertionError):m.validate_composition()

    def test_timeout_retains_command_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            error=m.subprocess.TimeoutExpired(['probe'],1)
            with patch.object(m,'ROOT',root),patch.object(m.subprocess,'run',side_effect=error),self.assertRaises(m.subprocess.TimeoutExpired):
                m.command('timeout',['probe'],1)
            receipt=json.loads((root/'timeout.json').read_text())
            self.assertIsNone(receipt['exit_code'])
            self.assertEqual(receipt['command'],['probe'])
            self.assertIn('TimeoutExpired',receipt['error'])
            self.assertTrue((root/'timeout.stdout').exists())

    def test_observer_subreaper_collects_untracked_debugger_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            script="""import sys,subprocess,os
from tools.run_display_owned_server import OwnedTree
owner=OwnedTree(sys.argv[1])
subprocess.run([sys.executable,'-c','import os,time; p=os.fork(); time.sleep(.05) if p==0 else None'],check=True)
result=owner.finish()
assert result['echild'] and result['waits'],result
try:os.waitpid(-1,os.WNOHANG)
except ChildProcessError:pass
else:raise AssertionError('observer left a child')
"""
            result=m.subprocess.run([m.sys.executable,'-c',script,str(Path(tmp)/'owner')],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_waits_for_every_initial_library(self):
        cfg=m.configuration(dict(pid=1,start='2'),'springboard')
        rows=['r-x '+i['image'] for i in [cfg,*cfg['images'].values()]]
        self.assertTrue(m.images_ready('\n'.join(rows),cfg))
        self.assertFalse(m.images_ready('\n'.join(rows[:-1]),cfg))

    def test_registration_does_not_hide_mapdb_handler(self):
        cfg=m.configuration(dict(pid=1,start='2'),'lsd')
        self.assertIn('read_request',cfg['initial'])
        self.assertEqual(len(cfg['initial']),4)
        self.assertIn('registration',cfg['stages']['listener']['remove'])

    def test_host_services_use_explicit_prefix(self):
        from tools.run_display_host_services import Services
        service=Services('/tmp/unused',prefix=m.PREFIX)
        self.assertEqual(service.prefix,m.PREFIX)
        self.assertIn('DPREFIX='+str(m.PREFIX),service.d)
        self.assertIn('xsim-display',service.d)

    def test_receiving_refuses_mutable_payload_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'snapshot';p.mkdir();(p/'payload').write_bytes(b'provider')
            m.save(p/'snapshot.json',dict(files={'payload':m.sha(p/'payload')}))
            pin=m.sha(p/'snapshot.json')
            with self.assertRaises(AssertionError):verify(p,pin)
            for f in p.iterdir():f.chmod(0o444)
            p.chmod(0o555)
            self.assertEqual(verify(p,pin)['files']['payload'],m.sha(p/'payload'))
            p.chmod(0o755);(p/'payload').chmod(0o644);(p/'payload').write_bytes(b'wrong');(p/'payload').chmod(0o444);p.chmod(0o555)
            with self.assertRaises(AssertionError):verify(p,pin)
            p.chmod(0o755)

    def test_relocation_preserves_job_semantics(self):
        job={'KeepAlive':True,'UserName':'mobile','MachServices':{'com.apple.lsd.mapdb':True},'ProgramArguments':['/old/usr/libexec/lsd']}
        actual=m.relocate(job,[('/old','/new')])
        self.assertEqual(actual,{**job,'ProgramArguments':['/new/usr/libexec/lsd']})
        self.assertEqual(job['ProgramArguments'],['/old/usr/libexec/lsd'])

    def test_fast_shutdown_spawns_observer_before_services_start(self):
        import contextlib
        import os
        from unittest.mock import Mock

        for fast_flag, expected_order in (
            ('1', ['observer-popen', 'services-start', 'services-close']),
            ('0', ['services-start', 'observer-popen', 'services-close']),
        ):
            with self.subTest(XSIM_FAST_SHUTDOWN=fast_flag), tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                root = tmp_path / 'root'
                (root / 'candidate').mkdir(parents=True)
                (root / 'configuration').mkdir(parents=True)
                snap_dir = tmp_path / 'snap'
                snap_dir.mkdir(parents=True)
                (snap_dir / 'darlingserver').write_text('bin')
                (tmp_path / 'display-ofd-r7-provider').mkdir(parents=True)
                (tmp_path / 'display-ofd-r7-provider/snapshot.json').write_text('{}')
                (tmp_path / 'bootstrap-gate-publication-owner-20261027-r1/helper-frozen').mkdir(parents=True)
                (tmp_path / 'bootstrap-gate-publication-owner-20261027-r1/helper-frozen/snapshot.json').write_text('{}')
                (root / 'entry.stdout').write_text(json.dumps({'server': [], 'originals': []}))
                (root / 'installed-report.json').write_text(
                    json.dumps({'files': {'darlingserver': {'snapshot': str(snap_dir / 'darlingserver'), 'sha256': 'abc'}}})
                )
                (root / 'receiving.json').write_text(json.dumps({'provider_sha256': 'snapsha'}))
                (root / 'candidate-installed.stdout').write_text(json.dumps({'server': [{'pid': 100}]}))
                (root / 'configuration/environment.json').write_text(
                    json.dumps(
                        {
                            'XPC_SIMULATOR_LAUNCHD_NAME': 'sim.launchd',
                            'HOME': '/var/mobile',
                            'SIMULATOR_ROOT': '/simroot',
                        }
                    )
                )
                (root / 'bridge-identity.json').write_text(json.dumps({'pid': 555, 'birth': 'b1'}))
                (root / 'finish').touch()

                events = []
                cmd_labels = []

                def fake_command(label, argv, timeout=120, check=True):
                    cmd_labels.append(label)
                    if label == 'start-server':
                        (root / 'candidate/startup-completed').touch()
                    elif label == 'stop-candidate':
                        (root / 'candidate/final.json').write_text('{}')
                    return None

                def fake_popen(argv, **kw):
                    events.append('observer-popen')
                    (root / 'observer-ready').touch()
                    proc = Mock()
                    proc.poll.return_value = None
                    proc.wait.return_value = 0
                    return proc

                svc = Mock()
                svc.readiness_errors = []
                svc.jobs = []
                svc.start.side_effect = lambda: events.append('services-start')
                svc.close.side_effect = lambda: events.append('services-close')

                patches = [
                    patch.dict(os.environ, {'XSIM_FAST_SHUTDOWN': fast_flag, 'XSIM_BUILD_OUTPUT': ''}, clear=False),
                    patch.object(m, 'ROOT', root),
                    patch.object(m, 'BASE', tmp_path),
                    patch.object(m, 'PREFIX', tmp_path / 'prefix'),
                    patch.object(m, 'D', ['true']),
                    patch.object(m, 'validate_composition'),
                    patch.object(m, 'command', side_effect=fake_command),
                    patch.object(m, 'verify', return_value={'files': {'darlingserver': 'abc'}}),
                    patch.object(m, 'runtime_alias_commands', return_value=[]),
                    patch.object(m, 'fixed_overlay_commands', return_value=[]),
                    patch.object(m, 'launch_helpers', return_value=('/helper', '/numeric')),
                    patch.object(m, '_unload_parent_with_server_watch', return_value=True),
                    patch.object(m, 'restore_accepted_providers'),
                    patch.object(m.owner, 'host_start_bridge'),
                    patch.object(m.owner, 'identity', return_value={'birth': 'b1'}),
                    patch.object(m.os, 'kill'),
                    patch.object(m.subprocess, 'Popen', side_effect=fake_popen),
                    patch('tools.run_display_host_services.Services', return_value=svc),
                ]
                with contextlib.ExitStack() as stack:
                    for p in patches:
                        entered = stack.enter_context(p)
                        if getattr(p, 'attribute', None) == '_unload_parent_with_server_watch':
                            mock_unload = entered
                    m.execute()

                self.assertEqual(events, expected_order)
                self.assertIn('disk-floor', cmd_labels)
                if fast_flag == '1':
                    mock_unload.assert_not_called()
                    self.assertNotIn('disk-floor-server', cmd_labels)
                    self.assertNotIn('disk-floor-original', cmd_labels)
                else:
                    mock_unload.assert_called_once()
                    self.assertIn('disk-floor-server', cmd_labels)
                    self.assertIn('disk-floor-original', cmd_labels)

if __name__=='__main__':unittest.main()
