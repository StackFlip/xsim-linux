"""Read-only hardware observer for one task's LaunchServices context lock.

Run as a GDB Python script with XSIM_CONTEXT_CONFIG. The synthetic fixture uses
the same engine, including signal delivery, return-site rotation and final TLS
owner matching. No inferior calls, software breakpoints or register writes.
"""
import json
import os
from pathlib import Path
import struct
import time


def run(gdb, config):
    from tools.observe_launchservices_session_lock import snapshot
    from tools.observer_mapped_image import checked_image_site

    inferior = gdb.selected_inferior()
    root = Path('/proc') / str(inferior.pid)
    state = dict(started_unix_time=time.time(), events=[], signals=[], errors=[],
                 validations=[], rotations=[], calls=[], outcome='incomplete')
    pending, returns, permanent = {}, {}, {}

    def save():
        Path(config['output']).write_text(json.dumps(state, indent=2) + '\n')

    def emit(kind, value):
        value = dict(value, kind=kind, unix_time=time.time())
        state['events'].append(value)
        print('XSIM_CONTEXT ' + json.dumps(value), flush=True)
        save()

    def memory(address, size):
        return bytes(inferior.read_memory(address, size))

    def word(address):
        return struct.unpack('<Q', memory(address, 8))[0]

    def regs():
        return {r: int(gdb.parse_and_eval('$' + r)) & ((1 << 64) - 1)
                for r in ('rip', 'rsp', 'rbp', 'rax', 'rdi', 'rsi', 'rdx',
                          'rcx', 'r8', 'r9', 'rbx', 'r12', 'r13', 'r14', 'r15', 'gs_base')}

    def chain(r):
        result, fp = [], r['rbp']
        for _ in range(64):
            if not r['rsp'] <= fp < r['rsp'] + (16 << 20) or fp % 8:
                break
            try:
                previous, returned = struct.unpack('<QQ', memory(fp, 16))
            except gdb.error:
                break
            result.append(dict(frame=fp, previous=previous, returned=returned))
            if previous <= fp or previous - fp > (1 << 20):
                break
            fp = previous
        return result

    def errno(r):
        try:
            # Authenticated ___error loads the pointer from GS TSD slot 1.
            address = word(r['gs_base'] + 8)
            return dict(address=address, value=struct.unpack('<i', memory(address, 4))[0])
        except (gdb.error, ValueError) as error:
            return dict(unavailable=str(error))

    def capture_threads(label):
        selected = gdb.selected_thread()
        result = snapshot(gdb, dict(expected_pid=inferior.pid,
                                   lock_address=config['lock_address'], frame_limit=48))
        for row in result['threads']:
            thread = next(t for t in inferior.threads() if list(t.ptid) == row['ptid'])
            thread.switch()
            task = root / 'task' / str(thread.ptid[1])
            row['stat'] = (task / 'stat').read_text()
            row['starttime'] = row['stat'][row['stat'].rindex(')') + 2:].split()[19]
            row['status'] = (task / 'status').read_text()
            row['registers'] = regs()
            row['frames'] = chain(row['registers'])
            row['backtrace'] = gdb.execute('bt 64', to_string=True)
            sp = row['registers']['rsp']
            try:
                mapping = next(l.split() for l in (root / 'maps').read_text().splitlines()
                               if int(l.split()[0].split('-')[0], 16) <= sp <
                               int(l.split()[0].split('-')[1], 16))
                size = min(32768, int(mapping[0].split('-')[1], 16) - sp)
                row.update(stack_address=sp, stack_hex=memory(sp, size).hex())
            except gdb.error as error:
                row['stack_error'] = str(error)
        selected.switch()
        state[label] = result
        state['maps'] = (root / 'maps').read_text()
        return result

    def rebalance():
        used = 2 + sum(b.enabled for b in returns.values())
        for name in ('mach', 'request'):
            bp = permanent.get(name)
            if bp:
                enabled = used < 4 and not (name == 'request' and state.get('request'))
                if bp.enabled != enabled:
                    state['rotations'].append(dict(site=name, enabled=enabled, unix_time=time.time()))
                    bp.enabled = enabled
                used += int(enabled)
        if used > 4:
            raise RuntimeError('more than four hardware sites required')

    class Returned(gdb.Breakpoint):
        def __init__(self, address):
            super().__init__('*%#x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
            self.address = address

        def stop(self):
            try:
                r, tid = regs(), list(gdb.selected_thread().ptid)
                matches = [x for x in pending.values() if x['return_address'] == self.address
                           and x['thread'] == tid and r['rsp'] == x['entry_rsp'] + 8]
                for item in matches:
                    value = r['rax'] & 0xffffffff
                    item.update(result=value if value < (1 << 31) else value - (1 << 32),
                                errno_after=errno(r), returned_unix_time=time.time(),
                                lock_after=memory(config['lock_address'], 8).hex())
                    pending.pop(item['id'])
                    emit('ulock_return', item)
                if not any(x['return_address'] == self.address for x in pending.values()):
                    self.enabled = False
                rebalance()
            except Exception as error:
                state['errors'].append(repr(error))
                return True
            return False

    class Entry(gdb.Breakpoint):
        def __init__(self, name, address):
            super().__init__('*%#x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
            self.name = name

        def stop(self):
            try:
                r, tid = regs(), list(gdb.selected_thread().ptid)
                if self.name in ('wait', 'wake'):
                    if r['rsi'] != config['lock_address']:
                        return False
                    item = dict(id=len(state['calls']) + 1, operation=self.name, thread=tid,
                                flags=r['rdi'] & 0xffffffff, address=r['rsi'], value=r['rdx'],
                                timeout=r['rcx'] & 0xffffffff if self.name == 'wait' else None,
                                registers=r, errno_before=errno(r), frames=chain(r),
                                lock_before=memory(config['lock_address'], 8).hex(),
                                entry_rsp=r['rsp'], return_address=word(r['rsp']),
                                entered_unix_time=time.time(), result=None)
                    state['calls'].append(item)
                    pending[item['id']] = item
                    address = item['return_address']
                    # Suspend optional sites before enabling a real return site.
                    for name in ('request', 'mach'):
                        if name in permanent:
                            permanent[name].enabled = False
                    if address not in returns:
                        returns[address] = Returned(address)
                    returns[address].enabled = True
                    rebalance()
                    emit('ulock_entry', item)
                elif self.name == 'request':
                    selector = bytearray()
                    for n in range(128):
                        ch = memory(r['rdx'] + n, 1)
                        if ch == b'\0':
                            break
                        selector.extend(ch)
                    if selector.decode(errors='replace') != 'getServerStoreNonBlockingWithCompletionHandler:':
                        return False
                    frames = chain(r)
                    if config.get('request_outer') and not any(
                            f['returned'] == config['request_outer'] for f in frames):
                        return False
                    flags = struct.unpack('<I', memory(r['rdi'] + 0x24, 4))[0]
                    item = dict(selector=selector.decode(), thread=tid, registers=r,
                                frames=frames, connection=r['rdi'], nsxpc_flags=flags,
                                proxy=r['rcx'], completion=r['r8'])
                    if 'service_offset' in config:
                        service = word(r['rdi'] + config['service_offset'])
                        item.update(service_object=service,
                                    service=config['service_constants'].get(str(service)),
                                    service_bytes=memory(service, 32).hex() if service else None)
                    if not flags & 0x40:
                        xpc = word(r['rdi'] + 8)
                        item.update(xpc=xpc, xpc_bytes=memory(xpc, 512).hex(),
                                    cached_audit=list(struct.unpack('<8I', memory(xpc + 0x68, 32))))
                    state['request'] = item
                    self.enabled = False
                    emit('request', item)
                elif self.name == 'mach':
                    frames = chain(r)
                    if config.get('mach_outer') and not any(
                            f['returned'] == config['mach_outer'] for f in frames):
                        return False
                    item = dict(thread=tid, registers=r, frames=frames, options=r['rsi'],
                                send_size=r['rdx'], receive_size=r['rcx'],
                                receive_name=r['r8'], timeout=r['r9'],
                                stack_arguments=memory(r['rsp'] + 8, 24).hex())
                    if r['rsi'] & 1 and 24 <= r['rdx'] <= 65536:
                        raw = memory(r['rdi'], r['rdx'])
                        item.update(message=raw.hex(), header=list(struct.unpack('<6I', raw[:24])))
                    emit('mach_trap_entry', item)
                if len(state['events']) > 512:
                    raise RuntimeError('context event cap reached')
            except Exception as error:
                state['errors'].append(repr(error))
                return True
            return False

    try:
        for text in ('set pagination off', 'set confirm off', 'set print thread-events off',
                     'handle all nostop noprint pass',
                     'handle SIGTRAP stop print nopass',
                     'handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass',
                     'handle SIGINT stop print nopass'):
            gdb.execute(text, to_string=True)
        raw = (root / 'stat').read_text()
        assert raw[raw.rindex(')') + 2:].split()[19] == config['starttime'], 'target changed'
        assert not (gdb.breakpoints() or []), 'unexpected existing breakpoint'
        state.update(pid=inferior.pid, starttime=config['starttime'], config=config)
        maps = (root / 'maps').read_text()
        for spec in config.get('validations', []):
            state['validations'].append(checked_image_site(inferior.pid, maps,
                spec['suffix'], spec['address'], spec['sha256'], memory, spec.get('aliases', [])))
        for guard in config.get('guards', []):
            assert memory(guard['address'], len(bytes.fromhex(guard['hex']))) == bytes.fromhex(guard['hex']), guard
        for name, address in config['sites'].items():
            permanent[name] = Entry(name, address)
        state['armed_unix_time'] = time.time()
        save()
        if config.get('fixture_go'):
            Path(config['fixture_go']).touch()
        resume = 'continue'
        while inferior.pid:
            gdb.execute(resume, to_string=True)
            if state['errors']:
                state['outcome'] = 'observer-error'
                break
            if not inferior.pid:
                break
            signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
            state['signals'].append(signo)
            if signo == 5:
                resume = 'signal SIGTRAP'
                continue
            state['outcome'] = 'bounded-stall' if signo == 2 else 'fault-observed'
            break
    except KeyboardInterrupt:
        state['outcome'] = 'bounded-stall'
    except Exception as error:
        state['errors'].append(repr(error))
        state['outcome'] = 'observer-error'
    finally:
        if inferior.pid:
            try:
                capture_threads('final_snapshot')
            except Exception as error:
                state['errors'].append('snapshot: ' + repr(error))
            for bp in gdb.breakpoints() or []:
                bp.enabled = False
            state['detach'] = gdb.execute('detach', to_string=True)
        state['pending_call_ids'] = list(pending)
        state['finished_unix_time'] = time.time()
        save()
        print('XSIM_CONTEXT_RESULT ' + json.dumps(dict(outcome=state['outcome'],
            errors=state['errors'], detach=state.get('detach'))), flush=True)


if __name__ == '__main__':
    import gdb
    run(gdb, json.loads(os.environ['XSIM_CONTEXT_CONFIG']))
