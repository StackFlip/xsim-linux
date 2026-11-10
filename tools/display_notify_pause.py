"""Passive thread/server capture for one notifyd and SpringBoard lifetime."""
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time


def target(argv):
    return any(name in argv for name in ('/usr/sbin/notifyd', '/SpringBoard.app/SpringBoard'))


def relevant(line, pids):
    # Keep all records attributed to either task, including unrelated callers
    # sending to its Darwin PID. Global timer records have no task attribution.
    numbers = set()
    for pattern in (r'\[P:(\d+)\((\d+)\)\]', r'from PID (\d+)(?: \((\d+)\))?',
                    r'to pid (\d+)', r'\(dtape, \w+\) (\d+)\((\d+)\):'):
        for match in re.finditer(pattern, line):
            numbers.update(int(n) for n in match.groups() if n is not None)
    return bool(numbers & pids) or 'timer' in line.lower()


def pause_rows(path):
    rows = []
    for number, line in enumerate(path.read_text(errors='replace').splitlines(), 1) if path.exists() else []:
        m = re.search(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+).*SpringBoard\[(\d+):([0-9a-fA-F]+)\]', line)
        if m and m[2] == m[3]:
            stamp = datetime.datetime.fromisoformat(m[1]).replace(tzinfo=datetime.timezone.utc).timestamp()
            rows.append(dict(line=number, unix=stamp, text=line))
    return [dict(before=a, after=b, seconds=b['unix']-a['unix']) for a,b in zip(rows, rows[1:]) if 9 <= b['unix']-a['unix'] <= 12]


def stop_reason(root):
    root = Path(root)
    gaps = pause_rows(root/'ui-logs/com.apple.SpringBoard.stderr.log')
    (root/'pause-gaps.json').write_text(json.dumps(gaps, indent=2))
    return 'three complete 9–12 second main-thread log pauses' if len(gaps) >= 3 else None


def sample(root, prefix, proc=Path('/proc')):
    root, prefix = Path(root), Path(prefix)
    pids = set()
    done = threading.Event()
    server = prefix/'private/var/log/dserver.log'
    offset = server.stat().st_size if server.exists() else 0
    def tail():
        nonlocal offset
        if (root/'server-log-level').read_text().strip() != 'debug':
            return
        with (root/'server-filtered.log').open('w', buffering=1) as out:
            while not done.is_set():
                if server.exists():
                    if server.stat().st_size < offset:
                        offset = 0
                    with server.open(errors='replace') as stream:
                        stream.seek(offset)
                        for line in stream:
                            match = re.search(r'from PID (\d+) \((\d+)\)', line)
                            if match and int(match[1]) in pids:
                                pids.add(int(match[2]))
                            if relevant(line, pids):
                                out.write(line)
                        offset = stream.tell()
                done.wait(.05)
    thread = threading.Thread(target=tail)
    thread.start()
    (root/'pause-ready').write_text(json.dumps(dict(unix=time.time(), server_offset=offset)))
    try:
        with (root/'pause-proc.jsonl').open('w', buffering=1) as out:
            while not (root/'census-stop').exists():
                started = time.monotonic()
                for p in proc.iterdir():
                    if not p.name.isdigit():
                        continue
                    try:
                        argv = (p/'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
                        if not target(argv):
                            continue
                        stat = (p/'stat').read_text()
                        birth = stat.rsplit(')', 1)[1].split()[19]
                        status = (p/'status').read_text()
                        pids.add(int(p.name))
                        for line in status.splitlines():
                            if line.startswith('NSpid:'):
                                pids.update(map(int, line.split()[1:]))
                        row = dict(unix=time.time(), monotonic=time.monotonic(), pid=int(p.name), argv=argv, stat=stat, status=status, tasks={})
                        for t in (p/'task').iterdir():
                            task = {}
                            for name in ('stat', 'wchan', 'syscall', 'status'):
                                try:
                                    task[name] = (t/name).read_text()
                                except OSError as error:
                                    task[name] = repr(error)
                            row['tasks'][t.name] = task
                        if (p/'stat').read_text().rsplit(')', 1)[1].split()[19] == birth:
                            out.write(json.dumps(row)+'\n')
                    except (OSError, ValueError, IndexError):
                        continue
                time.sleep(max(0, .25-(time.monotonic()-started)))
    finally:
        done.set()
        thread.join()
        (root/'pause-sampler-result.json').write_text(json.dumps(dict(unix=time.time(), pids=sorted(pids), final_offset=offset)))


def configure_logging(root):
    level = os.environ.get('XSIM_PASSIVE_SERVER_LOG_LEVEL', 'debug')
    if level not in ('debug', 'warning'):
        raise ValueError('unsupported passive server log level')
    (Path(root)/'server-log-level').write_text(level+'\n')


def run(root):
    root = Path(root)
    configure_logging(root)
    args = ['docker', 'exec', '--user', 'root', 'xsim-display', 'python3', '-m', 'tools.display_notify_pause', 'sample', str(root), os.environ['XSIM_RENDER_PREFIX']]
    with (root/'pause-sampler.stdout').open('w') as out, (root/'pause-sampler.stderr').open('w') as err:
        child = subprocess.Popen(args, stdout=out, stderr=err)
        (root/'pause-command.json').write_text(json.dumps(dict(command=args, unix=time.time())))
        try:
            deadline = time.monotonic()+20
            while not (root/'pause-ready').exists():
                if child.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError('passive sampler failed before launch')
                time.sleep(.05)
            from tools.run_display_fixedroot import launch
            launch(root)
        finally:
            if not (root/'census-stop').exists():
                (root/'census-stop').touch()
            child.wait(timeout=30)
            (root/'pause-controller-result.json').write_text(json.dumps(dict(exit_code=child.returncode, unix=time.time())))


if __name__ == '__main__':
    if sys.argv[1] == 'sample':
        sample(*sys.argv[2:])
    else:
        run(sys.argv[2])
