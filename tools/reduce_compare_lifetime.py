"""Offline reduction of one round-three comparison lifetime (2026-11-20).

Reads a finished tree; never touches a live process. Selects the frame at home
recognition, the periodic home frames nearest +30/+60/+120/+180 s after it
(all before the Settings tap), and the first Settings list frame; copies them
into the evidence directory; and counts the icon-path symptoms the brief names.
Icon counts by eye are entered separately (icon-counts.json).
"""
import calendar
import collections
import json
from pathlib import Path
import re
import shutil
import time

from tools.build_server_hash_perf import sha

OFFSETS = (0, 30, 60, 120, 180)


def stamp(text):
    """'2026-11-20 15:25:43.552434[+0000]' (UTC) to unix seconds."""
    match = re.match(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(\.\d+)?', text)
    if not match:
        return None
    return calendar.timegm(time.strptime(match.group(1), '%Y-%m-%d %H:%M:%S')) + float(match.group(2) or 0)


def launchd_text(root):
    final = root / 'launchd-final-read.json'
    if final.exists():
        row = json.loads(final.read_text())
        if row.get('exit_code') == 0 and row.get('stdout'):
            return row['stdout']
    path = root / 'launchd-live.log'
    return path.read_text(errors='replace') if path.exists() else ''


def springboard_text(root):
    return '\n'.join(p.read_text(errors='replace') for p in sorted((root / 'ui-logs').glob('com.apple.SpringBoard.*.log')))


def select_frames(rows, recognized_unix, home_file, tap_unix):
    periodic = [r for r in rows if r.get('reason') == 'periodic' and (tap_unix is None or r['received_unix'] < tap_unix)]
    chosen = {}
    for offset in OFFSETS:
        if offset == 0:
            row = next((r for r in rows if r['file'] == home_file), None)
        else:
            target = recognized_unix + offset
            row = min(periodic, key=lambda r: abs(r['received_unix'] - target), default=None)
        if row is not None:
            chosen[offset] = dict(file=row['file'], received_unix=row['received_unix'],
                                  after_recognition=row['received_unix'] - recognized_unix,
                                  payload_sha256=row.get('payload_sha256'))
    return chosen


def settings_frame(root, tap_unix):
    path = root / 'settings-ocr.jsonl'
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if {'settings', 'general', 'accessibility'} <= set(row['text'].casefold().split()):
            return dict(file=row['frame']['file'], received_unix=row['frame']['received_unix'],
                        recognized_unix=row['unix'], tap_to_frame=row['frame']['received_unix'] - tap_unix,
                        tap_to_recognized=row['unix'] - tap_unix)
    return None


def symptoms(root, launch_unix):
    launchd, springboard = launchd_text(root), springboard_text(root)
    deaths = [l for l in launchd.splitlines() if 'iconservicesagent' in l and 'exited due to' in l]
    signals = collections.Counter(re.search(r'exited due to (\w+)', l).group(1) for l in deaths)
    # Deaths at or after the controller's stop request are shutdown, not faults.
    stop = root / 'stop-reason.json'
    stop_unix = json.loads(stop.read_text())['unix'] if stop.exists() else None
    detail = []
    for l in deaths:
        unix = stamp(l)
        detail.append(dict(signal=re.search(r'exited due to (\w+)', l).group(1),
                           after_launch=None if unix is None or launch_unix is None else unix - launch_unix,
                           at_shutdown=bool(unix is not None and stop_unix is not None and unix >= stop_unix)))
    before = collections.Counter(d['signal'] for d in detail if not d['at_shutdown'])
    lookups = [l for l in launchd.splitlines() if 'failed lookup: name = com.apple.metal.simulator' in l]
    by_name = collections.Counter(re.search(r'name = ([^,]+)', l).group(1) for l in lookups)
    precache = [l for l in springboard.splitlines() if 'Finished high-priority pre-caching' in l]
    first = None
    if precache:
        unix = stamp(precache[0])
        first = dict(line=precache[0], unix=unix, after_launch=None if unix is None or launch_unix is None else unix - launch_unix)
    return dict(
        icon_agent_deaths=len(deaths), icon_agent_deaths_by_signal=dict(signals),
        icon_agent_deaths_before_stop_by_signal=dict(before), icon_agent_death_detail=detail, icon_agent_death_lines=deaths,
        failed_to_generate_image=springboard.count('Failed to generate image'),
        invalid_image_colorspace=springboard.count('invalid image colorspace'),
        metal_simulator_failed_lookups=len(lookups), metal_simulator_failed_lookups_by_name=dict(by_name),
        icon_agent_metal_lookups=sum(v for k, v in by_name.items() if k.endswith('iconservicesagent')),
        high_priority_precache=first, high_priority_precache_lines=precache)


def ready_lines(root):
    rows = {}
    for name in ('runningboardd', 'backboardd', 'SpringBoard'):
        lines = []
        for stream in ('stdout', 'stderr'):
            path = root / ('ui-logs/com.apple.' + name + '.' + stream + '.log')
            if path.exists():
                lines += [l for l in path.read_text(errors='replace').splitlines() if 'ready_mask=7' in l]
        rows[name] = lines
    return rows


def reduce(root, name, evidence):
    root, evidence = Path(root), Path(evidence)
    launch = json.loads((root / 'launch.json').read_text())['unix'] if (root / 'launch.json').exists() else None
    # A controller killed during its shutdown leaves no fixedroot-result.json;
    # then the stop decision (stop-reason.json) is the only end-of-run record.
    path = root / 'fixedroot-result.json'
    stop = json.loads((root / 'stop-reason.json').read_text()) if (root / 'stop-reason.json').exists() else {}
    result = json.loads(path.read_text()) if path.exists() else dict(
        missing='fixedroot-result.json', reason=stop.get('reason'), stop_unix=stop.get('unix'))
    tap = json.loads((root / 'tap.json').read_text())['unix'] if (root / 'tap.json').exists() else None
    home = [json.loads(l) for l in (root / 'home-recognition.jsonl').read_text().splitlines()]
    recognized = home[-1]
    dwell = json.loads((root / 'home-dwell.json').read_text()) if (root / 'home-dwell.json').exists() else None
    rows = [json.loads(l) for l in (root / 'frames/manifest.jsonl').read_text().splitlines()]
    frames = select_frames(rows, recognized['unix'], recognized['frame']['file'], tap)
    settings = settings_frame(root, tap) if tap else None
    out = evidence / (name + '-frames')
    out.mkdir(exist_ok=True)
    kept = {}
    for key, row in [*((f'home+{o:03d}', r) for o, r in frames.items()), *((('settings', settings),) if settings else ())]:
        src = root / 'frames' / row['file']
        dst = out / (key + '.png')
        shutil.copy2(src, dst)
        kept[key] = dict(row, source=str(src), copy=str(dst), sha256=sha(dst))
    times = dict(
        home_recognized_after_launch=None if launch is None else recognized['unix'] - launch,
        home_frame_after_launch=None if launch is None else recognized['frame']['received_unix'] - launch,
        tap_after_home_recognition=None if tap is None else tap - recognized['unix'],
        tap_to_settings_frame=settings and settings['tap_to_frame'],
        whole_run=result.get('elapsed'),
        launch_to_stop_decision=None if launch is None or not stop.get('unix') else stop['unix'] - launch)
    record = dict(name=name, root=str(root), result=result, launch_unix=launch, tap_unix=tap,
                  home_recognition=dict(unix=recognized['unix'], frame=recognized['frame']['file']),
                  dwell=dwell, times=times, frames=kept, ready_mask_7=ready_lines(root),
                  **symptoms(root, launch))
    (evidence / (name + '-reduction.json')).write_text(json.dumps(record, indent=2))
    return record


if __name__ == '__main__':
    import sys
    record = reduce(sys.argv[1], sys.argv[2], sys.argv[3])
    print(json.dumps({k: record[k] for k in ('times', 'icon_agent_deaths_by_signal', 'icon_agent_deaths_before_stop_by_signal', 'failed_to_generate_image',
                                             'invalid_image_colorspace', 'metal_simulator_failed_lookups')}, indent=2))
