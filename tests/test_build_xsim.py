import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from tools import build_xsim


class BuildTests(unittest.TestCase):
    def test_clean_refuses_dirty_checkout(self):
        with tempfile.TemporaryDirectory() as root:
            subprocess.run(['git','init','-q',root],check=True)
            Path(root,'untracked').write_text('x')
            with self.assertRaisesRegex(ValueError,'dirty checkout'):
                build_xsim.clean(Path(root))

    def test_provider_contains_nineteen_unique_outputs(self):
        mapping=json.loads((build_xsim.ROOT/'tools/xsim_provider_mapping.json').read_text())
        self.assertEqual(len(mapping),19)
        self.assertEqual(len(set(mapping.values())),19)
        self.assertIn('host/host-launchd',mapping.values())

    def test_display_driver_uses_no_installed_stock_sysroot(self):
        text=(build_xsim.ROOT/'tools/build_xsim_display.py').read_text()
        self.assertIn("root/'darling/stage'",text)
        self.assertIn("str(merged)) for x in argv",text)
        self.assertIn("(root/'adapters').glob('*.dylib')",text)

    def test_adapter_headers_follow_build_receipt(self):
        text=(build_xsim.ROOT/'tools/build_source_adapter.py').read_text()
        self.assertIn("args.build.parent/'receipt.json'",text)
        self.assertIn("b.HEADER_TREE=source_checkout",text)

    def test_build_honors_private_container_prefix_and_low_priority(self):
        source=(build_xsim.ROOT/'tools/build_xsim.py').read_text()
        self.assertIn("os.environ.get('XSIM_BUILD_CONTAINER_PREFIX'",source)
        shell=(build_xsim.ROOT/'tools/build_clean_darling_core.sh').read_text()
        self.assertIn('"$IMAGE" nice -n 19 bash',shell)

    def test_optimization_is_explicit_and_default_off(self):
        self.assertFalse(build_xsim.arguments(['src', 'out']).optimize)
        self.assertTrue(build_xsim.arguments(['src', 'out', '--optimize']).optimize)
        shell=(build_xsim.ROOT/'tools/build_clean_darling_core.sh').read_text()
        for language in ('C', 'CXX', 'OBJC', 'OBJCXX'):
            self.assertIn('-DCMAKE_'+language+'_FLAGS=-O2', shell)
        self.assertNotIn('-DNDEBUG', shell)
