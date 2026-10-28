"""Host acquisition refuses publication before authority is established."""
import pathlib
import subprocess
import unittest
from unittest.mock import Mock, patch
import tempfile
from tools.observe_display_bootstrap_owner import host_context_config
from tools import stage_display_host_endpoint
class HostContextTests(unittest.TestCase):
    def test_host_protocol_is_explicit_and_untriggered(self):
        c=host_context_config()
        self.assertEqual(len(c['initial']),2)
        for s in c['stages'].values():
            self.assertIn('None,(418,518,404,504)',s['capture']['owner'])
    def test_controller_is_part_of_qualified_inputs(self):
        self.assertTrue(callable(stage_display_host_endpoint.run))

    def test_acquisition_compiles_and_has_no_registration(self):
        p=pathlib.Path(__file__).resolve().parents[1]/'tools/display_host_endpoint_registrar.c'
        subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-fsyntax-only',str(p)],check=True,capture_output=True)
        text=p.read_text()
        self.assertNotIn('launch_sim_register_endpoint',text)
        self.assertIn('context(parent,0,&root)',text)
        self.assertIn('registration_attempted=0',text)

    def test_detach_failure_still_restores_accepted_owner(self):
        observer=Mock()
        observer.wait.side_effect=RuntimeError('detach deadline')
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            with patch.object(stage_display_host_endpoint.owner,'host_restore') as restore:
                with self.assertRaisesRegex(RuntimeError,'detach deadline'):
                    stage_display_host_endpoint.finish_acquisition(observer,pathlib.Path(tmp),[],pathlib.Path(tmp))
                restore.assert_called_once_with()
