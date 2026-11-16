import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.run_filesystem_matrix import verify

class VerificationTests(unittest.TestCase):
    def test_modified_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'payload').write_bytes(b'original')
            (p/'receipt.json').write_text(json.dumps({'outputs':{'payload':{'sha256':hashlib.sha256(b'original').hexdigest()}}}))
            self.assertEqual(verify(p)['records'],1)
            (p/'payload').write_bytes(b'changed')
            with self.assertRaises(ValueError):verify(p)

    def test_build_paths_are_not_live_servers(self):
        from tools.run_filesystem_matrix import live_servers
        text='PID STAT COMMAND COMMAND\n1 S make make src/darlingserver/build\n2 Z darlingserver defunct\n3 S darlingserver darlingserver /prefix\n'
        self.assertEqual([row[0] for row in live_servers(text)],['3'])

    def test_copied_host_manifest_paths_rebase(self):
        import re
        source='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ip2/b3/host-kit/bridge/XsimUlock.dylib:/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ip2/b3/host-kit/bridge/XsimLog.dylib'
        target='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/fs1/x2/old/host-kit/bridge'
        result=re.sub(r'/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/[^:\s]*/host-kit/bridge',lambda _:target,source)
        self.assertEqual(result,target+'/XsimUlock.dylib:'+target+'/XsimLog.dylib')
