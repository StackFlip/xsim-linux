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
        d.source_contract(d.ROOT_OUT/'snapshot/directory-root-build/source/filesystem.c',d.ROOT_SOURCE_PIN)
        prior=json.loads((d.ROOT_INPUT/'device-identity-build/device-build.json').read_text())
        self.assertEqual(prior['candidate_source_sha256'],d.SOURCE_PIN)
        self.assertEqual(len(prior['commands']),3)
        with tempfile.TemporaryDirectory(dir=d.OUT.parent) as tmp:
            p=Path(tmp)/'filesystem.c';shutil.copyfile(d.ROOT_OUT/'snapshot/directory-root-build/source/filesystem.c',p)
            with p.open('a') as f:f.write('\n/* substituted */\n')
            with self.assertRaisesRegex(ValueError,'source changed'):d.source_contract(p,d.ROOT_SOURCE_PIN)

class PublicFstatBuildTests(unittest.TestCase):
    def test_frozen_canonical_bridge_and_unchanged_backends(self):
        from tools import build_device_identity_repair as d
        from xsim.macho import MachO
        import json
        d.source_contract(d.PUBLIC_OUT/'snapshot/public-fstat-build/filesystem_enumeration_bridge.c',d.PUBLIC_SOURCE_PIN)
        p=d.PUBLIC_OUT/'snapshot';m=json.loads((p/'snapshot.json').read_text());old=json.loads((d.PUBLIC_INPUT/'snapshot.json').read_text())
        self.assertEqual({n for n,h in old['files'].items() if m['files'][n]!=h},{'libsystem_sim_kernel.dylib','handoff.json'})
        image=MachO.open(p/'libsystem_sim_kernel.dylib')
        self.assertIn('_fstat',image.symbols);self.assertIn('_getfsstat',image.symbols)
        self.assertEqual(image.data[image.file_offset(image.symbols['_fstat']):][:6],bytes.fromhex('554889e55350'))
        record=json.loads((p/'public-fstat-build/public-fstat-build.json').read_text())
        self.assertEqual(len(record['commands']),2)
        for n,h in record['adapters_unchanged'].items():self.assertEqual(d.sha(p/n),h)

class BulkBuildTests(unittest.TestCase):
    def test_complete_bulk_composition_and_only_required_provider_delta(self):
        from tools import build_device_identity_repair as d
        from xsim.macho import MachO
        import json
        d.source_contract(d.BULK_OUT/'snapshot/bulk-directory-build/source/filesystem.c',d.BULK_SOURCE_PIN)
        d.source_contract(d.BULK_OUT/'snapshot/bulk-directory-build/bulk-bridge/filesystem_enumeration_bridge.c',d.BULK_BRIDGE_PIN)
        p=d.BULK_OUT/'snapshot';m=json.loads((p/'snapshot.json').read_text());old=json.loads((d.BULK_INPUT/'snapshot.json').read_text())
        changed={n for n,h in old['files'].items() if m['files'][n]!=h}
        self.assertEqual(changed,{'libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib','handoff.json'})
        record=json.loads((p/'bulk-directory-build/bulk-build.json').read_text())
        self.assertEqual(len(record['commands']),5);self.assertEqual(record['input_snapshot_sha256'],d.BULK_PIN)
        image=MachO.open(p/'libsystem_sim_kernel.dylib');self.assertIn('_getattrlistbulk',image.symbols);self.assertIn('_fstat',image.symbols);self.assertIn('_getfsstat',image.symbols)
        for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:
            image=MachO.open(p/name);self.assertIn('_xsim_sys_getattrlistbulk',image.symbols);self.assertIn('_xsim_identity_fstat',image.symbols)
        self.assertEqual(record['unchanged_objects'],json.loads((d.BULK_INPUT/'directory-root-build/root-build.json').read_text())['unchanged_objects'])

class MixedFullpathBuildTests(unittest.TestCase):
    def test_exact_baseline_pair_delta_and_canonical_bridge_preserved(self):
        from tools import build_device_identity_repair as d
        import json
        d.source_contract(d.MIXED_OUT/'snapshot/mixed-fullpath-build/source/filesystem.c',d.MIXED_SOURCE_PIN)
        p=d.MIXED_OUT/'snapshot';old=json.loads((d.MIXED_INPUT/'snapshot.json').read_text());m=json.loads((p/'snapshot.json').read_text())
        self.assertEqual({n for n,h in old['files'].items() if m['files'][n]!=h},{'libxsim_kernel.dylib','libxsim_kernel_sim.dylib','handoff.json'})
        record=json.loads((p/'mixed-fullpath-build/mixed-build.json').read_text());self.assertEqual(len(record['commands']),3)
        before=json.loads((d.MIXED_INPUT/'bulk-directory-build/bulk-build.json').read_text())['unchanged_objects']
        self.assertEqual({n:h for n,h in record['unchanged_objects'].items() if not n.startswith('bulk-bridge/')},before)
        for n,h in record['unchanged_objects'].items():self.assertEqual(d.sha(d.MIXED_INPUT/'bulk-directory-build'/n),h)
        self.assertEqual(d.sha(p/'libsystem_sim_kernel.dylib'),d.sha(d.MIXED_INPUT/'libsystem_sim_kernel.dylib'))
