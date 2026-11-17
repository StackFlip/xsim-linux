import unittest
from tools.run_container_cpu_lifetime import run
class ContainerLifetimeTests(unittest.TestCase):
    def test_fresh_path_guard(self):
        from unittest.mock import patch
        from pathlib import Path
        with patch.object(Path,'exists',return_value=True):
            with self.assertRaisesRegex(ValueError,'fresh attempt'):run('synthetic-test')
