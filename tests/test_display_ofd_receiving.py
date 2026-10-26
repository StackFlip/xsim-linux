"""The receiving verifier refuses incomplete, mutable and escaping inputs."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.prepare_display_ofd_receiving import verify

class DisplayOFDReceivingTests(unittest.TestCase):
    def test_exhaustive_inventory_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); p=root/'client';p.write_bytes(b'frozen');p.chmod(0o444)
            m=root/'snapshot.json';m.write_text(json.dumps(dict(runtime_apple_files_modified=False,files={'client':hashlib.sha256(b'frozen').hexdigest()})));m.chmod(0o444)
            self.assertEqual(verify(root)['files'],1)
            extra=root/'unlisted';extra.write_bytes(b'extra');extra.chmod(0o444)
            with self.assertRaisesRegex(ValueError,'unlisted'):verify(root)
            extra.unlink();p.chmod(0o644)
            with self.assertRaisesRegex(ValueError,'writable'):verify(root)
            p.write_bytes(b'different');p.chmod(0o444)
            with self.assertRaisesRegex(ValueError,'changed'):verify(root)
    def test_symlink_is_never_a_capsule_payload(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'snapshot.json').write_text(json.dumps(dict(runtime_apple_files_modified=False,files={})));(root/'snapshot.json').chmod(0o444)
            (root/'escape').symlink_to('/etc/hosts')
            with self.assertRaisesRegex(ValueError,'nonregular'):verify(root)

    def test_composition_keeps_nine_artifacts_and_changes_current_metadata(self):
        from unittest.mock import patch
        from tools import prepare_display_ofd_receiving as receiving
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'base';ofd=root/'ofd';base.mkdir();ofd.mkdir()
            def write(p,v):
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(json.dumps(v) if isinstance(v,dict) else v)
            def freeze(p):
                write(p/'snapshot.json',dict(runtime_apple_files_modified=False,original_apple_image_sha256='d'*64,
                    files={x.relative_to(p).as_posix():receiving.sha(x) for x in p.rglob('*') if x.is_file()}))
                for x in p.rglob('*'):
                    if x.is_file():x.chmod(0o444)
            for n in receiving.ARTIFACTS:write(base/n,'baseline '+n)
            write(base/'manifest.json',{'old':True});write(base/'composition.json',{'old':True})
            write(base/'mldr-provenance.json',{'mldr_sha256':receiving.sha(base/'mldr')})
            write(base/'host-launchd-provenance.json',{'host_launchd_sha256':receiving.sha(base/'host-launchd')})
            freeze(base)
            write(ofd/receiving.KERNEL,'new OFD client');write(ofd/'ofd/fcntl_ofd.c','source');write(ofd/'ofd/patch_fcntl_ofd.py','builder')
            write(ofd/'ofd/build.json',dict(original_sha256=receiving.sha(base/receiving.KERNEL),patched_sha256=receiving.sha(ofd/receiving.KERNEL),source_sha256=receiving.sha(ofd/'ofd/fcntl_ofd.c')))
            freeze(ofd)
            prior=root/'prior.json';write(prior,dict(coherent_source_snapshot=str(base/'snapshot.json'),prefix='/old',overlay='/unchanged',files={n:{'sha256':receiving.sha(base/n)} for n in receiving.ARTIFACTS}))
            output=root/'display-capsule';report=root/'report.json'
            with patch.multiple(receiving,BASE_SHA=receiving.sha(base/'snapshot.json'),OFD_SHA=receiving.sha(ofd/'snapshot.json'),KERNEL_SHA=receiving.sha(ofd/receiving.KERNEL)):
                receiving.compose(base,ofd,output,report,prior,'/cache/display-new-prefix')
            for n in receiving.ARTIFACTS:
                self.assertEqual(receiving.sha(output/n),receiving.sha((ofd if n==receiving.KERNEL else base)/n))
            self.assertEqual((output/'mldr-provenance.json').read_bytes(),(base/'mldr-provenance.json').read_bytes())
            current=json.loads((output/'manifest.json').read_text())
            self.assertEqual(current['artifacts'][receiving.KERNEL]['sha256'],receiving.sha(ofd/receiving.KERNEL))
            self.assertEqual(json.loads(report.read_text())['coherent_source_snapshot'],str(output/'snapshot.json'))
            for p in output.rglob('*'):
                p.chmod(0o755 if p.is_dir() else 0o644)
            output.chmod(0o755)
