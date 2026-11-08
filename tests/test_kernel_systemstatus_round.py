import unittest
from unittest.mock import patch
from tools.kernel_systemstatus_round import check_owner, PREFIX

class RoundTests(unittest.TestCase):
    def test_owner_guard_rejects_other_container(self):
        with patch('pathlib.Path.read_text',return_value='another-owner'):
            with self.assertRaises(RuntimeError):check_owner()
    def test_owned_reused_prefix(self):
        self.assertEqual(str(PREFIX),'/mnt/DATA/xsim-linux-cache/nps89p')

    def test_selects_mapped_simulator_adapter_and_refuses_ambiguity(self):
        from tools.kernel_systemstatus_round import select_adapter
        actual='/overlay/usr/lib/system/libxsim_kernel_base.dylib'
        maps='1000-2000 r-xp 0000 00:01 7 '+actual+'\n'
        self.assertEqual(select_adapter(maps),actual)
        with self.assertRaises(ValueError):select_adapter(maps+maps.replace('/overlay/','/host/'))
        with self.assertRaises(ValueError):select_adapter('')

    def test_zero_debugger_exit_is_not_capture_success(self):
        import json
        from tools.kernel_systemstatus_round import require_capture
        for record in ({'error':'frozen image SHA-256 mismatch','events':[]},
                       {'error':None,'events':[]}):
            with self.assertRaises(RuntimeError):
                require_capture('XSIM_REGISTRATION_RESULT '+json.dumps(record))
