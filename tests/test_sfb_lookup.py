import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import run_sfb_lookup as probe


class LookupMeasurementTests(unittest.TestCase):
    def test_exact_owned_process_and_map_census(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            for pid, image in [(1, probe.services.guest(probe.BUILD/'sfb-listener')), (2, '/unrelated/sfb-listener')]:
                p=root/str(pid);p.mkdir();(p/'fd').mkdir()
                (p/'fd'/'3').touch()
                (p/'cmdline').write_bytes(image.encode()+b'\0arg\0')
                (p/'maps').write_text('a /dev/shm/xsim-iosurface-1\nb other\n')
            self.assertEqual(probe.sample(root),[dict(pid=1,image=probe.services.guest(probe.BUILD/'sfb-listener'),fds=1,maps=2,surfaces=1)])

    def test_capture_sources_compile_and_link(self):
        with tempfile.TemporaryDirectory(dir=probe.BASE, prefix='display-lookup-test-') as root:
            with patch.object(probe,'BUILD',Path(root)/'build'), patch.object(probe,'EVIDENCE',Path(root)):
                probe.build()
                records=json.loads((Path(root)/'build.json').read_text())
                self.assertEqual(len(records),7)
                self.assertTrue(all(r['exit_code']==0 for r in records))
                self.assertFalse((probe.BUILD/'sfb-listener').stat().st_mode & 0o222)

    def test_refuses_stale_attempt_before_any_launch(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);(root/'candidate').mkdir()
            with patch.object(probe,'ROOT',root), patch.object(probe.subprocess,'run') as run:
                with self.assertRaises(FileExistsError): probe.execute()
                run.assert_not_called()
