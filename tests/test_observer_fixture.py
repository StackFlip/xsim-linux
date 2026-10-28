"""Check host/container paths, environment and natural signal statuses."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from observer_fixture import observer_prefix, observer_path, signal_status

class ObserverFixtureSelectionTests(unittest.TestCase):
    def test_explicit_owner_wins_even_with_host_gdb(self):
        with patch.dict(os.environ, {'XSIM_OBSERVER_TEST_CONTAINER':'xsim-bootstrap'}, clear=True), patch('observer_fixture.shutil.which', return_value='/usr/bin/gdb'):
            command=observer_prefix(environment={'TRACE':'1'})
            self.assertEqual(command[-1], 'xsim-bootstrap')
            self.assertIn('TRACE=1',command)
            self.assertIn('PYTHONPATH=/workspace:/workspace/tests:',command)
            self.assertEqual(observer_path('tools/a.py'), '/workspace/tools/a.py')
            self.assertEqual(signal_status(11),139)

    def test_host_carries_environment_and_imports(self):
        with patch.dict(os.environ, {}, clear=True), patch('observer_fixture.shutil.which', return_value='/usr/bin/gdb'):
            command=observer_prefix(environment={'TRACE':'1'})
            self.assertEqual(command[0],'env')
            self.assertIn('TRACE=1',command)
            self.assertTrue(Path(observer_path('tools/a.py')).is_absolute())
            self.assertIn(str(Path(__file__).resolve().parents[1]),command[1])
            self.assertEqual(signal_status(11),-11)

    def test_missing_gdb_retains_explicit_default(self):
        with patch.dict(os.environ, {}, clear=True), patch('observer_fixture.shutil.which', return_value=None):
            self.assertEqual(observer_prefix()[-1],'xsim-bootstrap')
