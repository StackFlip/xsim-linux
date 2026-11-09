"""Read-only x86-64 GDB observer for one FrontBoard bootstrap lifetime.

Global hardware sites are rotated in all-stop mode; Linux debug registers are
read back on every stop, including new threads. No inferior calls or writes.
"""
import json
from pathlib import Path

FRONTBOARD_SHA = '14faf5aed26f512dfee54de0a4c7b055060bdd75e84a0bd9ef3e05950ce5b99a'
RBS_SHA = 'dc488f5c6f09de666210a5fe3d34e9ccc843f79ddbf0ea1fecfa3b6dfe25db5c'
SITES = dict(constructor=0x559dc, enqueue=0x565ec, block=0x56639,
             manager_return=0x5664f, bootstrap=0x29338, recursive_return=0x29371,
             body=0x2a943, request=0x2ad0c, execute_call=0x2ae26,
             rbs_execute=0x30de0, rbs_connection=0x1bbab)


def configuration(identity):
    maps = [r.split(maxsplit=5) for r in identity['maps'].splitlines()]
    images = {}
    for name, suffix, sha in [('fb', '/FrontBoard', FRONTBOARD_SHA),
                              ('rbs', '/RunningBoardServices', RBS_SHA)]:
        paths = {r[5] for r in maps if len(r) == 6 and r[5].endswith(suffix)}
        if len(paths) != 1:
            raise ValueError('missing or ambiguous ' + suffix)
        images[name] = dict(suffix=paths.pop(), sha256=sha, fat_offset=16384)
    main_paths = {p: sha for p, sha in identity['images'].items() if p.endswith('/SpringBoard.app/SpringBoard')}
    if len(main_paths) != 1 or next(iter(main_paths.values())) != 'e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb':
        raise ValueError('unverified original SpringBoard image')
    main_path, main_sha = next(iter(main_paths.items()))
    return dict(main_image=dict(suffix=main_path, sha256=main_sha), cmdline_hex=identity['argv_hex'], pid=identity['pid'], starttime=str(identity['start_ticks']),
                images=images, sites={n: dict(image='rbs' if n.startswith('rbs_') else 'fb', vm=v)
                                     for n, v in SITES.items()}, bracket_seconds=180, total_seconds=900)


def render(config):
    # Source remains in tools/; generated wrapper is a reproducible artifact.
    return 'python\n__file__ = ' + repr(str(Path(__file__).resolve())) + '\nCONFIG = ' + repr(config) + '\n' + Path(__file__).read_text() + '\nrun(CONFIG)\nend\n'


