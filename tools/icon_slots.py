"""Offline aid for counting home-screen icons that show artwork (2026-11-20).

Crops the eight app slots and two dock slots of a 1170x2532 home frame (slot
geometry measured on v1b-claude/r5 frame 000026-9: 192 px squares at x 84,
354, 624, 894; rows y 789 and 1083; dock y 2256 at x 354 and 624) and
compares each with a grey placeholder crop. Mean absolute difference near 0
means the slot still shows the placeholder. The count in the report is by eye;
this only cross-checks it.
"""
import json
import sys

from PIL import Image, ImageChops, ImageStat

SIZE = 192
APPS = ('Calendar', 'Photos', 'Reminders', 'News', 'Maps', 'Health', 'Wallet', 'Settings')
SLOTS = {name: (84 + 270 * (i % 4), 789 if i < 4 else 1083) for i, name in enumerate(APPS)}
SLOTS.update({'dock-left': (354, 2256), 'dock-right': (624, 2256)})
# A slot known to show the placeholder in the reference frame.
REFERENCE = ('/mnt/DATA/xsim-linux-cache/v1b-claude/r5/frames/000026-9-periodic.png', 'Calendar')
THRESHOLD = 6.0


def crop(image, name):
    x, y = SLOTS[name]
    return image.crop((x, y, x + SIZE, y + SIZE))


def compare(path, reference=None):
    reference = reference or crop(Image.open(REFERENCE[0]).convert('RGB'), REFERENCE[1])
    image = Image.open(path).convert('RGB')
    if image.size != (1170, 2532):
        raise ValueError(f'{path}: unexpected size {image.size}')
    rows = {}
    for name in SLOTS:
        diff = ImageStat.Stat(ImageChops.difference(crop(image, name), reference)).mean
        rows[name] = round(sum(diff) / 3, 2)
    return dict(path=str(path), mad=rows, differs=[n for n, v in rows.items() if v > THRESHOLD])


if __name__ == '__main__':
    print(json.dumps([compare(p) for p in sys.argv[1:]], indent=2))
