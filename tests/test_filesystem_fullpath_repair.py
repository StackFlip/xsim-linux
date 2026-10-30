"""Material R49 build-input refusals using the actual retained inputs."""
from pathlib import Path
import shutil
import tempfile
import unittest
from tools import build_filesystem_fullpath_repair as b

class FullpathRepairBuildTests(unittest.TestCase):
    def test_source_is_exact_proven_reference_and_rejects_substitution(self):
        b.source_contract(b.OUT/'snapshot/fullpath-repair-build/source/filesystem.c')
        b.source_contract(b.REFERENCE/'received-handoff/provider/source/native/filesystem.c')
        with tempfile.TemporaryDirectory(dir=b.OUT.parent) as work:
            p=Path(work)/'filesystem.c';shutil.copyfile(b.ROOT/'native/filesystem.c',p)
            p.write_bytes(p.read_bytes()+b'\n/* substituted source */\n')
            with self.assertRaisesRegex(ValueError,'source changed'):b.source_contract(p)

    def test_real_descriptor_object_mutation_and_inventory_refuse(self):
        with tempfile.TemporaryDirectory(dir=b.OUT.parent) as work:
            p=Path(work);original=b.INPUT/'visible-mount-build/filesystem_private_dispatch.o'
            shutil.copyfile(original,p/original.name)
            expected={original.name:b.sha(original)}
            b.unchanged_objects(p,expected)
            with (p/original.name).open('ab') as f:f.write(b'\0')
            with self.assertRaisesRegex(ValueError,'object changed'):b.unchanged_objects(p,expected)
            shutil.copyfile(original,p/original.name)
            shutil.copyfile(original,p/'unexpected.o')
            with self.assertRaisesRegex(ValueError,'object changed'):b.unchanged_objects(p,expected)

class DeviceRepairBuildTests(unittest.TestCase):
    def test_current_source_and_reused_receipt(self):
        from tools import build_device_identity_repair as d
        import json
        d.source_contract(d.OUT/'snapshot/device-identity-build/source/filesystem.c')
        record=json.loads((d.OUT/'snapshot/device-identity-build/device-build.json').read_text())
        self.assertTrue(record['baseline_receipt_verified'])
        self.assertEqual(len(record['commands']),3)
        self.assertEqual(set(record['provider_changes']),{'libxsim_kernel.dylib','libxsim_kernel_sim.dylib'})
        prior=json.loads((d.INPUT/'fullpath-repair-build/fullpath-build.json').read_text())
        self.assertEqual(record['unchanged_objects'],prior['unchanged_objects'])

class RootRepairBuildTests(unittest.TestCase):
    def test_current_source_and_baseline_receipt(self):
        from tools import build_device_identity_repair as d
        import json
        d.source_contract(d.ROOT/'native/filesystem.c',d.ROOT_SOURCE_PIN)
        prior=json.loads((d.ROOT_INPUT/'device-identity-build/device-build.json').read_text())
        self.assertEqual(prior['candidate_source_sha256'],d.SOURCE_PIN)
        self.assertEqual(len(prior['commands']),3)
        with tempfile.TemporaryDirectory(dir=d.OUT.parent) as tmp:
            p=Path(tmp)/'filesystem.c';shutil.copyfile(d.ROOT/'native/filesystem.c',p)
            with p.open('a') as f:f.write('\n/* substituted */\n')
            with self.assertRaisesRegex(ValueError,'source changed'):d.source_contract(p,d.ROOT_SOURCE_PIN)
