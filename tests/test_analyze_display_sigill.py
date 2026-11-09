import struct
import unittest
from tools.analyze_display_sigill import resolve, slice_offset


def image():
    data = bytearray(256)
    struct.pack_into('<8I', data, 0, 0xfeedfacf, 0x01000007, 3, 6, 2, 96, 0, 0)
    struct.pack_into('<II16sQQQQIIII', data, 32, 0x19, 72, b'__TEXT',
                     0x1000, 256, 0, 256, 7, 5, 0, 0)
    struct.pack_into('<6I', data, 104, 2, 24, 160, 2, 192, 12)
    struct.pack_into('<IBBHQ', data, 160, 1, 0x0e, 1, 0, 0x1080)
    struct.pack_into('<IBBHQ', data, 176, 6, 0x0e, 1, 0, 0x1090)
    data[192:204] = b'\0_one\0_two\0\0'
    return bytes(data)


class SymbolicationTests(unittest.TestCase):
    def test_fat_file_offset_is_not_a_slice_address(self):
        fat = struct.pack('>7I',0xcafebabe,1,0x01000007,3,4096,256,12)
        fat = fat.ljust(4096,b'\0') + image()
        self.assertEqual(slice_offset(fat),4096)
        row=resolve(fat,4096+0x88)
        self.assertEqual(row['address'],'0x1088')
        self.assertEqual(row['symbol'],'_one')

    def test_return_pc_at_next_symbol_uses_calling_function(self):
        self.assertEqual(resolve(image(),0x90)['symbol'],'_one')
        self.assertEqual(resolve(image(),0x90,False)['symbol'],'_two')

    def test_invalid_offset_rejected(self):
        with self.assertRaises(ValueError):
            resolve(image(),256)
