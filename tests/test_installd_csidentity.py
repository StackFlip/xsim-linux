from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
IMAGE=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/libexec/installd')

class InstalldIdentity(unittest.TestCase):
    def test_original_mapping_identity_and_invalidation(self):
        if not IMAGE.is_file():
            self.skipTest('read-only runtime mount unavailable')
        with tempfile.TemporaryDirectory() as d:
            binary=Path(d)/'probe'
            subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-pthread','-I',str(ROOT/'native'),str(ROOT/'tools/installd_csidentity_probe.cpp'),'-o',str(binary)],check=True)
            result=subprocess.run([str(binary),str(IMAGE)],check=True,text=True,capture_output=True)
            self.assertEqual(result.stdout.strip(),'identity=com.apple.installd status=0x20000001 cdhash=8a1432f4317633d7062af0b4c1a49f041cbf36f1')

    def test_patch_preserves_all_retirement_hooks(self):
        patch=(ROOT/'native/patches/darlingserver-installd-load-validity.patch').read_text()
        self.assertEqual(patch.count('+')>0,True)
        self.assertIn('_signedInstalldMain.prepareWritable',patch)
        self.assertIn('_signedInstalldMain.invalidate(remoteAddress,length)',patch)
        self.assertIn('target->_signedInstalldMain.invalidate()',patch)
        self.assertGreaterEqual(patch.count('_signedInstalldMain.reset()'),6)

    def test_log_summary_tracks_exec_and_distinguishes_peer(self):
        from tools.summarize_csidentity_log import summarize
        rows=summarize(['[P:20(3)] execve expand /a -> /root/a, ret 0',
                        '[P:20(3)] XSIM_CSOPS_REQUEST caller=20 target=3 op=11 ',
                        '[P:20(3)] XSIM_CSOPS_REQUEST caller=20 target=8 op=11 ',
                        '[P:20(3)] execve expand /b -> /root/b, ret 0',
                        '[P:20(3)] XSIM_CSOPS_REQUEST caller=20 target=0 op=11 '])
        self.assertEqual(rows,[{'process':'/a','kind':'peer','requests':1},
                               {'process':'/a','kind':'self','requests':1},
                               {'process':'/b','kind':'self','requests':1}])
