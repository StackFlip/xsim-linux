"""Real service staging validates frozen inputs and always owns partial submissions."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from tools import run_display_host_services as services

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
            self.assertTrue((Path(tmp)/'managed-cleanup.json').exists())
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
