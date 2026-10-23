"""Select a post-exec cfprefsd only after every hooked image is executable.

One invocation is one poll. Callers retry all misses, including resolution
errors, on their 0.5 second schedule. No process is stopped or modified here.
"""
import json
from pathlib import Path

from tools.observer_mapped_image import checked_image_site


def identity(pid):
    root = Path('/proc') / str(pid)
    raw = (root / 'stat').read_text()
    fields = raw[raw.rindex(')') + 2:].split()
    status = (root / 'status').read_text().splitlines()
    return dict(pid=int(pid), starttime=fields[19], state=fields[0],
                command=(root / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace'),
                darwin_pid=int(next(line.split()[-1] for line in status if line.startswith('NSpid:'))),
                tracer_pid=int(next(line.split()[1] for line in status if line.startswith('TracerPid:'))))


def resolve(pid, maps, config):
    rows = [line.split(maxsplit=5) for line in maps.splitlines()]
    slides = {}
    for name, spec in config['images'].items():
        row = next((r for r in rows if len(r) == 6 and 'x' in r[1] and r[5].endswith(spec['suffix'])), None)
        if row is None:
            raise ValueError('missing executable image: ' + spec['suffix'])
        slides[name] = int(row[0].split('-')[0], 16) - int(row[2], 16) + spec['fat_offset'] - spec['text_vm']
    sites, authentication = {}, {}
    with open('/proc/%d/mem' % pid, 'rb', buffering=0) as stream:
        def read(address, size):
            stream.seek(address)
            return stream.read(size)
        for name, (image, vm) in config['sites'].items():
            spec = config['images'][image]
            sites[name] = checked_image_site(pid, maps, spec['suffix'], slides[image] + vm,
                                              spec['sha256'], read, spec.get('aliases', []))
        for suffix, digest in config.get('authenticate_images', {}).items():
            row = next((r for r in rows if len(r) == 6 and 'x' in r[1] and r[5].endswith(suffix)), None)
            if row is None:
                raise ValueError('missing authenticated image: ' + suffix)
            authentication[suffix] = checked_image_site(pid, maps, suffix, int(row[0].split('-')[0], 16), digest, read)
    return dict(slides=slides, sites=sites, image_authentication=authentication)


def poll_once(config, excluded=(), pids=None):
    misses = []
    excluded = {tuple(item) for item in excluded}
    for pid in sorted(pids if pids is not None else (int(p.name) for p in Path('/proc').iterdir() if p.name.isdigit())):
        maps = None
        try:
            row = identity(pid)
            if ('usr/sbin/cfprefsd' not in row['command'] or 'xpcproxy_sim' in row['command']
                    or row['command'].startswith(('python3 ', 'python ')) or row['state'] == 'Z'
                    or row['tracer_pid'] or (pid, row['starttime']) in excluded):
                continue
            maps = Path('/proc/%d/maps' % pid).read_text()
            if not any(len(r := line.split(maxsplit=5)) == 6 and 'x' in r[1]
                       and r[5].endswith('/usr/sbin/cfprefsd') for line in maps.splitlines()):
                raise ValueError('cfprefsd executable not mapped')
            resolved = resolve(pid, maps, config)
            after = identity(pid)
            if (after['starttime'], after['command']) != (row['starttime'], row['command']):
                raise ValueError('identity changed during resolution')
            return dict(target=row, maps=maps, resolution=resolved, misses=misses)
        except (OSError, ValueError, StopIteration) as error:
            if maps is not None:
                misses.append(dict(pid=pid, maps=maps, error=repr(error)))
    return dict(target=None, misses=misses)


if __name__ == '__main__':
    import sys
    print(json.dumps(poll_once(json.loads(sys.argv[1]), json.loads(sys.argv[2]))), flush=True)
