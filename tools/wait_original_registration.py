"""Wait for this replay's complete registration event, before observing it.

The caller supplies the exact event path, round identity, parent PID/starttime
and earliest allowed writer time. No directory discovery or generation fallback.
"""
import json
import math
from pathlib import Path
import time


def wait_for_registered(events_path, stop_path, *, round_id, parent,
                        not_before, timeout=150, poll_interval=.01):
    """Return the complete matching JSON event or a bounded explicit failure.

    A JSON value without its terminating newline is still being written.
    Wrong identities and malformed rows cannot make the observer ready.
    Stop wins even when a matching row is already available.
    """
    events_path, stop_path = Path(events_path), Path(stop_path)
    if (not isinstance(round_id, str) or not round_id or
            type(parent.get('pid')) is not int or parent['pid'] <= 0 or
            not isinstance(parent.get('starttime'), str) or
            not parent['starttime'].isdigit()):
        raise ValueError('explicit round and parent PID/starttime required')
    if (not math.isfinite(not_before) or not math.isfinite(timeout) or timeout < 0
            or not math.isfinite(poll_interval) or poll_interval <= 0):
        raise ValueError('finite time bounds and positive poll interval required')
    deadline = time.monotonic() + timeout
    last = 'event file absent'
    while True:
        if stop_path.exists():
            raise RuntimeError('controller stopped before registration')
        if time.monotonic() >= deadline:
            raise TimeoutError('registration deadline expired: ' + last)
        try:
            data = events_path.read_bytes()
        except FileNotFoundError:
            data = b''
        for line in data[:data.rfind(b'\n') + 1].splitlines():
            try:
                row = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                last = 'malformed complete event'
                continue
            if not isinstance(row, dict) or row.get('event') != 'original-registered':
                continue
            actual = row.get('parent')
            stamp = row.get('unix_time')
            if row.get('round_id') != round_id:
                last = 'wrong round identity'
            elif not isinstance(actual, dict) or any(
                    actual.get(key) != parent[key] for key in ('pid', 'starttime')):
                last = 'wrong parent PID/starttime'
            elif (type(stamp) not in (int, float) or not math.isfinite(stamp)
                  or stamp < not_before or stamp > time.time()):
                last = 'stale or invalid event time'
            else:
                if stop_path.exists():
                    raise RuntimeError('controller stopped before registration')
                if time.monotonic() >= deadline:
                    raise TimeoutError('registration deadline expired before return')
                return row
        if data and not data.endswith(b'\n'):
            last = 'incomplete final event'
        time.sleep(min(poll_interval, max(0, deadline - time.monotonic())))
