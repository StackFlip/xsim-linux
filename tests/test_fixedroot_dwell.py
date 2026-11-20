import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import fixedroot_dwell as dwell

STOCK = '''
import json
from pathlib import Path
calls = []
def pending_settings_point(frame):
    calls.append(frame)
    return {'point': [1, 2]}
def launch(root):
    # The stock loop calls the module-global name, so the patch must apply.
    Path(root, 'launched.json').write_text(json.dumps([pending_settings_point('f1'), pending_settings_point('f2')]))
def detach(root):
    Path(root, 'detached').write_text('1')
def execute():
    calls.append('execute')
if __name__ == '__main__':
    raise SystemExit('stock main must not run')
'''


class DwellTests(unittest.TestCase):
    def test_returns_none_until_dwell_then_delegates(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            ns = {'pending_settings_point': lambda f: calls.append(f) or {'point': [3, 4]}}
            now = [100.0]
            state = dwell.install(ns, 190, d, clock=lambda: now[0])
            self.assertIsNone(ns['pending_settings_point']('home.png'))
            now[0] = 289.9
            self.assertIsNone(ns['pending_settings_point']('later.png'))
            self.assertEqual(calls, [])
            now[0] = 290.0
            self.assertEqual(ns['pending_settings_point']('tap.png'), {'point': [3, 4]})
            self.assertEqual(calls, ['tap.png'])
            receipt = json.loads(Path(d, 'home-dwell.json').read_text())
            self.assertEqual(receipt['first_unix'], 100.0)
            self.assertEqual(receipt['first_frame'], 'home.png')
            self.assertEqual(receipt['released_unix'], 290.0)
            self.assertEqual(receipt['released_frame'], 'tap.png')
            self.assertEqual(state['dwell'] if 'dwell' in state else receipt['dwell'], 190)

    def test_label_not_ready_after_dwell_keeps_waiting(self):
        with tempfile.TemporaryDirectory() as d:
            answers = [None, {'point': [1, 1]}]
            ns = {'pending_settings_point': lambda f: answers.pop(0)}
            now = [0.0]
            dwell.install(ns, 0, d, clock=lambda: now[0])
            self.assertIsNone(ns['pending_settings_point']('a'))
            self.assertNotIn('released_unix', json.loads(Path(d, 'home-dwell.json').read_text()))
            self.assertEqual(ns['pending_settings_point']('b'), {'point': [1, 1]})

    def test_main_runs_stock_code_with_patch(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, dwell.STOCK).write_text(STOCK)
            with patch.dict(os.environ, {'XSIM_RENDER_OUTPUT': d, 'XSIM_HOME_DWELL': '0'}):
                dwell.main(['x', 'launch'], here=Path(d, 'run_display_fixedroot.py'))
                self.assertEqual(json.loads(Path(d, 'launched.json').read_text()), [{'point': [1, 2]}, {'point': [1, 2]}])
                self.assertIn('released_unix', json.loads(Path(d, 'home-dwell.json').read_text()))
                dwell.main(['x', 'detach'], here=Path(d, 'run_display_fixedroot.py'))
                self.assertTrue(Path(d, 'detached').exists())
            with patch.dict(os.environ, {'XSIM_RENDER_OUTPUT': d, 'XSIM_HOME_DWELL': '1000'}):
                Path(d, 'home-dwell.json').unlink()
                dwell.main(['x', 'launch'], here=Path(d, 'run_display_fixedroot.py'))
                self.assertEqual(json.loads(Path(d, 'launched.json').read_text()), [None, None])


if __name__ == '__main__':
    unittest.main()
