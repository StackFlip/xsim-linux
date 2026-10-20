"""Prevent synthetic qualification from silently entering another owner's container."""
import os
import unittest
from unittest.mock import patch

from observer_fixture import observer_prefix


class ObserverFixtureSelectionTests(unittest.TestCase):
    def test_explicit_owner_wins_even_when_host_gdb_is_available(self):
        with patch.dict(os.environ, {'XSIM_OBSERVER_TEST_CONTAINER': 'xsim-display'}, clear=True), patch('observer_fixture.shutil.which', return_value='/usr/bin/gdb'):
            command = observer_prefix(environment={'TRACE': '1'}) + ['gdb', '-p', '123']
        self.assertEqual(command, ['docker', 'exec', '--user', 'root', '--env', 'TRACE=1', 'xsim-display', 'gdb', '-p', '123'])

    def test_unset_owner_preserves_host_qualification(self):
        with patch.dict(os.environ, {}, clear=True), patch('observer_fixture.shutil.which', return_value='/usr/bin/gdb'):
            self.assertEqual(observer_prefix(), [])

    def test_absent_host_gdb_uses_each_existing_owner_default(self):
        with patch.dict(os.environ, {}, clear=True), patch('observer_fixture.shutil.which', return_value=None):
            self.assertEqual(observer_prefix()[-1], 'xsim-bootstrap')
            self.assertEqual(observer_prefix('xsim-native')[-1], 'xsim-native')
