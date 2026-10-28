"""Qualify the exact renderer on synthetic signal, breakpoint and fault paths."""
from tests.test_lsd_registration_observer import RegistrationObserverTests
from tools.observe_native_trampoline import render,packet
from unittest.mock import patch
import struct

class Qualification(RegistrationObserverTests):
    def setUp(self):
        p=patch('tests.test_lsd_registration_observer.render',render)
        p.start();self.addCleanup(p.stop)
    def test_packet_keeps_body_and_port_names(self):
        raw=struct.pack('<IIIIIi',0x80001513,92,100,200,0,704)+bytes(68)
        result=packet(lambda a,n:raw[:n],0x1234,92)
        self.assertEqual(result['id'],704)
        self.assertEqual(result['remote'],100)
        self.assertEqual(result['hex'],raw.hex())
        self.assertIsNone(packet(None,0,92))
