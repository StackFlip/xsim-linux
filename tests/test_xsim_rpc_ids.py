import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class RpcIdsTests(unittest.TestCase):
    def test_raw_probe_ids_match_generated_protocol(self):
        source = pathlib.Path('/mnt/DATA/xsim-linux-cache/rb1/darlingserver/scripts/generate-rpc-wrappers.py')
        if not source.exists():
            self.skipTest('private rebase checkout unavailable')
        with tempfile.TemporaryDirectory() as folder:
            out = pathlib.Path(folder)
            subprocess.run(['python3', str(source), str(out/'rpc.h'), str(out/'internal.h'), str(out/'rpc.c'), '"rpc.h"'], check=True)
            header = (out/'rpc.h').read_text()
            ids = (ROOT/'native/xsim_rpc_ids.h').read_text()
            for name in ('main_image_commit','csops_status'):
                actual = int(re.search(r'dserver_callnum_'+name+r' = (\d+)U',header)[1])
                expected = int(re.search(r'XSIM_RPC_'+name.upper()+r' (0x[0-9A-Fa-f]+)U',ids)[1],16)
                self.assertEqual(actual,expected)
            self.assertIn('dserver_callnum_checkin = 1U',header)
            self.assertIn('dserver_callnum_watchports = 1481834497U',header)
