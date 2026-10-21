"""Sample our adapter's workloop table in one process from /proc without attaching.

usage: sample_workloop_notes.py PID STARTTIME SECONDS INTERVAL LOOPS_ADDRESS

Runs inside the owner's container as a plain /proc/PID/mem reader: no ptrace
attach, no stop and no signal. LOOPS_ADDRESS is the runtime address of the
adapter's static `loops` array (64 pointers, native/workloop.c). Every live
pointer names a `struct loop` of 9088 bytes (native/workloop.c built with
XSIM_SYNC_IPC_BACKEND; the adapter writes sync_ipc_registered at 0x2378 and
allocates 0x2380 bytes). Prints JSON lines:
  start  identity and address
  loop   a loop slot's summary changed: pointer, id, active, owner, servicer,
         servicer_tid, sync_ipc_registered (set once a server sync-IPC ATTACH
         answered 0 on that loop) and every used note with NOTE_WL_SYNC_IPC
         (filter EVFILT_WORKLOOP -17, fflags bit 31): ident, flags, fflags
  gone   a slot's pointer was cleared
  error  a read failed while the process was still alive (for example the
         loop was freed between reads); a failed read of an exited process
         ends the run with reason exit instead
  end    exit, identity or deadline, with every (loop id, ident) sync-IPC
         note seen, the idents seen on more than one loop, and the loops that
         set sync_ipc_registered, each with first and last sample times
A note appears only after the server answered ATTACH with 0, so the same
ident on a second loop is a successful attach of a reply already linked to
the first loop. Nothing here changes the target.
"""
import json
import struct
import sys
import time

SLOTS, LOOP_SIZE, NOTES, NOTE_SIZE, NOTES_AT = 64, 9088, 64, 104, 56
REGISTERED_AT, SERVICER_TID_AT, WORKLOOP_FILTER, SYNC_IPC = 0x2378, 0x237c, -17, 0x80000000


def stat_fields(path):
    text = open(path).read()
    return text[text.rindex(')') + 2:].split()


def emit(kind, **values):
    print(json.dumps(dict(kind=kind, unix_time=time.time(), **values)), flush=True)


def alive(pid, start, after_failed_read=False):
    try:
        fields = stat_fields('/proc/%d/stat' % pid)
    except OSError:
        return False
    if fields[19] != start or fields[0] in 'ZX':
        return False
    # After a failed read only: PF_EXITING (0x4) is set at the start of exit,
    # before the address space goes away and before the zombie state.
    return not (after_failed_read and int(fields[6]) & 0x4)


def read(handle, address, size):
    handle.seek(address)
    data = handle.read(size)
    if len(data) != size:
        raise OSError('short read at 0x%x' % address)
    return data


def parse_loop(data):
    loop_id, = struct.unpack_from('<Q', data, 0)
    active, = struct.unpack_from('<i', data, 20)
    owner, servicer = struct.unpack_from('<II', data, 32)
    registered, servicer_tid = struct.unpack_from('<ii', data, REGISTERED_AT)
    notes = []
    for n in range(NOTES):
        base = NOTES_AT + n * NOTE_SIZE
        used, = struct.unpack_from('<i', data, base)
        if not used:
            continue
        ident, filt, flags = struct.unpack_from('<QhH', data, base + 32)
        fflags, = struct.unpack_from('<I', data, base + 56)
        if filt == WORKLOOP_FILTER and fflags & SYNC_IPC:
            notes.append(dict(slot=n, ident=ident, flags=flags, fflags=hex(fflags)))
    return dict(id=hex(loop_id), active=active, owner=owner, servicer=servicer, servicer_tid=servicer_tid,
                sync_ipc_registered=registered, sync_notes=notes)


def main(argv):
    pid, start, seconds, interval, address = int(argv[1]), argv[2], float(argv[3]), float(argv[4]), int(argv[5], 0)
    deadline = time.time() + seconds
    try:
        fields = stat_fields('/proc/%d/stat' % pid)
    except OSError:
        fields = None
    if not fields or fields[19] != start:
        emit('end', reason='identity')
        return 2
    emit('start', pid=pid, starttime=start, loops_address=address, loop_size=LOOP_SIZE)
    known, seen, registered, samples, errors, reason = {}, {}, {}, 0, 0, 'deadline'
    with open('/proc/%d/mem' % pid, 'rb', buffering=0) as handle:
        while time.time() < deadline:
            if not alive(pid, start):
                reason = 'exit'
                break
            samples += 1
            now = time.time()
            try:
                pointers = struct.unpack('<%dQ' % SLOTS, read(handle, address, SLOTS * 8))
            except OSError as error:
                if not alive(pid, start, True):
                    reason = 'exit'
                    break
                errors += 1
                emit('error', sample=samples, where='table', error=str(error))
                time.sleep(interval)
                continue
            exited = False
            for slot, pointer in enumerate(pointers):
                if not pointer:
                    if slot in known:
                        emit('gone', sample=samples, slot=slot, last=known.pop(slot))
                    continue
                try:
                    row = dict(pointer=hex(pointer), **parse_loop(read(handle, pointer, LOOP_SIZE)))
                except OSError as error:
                    if not alive(pid, start, True):
                        exited = True
                        break
                    errors += 1
                    emit('error', sample=samples, where='loop', slot=slot, pointer=hex(pointer), error=str(error))
                    continue
                for note in row['sync_notes']:
                    key = '%s/%d' % (row['id'], note['ident'])
                    seen.setdefault(key, dict(loop=row['id'], ident=note['ident'], first=now, first_sample=samples))
                    seen[key].update(last=now, last_sample=samples)
                if row['sync_ipc_registered']:
                    registered.setdefault(row['id'], dict(first=now, first_sample=samples, slot=slot))
                summary = (row['pointer'], row['id'], row['sync_ipc_registered'],
                           tuple((n['ident'], n['fflags']) for n in row['sync_notes']))
                if known.get(slot, {}).get('summary') != summary:
                    emit('loop', sample=samples, slot=slot, **row)
                known[slot] = dict(row, summary=summary)
            if exited:
                reason = 'exit'
                break
            time.sleep(interval)
    loops_by_ident = {}
    for row in seen.values():
        loops_by_ident.setdefault(row['ident'], set()).add(row['loop'])
    emit('end', reason=reason, samples=samples, errors=errors, sync_notes=list(seen.values()),
         idents_on_several_loops={str(k): sorted(v) for k, v in loops_by_ident.items() if len(v) > 1},
         registered_loops=registered)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
