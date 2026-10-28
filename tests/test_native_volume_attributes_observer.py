"""Exercise the final renderer with ordinary signals, traps, faults and detach."""
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools.observe_native_volume_attributes import render
from unittest.mock import patch

class Qualification(RegistrationObserverTests):
    def setUp(self):
        p=patch('tests.test_lsd_registration_observer.render',render)
        p.start();self.addCleanup(p.stop)

class CensusRaceTests(__import__('unittest').TestCase):
    def test_exited_loader_is_skipped_before_any_attach(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.observe_native_volume_attributes import capture
        controller=SimpleNamespace(processes=lambda:[dict(comm='mldr',pid=123)])
        with patch('tools.observe_native_volume_attributes.time.monotonic',side_effect=[0,1,500]),patch('tools.observe_native_volume_attributes.time.sleep'),patch('pathlib.Path.read_text',side_effect=FileNotFoundError):
            with self.assertRaisesRegex(RuntimeError,'CoreServices not observed'):capture(controller,threading.Event())
