"""Record native/Qt frames and send a single OCR-located row tap via Qt."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tools.display_data_snapshots import command
from tools.run_display_home_input import private_display


def row_point(tsv, label, size, window=(480, 800)):
    rows = list(csv.DictReader(io.StringIO(tsv), delimiter='\t'))
    hits = [r for r in rows if r['text'].strip().casefold() == label.casefold()]
    if len(hits) != 1:
        raise ValueError('row label absent or ambiguous: ' + label)
    r = hits[0]
    x = int(r['left']) + int(r['width']) / 2
    y = int(r['top']) + int(r['height']) / 2
    scale = min(window[0] / size[0], window[1] / size[1])
    offset = [(window[i] - size[i] * scale) / 2 for i in (0, 1)]
    return dict(label_box=r, source_size=list(size), source_point=[x, y],
                window_size=list(window), scale=scale, offset=offset,
                point=[round(offset[0] + x * scale), round(offset[1] + y * scale)])


def capture(root, name, label=None):
    from PIL import Image
    root = Path(root)
    launch = json.loads((root/'launch.json').read_text())
    env = dict(os.environ, DISPLAY=private_display(launch['environment']['XSIM_DISPLAY_DESKTOP']))
    ids = command(root, name+'-window', ['xdotool', 'search', '--name', '^iOS runtime display'], env=env).stdout.split()
    if len(ids) != 1:
        raise ValueError('ambiguous Qt window')
    wid = ids[0]
    command(root, name+'-geometry', ['xdotool', 'getwindowgeometry', '--shell', wid], env=env)
    window = root/(name+'.window.png')
    command(root, name+'-capture', ['import', '-window', wid, window], env=env)
    frame = json.loads((root/'frames/manifest.jsonl').read_text().splitlines()[-1])
    source = root/'frames'/frame['file']
    ocr = command(root, name+'-ocr', ['tesseract', source, 'stdout', 'tsv'])
    command(root, name+'-window-ocr', ['tesseract', window, 'stdout'])
    record = dict(unix=time.time(), frame=frame, window=str(window),
                  window_sha256=hashlib.sha256(window.read_bytes()).hexdigest())
    if label:
        if Image.open(window).size != (480, 800):
            raise ValueError('Qt window must be 480 by 800')
        record['geometry'] = row_point(ocr.stdout, label, Image.open(source).size)
        command(root, name+'-move', ['xdotool', 'mousemove', '--window', wid, *record['geometry']['point']], env=env)
        record['down_unix'] = time.time()
        try:
            command(root, name+'-down', ['xdotool', 'mousedown', '1'], env=env)
            time.sleep(.1)
        finally:
            command(root, name+'-up', ['xdotool', 'mouseup', '1'], env=env)
        record['up_unix'] = time.time()
    (root/(name+'.json')).write_text(json.dumps(record, indent=2))


if __name__ == '__main__':
    capture(*sys.argv[1:])
