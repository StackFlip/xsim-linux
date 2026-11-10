"""Passive, identity-checked Preferences startup capture in the display container."""
import json
import os
from pathlib import Path
import stat
import sys
import time

PREDICATES = {
    'endpoint': r'FBSWorkspace connected to endpoint.*com\.apple\.frontboard\.systemappservices.*com\.apple\.frontboard\.workspace-service',
    'app_handshake': r'FBSWorkspaceScenesClient.*(sent handshake|cannot send handshake due to remoteTarget failure)',
    'proxy': r'\[app<com\.apple\.Preferences>:[0-9]+\].*created proxy',
    'handshake': r'received incoming handshake.*com\.apple\.Preferences',
    'create': r'com\.apple\.Preferences-default\].*Sending scene (create|reconnect)\.',
    'completion': r'com\.apple\.Preferences-default\].*Scene action.*completed with success: [01]',
    'ready': r'com\.apple\.Preferences-default\].*scene content state changed: ready',
    'ca_failure': r'Null Context server port!|Failed to get Context port name!|Service .*failed bootstrap look up|Message::send_message\(\) returned',
}


def read(path):
    try:
        return path.read_text()
    except OSError as error:
        return {'error': str(error)}


def birth(path):
    return path.read_text().rsplit(')', 1)[1].split()[19]


def snapshot(pid, start, proc=Path('/proc')):
    p = proc / str(pid)
    if birth(p/'stat') != str(start):
        raise ValueError('process identity changed')
    row = dict(pid=pid, start_ticks=str(start), unix=time.time())
    row['process'] = {n: read(p/n) for n in ('stat', 'status', 'maps', 'net/unix')}
    row['fds'] = {}
    for fd in (p/'fd').iterdir():
        try:
            target = os.readlink(fd)
            item = dict(target=target, info=read(p/'fdinfo'/fd.name))
            # Never consume pipes, sockets, devices, or any output stream.
            # Output destinations are retained without opening the output stream.
            item['regular'] = stat.S_ISREG(fd.stat().st_mode)
            row['fds'][fd.name] = item
        except OSError as error:
            row['fds'][fd.name] = {'error': str(error)}
    row['threads'] = {}
    for t in (p/'task').iterdir():
        row['threads'][t.name] = {n: read(t/n) for n in ('stat', 'status', 'wchan', 'syscall', 'stack')}
    if birth(p/'stat') != str(start):
        raise ValueError('process identity changed during sample')
    return row


def identities(path):
    found = {}
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('event') not in ('start-observed', 'exec-observed'):
                continue
            for image in row.get('images', {}):
                name = image.rsplit('/', 1)[-1]
                if name in ('Preferences', 'SpringBoard'):
                    found[name] = row
    return found


def main(root):
    root = Path(root)
    (root/'preferences-predicates.json').write_text(json.dumps(PREDICATES, indent=2))
    last = {}
    with (root/'preferences-proc.jsonl').open('w') as out:
        while not (root/'finish').exists():
            targets = identities(root/'process-census.jsonl')
            if 'Preferences' in targets:
                for name, target in targets.items():
                    now = time.time()
                    if now-last.get(name, 0) < (1 if name == 'Preferences' else 10):
                        continue
                    last[name] = now
                    try:
                        row = snapshot(target['pid'], target['start_ticks'])
                        row.update(name=name, images=target['images'])
                    except (OSError, ValueError) as error:
                        row = dict(name=name, unix=now, error=str(error))
                    out.write(json.dumps(row)+'\n');out.flush()
            time.sleep(.25)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1]))
