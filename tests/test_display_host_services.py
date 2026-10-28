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
