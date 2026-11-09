"""Read-only commit/dirty/update capture and a three-minute frame stop gate.

Sites are from the pinned QuartzCore Ghidra bodies in display-render-present
20261103-r7/static. Four hardware slots: reception, decoded dirty flag,
render attempt (rotating to its return), and renderer entry. No inferior calls.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_display_threadpolicy as prior
from tools import measure_display_render_present as display

render = prior.render
base_configuration = display.configuration


def configuration(process, role):
    cfg = prior.configuration(process, role)
    if role != 'backboardd':
        return cfg
    stages = cfg['stages']
    stages['commit_receive']['capture'].pop('context_bytes', None)
    stages['did_commit'] = dict(vm=0xc7334, once=False, capture=dict(
        context='rdi', context_id='word(rdi+0x10) & 0xffffffff',
        owner_pid='word(rdi+0xe4) & 0xffffffff', changed='rsi & 255',
        immediate='rcx & 255', suppress='word(rdi+0x240) & 0x40',
        hosting_parent='word(rdi+0x1c0)', commit_seed='word(rdi+0x28) & 0xffffffff',
        change_seed='word(rdi+0x2c) & 0xffffffff'))
    tick = base_configuration(process, role)['stages']['update_tick']
    tick = dict(tick, once=True, remember=True, static_add=['update_return'])
    stages['update_tick'] = tick
    # Shared epilogue before register restoration; the caller can be outside CA.
    stages['update_return'] = dict(vm=0x28434a, capture=dict(attempt="saved['update_tick']",
        display_flags="word(saved['update_tick']['display']+0x350) & 0xffffffff",
        surface_ring="opaque(saved['update_tick']['display']+0x6488,80)"),
        accept="thread_birth()['ptid'] == saved['update_tick']['thread']",
        static_add=['update_tick'])
    stages['renderer_entry'] = dict(vm=0x3f120, once=False,
        capture=dict(renderer='rdi', update='rsi', update_bytes='opaque(rsi,0x120)'))
    cfg['initial'] = ['commit_receive', 'did_commit', 'update_tick', 'renderer_entry']
    target = os.environ.get('XSIM_DISPLAY_CLOCK_OWNER')
    if target is not None:
        # The owner is taken from this lifetime's authenticated SpringBoard
        # receipt and log PID. Keep only reception armed during migration.
        stages['await_springboard'] = dict(stages['commit_receive'], once=True,
            accept='rax != 0 and (word(rax+0xe4) & 0xffffffff) == %d' % int(target),
            static_add=list(cfg['initial']))
        cfg['initial'] = ['await_springboard']
    return cfg


class ClockStop:
    """Require recognized home content and three complete UTC boundaries
    without a new transport sequence. OCR failure never establishes home.
    """
    def __init__(self, root):
        self.root = Path(root)
        self.position = 0
        self.home = False
        self.sequence = None
        self.quiet_since = None
        self.last_hash = None

    def consume(self, row, text, now):
        if 'calendar' in text.lower() and ('search' in text.lower() or 'settings' in text.lower()):
            self.home = True
        if self.home and self.sequence != row['sequence']:
            self.sequence = row['sequence']
            self.quiet_since = now
        return self.reason(now)

    def reason(self, now):
        if self.home and self.quiet_since is not None and int(now // 60) - int(self.quiet_since // 60) >= 3:
            return 'three-minute-boundaries-without-presentation-after-home'
        return None

    def check(self, now):
        path = self.root / 'frames/manifest.jsonl'
        if path.exists():
            with path.open() as stream:
                stream.seek(self.position)
                for line in stream:
                    row = json.loads(line)
                    text = ''
                    if not self.home and self.last_hash != row['payload_sha256']:
                        command = ['tesseract', str(self.root / 'frames' / row['file']), 'stdout']
                        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
                        text = result.stdout if result.returncode == 0 else ''
                        with (self.root / 'home-recognition.jsonl').open('a') as out:
                            out.write(json.dumps(dict(command=command, exit_code=result.returncode,
                                stdout=result.stdout, stderr=result.stderr, frame=row, unix=now)) + '\n')
                    self.last_hash = row['payload_sha256']
                    self.consume(row, text, now)
                self.position = stream.tell()
        # The viewer receipt advances for every presentation, including frames
        # between periodic PNGs. Never infer a quiet interval from PNG cadence.
        receipt = self.root / 'viewer-report.json'
        if self.home and receipt.exists():
            try:
                latest = json.loads(receipt.read_text())
                sequence = int(latest['sequence'])
                if sequence != self.sequence:
                    self.sequence, self.quiet_since = sequence, now
            except (ValueError, KeyError):
                return None
        reason = self.reason(now)
        display.save(self.root / 'clockstop-progress.json', dict(home=self.home,
            sequence=self.sequence, quiet_since=self.quiet_since, unix=now, reason=reason))
        return reason


if __name__ == '__main__':
    display.configuration = configuration
    display.observer.render = render
    display.observe(backboard_only='--backboard-only' in sys.argv)
