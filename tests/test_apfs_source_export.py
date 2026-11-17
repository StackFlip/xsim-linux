from pathlib import Path
import json
import tempfile
import unittest
from tools.build_xsim_payload import export_apfs_source
from tools.build_xsim import sha


class ApfsExportTests(unittest.TestCase):
    def test_patched_and_control_exports_preserve_source(self):
        source=Path('/mnt/DATA/xsim-linux-cache/apfs-fuse')
        original=sha(source/'apfsfuse/ApfsFuse.cpp')
        with tempfile.TemporaryDirectory() as temp:
            for enabled in (False,True):
                root=Path(temp)/str(enabled);root.mkdir()
                dest=export_apfs_source(root,keep_cache=enabled)
                text=(dest/'apfsfuse/ApfsFuse.cpp').read_text()
                self.assertEqual('fi->keep_cache = 1;' in text,enabled)
                receipt=json.loads((root/'apfs-source-pin.json').read_text())
                self.assertEqual(receipt['keep_cache'],enabled)
                self.assertEqual(len(receipt['patches']),int(enabled))
                if enabled:
                    self.assertEqual(receipt['patches'][0]['sha256'],sha(Path('patches/apfs-fuse/keep-cache.patch')))
                else:self.assertEqual(sha(dest/'apfsfuse/ApfsFuse.cpp'),original)
        self.assertEqual(sha(source/'apfsfuse/ApfsFuse.cpp'),original)
