"""The offline provider builder changes only the authenticated adapter slot."""
import unittest

from tools.build_codesign_read_ahead import replace_verified_payload


class CodesignProviderTests(unittest.TestCase):
    def setUp(self):
        self.prefix = b'Darling dyld, unchanged'
        self.old = b'legacy verifier'
        self.tail = b'trampoline!!!' + b'unchanged remaining bytes'
        self.image = self.prefix + self.old + bytes(65536 - len(self.old)) + self.tail

    def test_replaces_payload_and_preserves_trampoline_and_all_other_bytes(self):
        for payload in [b'new', b'a' * 65536]:
            actual = replace_verified_payload(self.image, len(self.prefix), self.old, payload)
            self.assertEqual(len(actual), len(self.image))
            self.assertEqual(actual[:len(self.prefix)], self.prefix)
            self.assertEqual(actual[len(self.prefix):len(self.prefix) + len(payload)], payload)
            self.assertEqual(actual[len(self.prefix) + len(payload):len(self.prefix) + 65536],
                             bytes(65536 - len(payload)))
            self.assertEqual(actual[len(self.prefix) + 65536:], self.tail)

    def test_refuses_mismatched_legacy_unknown_padding_or_invalid_reservation(self):
        with self.assertRaisesRegex(ValueError, 'legacy'):
            replace_verified_payload(self.image, len(self.prefix), b'wrong', b'new')
        damaged = bytearray(self.image)
        damaged[len(self.prefix) + 100] = 1
        with self.assertRaisesRegex(ValueError, 'nonzero'):
            replace_verified_payload(damaged, len(self.prefix), self.old, b'new')
        for offset, image, new in [(-1, self.image, b'new'),
                                   (len(self.prefix), self.image[:100], b'new'),
                                   (len(self.prefix), self.image, bytes(65537))]:
            with self.assertRaisesRegex(ValueError, 'outside'):
                replace_verified_payload(image, offset, self.old, new)


if __name__ == '__main__':
    unittest.main()
