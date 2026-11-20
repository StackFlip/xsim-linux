import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tools import icon_slots


class IconSlotTests(unittest.TestCase):
    def test_only_painted_slot_differs(self):
        placeholder = Image.new('RGB', (icon_slots.SIZE, icon_slots.SIZE), (90, 90, 90))
        image = Image.new('RGB', (1170, 2532))
        for x, y in icon_slots.SLOTS.values():
            image.paste(placeholder, (x, y))
        x, y = icon_slots.SLOTS['Reminders']
        image.paste(Image.new('RGB', (icon_slots.SIZE, icon_slots.SIZE), (250, 250, 250)), (x, y))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, 'f.png')
            image.save(path)
            row = icon_slots.compare(path, placeholder)
        self.assertEqual(row['differs'], ['Reminders'])
        self.assertEqual(len(row['mad']), 10)

    def test_size_checked(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, 'f.png')
            Image.new('RGB', (10, 10)).save(path)
            with self.assertRaises(ValueError):
                icon_slots.compare(path, Image.new('RGB', (icon_slots.SIZE, icon_slots.SIZE)))


if __name__ == '__main__':
    unittest.main()
