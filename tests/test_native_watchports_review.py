import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import run_native_watchports_review as review


class ReviewTests(unittest.TestCase):
    def test_scope_classification(self):
        self.assertEqual(review.classify('actual_public_spawn mode=exec result=1 child=91'),
                         'reproduced-result1-branch-unmeasured')
        self.assertEqual(review.classify('actual_public_spawn mode=exec result=0 child=91'),
                         'exact-operation-unverified')
        self.assertEqual(review.classify('actual_public_spawn mode=exec result=0 child=91\n'
                                        'mode=exec parent_Task4_unchanged=1 parent_watches=0 parent_transactions=0'),
                         'current-fixture-passed-historical-cause-unverified')

    def test_exact_fixture_and_owned_prefix(self):
        command = review.fixture_command('/overlay')
        self.assertIn('DPREFIX=/mnt/DATA/xsim-linux-cache/gc2p', command)
        self.assertEqual(command[-2:], ['/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/'
                                       'bootstrap-watchports-public-probe-v1f/watchports_probe_sim', 'exec'])
        self.assertIn('DYLD_ROOT_PATH=/overlay', command)
        self.assertEqual(command[command.index('timeout'):command.index('timeout') + 4],
                         ['timeout', '--kill-after=5', '180', 'darling'])

    def test_command_receipt_keeps_failure_and_streams(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(review, 'OUT', Path(directory)):
            self.assertEqual(review.run('failure', ['sh', '-c', 'echo actual; echo error >&2; exit 5']), 5)
            self.assertEqual((Path(directory) / 'failure.stdout').read_text(), 'actual\n')
            self.assertIn('"exit_code": 5', (Path(directory) / 'failure.json').read_text())


if __name__ == '__main__':
    unittest.main()
