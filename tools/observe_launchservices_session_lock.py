"""Read a LaunchServices lock and all thread identities at one existing GDB stop.

The helper owns no signal handling, breakpoint, continuation or detach policy.
Its layout is derived from the pinned retained-provider instructions in r29.
"""
import struct
import time


def snapshot(gdb, config):
    """Return raw observations; identify an owner only from complete same-stop TLS."""
    inferior = gdb.selected_inferior()
    original = gdb.selected_thread()
    threads = list(inferior.threads())
    result = dict(kind='launchservices_session_lock', monotonic_ns=time.monotonic_ns(),
                  pid=inferior.pid, provenance=config.get('provenance'), threads=[])
    if inferior.pid != int(config['expected_pid']):
        raise ValueError('session-lock target PID changed')
    if not threads or not all(t.is_stopped() for t in threads):
        raise ValueError('session-lock snapshot requires every thread stopped')
    address = int(config['lock_address'])
    if address <= 0 or address % 4:
        raise ValueError('invalid session-lock address')

    def memory(at, size):
        raw = bytes(inferior.read_memory(at, size))
        if len(raw) != size:
            raise ValueError('short memory read')
        return raw

    def u32(at):
        return struct.unpack('<I', memory(at, 4))[0]

    def u64(at):
        return struct.unpack('<Q', memory(at, 8))[0]

    for guard in config.get('guards', []):
        expected = bytes.fromhex(guard['hex'])
        if not expected or memory(int(guard['address']), len(expected)) != expected:
            raise ValueError('session-lock instruction guard mismatch: ' + guard['name'])
    result['guards_passed'] = len(config.get('guards', []))
    before = memory(address, 8)
    result.update(lock_address=address, lock_vm=0x2b63a0, lock_before_hex=before.hex(),
                  lock_word=struct.unpack_from('<I', before)[0],
                  recursive_count=struct.unpack_from('<I', before, 4)[0])
    try:
        for thread in threads:
            thread.switch()
            row = dict(ptid=list(thread.ptid), registers={}, frames=[])
            result['threads'].append(row)
            try:
                frame = gdb.newest_frame()
                for name in ('rip', 'rsp', 'rbp', 'fs_base', 'gs_base', 'rdi', 'rsi', 'rdx', 'r15'):
                    row['registers'][name] = int(frame.read_register(name))
                gs = row['registers']['gs_base']
                tls = memory(gs, 32)
                self_pointer = struct.unpack_from('<Q', tls)[0]
                row.update(tls_address=gs, tls_hex=tls.hex(), pthread_self=self_pointer,
                           mach_thread_name=struct.unpack_from('<I', tls, 24)[0],
                           darwin_thread_id_address=self_pointer + 0xd8,
                           darwin_thread_id=u64(self_pointer + 0xd8),
                           pthread_mach_name_address=self_pointer + 0xf8,
                           pthread_mach_name=u32(self_pointer + 0xf8))
                row['identity_consistent'] = (gs == self_pointer + 0xe0 and
                    row['mach_thread_name'] == row['pthread_mach_name'] and
                    row['mach_thread_name'] not in (0, 0xffffffff) and
                    row['darwin_thread_id'] not in (0, 0xffffffffffffffff))
                fp = row['registers']['rbp']
                sp = row['registers']['rsp']
                for level in range(min(int(config.get('frame_limit', 48)), 48)):
                    if not sp <= fp < sp + (16 << 20) or fp % 8:
                        row['frame_end'] = 'outside bounded stack or unaligned'
                        break
                    previous, returned = struct.unpack('<QQ', memory(fp, 16))
                    row['frames'].append(dict(level=level, frame=fp, previous=previous, returned=returned))
                    if previous <= fp or previous - fp > (1 << 20):
                        row['frame_end'] = 'non-increasing or oversized frame'
                        break
                    fp = previous
            except Exception as error:
                row['error'] = str(error)
    finally:
        if original is not None:
            original.switch()
    after = memory(address, 8)
    result['lock_after_hex'] = after.hex()
    current = list(inferior.threads())
    result['snapshot_consistent'] = (before == after and
        sorted(tuple(t.ptid) for t in threads) == sorted(tuple(t.ptid) for t in current) and
        all(t.is_stopped() for t in current))
    word = result['lock_word']
    result['encoded_owner_name'] = (word | 1) if word else None
    result['matching_ptids'] = [r['ptid'] for r in result['threads']
        if r.get('identity_consistent') and r.get('mach_thread_name') == result['encoded_owner_name']]
    complete = all(r.get('identity_consistent') for r in result['threads'])
    result['identity_complete'] = complete
    if not result['snapshot_consistent']:
        result['owner_status'] = 'inconsistent-snapshot'
    elif word == 0:
        result['owner_status'] = 'unlocked-at-snapshot'
    elif complete and len(result['matching_ptids']) == 1:
        result['owner_status'] = 'unique-same-task-TLS-match'
    else:
        result['owner_status'] = 'unproved'
    result['finished_monotonic_ns'] = time.monotonic_ns()
    return result


# Rendering boundary. Only the helper above is included in the rendered script.
def render_gdb():
    """Compose the existing stopped-snapshot engine without changing its policy."""
    from pathlib import Path
    helper = Path(__file__).read_text().split('# Rendering boundary.')[0]
    engine = Path(__file__).with_name('live_stack_observer.py').read_text()
    marker = "    state['maps'] = (root / 'maps').read_text()"
    if engine.count(marker) != 1:
        raise ValueError('pinned stopped-snapshot engine marker changed')
    return helper + '\n' + engine.replace(marker, marker +
        "\n    state['session_lock'] = snapshot(gdb, config['session_lock'])")


if __name__ == '__main__':
    import sys
    sys.stdout.write(render_gdb())
