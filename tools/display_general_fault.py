"""Attach the qualified persistent stack observer before one General row tap."""
import json
import os
from pathlib import Path
import subprocess
import time
from tools.display_settings_interact import capture
from tools.display_preferences_watch import identities, PREDICATES
import re


class ProcessFault:
    """Capture one named original process fault from the passive census."""
    def __init__(self, root, name):
        self.root, self.name, self.observer = Path(root), name, None

    def check(self):
        output = self.root/'process-fault-snapshot.json'
        if output.exists():
            value=json.loads(output.read_text())
            return self.name+' fault captured' if value.get('outcome')=='captured' else None
        if self.observer is not None:
            if self.observer.poll() is not None:
                raise RuntimeError('process fault observer exited without a snapshot')
            return None
        census=self.root/'process-census.jsonl'
        if not census.exists():return None
        for line in reversed(census.read_text().splitlines()):
            row=json.loads(line)
            if row.get('event')!='exec-observed':continue
            if not any(Path(p).name==self.name for p in row.get('images',{})):continue
            config=dict(starttime=str(row['start_ticks']),await_fault=True,
                        output=str(output),ready=str(self.root/'process-observer-ready'))
            args=['docker','exec','--user','root','--env','XSIM_STACK_CONFIG='+json.dumps(config),
                  'xsim-display','gdb','-q','-nx','-batch','-p',str(row['pid']),
                  '-x','/workspace/tools/live_stack_observer.py']
            self.observer=subprocess.Popen(args,stdout=(self.root/'process-observer.stdout').open('w'),
                                           stderr=(self.root/'process-observer.stderr').open('w'))
            (self.root/'process-observer-launch.json').write_text(json.dumps(dict(command=args,target=row)))
            break
        return None


class GeneralFault:
    def __init__(self, root):
        self.root = Path(root)
        self.observer = None
        self.tapped = False

    def check(self):
        root = self.root
        if (root/'general-fault.json').exists():
            return 'Preferences SIGSEGV captured by qualified observer'
        if self.tapped:
            return None
        log = root/'ui-logs/com.apple.SpringBoard.stderr.log'
        if not log.exists() or not re.search(PREDICATES['ready'], log.read_text(errors='replace')):
            return None
        # Wait for the rendered General row before attaching, then gate input on readiness.
        try:
            capture(root, 'before-general')
            receipt = json.loads((root/'before-general-ocr.json').read_text())
            from PIL import Image
            from tools.display_settings_interact import row_point
            frame = json.loads((root/'frames/manifest.jsonl').read_text().splitlines()[-1])
            row_point(receipt['stdout'], 'General', Image.open(root/'frames'/frame['file']).size)
        except (ValueError, KeyError, FileNotFoundError):
            return None
        if self.observer is None:
            target = identities(root/'process-census.jsonl')['Preferences']
            config = dict(starttime=str(target['start_ticks']), await_fault=True,
                          ready=str(root/'general-observer-ready'), output=str(root/'general-fault.json'))
            args = ['docker', 'exec', '--user', 'root', '--env', 'XSIM_STACK_CONFIG='+json.dumps(config),
                    'xsim-display', 'gdb', '-q', '-nx', '-batch', '-p', str(target['pid']),
                    '-x', '/workspace/tools/live_stack_observer.py']
            self.observer = subprocess.Popen(args, stdout=(root/'general-observer.stdout').open('w'),
                                             stderr=(root/'general-observer.stderr').open('w'))
            (root/'general-observer-launch.json').write_text(json.dumps(dict(command=args, unix=time.time(), target=target)))
        end = time.monotonic()+30
        while not (root/'general-observer-ready').exists():
            if self.observer.poll() is not None or time.monotonic()>end:
                raise RuntimeError('General observer failed readiness; no tap')
            time.sleep(.1)
        capture(root, 'general-tap', 'General')
        self.tapped = True
        return None
