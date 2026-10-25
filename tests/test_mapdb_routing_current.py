"""The composer refuses drift and preserves unrelated retained behavior."""
import tempfile
from pathlib import Path
import unittest

from tools.build_mapdb_routing_current import compose, inventory, mig_code


class CurrentCompositionTests(unittest.TestCase):
    def test_mig_timestamp_is_not_protocol_but_code_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'mig.c'
            p.write_bytes(b'/*\n * stub generated Sunday\n */\ncall7(716211);\n')
            first = mig_code(p)
            p.write_bytes(b'/*\n * stub generated Monday\n */\ncall7(716211);\n')
            self.assertEqual(first, mig_code(p))
            p.write_bytes(b'/*\n * stub generated Monday\n */\ncall7(716212);\n')
            self.assertNotEqual(first, mig_code(p))

    def fixture(self, root, name='src/process.cpp'):
        source = root / 'base'
        p = source / 'darlingserver' / name
        p.parent.mkdir(parents=True)
        p.write_text('retained_signal_count();\nretained_call7();\n')
        patch = root / 'observer.patch'
        patch.write_text('--- a/' + name + '\n+++ b/' + name + '\n'
                         '@@ -1,2 +1,3 @@\n+observe();\n'
                         ' retained_signal_count();\n retained_call7();\n')
        return source, patch

    def test_roundtrip_preserves_retained_code_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, patch = self.fixture(root)
            (source / 'unchanged-link').symlink_to('darlingserver/src/process.cpp')
            expected = inventory(source)
            after, changed = compose(source, root / 'out', patch, expected)
            self.assertEqual(changed, ['darlingserver/src/process.cpp'])
            self.assertEqual(inventory(source), expected)
            self.assertEqual(after['unchanged-link'], expected['unchanged-link'])
            self.assertEqual((root / 'out/darlingserver/src/process.cpp').read_text(),
                             'observe();\nretained_signal_count();\nretained_call7();\n')

    def test_drift_refused_before_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, patch = self.fixture(root)
            expected = inventory(source)
            (source / 'darlingserver/src/process.cpp').write_text('different base\n')
            with self.assertRaisesRegex(AssertionError, 'base source differs'):
                compose(source, root / 'out', patch, expected)
            self.assertFalse((root / 'out').exists())

    def test_protocol_change_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, patch = self.fixture(root, 'duct-tape/xnu/osfmk/mach/mach_eventlink.defs')
            with self.assertRaises(AssertionError):
                compose(source, root / 'out', patch, inventory(source))
