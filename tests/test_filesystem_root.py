"""Filesystem placement keeps controller sockets and runtime aliases local."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import json
import hashlib
import plistlib
import tempfile

class FilesystemRootTests(unittest.TestCase):
    def test_selected_root_reaches_aliases_and_sockets(self):
        script = '''from tools import measure_display_mapdb as m, run_display_owned_server as o
from tools.run_display_host_services import Services
from pathlib import Path
assert m.BASE == o.BASE == Path('/home/sal/.cache/xsim-fs')
from tools import check_observers
assert check_observers.BASE == Path('/home/sal/.cache/xsim-fs/checks')
s = Services('/unused')
assert s.frame.parent == m.BASE
assert s.input.parent == m.BASE
'''
        env=dict(os.environ,XSIM_FILESYSTEM_ROOT='/home/sal/.cache/xsim-fs', XSIM_CHECK_WORKDIR='/home/sal/.cache/xsim-fs/checks')
        subprocess.run([sys.executable,'-B','-c',script],env=env,check=True)

    def test_mode_profile_reads_selected_disk(self):
        from tools.sfb_mode_configuration import load_mode_configuration
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=plistlib.dumps(dict(mainScreenWidth=10,mainScreenHeight=20,mainScreenScale=1,modelIdentifier='test'))
            (root/'profile.plist').write_bytes(raw)
            mode=dict(device_profile='/mnt/DATA/xsim-linux-cache/profile.plist',device_profile_sha256=hashlib.sha256(raw).hexdigest(),width=10,height=20,preferred_ui_scale=1,model_identifier='test',refresh_available=True,refresh_source='QScreen::refreshRate',refresh_centihz=6000,refresh_hz=60)
            (root/'mode.json').write_text(json.dumps(mode))
            with patch.dict(os.environ,XSIM_FILESYSTEM_ROOT=str(root)):
                self.assertEqual(load_mode_configuration(root/'mode.json'),mode)
