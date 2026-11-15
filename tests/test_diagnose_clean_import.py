import unittest
from tools.diagnose_clean_import import client_pid
class ImportDiagnosticTests(unittest.TestCase):
    def test_selects_client_not_launcher_or_launchd(self):
        self.assertEqual(client_pid([dict(pid=1,argv='docker exec /bootstrap-runtime-launch '),dict(pid=2,argv='launchd_sim '),dict(pid=3,argv='/Volumes/SystemRoot/a/bootstrap-runtime-launch library ')]),3)
        self.assertIsNone(client_pid([]))
