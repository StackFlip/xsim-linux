import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools import build_compare_bundles as b


def bundle(root, files):
    provider = Path(root) / 'provider'
    provider.mkdir(parents=True)
    for name, data in files.items():
        (provider / name).write_bytes(data)
    manifest = dict(files={n: hashlib.sha256(d).hexdigest() for n, d in files.items()})
    (provider / 'snapshot.json').write_text(json.dumps(manifest))
    return hashlib.sha256((provider / 'snapshot.json').read_bytes()).hexdigest()


class CompareBundleTests(unittest.TestCase):
    def test_verify_accepts_and_refuses(self):
        with tempfile.TemporaryDirectory() as d:
            digest = bundle(d, {'darlingserver': b'x'})
            self.assertEqual(b.verify(d, digest), digest)
            with self.assertRaises(ValueError):
                b.verify(d, '0' * 64)
            (Path(d) / 'provider/darlingserver').write_bytes(b'y')
            with self.assertRaises(ValueError):
                b.verify(d)

    def test_controller_overlay(self):
        with tempfile.TemporaryDirectory() as d:
            stock = Path(d, 'stock')
            (stock / 'tools/__pycache__').mkdir(parents=True)
            (stock / 'xsim').mkdir()
            (stock / 'tools/run_display_fixedroot.py').write_text('stock')
            (stock / 'tools/other.py').write_text('other')
            wrapper = Path(d, 'wrapper.py')
            wrapper.write_text('wrapper')
            dest = Path(d, 'overlay')
            receipt = b.controller(wrapper, stock, dest)
            self.assertEqual((dest / 'tools/run_display_fixedroot.py').read_text(), 'wrapper')
            self.assertFalse((dest / 'tools/run_display_fixedroot.py').is_symlink())
            self.assertEqual((dest / 'tools/run_display_fixedroot_stock.py').read_text(), 'stock')
            self.assertEqual((dest / 'tools/other.py').resolve(), (stock / 'tools/other.py').resolve())
            self.assertFalse((dest / 'tools/__pycache__').exists())
            self.assertTrue((dest / 'xsim').is_symlink())
            self.assertEqual(receipt['symlinks'], 1)
            self.assertFalse((dest / 'tools').stat().st_mode & 0o222)
            (dest / 'tools').chmod(0o755)
            dest.chmod(0o755)


if __name__ == '__main__':
    unittest.main()
