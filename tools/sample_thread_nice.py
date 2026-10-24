"""Sample one process's per-thread Linux nice from /proc without attaching.

usage: sample_thread_nice.py PID STARTTIME SECONDS INTERVAL [RECORD_ADDRESS [RECORD_SIZE]]

Runs inside the owner's container as a plain /proc reader: no ptrace attach,
no stop and no signal. Prints JSON lines:
  start   process nice, RLIMIT_NICE, CapEff, and the same for its parent
  new     a thread first seen: Linux TID, NSpid, nice, kernel start ticks
  nice    a thread's nice changed between samples
  gone    a thread left the table
  record  the RECORD_SIZE bytes at RECORD_ADDRESS changed (read through
          /proc/PID/mem); with a nonzero donor TID at offset 60 it also
          reads that thread's nice, state and wait channel
  table   every thread with nice and voluntary context switches (at start,
          after each record change, one second later, every 30 s, at end)
  end     the process left (exit, zombie or new start time) or time ran out
The record layout is native/workloop_sync_ipc_refusal.h (184 bytes, the
donor TID is bind_donor_tid at offset 60). Nothing here changes the target.
"""
import json
import os
import struct
import sys
import time


def stat_fields(path):
    text = open(path).read()
    return text[text.rindex(')') + 2:].split()


def status_fields(path):
    rows = {}
    for line in open(path).read().splitlines():
        if ':' in line:
            key, value = line.split(':', 1)
            rows[key] = value.strip()
    return rows


def nice_limit(path):
    for line in open(path).read().splitlines():
        if line.startswith('Max nice priority'):
            return line.split()[3:5]
    return None


def describe(proc):
    out = dict(path=proc)
    try:
        fields = stat_fields(proc + '/stat')
        status = status_fields(proc + '/status')
        out.update(state=fields[0], ppid=int(fields[1]), nice=int(fields[16]),
                   starttime=fields[19], name=status.get('Name'), nspid=status.get('NSpid'),
                   tgid=status.get('Tgid'), cap_eff=status.get('CapEff'),
                   voluntary_ctxt_switches=status.get('voluntary_ctxt_switches'),
                   rlimit_nice=nice_limit(proc + '/limits'))
        try:
            out['wchan'] = open(proc + '/wchan').read()
        except OSError as error:
            out['wchan_error'] = str(error)
    except (OSError, ValueError, IndexError) as error:
        out['error'] = str(error)
    return out


def emit(kind, **values):
    print(json.dumps(dict(kind=kind, unix_time=time.time(), **values)), flush=True)


def threads(pid):
    rows = {}
    for tid in os.listdir('/proc/%d/task' % pid):
        try:
            fields = stat_fields('/proc/%d/task/%s/stat' % (pid, tid))
            rows[int(tid)] = dict(state=fields[0], nice=int(fields[16]), priority=int(fields[15]),
                                  start_ticks=int(fields[19]))
        except (OSError, ValueError, IndexError):
            pass
    return rows


def table(pid, reason):
    rows = []
    for tid in sorted(os.listdir('/proc/%d/task' % pid), key=int):
        row = describe('/proc/%d/task/%s' % (pid, tid))
        row.pop('rlimit_nice', None)
        row.pop('cap_eff', None)
        rows.append(dict(tid=int(tid), **row))
    emit('table', reason=reason, threads=rows)


def read_record(pid, address, size):
    with open('/proc/%d/mem' % pid, 'rb', buffering=0) as handle:
        handle.seek(address)
        return handle.read(size)


def exited(pid, start):
    fields = stat_fields('/proc/%d/stat' % pid)
    # Linux PF_EXITING is visible before the state becomes Z, after teardown
    # has already made /proc/PID/mem inaccessible.
    return fields[19] != start or fields[0] in 'ZX' or bool(int(fields[6]) & 0x4)


def main(argv):
    pid, start, seconds, interval = int(argv[1]), argv[2], float(argv[3]), float(argv[4])
    address = int(argv[5], 0) if len(argv) > 5 else 0
    size = int(argv[6]) if len(argv) > 6 else 184
    deadline = time.time() + seconds
    process = describe('/proc/%d' % pid)
    if process.get('starttime') != start:
        emit('end', reason='identity', process=process)
        return 2
    emit('start', pid=pid, starttime=start, process=process,
         parent=describe('/proc/%d' % process['ppid']), record_address=address, record_size=size)
    known, samples, record, last_table, follow_up = {}, 0, None, time.time(), None
    reason = 'deadline'
    table(pid, 'start')
    next_record = 0.0
    while time.time() < deadline:
        try:
            if exited(pid, start):
                reason = 'exit'
                break
            current = threads(pid)
        except OSError:
            reason = 'exit'
            break
        samples += 1
        for tid, row in current.items():
            old = known.get(tid)
            if old is None:
                status = {}
                try:
                    status = status_fields('/proc/%d/task/%d/status' % (pid, tid))
                except OSError:
                    pass
                emit('new', sample=samples, tid=tid, nspid=status.get('NSpid'), name=status.get('Name'), **row)
            elif old['nice'] != row['nice']:
                emit('nice', sample=samples, tid=tid, old=old['nice'], new=row['nice'])
        for tid in set(known) - set(current):
            emit('gone', sample=samples, tid=tid, last_nice=known[tid]['nice'])
        known = current
        now = time.time()
        if address and now >= next_record:
            next_record = now + 0.25
            try:
                data = read_record(pid, address, size)
            except OSError as error:
                # The process can exit between the loop's check and this open.
                # Keep real permission errors when exit cannot be established.
                try:
                    ended = exited(pid, start)
                except (FileNotFoundError, ProcessLookupError):
                    ended = True
                except OSError:
                    ended = False
                if ended:
                    reason = 'exit'
                    break
                data = None
                if record != 'error':
                    emit('record', error=str(error))
                    record = 'error'
            if data is not None and data != record:
                record = data
                donor = struct.unpack_from('<I', data, 60)[0] if len(data) >= 64 else 0
                emit('record', sample=samples, bytes=data.hex(),
                     donor=describe('/proc/%d' % donor) if donor else None)
                table(pid, 'record')
                follow_up = now + 1.0
        if follow_up and now >= follow_up:
            follow_up = None
            table(pid, 'record+1s')
        if now - last_table >= 30:
            last_table = now
            table(pid, 'periodic')
        time.sleep(interval)
    if reason == 'deadline':
        try:
            table(pid, 'end')
        except OSError:
            pass
    emit('end', reason=reason, samples=samples)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
