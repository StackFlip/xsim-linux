"""Check the receiving recipe without touching a live prefix."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import prepare_display_minutetimer_r8 as prep

class ReceivingTests(unittest.TestCase):
    def test_extra_adapters_and_fresh_device_recipe(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); old=base/'old'; old.mkdir(); root=base/'new'; kernel=base/'kernel'; kernel.mkdir()
            (old/'composition.json').write_text(json.dumps({'pins':{'kernel':{},'display':{'path':'display','sha256':'test'}}}))
            (old/'installed-report.json').write_text(json.dumps({'files':{}}))
            (old/'receiving.json').write_text('{}')
            extra={'install_additional_host_files':{'libxsim_mk_timer.dylib':'/usr/libexec/darling/usr/lib/system/libxsim_mk_timer.dylib'},'install_additional_overlay_files':{'libxsim_mk_timer_sim.dylib':'usr/lib/system/libxsim_mk_timer.dylib'}}
            (kernel/'snapshot.json').write_text(json.dumps(extra))
            for name in ('libxsim_mk_timer.dylib','libxsim_mk_timer_sim.dylib'):(kernel/name).write_bytes(b'provider')
            calls=[]
            with patch.multiple(prep,BASE=base,ROOT=root,OLD=old,PREFIX=base/'prefix',KERNEL=kernel),patch.object(prep,'command',side_effect=lambda r,n,a:calls.append((n,a))):prep.main()
            report=json.loads((root/'installed-report.json').read_text())
            self.assertEqual(report['files']['libxsim_mk_timer_sim.dylib']['installed_path'],str(root/'overlay/usr/lib/system/libxsim_mk_timer.dylib'))
            self.assertEqual(report['files']['libxsim_mk_timer.dylib']['installed_path'],extra['install_additional_host_files']['libxsim_mk_timer.dylib'])
            self.assertIn('fresh-device',dict(calls));self.assertNotIn('clone-device',dict(calls))
            self.assertIn('prepare_device_data',dict(calls)['fresh-device'][-4])
