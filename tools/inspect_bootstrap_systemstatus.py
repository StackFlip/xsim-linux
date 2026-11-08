"""One passive, image-authenticated snapshot in the bootstrap owner's prefix."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import run_bootstrap_lsd_user_container as c

PREFIX = '/mnt/DATA/xsim-linux-cache/bsa7p'
IMAGE = '/RuntimeRoot/System/Library/PrivateFrameworks/SystemStatusServer.framework/Support/systemstatusd'
PIN = 'ab842911f7a5285f29f184bbe769474bddbd12f27537ce5377013df25923085d'


def owned(process, census, prefix=PREFIX):
    by_pid = {row['pid']: row for row in census}
    seen = set()
    while process['pid'] not in seen:
        seen.add(process['pid'])
        if process['comm'] == 'darlingserver':
            return process['argv'][1:2] == [prefix]
        process = by_pid.get(process['ppid'])
        if process is None:
            return False
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prefix', default=PREFIX)
    args = parser.parse_args()
    rows = c.census()
    result = []
    for process in rows:
        if process['state'] == 'Z' or not owned(process, rows, args.prefix):
            continue
        root = Path('/proc', str(process['pid']))
        try:
            maps = (root / 'maps').read_text()
            if not any('r-x' in line and line.endswith(IMAGE) for line in maps.splitlines()):
                continue
            proof = c.authenticate_original(process, maps, IMAGE, PIN)
            tasks = {}
            for task in (root / 'task').iterdir():
                tasks[task.name] = {name: (task / name).read_text()
                                    for name in ('stat', 'syscall', 'wchan')}
            result.append(dict(process=process, maps=maps, authentication=proof, tasks=tasks))
        except (OSError, ValueError) as error:
            result.append(dict(process=process, error=repr(error)))
    print(json.dumps(dict(unix_time=time.time(), prefix=args.prefix, rows=result), indent=2))


if __name__ == '__main__':
    main()
