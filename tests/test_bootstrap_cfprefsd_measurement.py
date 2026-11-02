"""Reuse the qualified hardware engine's signal/trap/fault fixture."""
import unittest
from unittest.mock import patch
from tests import test_lsd_registration_observer as previous
from tools.measure_bootstrap_cfprefsd import render, stage
class CfprefsdMeasurementTests(unittest.TestCase):
    def test_signal_trap_fault(self):
        with patch.object(previous,'render',render):
            previous.RegistrationObserverTests().capture('fault')
    def test_capture_is_read_only_and_bounded(self):
        self.assertEqual(stage(1)['capture']['stack'],'opaque(rsp,8192)')
