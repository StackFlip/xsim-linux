import unittest
from pathlib import Path
from tools.run_bootstrap_existing_ls_client import request

class ExistingClientTests(unittest.TestCase):
    def test_preserves_bootstrap_identity_and_transport(self):
        original=[str(n) for n in range(30)]
        original[1]='DPREFIX=/owned/prefix'
        changed=request({'exact_command':original},Path('/owned/output'),Path('/existing/client'))
        self.assertEqual(changed[:15],original[:15])
        self.assertEqual(changed[20:],original[20:])
        self.assertEqual(changed[17:20],['/Volumes/SystemRoot/existing/client','/Volumes/SystemRoot/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/Applications/Preferences.app','com.apple.Preferences'])
        self.assertEqual(original[17],'17')
