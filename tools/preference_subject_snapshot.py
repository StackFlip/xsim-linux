"""Read-only Linux subject, descriptor and x86_64 message snapshots.

The caller stops the selected thread first. O_PATH pins come through that
thread's proc fd table, never through the pathname printed by readlink.
Pins last only for this snapshot and provide no future backend guarantee.
"""
import os
from pathlib import Path
import stat
import struct
import time


def attempt(function):
    try:
        return function()
    except (OSError, ValueError) as error:
        return dict(error=repr(error))


def starttime(path):
    raw = (path / 'stat').read_text()
    return raw[raw.rindex(')') + 2:].split()[19]


def subject_snapshot(pid, tid, expected_start):
    process = Path('/proc') / str(pid)
    thread = process / 'task' / str(tid)
    result = dict(pid=pid, tid=tid, expected_process_starttime=expected_start,
                  unix_time=time.time(), process_start_before=starttime(process),
                  thread_start_before=starttime(thread))
    if result['process_start_before'] != expected_start:
        raise ValueError('process identity changed before subject snapshot')
    result['thread_status_before'] = (thread / 'status').read_text()
    fields = dict(line.split(':', 1) for line in result['thread_status_before'].splitlines() if ':' in line)
    result['credentials'] = {name: [int(v) for v in fields[name].split()]
                             for name in ('Uid', 'Gid', 'Groups', 'NSpid', 'NStgid') if name in fields}
    result['uid_gid_order'] = ['real', 'effective', 'saved', 'filesystem']
    result['linux_confinement_fields'] = {name: fields[name].strip() for name in fields
                                         if name.startswith('Cap') or name in ('NoNewPrivs', 'Seccomp', 'Seccomp_filters')}
    for name in ('uid_map', 'gid_map', 'setgroups', 'attr/current'):
        result[name] = attempt(lambda name=name: (thread / name).read_text())
    result['namespace_links'] = {name: attempt(lambda name=name: os.readlink(thread / 'ns' / name))
                                 for name in ('user', 'pid', 'mnt', 'net')}
    result['fs_links'] = {name: attempt(lambda name=name: os.readlink(thread / name)) for name in ('root', 'cwd')}
    result['thread_status_after'] = (thread / 'status').read_text()
    result['thread_start_after'] = starttime(thread)
    result['process_start_after'] = starttime(process)
    result['identity_stable'] = (result['process_start_before'] == result['process_start_after'] == expected_start
                                 and result['thread_start_before'] == result['thread_start_after'])
    result['status_stable'] = result['thread_status_before'] == result['thread_status_after']
    result['apple_profile_state'] = 'UNMEASURED; Linux confinement is not Apple Sandbox state'
    return result


def stat_record(value):
    return dict(device=value.st_dev, device_major=os.major(value.st_dev), device_minor=os.minor(value.st_dev),
                inode=value.st_ino, mode=value.st_mode, permissions=oct(stat.S_IMODE(value.st_mode)),
                type=stat.S_IFMT(value.st_mode), uid=value.st_uid, gid=value.st_gid,
                size=value.st_size, nlink=value.st_nlink, ctime_ns=value.st_ctime_ns,
                mtime_ns=value.st_mtime_ns)


def fd_snapshot(pid, tid, fd, parent_fd, basename, expected_start):
    process = Path('/proc') / str(pid)
    thread = process / 'task' / str(tid)
    result = dict(pid=pid, tid=tid, fd=fd, parent_fd=parent_fd, basename=basename,
                  unix_time=time.time(), process_start_before=starttime(process), thread_start_before=starttime(thread),
                  pins_released=False, limit='Pins end before target resumes; other processes may change directory entries.')
    if result['process_start_before'] != expected_start:
        raise ValueError('process identity changed before fd snapshot')
    pins = []
    try:
        for label, number in (('file', fd), ('parent', parent_fd)):
            procfd = thread / 'fd' / str(number)
            item = dict(proc_fd=str(procfd), readlink_before=attempt(lambda: os.readlink(procfd)),
                        fdinfo_before=attempt(lambda: (thread / 'fdinfo' / str(number)).read_text()))
            result[label] = item
            if number < 0:
                item['error'] = 'negative descriptor'
                continue
            try:
                pin = os.open(procfd, os.O_PATH | os.O_CLOEXEC)
                pins.append(pin)
                item.update(pin=pin, pinned_stat=stat_record(os.fstat(pin)),
                            readlink_pinned=os.readlink('/proc/self/fd/%d' % pin))
                item['proc_stat_after'] = stat_record(os.stat(procfd))
                item['readlink_after'] = attempt(lambda: os.readlink(procfd))
                item['fdinfo_after'] = attempt(lambda: (thread / 'fdinfo' / str(number)).read_text())
                item['binding_stable'] = all(item['pinned_stat'][key] == item['proc_stat_after'][key]
                                              for key in ('device', 'inode', 'type'))
            except OSError as error:
                item['error'] = repr(error)
        if all('pin' in result[label] for label in ('file', 'parent')) and basename and '/' not in basename:
            result['entry_relative_to_pinned_parent'] = attempt(
                lambda: stat_record(os.stat(basename, dir_fd=result['parent']['pin'], follow_symlinks=False)))
            entry = result['entry_relative_to_pinned_parent']
            result['parent_entry_matches_pinned_file'] = 'error' not in entry and all(
                entry[key] == result['file']['pinned_stat'][key] for key in ('device', 'inode', 'type'))
    finally:
        for pin in pins:
            os.close(pin)
        result['pins_released'] = True
    result['process_start_after'] = starttime(process)
    result['thread_start_after'] = starttime(thread)
    result['identity_stable'] = (result['process_start_before'] == result['process_start_after'] == expected_start
                                 and result['thread_start_before'] == result['thread_start_after'])
    return result


def message_snapshot(memory, address, received=None):
    """Capture Linux x86_64 msghdr/iovec bytes, bounded to 4096 payload bytes."""
    raw = memory(address, 56)
    name, namelen, _, iov, count, control, controllen, flags, _ = struct.unpack('<QIIQQQQII', raw)
    if count > 16:
        raise ValueError('message iovec count exceeds capture bound')
    remaining = 4096 if received is None else min(max(received, 0), 4096)
    result = dict(address=address, header_hex=raw.hex(), name=name, namelen=namelen,
                  iov=iov, iov_count=count, control=control, controllen=controllen, flags=flags, iovecs=[])
    payload = bytearray()
    for index in range(count):
        base, size = struct.unpack('<QQ', memory(iov + index * 16, 16))
        take = min(size, remaining)
        data = memory(base, take) if take else b''
        result['iovecs'].append(dict(base=base, size=size, captured=take, data_hex=data.hex()))
        payload.extend(data)
        remaining -= take
    result['payload_hex'] = payload.hex()
    result['total_iov_bytes'] = sum(i['size'] for i in result['iovecs'])
    result['complete'] = len(payload) == (result['total_iov_bytes'] if received is None else received)
    return result
