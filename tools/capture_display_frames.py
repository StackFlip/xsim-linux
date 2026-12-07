"""Transparent SFB stream recorder around the unchanged frozen Qt viewer."""
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from PIL import Image

HEADER = struct.Struct('<IIIIQIIIIQ')


def _should_capture_frame_change(seq, last_seq, now, last_mono, enabled, min_interval=0.25):
    """Return True when frame-change capture should enqueue seq after debounce."""
    if not enabled or seq == last_seq:
        return False
    return last_seq is None or (now - last_mono) >= min_interval


def _should_enqueue_periodic(latest, last_enqueued, capture_on_change):
    """Return True unless change-capture already queued this exact latest frame."""
    return bool(latest) and not (capture_on_change and latest is last_enqueued)


def decode(header, payload):
    magic, version, size, flags, seq, width, height, stride, fmt, count = HEADER.unpack(header)
    if (magic, version, size) != (0x46535358, 1, 48) or not 0 < width <= 16384 or not 0 < height <= 16384:
        raise ValueError('invalid frame header')
    if stride < width * 4 or count != stride * height or count != len(payload) or count > 128 * 1024 * 1024:
        raise ValueError('invalid frame storage')
    if fmt not in (0x42475241, 0x52474241) or flags & ~1:
        raise ValueError('invalid frame format')
    image = Image.frombytes('RGBA', (width, height), payload, 'raw', 'BGRA' if fmt == 0x42475241 else 'RGBA', stride)
    return image, dict(sequence=seq, width=width, height=height, stride=stride, flags=flags,
                       payload_sha256=hashlib.sha256(payload).hexdigest())


class StreamRelay:
    """Parse each received byte once; retry partial writes without replaying bytes."""
    def __init__(self, rejected):
        self.pending = bytearray()
        self.buffer = bytearray()
        self.offset = 0
        self.parsing = True
        self.rejected = rejected

    def feed(self, chunk):
        self.pending.extend(chunk)
        if not self.parsing:
            return []
        self.buffer.extend(chunk)
        frames = []
        while len(self.buffer) >= HEADER.size:
            header = bytes(self.buffer[:HEADER.size])
            magic, version, size, flags, seq, width, height, stride, fmt, count = HEADER.unpack(header)
            try:
                if (magic, version, size) != (0x46535358, 1, HEADER.size):
                    raise ValueError('invalid frame header')
                if not 0 < width <= 16384 or not 0 < height <= 16384:
                    raise ValueError('invalid frame dimensions')
                if count > 128 * 1024 * 1024:
                    raise ValueError('oversized stream frame')
                if stride < width * 4 or count != stride * height:
                    raise ValueError('invalid frame storage')
                if fmt not in (0x42475241, 0x52474241) or flags & ~1:
                    raise ValueError('invalid frame format')
            except ValueError as error:
                self.rejected.append(dict(error=str(error), offset=self.offset,
                                          header_hex=header.hex()))
                self.parsing = False
                self.buffer.clear()
                break
            if len(self.buffer) < HEADER.size + count:
                break
            frames.append((header, bytes(self.buffer[HEADER.size:HEADER.size + count])))
            del self.buffer[:HEADER.size + count]
            self.offset += HEADER.size + count
        return frames

    def forward(self, target):
        if not self.pending:
            return
        try:
            sent = target.send(self.pending)
        except (BlockingIOError, socket.timeout):
            return
        if sent == 0:
            raise ConnectionError('viewer socket closed during forwarding')
        del self.pending[:sent]


class Schedule:
    def __init__(self, interval=60):
        if interval <= 0:
            raise ValueError("frame interval must be positive")
        self.interval = interval
        self.events = []
        self.seen = set()
        self.until = 0
        self.periodic = -interval

    def trigger(self, name, now):
        if name not in self.seen:
            self.events.append(dict(name=name, monotonic=now, unix=time.time()))
            self.seen.add(name)
            self.until = max(self.until, now + 10)
            return True
        return False

    def due(self, now, new_frame):
        periodic = now - self.periodic >= self.interval
        if periodic:
            self.periodic = now
        return periodic or (new_frame and now <= self.until)


def live_policy_reader(path):
    """Only newly appended policy calls belong to this replay's milestones."""
    from tools.measure_display_render_present import PassiveLines
    reader = PassiveLines(path)
    reader.position = Path(path).stat().st_size if Path(path).exists() else 0
    return reader


