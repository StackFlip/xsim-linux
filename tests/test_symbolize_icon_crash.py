import unittest
from tools import symbolize_icon_crash as s


class SymbolizeTests(unittest.TestCase):
    def test_vm_address(self):
        segments = [(0, 0x1000, 0x100000000), (0x1000, 0x3000, 0x100001000), (0x4000, 0, 0x100004000)]
        self.assertEqual(s.vm_address(0x4000 + 0x1234, 0x4000, segments), 0x100001234)
        self.assertEqual(s.vm_address(0x4000 + 0x10, 0x4000, segments), 0x100000010)
        self.assertIsNone(s.vm_address(0x4000 + 0x5000, 0x4000, segments))
        self.assertIsNone(s.vm_address(0x10, 0x4000, segments))

    def test_nearest(self):
        symbols = [(0x100, '_a'), (0x200, '_b')]
        self.assertEqual(s.nearest(symbols, 0x1ff), ('_a', 0xff))
        self.assertEqual(s.nearest(symbols, 0x200), ('_b', 0))
        self.assertEqual(s.nearest(symbols, 0x50), (None, None))

    def test_runtime_relative_and_unmapped(self):
        self.assertEqual(s.runtime_relative('/ios-mount-root/root/x/RuntimeRoot/usr/lib/libobjc.A.dylib'),
                         'usr/lib/libobjc.A.dylib')
        self.assertIsNone(s.runtime_relative('/usr/lib/x86_64-linux-gnu/libc.so.6'))
        capture = {'events': [{'kind': 'SIGSEGV', 'frames': [
            {'pc': 0x10, 'mapping': {'path': '/opt/darling/libsystem_kernel.dylib', 'file_offset': 0x20}},
            {'pc': 0x30}, {'error': 'unreadable'}]}]}
        rows = s.symbolize(capture, '/nonexistent')
        self.assertEqual(rows[0]['frames'][0]['module'], '/opt/darling/libsystem_kernel.dylib')
        self.assertNotIn('vm', rows[0]['frames'][0])
        self.assertEqual(rows[0]['frames'][1], {'pc': '0x30'})
        self.assertEqual(rows[0]['frames'][2], {'error': 'unreadable'})


if __name__ == '__main__':
    unittest.main()
