"""Material R49 build-input refusals using the actual retained inputs."""
from pathlib import Path
import shutil
import tempfile
import unittest
from tools import build_filesystem_fullpath_repair as b

class FullpathRepairBuildTests(unittest.TestCase):
    def test_source_is_exact_proven_reference_and_rejects_substitution(self):
        b.source_contract(b.ROOT/'native/filesystem.c')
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
