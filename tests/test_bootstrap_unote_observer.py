from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools import observe_bootstrap_unote as observer


class PassiveUnoteTests(unittest.TestCase):
    def test_existing_output_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(observer,'OUT',Path(tmp)):
            out=Path(tmp)/'fresh'
            self.assertEqual(observer.destination(out),out)
            with self.assertRaises(FileExistsError):observer.destination(out)

    def test_outside_root_and_root_refused(self):
        with patch.object(observer,'OUT',Path('/evidence/root')):
            for path in (Path('/evidence/root'),Path('/other/root'),Path('/evidence/root/../outside')):
                with self.assertRaises(ValueError):observer.destination(path)


if __name__=='__main__':unittest.main()
