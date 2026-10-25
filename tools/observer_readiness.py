#!/usr/bin/env python3
"""One-shot passive handoff after the signal-note adapter removes its marker."""
import argparse
import json
from pathlib import Path
import sys
import time

from launch_qualified_observer import digest, finite, integer
from observe_parent_unload import identity


def untraced(state):
    tasks = list(Path('/proc', str(state['pid']), 'task').iterdir())
    if not tasks:
        raise ValueError('missing live tasks')
    for task in tasks:
        status = (task/'status').read_text()
        if next(line.split()[1] for line in status.splitlines() if line.startswith('TracerPid:')) != '0':
            raise ValueError('residual tracer')


def passive_release(capture, observer, output):
    capture, output = Path(capture), Path(output)
    observation = json.loads((capture/'observation.json').read_text())
    driver = json.loads((capture/'driver.json').read_text())
    integer(driver['exit_code'], 0)
    if finite(driver['elapsed_seconds']) <= 0 or driver['source_sha256'] != digest(observer):
        raise ValueError('driver source/duration mismatch')
    if (observation['outcome'] != 'bounded-detach' or observation['remaining_traced_tids'] != [] or
            any(observation.get(k) for k in ('error', 'coverage_invalid', 'stop_all_error', 'detach_errors'))):
        raise ValueError('observer did not detach successfully')
    if (capture/'unload-armed').exists():
        raise ValueError('detached adapter still has an armed marker')
    ready = [e for e in observation['events'] if e['kind'] == 'unload-ready']
    child_config = observation['child_authentication']['config']
    if len(ready) != 1 or ready[0]['child_authentication'] != observation['child_authentication']:
        raise ValueError('missing or mismatched historical unload-ready event')
    configs = (observation['config'], child_config)
    states = []
    for config in configs:
        if integer(config['pid']) <= 0 or type(config['start_ticks']) not in (str, int):
            raise ValueError('invalid process identity')
        state = identity(config['pid'], config['start_ticks'])
        if state['state'] in ('Z', 'X'):
            raise ValueError('process is no longer live')
        untraced(state)
        states.append(state)
    if states[1]['ppid'] != states[0]['pid']:
        raise ValueError('parent/child identity mismatch')
    for config, state in zip(configs, states):
        fresh = identity(config['pid'], config['start_ticks'])
        if fresh['state'] in ('Z', 'X') or fresh['ppid'] != state['ppid']:
            raise ValueError('identity changed during handoff')
        untraced(fresh)
    result = dict(mode='passive-controller-release', hardware_coverage=False,
                  meaning='Historical unload-ready event after bounded detach; no current hardware coverage.',
                  parent=states[0], child=states[1], driver=driver,
                  original_unload_ready=ready[0], monotonic_ns=time.monotonic_ns())
    # An existing receipt is never a second release. Poll this separate path;
    # leave the adapter's deleted unload-armed marker deleted.
    with output.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', required=True)
    parser.add_argument('--observer', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    try:
        passive_release(args.capture, args.observer, args.output)
        return 0
    except (ValueError, KeyError, TypeError, OSError, StopIteration) as error:
        print('readiness refused: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
