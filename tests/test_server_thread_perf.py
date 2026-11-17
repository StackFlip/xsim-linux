import unittest
from unittest.mock import patch
from tools import run_server_thread_perf as run

class RoundFiveTests(unittest.TestCase):
    def test_start_limit_before_launch(self):
        with patch('sys.argv',['driver','run']),patch.object(run.driver,'controller_starts',return_value=4),patch.object(run.driver,'run') as launch,patch.object(run.ROOT.__class__,'mkdir'):
            with self.assertRaisesRegex(ValueError,'four controller'):run.main()
            launch.assert_not_called()
