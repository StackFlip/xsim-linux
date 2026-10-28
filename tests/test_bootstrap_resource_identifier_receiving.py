import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import receive_bootstrap_resource_identifier as r

class ReceivingTests(unittest.TestCase):
    def test_manifest_rejects_unlisted_payload(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'a').write_text('a');r.freeze(p,{'kind':'test'})
            (p/'extra').write_text('extra')
            with self.assertRaisesRegex(AssertionError,'incomplete'):r.complete(p,r.c.sha(p/'snapshot.json'))
    def test_unchanged_client_mismatch_refuses(self):
        names={'client':'c',**r.ADAPTERS};base={'files':dict(names)};sender={'files':dict(names,client='wrong')}
        with patch.object(r.c,'owned_state',return_value={'providers':names}):
            with self.assertRaises(AssertionError):r.dependencies_match(sender,base)
    def test_recursive_staging_replace_preserves_numeric_values(self):
        old=Path('/old');v={'a':['/old/device',str(r.DATA/'b54p'),1000]}
        self.assertEqual(r.replace(v,old,Path('/new')),{'a':['/new/device',str(r.PREFIX),1000]})
    def test_writable_sender_refuses(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'a').write_text('a');r.freeze(p,{'kind':'test'});(p/'a').chmod(0o644)
            with self.assertRaisesRegex(ValueError,'writable'):r.complete(p,r.c.sha(p/'snapshot.json'))

    def test_nested_snapshot_is_included_in_composition(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'sender').mkdir();(p/'sender/snapshot.json').write_text('{}')
            r.freeze(p,{'kind':'test'})
            manifest=r.complete(p,r.c.sha(p/'snapshot.json'))
            self.assertIn('sender/snapshot.json',manifest['files'])

    def test_execution_reuses_prepared_state_without_overwriting_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);prepared=root/'prepared';prepared.mkdir()
            (prepared/'candidate-state.json').write_text('{}')
            state,out=r.execution_paths(prepared,root/'run')
            self.assertEqual(state,prepared/'candidate-state.json')
            with self.assertRaises(FileExistsError):r.execution_paths(prepared,out)
            with self.assertRaisesRegex(AssertionError,'fresh'):r.execution_paths(prepared,prepared)

    def test_runtime_link_remains_relative_and_resolves_to_same_original(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);overlay=root/'cache/candidate/overlay';overlay.mkdir(parents=True)
            runtime=root/'ios-mount-root/sbin';runtime.mkdir(parents=True)
            link=overlay/'sbin';link.symlink_to(r.relative_runtime_link(link,runtime))
            self.assertFalse(Path(link.readlink()).is_absolute())
            self.assertEqual(link.resolve(),runtime)

    def test_link_repair_has_exact_reversal_and_retained_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);overlay=root/'overlay';overlay.mkdir();link=overlay/'sbin'
            target='/ios-mount-root/RuntimeRoot/sbin';link.symlink_to(target)
            receipt=root/'repair.json';r.repair_overlay_links(overlay,receipt)
            self.assertFalse(link.readlink().is_absolute())
            with self.assertRaises(AssertionError):r.repair_overlay_links(overlay,receipt)
            r.repair_overlay_links(overlay,receipt,reverse=True)
            self.assertEqual(str(link.readlink()),target)
            self.assertTrue(receipt.exists())
