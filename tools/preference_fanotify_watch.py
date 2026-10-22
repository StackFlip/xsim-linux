"""Passive fanotify record of one directory's file events with the acting process.

usage: python3 -I -B preference_fanotify_watch.py DIRECTORY OUTPUT_JSONL STOP_FILE MAX_SECONDS

Runs as root in the owner's container (fanotify needs CAP_SYS_ADMIN). It marks only
DIRECTORY with notification events (no permission events), so no process waits on
it. Each event records the kernel-reported actor PID in this PID namespace, the
entry name and the event kinds. The first event from a PID also records that
process's start time, NSpid, command and executable link, when it is still alive.
Nothing is traced, signalled or written outside OUTPUT_JSONL.
"""
import ctypes
import json
import os
import struct
import sys
import time

FAN_CLOEXEC, FAN_NONBLOCK, FAN_CLASS_NOTIF = 0x1, 0x2, 0x0
FAN_REPORT_FID, FAN_REPORT_DIR_FID, FAN_REPORT_NAME = 0x200, 0x400, 0x800
FAN_MARK_ADD, AT_FDCWD = 0x1, -100
EVENTS = {0x2: 'MODIFY', 0x4: 'ATTRIB', 0x8: 'CLOSE_WRITE', 0x10: 'CLOSE_NOWRITE', 0x20: 'OPEN', 0x40: 'MOVED_FROM',
          0x80: 'MOVED_TO', 0x100: 'CREATE', 0x200: 'DELETE', 0x400: 'DELETE_SELF', 0x800: 'MOVE_SELF',
          0x4000: 'Q_OVERFLOW', 0x40000000: 'ONDIR'}
FAN_EVENT_ON_CHILD = 0x08000000
INFO_FID, INFO_DFID_NAME, INFO_DFID = 1, 2, 3


def identity(pid):
    root = '/proc/%d' % pid
    out = dict(pid=pid)
    try:
        raw = open(root + '/stat').read()
        out['starttime'] = raw[raw.rindex(')') + 2:].split()[19]
        status = open(root + '/status').read()
        out['nspid'] = next((l.split()[1:] for l in status.splitlines() if l.startswith('NSpid:')), None)
        out['command'] = open(root + '/cmdline', 'rb').read().replace(b'\0', b' ').decode(errors='replace')[:400]
        out['exe'] = os.readlink(root + '/exe')
    except OSError as error:
        out['error'] = str(error)
    return out


def parse(data):
    events, offset = [], 0
    while offset + 24 <= len(data):
        length, version, _, metadata_length, mask, fd, pid = struct.unpack_from('<IBBHQii', data, offset)
        if length < 24 or offset + length > len(data):
            break
        names, kinds, cursor = [], [], offset + metadata_length
        while cursor + 4 <= offset + length:
            info_type, _, info_length = struct.unpack_from('<BBH', data, cursor)
            if info_length < 4:
                break
            if info_type in (INFO_FID, INFO_DFID_NAME, INFO_DFID):
                handle_bytes = struct.unpack_from('<I', data, cursor + 12)[0]
                name_start = cursor + 20 + handle_bytes
                kinds.append(info_type)
                if info_type == INFO_DFID_NAME:
                    names.append(data[name_start:cursor + info_length].split(b'\0')[0].decode(errors='replace'))
            cursor += info_length
        if fd >= 0:
            os.close(fd)
        events.append(dict(mask=mask, flags=[n for b, n in EVENTS.items() if mask & b], pid=pid, names=names,
                           info_types=kinds, version=version))
        offset += length
    return events


def main():
    directory, output, stop, limit = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
    libc = ctypes.CDLL('libc.so.6', use_errno=True)
    libc.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int, ctypes.c_char_p]
    flags = FAN_CLOEXEC | FAN_NONBLOCK | FAN_CLASS_NOTIF | FAN_REPORT_FID | FAN_REPORT_DIR_FID | FAN_REPORT_NAME
    fd = libc.fanotify_init(flags, os.O_RDONLY | os.O_CLOEXEC)
    if fd < 0:
        raise OSError(ctypes.get_errno(), 'fanotify_init')
    mask = FAN_EVENT_ON_CHILD | 0x40000000
    for bit in EVENTS:
        if bit not in (0x4000, 0x40000000):
            mask |= bit
    if libc.fanotify_mark(fd, FAN_MARK_ADD, mask, AT_FDCWD, directory.encode()) != 0:
        raise OSError(ctypes.get_errno(), 'fanotify_mark')
    started, seen = time.monotonic(), set()
    with open(output, 'x', buffering=1) as out:
        out.write(json.dumps(dict(k='start', directory=directory, pid=os.getpid(), unix_time=time.time(), mask=mask,
                                  init_flags=flags, listing=sorted(os.listdir(directory)))) + '\n')
        while time.monotonic() - started < limit and not os.path.exists(stop):
            try:
                data = os.read(fd, 65536)
            except BlockingIOError:
                time.sleep(0.002)
                continue
            now = time.time()
            for row in parse(data):
                if row['pid'] > 0 and row['pid'] not in seen:
                    seen.add(row['pid'])
                    out.write(json.dumps(dict(k='actor', unix_time=time.time(), **identity(row['pid']))) + '\n')
                out.write(json.dumps(dict(k='event', unix_time=now, **row)) + '\n')
        out.write(json.dumps(dict(k='end', unix_time=time.time(), stop_file=os.path.exists(stop), actors=sorted(seen),
                                  listing=sorted(os.listdir(directory)))) + '\n')
    os.close(fd)


if __name__ == '__main__':
    main()
