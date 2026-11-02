import struct
import unittest
from tools.decode_bootstrap_xpc_wire import decode_wire

class PreferencesWireTests(unittest.TestCase):
    def message(self):
        payload = b'key\0' + struct.pack('<Iq', 0x3000, 5)
        body = struct.pack('<III', 0xf000, len(payload) + 4, 1) + payload
        return struct.pack('<6I', 0x1513, 32 + len(body), 10, 20, 0, 0x40000000) + b'?cpx' + struct.pack('<I', 5) + body

    def test_dictionary_and_exact_header(self):
        result = decode_wire(self.message())
        self.assertEqual(result['payload'], {'key': 5})
        self.assertEqual(result['header']['local'], 20)

    def test_truncation_and_bad_collection_length_refused(self):
        message = self.message()
        with self.assertRaises(ValueError):
            decode_wire(message[:-1])
        damaged = bytearray(message)
        struct.pack_into('<I', damaged, 36, 4)
        with self.assertRaises(ValueError):
            decode_wire(damaged)

    def test_unsigned_integer_reply_field(self):
        message = bytearray(self.message())
        struct.pack_into('<IQ', message, 48, 0x4000, 2**63 + 7)
        self.assertEqual(decode_wire(message)['payload'], {'key': 2**63 + 7})
