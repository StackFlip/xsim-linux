import tempfile
import unittest
from pathlib import Path
from tools.display_general_fault import GeneralFault

class GeneralFaultTests(unittest.TestCase):
    def test_no_attach_or_input_before_scene_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = GeneralFault(tmp)
            self.assertIsNone(c.check())
            self.assertIsNone(c.observer)
            self.assertFalse(c.tapped)

    def test_capture_ends_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'general-fault.json').write_text('{}')
            self.assertIn('SIGSEGV captured', GeneralFault(tmp).check())

class ProcessFaultTests(unittest.TestCase):
    def test_missing_census_does_not_attach(self):
        from tools.display_general_fault import ProcessFault
        with tempfile.TemporaryDirectory() as tmp:
            obj=ProcessFault(tmp,'diagnosticd')
            self.assertIsNone(obj.check())
            self.assertIsNone(obj.observer)

    def test_capture_finishes(self):
        from tools.display_general_fault import ProcessFault
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'process-fault-snapshot.json').write_text('{"outcome":"captured"}')
            self.assertEqual(ProcessFault(tmp,'diagnosticd').check(),'diagnosticd fault captured')
