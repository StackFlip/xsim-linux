import json
from pathlib import Path
import tempfile
import unittest
from tools import run_filesystem_identity_kernel as runner
class EvidenceRunnerTests(unittest.TestCase):
    def test_exit_streams_and_exact_command(self):
        old=runner.DATA
        with tempfile.TemporaryDirectory(dir=old.parent) as work:
            try:
                runner.DATA=Path(work)
                command=['python3','-c','import sys;print("result");sys.stderr.write("error");sys.exit(7)']
                self.assertEqual(runner.record('failed',command),7)
                p=Path(work)/'failed'
                self.assertEqual((p/'stdout').read_text(),'result\n')
                self.assertEqual((p/'stderr').read_text(),'error')
                self.assertEqual(json.loads((p/'receipt.json').read_text())['command'],command)
                with self.assertRaises(FileExistsError):runner.record('failed',command)
            finally:runner.DATA=old
    def test_direct_loader_is_explicit_and_has_no_other_owner(self):
        command=runner.direct_loader_command(Path('/original/lsd'),Path('/owned/overlay'),Path('/owned/prefix'))
        self.assertEqual(command[-1],'/Volumes/SystemRoot/original/lsd')
        self.assertIn('__mldr_sockpath=/owned/prefix/.darlingserver.sock',command)
        self.assertIn('__mldr_DYLD_ROOT_PATH=/usr/libexec/darling',command)
        self.assertNotIn('darling',command)
        self.assertLess(command.index('/usr/bin/env'),command.index('DYLD_ROOT_PATH=/Volumes/SystemRoot/owned/overlay'))
