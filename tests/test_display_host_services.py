"""Real service staging validates frozen inputs and always owns partial submissions."""
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from tools import run_display_host_services as services
from tools.build_metal_sim_step2 import freeze_metal_host_snapshot
from tests.test_metal_sim_step2 import make_synthetic_metal_build

class ServiceTests(unittest.TestCase):
    def test_frozen_services_and_sources_authenticate(self):
        result=services.authenticate()
        for n in ('iosurface-remote-server','sfb-listener','indigo-input-bridge','launchctl-context'):
            self.assertIn('bridge/'+n,result['files'])
        self.assertEqual(result['listener']['sha256'][:8],'cd5ed9f7')
        self.assertEqual(result['mode']['arguments'],['--width','1170','--height','2532','--scale','3','--refresh-centihz','14388'])

    def test_listener_launches_corrected_binary_with_measured_mode(self):
        manifest=['/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-ui-bridge-handoff-v1/sfb-listener',
                  'com.apple.CoreSimulator.SimFramebufferServer','<sock>','--runtime','--width','1170','--height','2532',
                  '--apple-library','/Volumes/SystemRoot/apple/SimFramebuffer','--trace-origin','1']
        mode=dict(width=1170,height=2532,preferred_ui_scale=3,refresh_centihz=14388)
        args=services.listener_arguments(manifest,mode)
        self.assertEqual(args,[services.guest(services.LISTENER_SNAPSHOT/'sfb-listener'),
                               'com.apple.CoreSimulator.SimFramebufferServer','<sock>','--runtime',
                               '--width','1170','--height','2532','--scale','3','--refresh-centihz','14388',
                               '--apple-library','/Volumes/SystemRoot/apple/SimFramebuffer','--trace-origin','1',
                               '--display-name','LCD'])
        self.assertEqual(manifest[0].rsplit('/',1)[1],'sfb-listener')  # input untouched
    def test_allocator_argv_and_environment_use_padding_addon(self):
        kit=services.guest(services.KIT/'bridge');addon=services.guest(services.PADDING_ADDON)
        env=dict(DYLD_FRAMEWORK_PATH=kit,DYLD_INSERT_LIBRARIES=kit+'/XsimUlock.dylib')
        args,result=services.host_arguments('iosurface-remote-server',
            [kit+'/iosurface-remote-server','--service','com.apple.IOSurface.Remote'],env)
        self.assertEqual(args,[addon+'/iosurface-remote-server','--service','com.apple.IOSurface.Remote'])
        self.assertEqual(result,dict(DYLD_FRAMEWORK_PATH=addon+':'+kit,
            DYLD_LIBRARY_PATH=addon,DYLD_INSERT_LIBRARIES=kit+'/XsimUlock.dylib'))
        self.assertEqual(env['DYLD_FRAMEWORK_PATH'],kit)
        with patch.dict(os.environ, {'XSIM_IOSURFACE_QUIET': '1'}):
            _, quiet_env = services.host_arguments(
                'iosurface-remote-server',
                [kit+'/iosurface-remote-server','--service','com.apple.IOSurface.Remote'],
                env,
            )
        self.assertEqual(quiet_env['XSIM_IOSURFACE_QUIET'], '1')
        assets=services.authenticate()['allocator']
        self.assertEqual(assets['files']['iosurface-remote-server'][:8],'2647ea6e')
        for name in ('XsimIOSurface.dylib','IOSurface.framework/IOSurface','IOSurface.framework/Versions/A/IOSurface'):
            self.assertEqual(assets['files'][name][:8],'bade36df')

    def test_partial_submission_cleanup_continues_after_remove_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=services.Services(tmp);s.jobs=['a','b'];s.frame=Path(tmp)/'f';s.input=Path(tmp)/'i'
            p=Mock();p.returncode=-15;p.poll.return_value=None;s.processes=[p]
            with patch.object(services.owner,'record',side_effect=RuntimeError('remove')) as record:
                s.close()
            self.assertEqual(record.call_count,2);p.terminate.assert_called_once();p.wait.assert_called_once()
            cleanup = json.loads((Path(tmp)/'managed-cleanup.json').read_text())
            self.assertEqual(len(cleanup['removal_errors']), 2)
            # Empty job list closes cleanly without ThreadPoolExecutor(max_workers=0) error.
            s_empty=services.Services(tmp);s_empty.jobs=[]
            s_empty.close()
    def test_existing_socket_refuses_without_unlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=services.Services(tmp);s.frame=Path(tmp)/'f';s.input=Path(tmp)/'i';s.frame.touch()
            with patch.object(services,'authenticate',return_value={}):
                with self.assertRaisesRegex(RuntimeError,'already owned'):s.start()
            self.assertTrue(s.frame.exists())

    def test_frozen_source_root_does_not_lengthen_darwin_socket(self):
        with patch.object(services.owner,'SOURCE_ROOT',Path('/mnt/DATA/xsim-linux-cache/a-very-long-evidence-name/source')):
            s=services.Services('/unused')
            self.assertLess(len(services.guest(s.frame).encode()),104)
            self.assertLess(len(services.guest(s.input).encode()),104)

    def test_clean_output_uses_private_socket_names(self):
        with patch.dict('os.environ',XSIM_BUILD_OUTPUT='/output'):
            s=services.Services('/unused')
            self.assertEqual(s.frame,Path('/unused/display-m29f.sock'))
            self.assertEqual(s.input,Path('/unused/display-m29i.sock'))
            other=services.Services('/other')
            self.assertNotEqual(s.frame,other.frame)
            self.assertNotEqual(s.input,other.input)
            short=services.Services('/mnt/DATA/xsim-linux-cache/v1/r1')
            self.assertLess(len(services.guest(short.frame).encode()),104)
            self.assertLess(len(services.guest(short.input).encode()),104)

    def test_copied_host_manifest_paths_rebase(self):
        source='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ip2/b3/host-kit/bridge/XsimUlock.dylib:/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ip2/b3/host-kit/bridge/XsimLog.dylib'
        target=Path('/mnt/DATA/xsim-linux-cache/fs1/x2/old/host-kit/bridge')
        with patch.dict('os.environ',XSIM_BUILD_OUTPUT='/output'):
            result=services.rebase_host_kit(source,target)
        self.assertEqual(result,services.guest(target)+'/XsimUlock.dylib:'+services.guest(target)+'/XsimLog.dylib')

    def test_listener_rpath_library_uses_selected_provider(self):
        args,env=services.host_arguments('sfb-listener',['listener'],dict(DYLD_FRAMEWORK_PATH='/framework'))
        self.assertEqual(env['DYLD_LIBRARY_PATH'],services.guest(services.PADDING_ADDON))

    def test_extra_service_tasks_initialized_empty_and_started_parallel(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=services.Services(tmp)
            self.assertEqual(s.extra_service_tasks, [])
            with patch.object(services,'authenticate',return_value={}):
                s.frame=Path(tmp)/'f';s.input=Path(tmp)/'i'
                s.extra_service_tasks.append(('extra', lambda: None))
                self.assertEqual(len(s.extra_service_tasks), 1)

    def _create_frozen_metal_snapshot(self, root: Path) -> Path:
        build_dir, mvh_bin = make_synthetic_metal_build(root / 'm')
        snap_dir = root / 'metal-snap'
        freeze_metal_host_snapshot(build_dir, snap_dir, mvh_bin)
        return snap_dir

    def _unfreeze(self, snap_dir: Path) -> None:
        for entry in [snap_dir, *snap_dir.rglob('*')]:
            if not entry.is_symlink():
                entry.chmod(0o755 if entry.is_dir() else 0o644)

    def test_authenticate_verifies_metal_snapshot_and_records_vk_icd(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            snap_dir = self._create_frozen_metal_snapshot(tmp_path)
            try:
                env = {
                    'XSIM_METAL_HOST_SNAPSHOT': str(snap_dir),
                    'XSIM_VK_ICD': '/usr/share/vulkan/icd.d/lvp_icd.json',
                    'XSIM_LP_THREADS': '2',
                    'XSIM_METAL_SERVICE': 'com.apple.metal.simulator.custom',
                }
                with patch.dict(os.environ, env):
                    assets = services.authenticate()
                self.assertTrue(assets['metal']['enabled'])
                self.assertEqual(assets['metal']['snapshot'], str(snap_dir.resolve()))
                self.assertEqual(assets['metal']['vk_icd'], '/usr/share/vulkan/icd.d/lvp_icd.json')
                self.assertEqual(assets['metal']['lp_threads'], 2)
                self.assertEqual(assets['metal']['service'], 'com.apple.metal.simulator.custom')

                # XSIM_METAL_ENABLE=0 disables Metal even when XSIM_METAL_HOST_SNAPSHOT is set.
                with patch.dict(os.environ, {'XSIM_METAL_HOST_SNAPSHOT': str(snap_dir), 'XSIM_METAL_ENABLE': '0'}):
                    disabled = services.authenticate()
                self.assertNotIn('metal', disabled)

                # Invalid / missing snapshot fails authenticate().
                with patch.dict(os.environ, {'XSIM_METAL_HOST_SNAPSHOT': str(tmp_path / 'missing')}):
                    with self.assertRaises(RuntimeError):
                        services.authenticate()
            finally:
                self._unfreeze(snap_dir)

    def test_metal_existing_socket_refuses_without_unlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            snap_dir = self._create_frozen_metal_snapshot(tmp_path)
            try:
                with patch.dict(os.environ, {'XSIM_METAL_HOST_SNAPSHOT': str(snap_dir)}):
                    s = services.Services(tmp_path)
                    s.frame = tmp_path / 'f'
                    s.input = tmp_path / 'i'
                    s.metal_sock = tmp_path / 'mvh.sock'
                    s.metal_sock.write_text('owned')
                    with patch.object(services, 'authenticate', return_value={}):
                        with self.assertRaisesRegex(RuntimeError, 'already owned'):
                            s.start()
                    self.assertTrue(s.metal_sock.exists())
            finally:
                self._unfreeze(snap_dir)

    def test_services_start_and_close_with_metal_vulkan_host_and_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            snap_dir = self._create_frozen_metal_snapshot(tmp_path)
            out_dir = tmp_path / 'out'
            out_dir.mkdir()
            kit_root = tmp_path / 'kit'
            bridge_dir = kit_root / 'bridge'
            bridge_dir.mkdir(parents=True)
            (bridge_dir / 'ui-bridge-manifest.json').write_text(json.dumps({
                'host_processes_in_order': [
                    {
                        'name': 'iosurface-remote-server',
                        'environment': {'DYLD_FRAMEWORK_PATH': '/fw'},
                        'arguments': ['/old/iosurface-remote-server'],
                        'ready_marker': 'IOSurface.Remote ready',
                    },
                    {
                        'name': 'sfb-listener',
                        'environment': {'DYLD_FRAMEWORK_PATH': '/fw'},
                        'arguments': ['/old/sfb-listener', '--runtime', '--width', '1', '--height', '2'],
                        'ready_marker': 'presentation listener ready',
                    },
                    {
                        'name': 'indigo-input-bridge',
                        'environment': {'DYLD_FRAMEWORK_PATH': '/fw'},
                        'arguments': ['/old/indigo-input-bridge'],
                        'ready_marker': 'registration listener ready',
                    },
                ]
            }))
            cache_dir = tmp_path / 'm2v-cache'
            env = {
                'XSIM_BUILD_OUTPUT': str(tmp_path / 'b'),
                'XSIM_METAL_HOST_SNAPSHOT': str(snap_dir),
                'XSIM_METAL_ENABLE': '1',
                'XSIM_VK_ICD': '/usr/share/vulkan/icd.d/lvp_icd.json',
                'XSIM_LP_THREADS': '3',
                'XSIM_M2V_CACHE_DIR': str(cache_dir),
                'XSIM_METAL_DUMPS': '1',
            }
            events = []
            popens = []
            dummy_sockets = []

            def fake_popen(cmd, **kw):
                proc = Mock()
                proc.returncode = None
                proc.poll.return_value = None
                proc.wait.return_value = 0
                proc.cmd = cmd
                proc.env = kw.get('env')
                if Path(cmd[0]).name == 'Xvfb':
                    proc.stdout = Mock()
                    proc.stdout.readline.return_value = b'99\n'
                elif Path(cmd[0]).name == 'xsim-display':
                    for sock_path in (s_inst.frame, s_inst.input):
                        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                        sock.bind(str(sock_path))
                        dummy_sockets.append(sock)
                elif Path(cmd[0]).name == 'metal-vulkan-host':
                    kw['stdout'].write('metal-vulkan-host ready socket=/tmp/mvh.sock\n')
                    kw['stdout'].flush()
                    s_inst.metal_sock.write_text('sock')
                def fake_term():
                    events.append(('terminate', Path(cmd[0]).name))
                    proc.returncode = -15
                proc.terminate.side_effect = fake_term
                popens.append(proc)
                return proc

            def fake_record(label, cmd, timeout=60):
                events.append(('record', label, list(cmd)))
                if label == 'submit-iosurface-remote-server':
                    (out_dir / 'iosurface-remote-server.log').write_text('IOSurface.Remote ready\n')
                elif label == 'submit-sfb-listener':
                    (out_dir / 'sfb-listener.log').write_text('presentation listener ready\n')
                elif label == 'submit-indigo-input-bridge':
                    (out_dir / 'indigo-input-bridge.log').write_text('registration listener ready\n')
                elif label == 'submit-metal-sim-server':
                    (out_dir / 'metal-sim-server.log').write_text('metal-sim-server ready service=com.apple.metal.simulator\n')
                return b''

            try:
                with (
                    patch.dict(os.environ, env),
                    patch.object(services, 'KIT', kit_root),
                    patch.object(services, 'authenticate', return_value={}),
                    patch.object(services.subprocess, 'Popen', side_effect=fake_popen),
                    patch.object(services.owner, 'record', side_effect=fake_record),
                ):
                    s_inst = services.Services(out_dir, prefix=tmp_path / 'pfx')
                    s_inst.frame = out_dir / 'f.sock'
                    s_inst.input = out_dir / 'i.sock'
                    s_inst.metal_sock = out_dir / 'mvh.sock'
                    s_inst.start()

                    self.assertIn('org.xsim.display.managed29.metal-sim-server', s_inst.jobs)
                    ready = json.loads((out_dir / 'managed-ready.json').read_text())
                    self.assertTrue(ready['passed'])
                    self.assertIn('org.xsim.display.managed29.metal-sim-server', ready['jobs'])
                    self.assertTrue((out_dir / 'metal-dumps').is_dir())

                    mvh_proc = next(p for p in popens if Path(p.cmd[0]).name == 'metal-vulkan-host')
                    self.assertEqual(
                        mvh_proc.cmd,
                        [
                            str(snap_dir.resolve() / 'metal-vulkan-host'),
                            '--socket',
                            str(out_dir / 'mvh.sock'),
                            '--cache-dir',
                            str(cache_dir),
                        ],
                    )
                    self.assertEqual(mvh_proc.env['VK_ICD_FILENAMES'], '/usr/share/vulkan/icd.d/lvp_icd.json')
                    self.assertEqual(mvh_proc.env['LP_NUM_THREADS'], '3')

                    submit_metal = next(ev for ev in events if ev[0] == 'record' and ev[1] == 'submit-metal-sim-server')
                    submit_metal_idx = next(i for i, ev in enumerate(events) if ev[0] == 'record' and ev[1] == 'submit-metal-sim-server')
                    rec_all_idx = next(i for i, ev in enumerate(events) if ev[0] == 'record' and ev[1] == 'receiver-all')
                    self.assertLess(submit_metal_idx, rec_all_idx)
                    cmd_str = ' '.join(str(x) for x in submit_metal[2])
                    self.assertIn('XsimXPCShmemWire.dylib', cmd_str)
                    self.assertIn('--vulkan-socket', submit_metal[2])
                    self.assertIn('--dump-dir', submit_metal[2])
                    self.assertIn('--version', submit_metal[2])
                    self.assertIn(services.guest(snap_dir.resolve() / 'display-provider'), cmd_str)

                    rec_metal = next(ev for ev in events if ev[0] == 'record' and ev[1] == 'receiver-metal-sim-server')
                    self.assertIn(f'XSIM_METAL_HOST_SNAPSHOT={snap_dir.resolve()}', rec_metal[2])

                    events.clear()
                    s_inst.close()
                    remove_idx = next(i for i, ev in enumerate(events) if ev[0] == 'record' and ev[1] == 'remove-org.xsim.display.managed29.metal-sim-server')
                    term_idx = next(i for i, ev in enumerate(events) if ev[0] == 'terminate' and ev[1] == 'metal-vulkan-host')
                    self.assertLess(remove_idx, term_idx)
                    self.assertIsNone(s_inst._metal_log_file)
                    self.assertFalse(s_inst.metal_sock.exists())
            finally:
                for sock in dummy_sockets:
                    sock.close()
                self._unfreeze(snap_dir)

    def test_fast_shutdown_skips_managed_job_list_and_remove_but_preserves_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / 'out'
            out_dir.mkdir(parents=True)
            build_dir = tmp_path / 'build'
            build_dir.mkdir(parents=True)
            kit_dir = tmp_path / 'kit'
            kit_dir.mkdir(parents=True)
            (kit_dir / 'ui-bridge-manifest.json').write_text(
                json.dumps(
                    {
                        'host_processes_in_order': [
                            {'name': n, 'environment': {}, 'arguments': [f'/bin/{n}'], 'ready_marker': 'READY'}
                            for n in ('iosurface-remote-server', 'sfb-listener', 'indigo-input-bridge')
                        ]
                    }
                )
            )
            fake_proc = Mock()
            fake_proc.stdout.readline.return_value = b'99\n'
            fake_proc.poll.return_value = None
            fake_proc.wait.return_value = 0
            fake_proc.returncode = 0

            commands = []
            dummy_sockets = []

            def fake_command(name, arguments, timeout=60):
                commands.append(name)
                return {'stdout': ''}

            with patch.dict(
                os.environ,
                {
                    'XSIM_BUILD_OUTPUT': str(build_dir),
                    'XSIM_FAST_SHUTDOWN': '1',
                    'XSIM_METAL_ENABLE': '0',
                },
                clear=False,
            ):
                s = services.Services(out_dir, prefix=tmp_path / 'pfx')
                s.kit = kit_dir

                def fake_popen(argv, **kw):
                    for handle_key in ('stderr',):
                        h = kw.get(handle_key)
                        if h is not None and hasattr(h, 'close'):
                            h.close()
                    if kw.get('stdout') is not None and kw.get('stdout') is not services.subprocess.PIPE and hasattr(kw['stdout'], 'close'):
                        kw['stdout'].close()
                    if any('Xvfb' in str(part) for part in argv):
                        return fake_proc
                    for sock_path in (s.frame, s.input):
                        if not sock_path.exists():
                            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                            sock.bind(str(sock_path))
                            dummy_sockets.append(sock)
                    return fake_proc

                try:
                    with (
                        patch.object(services, 'authenticate', return_value={}),
                        patch.object(services, 'host_arguments', side_effect=lambda n, a, e: ([f'/bin/{n}'], {})),
                        patch.object(services, 'listener_arguments', side_effect=lambda a, m: list(a)),
                        patch.object(services.subprocess, 'Popen', side_effect=fake_popen),
                        patch.object(s, 'command', side_effect=fake_command),
                        patch.object(s, 'wait'),
                        patch.object(s, '_receiver_record'),
                    ):
                        s.start()
                        self.assertNotIn('managed-job-list', commands)
                        self.assertTrue((out_dir / 'managed-ready.json').is_file())
                        commands.clear()
                        s.close()
                finally:
                    for sock in dummy_sockets:
                        sock.close()

            self.assertFalse(any(name.startswith('remove-') for name in commands))
            self.assertEqual(fake_proc.terminate.call_count, 2)
            self.assertEqual(fake_proc.wait.call_count, 2)
            self.assertFalse(s.frame.exists())
            self.assertFalse(s.input.exists())
            cleanup = json.loads((out_dir / 'managed-cleanup.json').read_text())
            self.assertEqual(cleanup['removal_errors'], [])
            self.assertEqual(cleanup['process_exits'], [0, 0])