def run(config):
    import ctypes
    import gdb
    import os
    import signal
    import sys
    import threading
    import time
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools.observer_mapped_image import checked_image_site

    inferior = gdb.selected_inferior()
    root = Path('/proc') / str(inferior.pid)
    active, events, coverage = {}, [], []
    state = dict(config=config, events=events, coverage=coverage, validations={}, outcome='setup')
    started = last = time.monotonic()
    done = threading.Event()
    event = None
    pending_signal = None
    manager = process = inner = worker = request = None
    libc = ctypes.CDLL(None, use_errno=True)
    libc.ptrace.restype = ctypes.c_long
    libc.ptrace.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]

    def emit(kind, row):
        print('XSIM_BOOTSTRAP_' + kind + ' ' + json.dumps(row), flush=True)

    def birth(path):
        return path.read_text().rsplit(')', 1)[1].split()[19]

    def lifetime():
        assert inferior.pid == config['pid'] and birth(root/'stat') == str(config['starttime']), 'target lifetime changed'
        if config.get('cmdline_hex'):
            assert (root/'cmdline').read_bytes().hex() == config['cmdline_hex'], 'target argv changed'

    def memory(address, size):
        assert 0 < size <= 256 and address > 0, 'invalid bounded read'
        rows = [r.split() for r in (root/'maps').read_text().splitlines()]
        assert any('r' in r[1] and int(r[0].split('-')[0], 16) <= address and
                   address + size <= int(r[0].split('-')[1], 16) for r in rows), 'read outside mapped region'
        return bytes(inferior.read_memory(address, size))

    def word(address, size=8):
        return int.from_bytes(memory(address, size), 'little')

    def fields():
        values = dict(manager=manager, process=process)
        for name, base, off, size in [('manager_lock',manager,0x48,4),('pending_set',manager,0x50,8),
                ('bootstrapping_set',manager,0x58,8),('handle',process,0x30,8),('identity',process,0x60,8),
                ('bootstrap_lock',process,0x7c,4),('recursive_lock_raw',process,0x70,8),('started',process,0x12a,1)]:
            if base:
                try:
                    raw = memory(base+off, size)
                    values[name] = raw.hex() if name == 'recursive_lock_raw' else int.from_bytes(raw, 'little')
                except Exception as error:
                    values[name] = dict(error=str(error))
        return values

    def regs():
        return {n: int(gdb.parse_and_eval('$'+n)) & ((1<<64)-1) for n in
                ('rip','rsp','rbp','rax','rbx','rdi','rsi','rdx','r12','r13','r14','r15')}

    def tid():
        thread = gdb.selected_thread()
        return [thread.ptid[1], birth(root/'task'/str(thread.ptid[1])/'stat')]

    def audit(reason):
        expected = {entry[1] for entry in active.values()}
        for thread in inferior.threads():
            if len(coverage) >= 4096:
                raise ValueError('bounded hardware-coverage record limit')
            linux_tid = thread.ptid[1]
            debug = []
            for index in (0,1,2,3,7):
                ctypes.set_errno(0)
                value = libc.ptrace(3, linux_tid, 848+index*8, 0)  # PEEKUSER, x86-64 struct user.u_debugreg
                if value == -1 and ctypes.get_errno():
                    raise OSError(ctypes.get_errno(), 'debug register read: '+os.strerror(ctypes.get_errno()))
                debug.append(value & ((1<<64)-1))
            enabled = {debug[i] for i in range(4) if (debug[4] >> (2*i)) & 3}
            row = dict(reason=reason, tid=linux_tid, starttime=birth(root/'task'/str(linux_tid)/'stat'),
                       addresses=debug[:4], dr7=debug[4], expected=sorted(expected), success=enabled == expected)
            coverage.append(row)
            emit('COVERAGE', row)
            assert row['success'], 'hardware coverage mismatch'

    def arm(name):
        assert len(active) < 4
        site = config['sites'][name]
        spec = config['images'][site['image']]
        rows = [r.split(maxsplit=5) for r in (root/'maps').read_text().splitlines()]
        row = next(r for r in rows if len(r)==6 and 'x' in r[1] and r[5].endswith(spec['suffix']))
        address = int(row[0].split('-')[0],16)-int(row[2],16)+spec.get('fat_offset',0)+site['vm']
        proof = checked_image_site(inferior.pid, (root/'maps').read_text(), spec['suffix'], address,
                                   spec['sha256'], memory, spec.get('aliases', []))
        proof['slide'] = address-site['vm']
        state['validations'][name] = proof
        bp = gdb.Breakpoint('*%#x'%address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        active[name] = (bp,address)

    def spend(name, additions=()):
        active.pop(name)[0].delete()
        for addition in additions:
            arm(addition)
        state['max_active'] = max(state.get('max_active',0),len(active))

    def snapshot():
        saved = gdb.selected_thread()
        rows = []
        threads = inferior.threads()
        # Explicit truncation is not described as a complete all-thread capture.
        for thread in threads[:256]:
            thread.switch()
            row = dict(thread=tid(), frames=[])
            try:
                frame = gdb.newest_frame()
                for _ in range(24):
                    if frame is None: break
                    row['frames'].append(dict(pc=int(frame.pc()), name=frame.name()))
                    frame = frame.older()
            except Exception as error:
                row['error'] = str(error)
            rows.append(row)
        if saved and saved.is_valid(): saved.switch()
        return dict(threads=rows, threads_total=len(threads), truncated=len(threads)>256, locks=fields())

    def stopped(value):
        nonlocal event
        event = value

    def new_thread(value):
        emit('NEW_THREAD', dict(tid=value.inferior_thread.ptid[1], policy='global hardware sites; readback at next all-stop'))

    def timer():
        while not done.wait(.1):
            if time.monotonic()-last >= config.get('bracket_seconds',180) or time.monotonic()-started >= config.get('total_seconds',900) or (config.get('stop_path') and Path(config['stop_path']).exists()):
                os.kill(os.getpid(), signal.SIGINT)
                return

    gdb.events.stop.connect(stopped)
    gdb.events.new_thread.connect(new_thread)
    try:
        for command in ('set pagination off','set confirm off','set breakpoint always-inserted on',
                        'handle all nostop noprint pass','handle SIGSEGV SIGBUS SIGILL SIGABRT SIGTRAP SIGINT stop print nopass'):
            gdb.execute(command, to_string=True)
        assert 'i386:x86-64' in gdb.selected_frame().architecture().name(), 'x86-64 observer only'
        lifetime()
        if config.get('main_image'):
            spec = config['main_image']
            row = next(r.split(maxsplit=5) for r in (root/'maps').read_text().splitlines() if 'x' in r.split()[1] and r.endswith(spec['suffix']))
            state['main_authentication'] = checked_image_site(inferior.pid, (root/'maps').read_text(), spec['suffix'], int(row[0].split('-')[0],16), spec['sha256'], memory)
        for name in ('constructor','enqueue','block','manager_return'): arm(name)
        state['max_active'] = 4
        emit('COVERAGE_PENDING', dict(reason='GDB programs hardware registers on resume', tids=[t.ptid[1] for t in inferior.threads()]))
        emit('ARMED', dict(pid=inferior.pid, validations=state['validations']))
        if config.get('go'): Path(config['go']).touch()
        threading.Thread(target=timer, daemon=True).start()
        resume = 'continue'
        while inferior.pid:
            if len(events) >= 256:
                state['outcome'] = 'capture-limit'
                break
            event = None
            pending_signal = None
            try:
                gdb.execute(resume, to_string=True)
            except KeyboardInterrupt:
                state['outcome'] = 'bounded-interrupt'
                break
            resume = 'continue'
            if not inferior.pid:
                state['outcome'] = 'target-exited'
                break
            lifetime()
            hits = [n for n,(bp,_) in active.items() if bp in getattr(event,'breakpoints',[])]
            if not hits:
                pending_signal = getattr(event, 'stop_signal', None)
                if pending_signal is None:
                    signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
                    pending_signal = {2:'SIGINT',4:'SIGILL',5:'SIGTRAP',6:'SIGABRT',7:'SIGBUS',11:'SIGSEGV'}.get(signo)
            # GDB removes/reinserts registers during its step-over internally;
            # always-inserted keeps the global set active at public stop events.
            audit('stop')
            if hits:
                name = hits[0]
                r = regs()
                current = tid()
                joined = True
                row = dict(name=name, monotonic=time.monotonic(), thread=current, registers=r)
                if name == 'constructor':
                    manager,process = r['rbx'],r['rax']
                    spend(name, ['bootstrap'])
                elif name == 'enqueue':
                    block = r['r12']
                    bm,bp = word(block+0x20),word(block+0x28)
                    joined = (bm,bp)==(manager,process)
                    row.update(queue=r['rdi'],wrapper=r['rsi'],inner_block=block,invoke=word(block+0x10),block_manager=bm,block_process=bp)
                    if joined: inner=block; spend(name)
                elif name == 'block':
                    block=r['rdi']
                    joined = block == inner and (word(block+0x20),word(block+0x28))==(manager,process)
                    if joined: worker=current; spend(name,['body'])
                elif name == 'manager_return':
                    joined = current == worker and r['rbx'] == inner and word(inner+0x20) == manager
                    if joined: spend(name,['recursive_return'])
                elif name in ('bootstrap','body'):
                    joined = current == worker and r['rdi'] == process
                    if joined: spend(name, ['request','execute_call'] if name=='body' else [])
                elif name == 'recursive_return':
                    joined = current == worker and r['r14'] == process
                    if joined: spend(name)
                elif name == 'request':
                    joined = current == worker
                    if joined: spend(name,['rbs_execute','rbs_connection'])
                elif name == 'execute_call':
                    joined = current == worker
                    if joined: request=r['rdi']; row['request']=request; spend(name)
                elif name == 'rbs_execute':
                    joined = current == worker and r['rdi'] == request
                    if joined: spend(name)
                elif name == 'rbs_connection':
                    joined = current == worker and r['rdx'] == request
                    if joined: spend(name); state['outcome']='rbs-connection-reached'
                row.update(joined=joined, fields=fields())
                events.append(row);emit('EVENT',row)
                if joined: last=time.monotonic()
                if state['outcome']=='rbs-connection-reached': break
                continue
            sig = pending_signal
            if sig == 'SIGINT':
                state['outcome']='bounded-interrupt';break
            events.append(dict(name=sig, monotonic=time.monotonic()))
            if sig == 'SIGTRAP':
                resume='signal SIGTRAP'
                continue
            if sig in ('SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
                state.update(outcome='fault-observed',detach_signal=sig);break
            raise RuntimeError('unclassified stop '+str(event))
    except Exception as error:
        state.update(outcome='observer-error',error=repr(error))
    finally:
        done.set()
        if inferior.pid:
            state['snapshot']=snapshot()
            for bp,_ in active.values(): bp.delete()
            active.clear()
            if pending_signal in ('SIGTRAP','SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
                state['detach_signal'] = pending_signal
            if state.get('detach_signal'):
                gdb.execute('handle '+state['detach_signal']+' stop print pass',to_string=True)
            state['detach']=gdb.execute('detach',to_string=True)
        gdb.events.stop.disconnect(stopped)
        gdb.events.new_thread.disconnect(new_thread)
        state['elapsed_seconds']=time.monotonic()-started
        emit('RESULT',state)
