"""Continue the same original run after visually qualifying a cosmetic frame change."""
import json
import os
from pathlib import Path
import signal
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.run_display_home_input import InputController, private_display


def lifetime(pid):
    root=Path('/proc',str(pid))
    stat=(root/'stat').read_text().rsplit(')',1)[1].split()
    return dict(pid=pid,start=stat[19],parent=int(stat[1]),argv=(root/'cmdline').read_bytes().hex())


def checked_signal(expected, signo):
    if lifetime(expected['pid']) != expected:
        raise RuntimeError('frontend lifetime changed')
    os.kill(expected['pid'],signo)


class ExistingObserver:
    def __init__(self, expected):self.expected=expected
    def poll(self):
        try:return None if lifetime(self.expected['pid'])==self.expected else 1
        except FileNotFoundError:return 1


def main(root):
    root=Path(root)
    live=json.loads((root/'launch.json').read_text())
    child=lifetime(live['pid']);front=lifetime(child['parent'])
    if b'tools/run_display_home_input.py' not in bytes.fromhex(front['argv']).split(b'\0'):
        raise RuntimeError('not the owned input frontend')
    observer=lifetime(json.loads((root/'hid-launch.json').read_text())['pid'])
    display=private_display(json.loads((root/'private-display.json').read_text())['display'])
    state=json.loads((root/'input-progress.json').read_text())
    if len(state['taps'])!=1 or state['taps'][0]['label']!='Settings' or (root/'finish').exists():
        raise RuntimeError('fallback requires one Settings tap and a continuing run')
    receipt=dict(frontend=front,lifecycle=child,observer=observer,started_unix=time.time(),reason='visual review: only clock and Search fade changed; no app content or launch')
    path=root/'calendar-continuation.json'
    checked_signal(front,signal.SIGSTOP)
    try:
        controller=InputController(root,display)
        controller.taps=state['taps'];controller.first_callback=state['first_callback']
        controller.watcher=ExistingObserver(observer)
        controller.tap('Calendar');controller.last=time.time();controller.save()
        receipt['tap']=controller.taps[-1];path.write_text(json.dumps(receipt,indent=2))
        while time.time()-controller.last<600:
            if lifetime(child['pid'])!=child:break
            if (root/'finish').exists():break
            time.sleep(1)
        receipt.update(finished_unix=time.time(),wait_seconds=time.time()-controller.last)
        path.write_text(json.dumps(receipt,indent=2))
        if not (root/'finish').exists():
            (root/'finish').touch()
    finally:
        checked_signal(front,signal.SIGCONT)

if __name__=='__main__':main(sys.argv[1])
