#!/usr/bin/env python3
"""Replay only server compile commands on the host, with outputs in scratch."""
import argparse
import json
from pathlib import Path
import shlex
import re
import subprocess
import time


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--darling', type=Path, required=True)
    p.add_argument('--scratch', type=Path, required=True)
    p.add_argument('--receipts', type=Path, required=True)
    a = p.parse_args()
    a.scratch.mkdir(parents=True, exist_ok=True)
    rows = json.loads((a.build / 'compile_commands.json').read_text())
    mappings = [('/src/darling/src/external/darlingserver', str(a.source)),
                ('/src/darling', str(a.darling)), ('/build', str(a.build))]
    with a.receipts.open('a') as log:
        for row in rows:
            if '/darlingserver/src/' not in row['file'] and '/darlingserver/duct-tape/src/thread.c' not in row['file']:
                continue
            args = shlex.split(row['command'])
            args = [arg.replace('\\"', '"') for arg in args]
            mapping = dict(mappings)
            pattern = re.compile('|'.join(re.escape(key) + r'(?=/|$)' for key in mapping))
            args = [pattern.sub(lambda m: mapping[m.group()], arg) for arg in args]
            # Compiler resource headers must match the host compiler.
            for i, arg in enumerate(args):
                if arg == '-isystem' and '/lib/clang/' in args[i + 1]:
                    args[i + 1] = subprocess.check_output([args[0], '-print-resource-dir'], text=True).strip() + '/include'
            output = a.scratch / (str(len(list(a.scratch.glob('*.o')))) + '-' + Path(row['file']).name + '.o')
            args[args.index('-o') + 1] = str(output)
            begin = time.monotonic()
            result = subprocess.run(args, cwd=a.scratch, text=True, capture_output=True)
            log.write(json.dumps({'command': args, 'exit_code': result.returncode,
                                  'elapsed': time.monotonic() - begin,
                                  'stdout': result.stdout, 'stderr': result.stderr}) + '\n')
            log.flush()
            print(Path(row['file']).name, result.returncode, flush=True)
            if result.returncode:
                print(result.stderr)
                return result.returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
