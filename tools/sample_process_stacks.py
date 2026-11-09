"""Read-only all-thread GDB snapshots, detaching between samples.

Run in the target's PID namespace. No breakpoints or inferior calls are used.
Identity is checked before each attach; raw stacks, maps and CPU ticks are kept.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def identity(pid):
    text = Path(f'/proc/{pid}/stat').read_text()
    return text[text.rindex(')') + 2:].split()[19]


def cpu(pid):
    rows = {}
    for path in Path(f'/proc/{pid}/task').glob('*/stat'):
        try:
            s = path.read_text(); f = s[s.rindex(')')+2:].split()
            rows[path.parent.name] = dict(user=int(f[11]), system=int(f[12]), start=f[19])
        except FileNotFoundError:
            pass
    return rows


def sample(pid, start, output, count=10, interval=2):
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    script = output/'snapshot.gdb'
    script.write_text('set pagination off\nset confirm off\nset auto-load off\n'
                      'handle SIG34 nostop noprint pass\nhandle SIG35 nostop noprint pass\n'
                      'info threads\nthread apply all bt 32\nthread apply all info registers rip rsp rbp\n'
                      'thread apply all x/32gx $rsp\ndetach\nquit\n')
    images = {}
    sources = {}
    for index in range(count):
        if identity(pid) != str(start):
            raise RuntimeError('process identity changed')
        before = cpu(pid); maps = Path(f'/proc/{pid}/maps').read_text()
        for line in maps.splitlines():
            fields = line.split(maxsplit=5)
            if len(fields) == 6 and fields[5].startswith('/') and 'x' in fields[1]:
                name = fields[5]
                sources.setdefault(name, (fields[0], name))
        args = ['gdb', '-q', '-nx', '-batch', '-p', str(pid), '-x', str(script)]
        begun = time.time(); tick = time.monotonic()
        result = subprocess.run(args, capture_output=True, text=True, timeout=60)
        row = dict(command=args, exit_code=result.returncode, stdout=result.stdout,
                   stderr=result.stderr, unix=begun, elapsed=time.monotonic()-tick,
                   before=before, after=cpu(pid), maps=maps)
        (output/f'sample-{index:02}.json').write_text(json.dumps(row, indent=2)+'\n')
        if result.returncode or 'detached' not in result.stdout.lower():
            raise RuntimeError('GDB did not report successful detach')
        if index+1 < count: time.sleep(interval)
    # Immutable image verification follows the time-critical snapshots.
    # Darling's target mount namespace can differ from the observer's root.
    for name, (region, _) in sources.items():
        errors=[]
        for path in (Path(name), Path(f'/proc/{pid}/root') / name.lstrip('/'),
                     Path(f'/proc/{pid}/map_files/{region}')):
            try:
                images[name]=hashlib.sha256(path.read_bytes()).hexdigest()
                break
            except OSError as error: errors.append(str(error))
        else: images[name]=dict(errors=errors)
    (output/'images.json').write_text(json.dumps(images, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('pid', type=int); p.add_argument('start'); p.add_argument('output')
    p.add_argument('--count', type=int, default=10); p.add_argument('--interval', type=float, default=2)
    a = p.parse_args(); sample(a.pid, a.start, a.output, a.count, a.interval)