def window_capture(path):
    result = subprocess.run(['xwininfo', '-root', '-tree'], capture_output=True, text=True, timeout=5)
    lines = [x for x in result.stdout.splitlines() if '"iOS runtime display' in x or '"IOSurface transport' in x]
    if not lines:
        return dict(error='viewer window absent', command=['xwininfo', '-root', '-tree'], stdout=result.stdout, stderr=result.stderr)
    line = lines[0].strip()
    wid = line.split()[0]
    cmd = ['import', '-window', wid, str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    return dict(command=cmd, window_id=wid, geometry=line, exit_code=result.returncode,
                stderr=result.stderr, sha256=hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None)


def write_captured_frame(out, index, header, payload, why, received, last_periodic_sha=None):
    """Decode and save one captured PNG frame, skipping duplicate periodic X11 window captures."""
    frame_trace_enabled = os.environ.get('XSIM_FRAME_TRACE') == '1'
    t_total0 = time.monotonic() if frame_trace_enabled else 0.0
    image, meta = decode(header, payload)
    t_dec1 = time.monotonic() if frame_trace_enabled else 0.0
    path = out / ('%06d-%s-%s.png' % (index, meta['sequence'], why))
    image.save(path, compress_level=1)
    t_png1 = time.monotonic() if frame_trace_enabled else 0.0
    payload_sha = meta['payload_sha256']
    t_win0 = time.monotonic() if frame_trace_enabled else 0.0
    if os.environ.get('XSIM_SKIP_WINDOW_CAPTURE') == '1':
        window_info = {'skipped': 'env_disabled', 'payload_sha256': payload_sha}
    elif why == 'periodic' and payload_sha == last_periodic_sha:
        window_info = {'skipped': 'duplicate_periodic', 'payload_sha256': payload_sha}
    else:
        window_info = window_capture(path.with_suffix('.window.png'))
    t_win1 = time.monotonic() if frame_trace_enabled else 0.0
    if why == 'periodic':
        last_periodic_sha = payload_sha
    saved_unix = time.time()
    meta.update(
        reason=why,
        received_unix=received,
        saved_unix=saved_unix,
        file=path.name,
        png_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        window=window_info,
    )
    if frame_trace_enabled:
        meta['frame_trace'] = {
            'recv_wall_us': int(received * 1_000_000),
            'decode_us': int((t_dec1 - t_total0) * 1_000_000),
            'write_png_us': int((t_png1 - t_dec1) * 1_000_000),
            'window_us': int((t_win1 - t_win0) * 1_000_000),
            'total_us': int((time.monotonic() - t_total0) * 1_000_000),
            'payload_bytes': len(payload),
        }
    return meta, last_periodic_sha


def run(root, command):
    root = Path(root)
    out = root / 'frames'
    out.mkdir()
    public = command[command.index('--socket') + 1]
    private = public + '.viewer'
    command = list(command)
    command[command.index('--socket') + 1] = private
    server = socket.socket(socket.AF_UNIX)
    server.bind(public)
    server.listen(1)
    server.settimeout(.2)
    viewer = subprocess.Popen(command)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    work = queue.Queue()
    errors = []

    def writer():
        index = 0
        last_periodic_sha = None
        while True:
            item = work.get()
            if item is None:
                return
            header, payload, why, received = item
            index += 1
            try:
                meta, last_periodic_sha = write_captured_frame(
                    out, index, header, payload, why, received, last_periodic_sha
                )
                report = root / 'viewer-report.json'
                try:
                    meta['qt_report_at_window_capture'] = json.loads(report.read_text())
                except (ValueError, FileNotFoundError):
                    meta['qt_report_at_window_capture'] = None
                with (out / 'manifest.jsonl').open('a') as stream:
                    stream.write(json.dumps(meta) + '\n')
            except Exception as error:
                errors.append(repr(error))

    thread = threading.Thread(target=writer)
    thread.start()
    from tools.measure_display_render_present import PassiveLines
    from tools.measure_display_render_present import EventReader
    logs = PassiveLines(root / 'ui-logs/com.apple.SpringBoard.stderr.log')
    events = EventReader(root / 'application-followup/observe-springboard/stdout')
    commits = EventReader(root / 'application-followup/observe-backboardd/stdout')
    policy = live_policy_reader(Path(os.environ.get('XSIM_RENDER_PREFIX', '/mnt/DATA/xsim-linux-cache/display-lookup-r2-prefix')) / 'private/var/log/dserver.log')
    (out / 'policy-start-offset.json').write_text(json.dumps(dict(path=str(policy.path), offset=policy.position, unix=time.time())))
    schedule = Schedule(float(os.environ.get("XSIM_FRAME_INTERVAL", "60")))
    capture_on_change = os.environ.get('XSIM_CAPTURE_ON_FRAME_CHANGE') == '1'
    frame_trace_enabled = os.environ.get('XSIM_FRAME_TRACE') == '1'
    relay_trace = (out / 'relay-trace.jsonl').open('a', encoding='utf-8', buffering=1) if frame_trace_enabled else None
    last_forward_us = 0
    last_change_seq = None
    last_change_mono = 0.0
    latest = None
    last_enqueued = None
    springboard_pid = None
    incoming = None
    target = None
    rejected = []
    relay = StreamRelay(rejected)
    eof = False
    try:
        while not stop.is_set() and viewer.poll() is None:
            now = time.monotonic()
            for line in logs.read():
                match = re.search(rb'SpringBoard\[(\d+):', line)
                if match:
                    springboard_pid = int(match.group(1))
                if b'precach' in line.lower():
                    schedule.trigger('icon-precaching', now)
                if b'FBSServiceMilestoneDataMigrationCompleted' in line:
                    schedule.trigger('migration-log', now)
            for event in events.read():
                if event.get('kind') == 'migration_reply':
                    schedule.trigger('migration-callback', now)
            for event in commits.read():
                if event.get('kind') == 'commit_receive' and springboard_pid is not None and event.get('owner_pid') == springboard_pid and 'icon-precaching' in schedule.seen:
                    schedule.trigger('post-icon-commit', now)
            for line in policy.read():
                if b'thread_policy_get flavor=3' in line:
                    schedule.trigger('thread-policy', now)
            trigger = root / 'input-frame-trigger'
            if trigger.exists():
                schedule.trigger('input-' + trigger.read_text().strip(), now)
            new_frame = False
            if incoming is None:
                try:
                    incoming, _ = server.accept()
                    incoming.settimeout(.1)
                    target = socket.socket(socket.AF_UNIX)
                    target.settimeout(5)
                    for _ in range(100):
                        try:
                            target.connect(private)
                            target.setblocking(False)
                            break
                        except FileNotFoundError:
                            time.sleep(.05)
                except socket.timeout:
                    pass
            else:
                if relay.pending:
                    select.select([], [target], [], .1)
                t_fwd0 = time.monotonic() if frame_trace_enabled else 0.0
                relay.forward(target)
                if frame_trace_enabled:
                    last_forward_us = int((time.monotonic() - t_fwd0) * 1_000_000)
                if not eof and len(relay.pending) < 2 * 1024 * 1024:
                    try:
                        chunk = incoming.recv(1024 * 1024)
                    except socket.timeout:
                        chunk = None
                    if chunk == b'':
                        eof = True
                    elif chunk:
                        t_feed0 = time.monotonic() if frame_trace_enabled else 0.0
                        fed = relay.feed(chunk)
                        feed_us = int((time.monotonic() - t_feed0) * 1_000_000) if frame_trace_enabled else 0
                        for latest in fed:
                            new_frame = True
                            enqueued = False
                            if now <= schedule.until:
                                if capture_on_change:
                                    last_change_seq = HEADER.unpack(latest[0])[4]
                                last_enqueued = latest
                                work.put((*latest, 'milestone', time.time()))
                                enqueued = True
                            elif capture_on_change:
                                seq = HEADER.unpack(latest[0])[4]
                                if _should_capture_frame_change(
                                    seq, last_change_seq, now, last_change_mono, capture_on_change
                                ):
                                    last_change_seq = seq
                                    last_change_mono = now
                                    last_enqueued = latest
                                    work.put((*latest, 'milestone', time.time()))
                                    enqueued = True
                            if relay_trace is not None:
                                _m, _v, _sz, _fl, f_seq, f_w, f_h, _st, _fmt, f_cnt = HEADER.unpack(latest[0])
                                f_now = time.monotonic()
                                relay_trace.write(
                                    json.dumps(
                                        {
                                            'seq': f_seq,
                                            'ts_wall_us': int(time.time() * 1_000_000),
                                            'ts_mono_us': int(f_now * 1_000_000),
                                            'width': f_w,
                                            'height': f_h,
                                            'payload_bytes': f_cnt,
                                            'feed_us': feed_us,
                                            'prev_forward_us': last_forward_us,
                                            'batch_len': len(fed),
                                            'enqueued': enqueued,
                                        }
                                    )
                                    + '\n'
                                )
                if eof and not relay.pending:
                    if relay.parsing and relay.buffer:
                        rejected.append(dict(error='truncated stream frame', offset=relay.offset,
                                             header_hex=bytes(relay.buffer[:HEADER.size]).hex()))
                    incoming.close()
                    target.close()
                    incoming = target = None
                    relay = StreamRelay(rejected)
                    eof = False
            if latest and schedule.due(now, False) and _should_enqueue_periodic(latest, last_enqueued, capture_on_change):
                last_enqueued = latest
                work.put((*latest, 'periodic', time.time()))
    except Exception as error:
        errors.append('main loop: ' + repr(error))
        raise
    finally:
        if relay_trace is not None:
            relay_trace.close()
        if latest:
            work.put((*latest, 'last', time.time()))
        work.put(None)
        thread.join()
        (out / 'capture-result.json').write_text(json.dumps(dict(errors=errors, rejected_headers=rejected, milestones=schedule.events)))
        if viewer.poll() is None:
            viewer.terminate()
        viewer.wait(timeout=10)
        for sock in (incoming, target, server):
            if sock:
                sock.close()
        Path(public).unlink(missing_ok=True)
        Path(private).unlink(missing_ok=True)


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    run(sys.argv[1], sys.argv[2:])
