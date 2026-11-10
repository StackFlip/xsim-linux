"""Passive short-lifetime /proc recorder and debug display bisect runner."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def target(argv):
    return any(s in argv for s in ('launchd_sim', 'simulator_trampoline', '/tank ', '/tank',
        'containermanagerd', '/lsd', '/systemstatusd', '/SpringBoard.app/SpringBoard',
        '/Preferences.app/Preferences'))


def stat_fields(raw):
    f = raw.rsplit(')', 1)[1].split()
    status = int(f[49])
    return dict(state=f[0], ppid=int(f[1]), start_ticks=f[19],
                raw_wait_status=status,
                decoded_exit=os.waitstatus_to_exitcode(status) if f[0] == 'Z' else None)


def sample(root, proc=Path('/proc')):
    root = Path(root)
    known = set()
    last_argv = {}
    with (root/os.environ.get('XSIM_PROC_CAPTURE_NAME', 'death-proc.jsonl')).open('w', buffering=1) as out:
        (root/'death-ready').touch()
        while not (root/'census-stop').exists():
            for p in proc.iterdir():
                if not p.name.isdigit():
                    continue
                try:
                    argv = (p/'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
                    row = stat_fields((p/'stat').read_text())
                    key = (p.name, row['start_ticks'])
                    if not (key in known or target(argv)):
                        continue
                    known.add(key)
                    row.update(pid=int(p.name), argv=argv, unix=time.time())
                    row['tasks'] = {}
                    for t in (p/'task').iterdir():
                        task = {}
                        for name in ('stat', 'syscall', 'wchan', 'status'):
                            try: task[name] = (t/name).read_text()
                            except OSError as error: task[name] = repr(error)
                        row['tasks'][t.name] = task
                    for name in (('status', 'maps') if last_argv.get(key) != argv else ('status',)):
                        try: row[name] = (p/name).read_text()
                        except OSError as error: row[name] = repr(error)
                    last_argv[key] = argv
                    out.write(json.dumps(row)+'\n')
                except (OSError, ValueError, IndexError):
                    continue
            time.sleep(float(os.environ.get('XSIM_PROC_SAMPLE_INTERVAL', '.02')))


def stop_after_tap(root):
    root = Path(root)
    while not (root/'census-stop').exists():
        if (root/'tap.json').exists():
            (root/'finish').touch()
            return
        time.sleep(.2)


def run(root):
    root = Path(root)
    (root/'server-log-level').write_text('debug\n')
    cmd = ['docker', 'exec', '--user', 'root', 'xsim-display',
           'python3', '-m', 'tools.display_launchd_death', 'sample', str(root)]
    child = subprocess.Popen(cmd, stdout=(root/'death-sampler.stdout').open('w'),
                             stderr=(root/'death-sampler.stderr').open('w'))
    (root/'death-command.json').write_text(json.dumps(dict(command=cmd, unix=time.time())))
    try:
        deadline = time.monotonic()+15
        while not (root/'death-ready').exists():
            if child.poll() is not None or time.monotonic()>deadline:
                raise RuntimeError('death sampler failed to start')
            time.sleep(.05)
        from tools.run_display_fixedroot import launch
        launch(root)
    finally:
        (root/'census-stop').touch()
        child.wait(timeout=30)
        (root/'death-result.json').write_text(json.dumps(dict(exit_code=child.returncode, unix=time.time())))


if __name__ == '__main__':
    if sys.argv[1] == 'sample': sample(sys.argv[2])
    elif sys.argv[1] == 'stop-after-tap': stop_after_tap(sys.argv[2])
    else: run(sys.argv[2])
