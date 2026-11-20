"""Stock fixed-root controller with a home dwell before the Settings tap.

Round-three comparison (2026-11-20) needs home frames at +30, +60, +120 and
+180 s after home recognition; the stock controller taps Settings as soon as
the home frame shows the label. This module is frozen into a controller
overlay as tools/run_display_fixedroot.py, next to tools/run_display_fixedroot_stock.py
(a symlink to the stock file). It executes the stock module's code unchanged
and replaces only pending_settings_point: until XSIM_HOME_DWELL seconds have
passed since its first call (the first loop after home recognition) it
returns None, which the stock loop already treats as "label not ready yet"
(sleep 2 s, retry). Frames keep arriving every XSIM_FRAME_INTERVAL seconds.
The receipt home-dwell.json records the first call, the frame it saw, and
the release time.
"""
import json
import os
from pathlib import Path
import sys
import time

STOCK = 'run_display_fixedroot_stock.py'


def load(path):
    path = Path(path)
    ns = {'__name__': 'run_display_fixedroot_stock', '__file__': str(path)}
    exec(compile(path.read_text(), str(path), 'exec'), ns)
    return ns


def install(ns, dwell, root, clock=time.time):
    stock = ns['pending_settings_point']
    root = Path(root)
    state = {}

    def save():
        (root / 'home-dwell.json').write_text(json.dumps(dict(dwell=dwell, **state), indent=2))

    def pending(frame):
        now = clock()
        if 'first_unix' not in state:
            state.update(first_unix=now, first_frame=str(frame))
            save()
        if now - state['first_unix'] < dwell:
            return None
        result = stock(frame)
        if result is not None and 'released_unix' not in state:
            state.update(released_unix=now, released_frame=str(frame))
            save()
        return result

    ns['pending_settings_point'] = pending
    return state


def main(argv, here=None):
    here = Path(here or __file__).parent
    ns = load(here / STOCK)
    root = os.environ['XSIM_RENDER_OUTPUT']
    if argv[1] == 'execute':
        return ns['execute']()
    if argv[1] == 'detach':
        return ns['detach'](root)
    install(ns, float(os.environ.get('XSIM_HOME_DWELL', '0')), root)
    return ns['launch'](root)


if __name__ == '__main__':
    main(sys.argv)
