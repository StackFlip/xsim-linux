#!/usr/bin/env python3
"""Optional, single-stop kernel attestation service; never starts a lifecycle.

Use option() with destination.configuration(kernel_bridge=...) and authenticate
its provider with kernel_bridge=True. At successful copyin the server debugger
publishes witness.json in that private directory. A controller reads that NEW
witness and calls run_launchd(), supplying current original image paths. Both
observers share the destination's absolute main-phase deadline. The reader's
importable validate_kernel sends two synchronous, fresh challenge requests.

The held kmsg owns its translated destination reference (frozen ipc_kmsg.c:
2177-2188); active transit links own their next reference (ipc_port.h:96-108).
No reference is manufactured: all server threads stay stopped at copyin result.
Every request rechecks that frame, kmsg, chain, all references, owner and exact
name-table entry. Terminal identity says nothing about delivery of the request.

Files retain witness/requests/responses/reads/release and failure diagnostics;
only generated GDB code is temporary. No containers, owner search or old port
selector. run_launchd proves detach before requesting release. On cancellation
or expiry the holder interrupts only the exact registered reader debugger and
checks all target tracers before releasing; any failed cleanup stays unproved.
"""

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import signal
import socket
import struct
import tempfile
import time

from tools import observe_bootstrap_startup_destination as destination
from tools import observe_bootstrap_launchd_port as launchd_reader

FIELDS = {
    'space_table': ('struct ipc_space', 'is_table', 48),
    'space_table_size': ('struct ipc_space', 'is_table_size', 36),
    'entry_object': ('struct ipc_entry', 'ie_object', 0),
    'entry_bits': ('struct ipc_entry', 'ie_bits', 8),
}
DEPENDENCIES = ('tools/bootstrap_launchd_kernel_bridge.py',
                'tools/observe_bootstrap_launchd_port.py')
MAX_PACKET = 256 * 1024
MAX_REQUESTS = 4  # register, before, after, release; malformed requests end service
GEN_MASK, RECEIVE = 0xff000000, 0x20000
CLEANUP_SECONDS = 2.0


def option(directory, deadline):
    """Allocate a fresh private transport; keep it until both debuggers finish."""
    directory = Path(directory).absolute()
    if not math.isfinite(deadline) or not 0 < deadline-time.monotonic() <= 60:
        raise ValueError('shared absolute deadline <=60s required')
    if len(os.fsencode(directory/'kernel.sock')) >= 104:
        raise ValueError('use a short private temporary transport path')
    directory.mkdir(mode=0o700, exist_ok=False)
    return dict(directory=str(directory), nonce=secrets.token_hex(32), deadline=deadline)


def validate_option(value, authentication, deadline):
    path = Path(value['directory'])
    if (value['deadline'] != deadline or not path.is_absolute() or path.is_symlink()
            or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077
            or any(path.iterdir()) or len(value['nonce']) != 64):
        raise ValueError('fresh private bridge directory/deadline required')
    expected = {k: v[2] for k, v in FIELDS.items()}
    expected['entry_size'] = 24
    expected.update(entry_bits_size=4, entry_object_size=8, table_size_width=4)
    if any(authentication['layout'].get(k) != v for k, v in expected.items()):
        raise ValueError('authenticated bridge DWARF layout required')
    if authentication['kind'] == 'frozen-v89' and not authentication.get('kernel_bridge_layout'):
        raise ValueError('bridge source authentication required')


def saved(directory, name, value):
    destination.publish(Path(directory)/name, value)


def live_identity(identity):
    if not destination.same_identity(destination.thread_identity(identity['pid'], identity['tid']), identity):
        raise ValueError('process/thread lifetime changed')


def proc_state(identity, tracer):
    """Independently check every current task and its debugger, without discovery."""
    live_identity(identity)
    root = Path('/proc')/str(identity['pid'])
    threads = []
    for path in sorted((root/'task').iterdir()):
        if len(threads) >= 4096:
            raise ValueError('thread bound')
        fields = dict(s.split(':', 1) for s in (path/'status').read_text().splitlines() if ':' in s)
        if fields['State'].strip()[0] not in ('t', 'T') or int(fields['TracerPid']) != tracer:
            raise ValueError('lost all-thread debugger stop')
        threads.append(destination.thread_identity(identity['pid'], int(path.name)))
    with (root/'maps').open() as stream:
        maps = stream.read(4*1024*1024+1)
    if not threads or len(maps) > 4*1024*1024:
        raise ValueError('thread/maps bound')
    live_identity(identity)
    return dict(lifetime=identity, threads=threads, all_stopped=True,
                maps_sha256=hashlib.sha256(maps.encode()).hexdigest())


def detached(identity):
    live_identity(identity)
    tracers = [int(next(s.split()[1] for s in p.read_text().splitlines()
                        if s.startswith('TracerPid:')))
               for p in (Path('/proc')/str(identity['pid'])/'task').glob('*/status')]
    return dict(verified=bool(tracers) and not any(tracers), tracers=tracers,
                lifetime=identity)


def frame_send(sock, value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    if len(raw) > MAX_PACKET:
        raise ValueError('packet bound')
    sock.sendall(struct.pack('!I', len(raw))+raw)


def frame_receive(sock, deadline):
    def exact(n):
        data = bytearray()
        while len(data) < n:
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise ValueError('packet deadline expired')
            sock.settimeout(min(1.0, remaining))
            part = sock.recv(n-len(data))
            if not part:
                raise ValueError('truncated bridge packet')
            data.extend(part)
        return bytes(data)
    size = struct.unpack('!I', exact(4))[0]
    if not 0 < size <= MAX_PACKET:
        raise ValueError('packet bound')
    return json.loads(exact(size))


def envelope(phase, witness, witness_hash, selection_hash, state=None):
    return dict(schema='launchd-kernel-request-v1', phase=phase,
        request_id=secrets.token_hex(32), witness_sha256=witness_hash,
        selection_sha256=selection_hash, nonce=witness['nonce'], sequence=witness['sequence'],
        deadline=witness['deadline'], server=witness['server'], launchd=witness['launchd'],
        debugger=destination.thread_identity(os.getpid(), os.getpid()), stopped_state=state)


def exchange(witness, request):
    remaining = witness['deadline']-time.monotonic()
    if remaining <= 0:
        raise ValueError('bridge deadline expired')
    start = time.monotonic()
    directory = witness['bridge']['directory']
    saved(directory, 'client-'+request['phase']+'-request.json', request)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(remaining)
        sock.connect(str(Path(directory)/'kernel.sock'))
        peer = struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
        if peer != witness['bridge']['debugger']['pid']:
            raise ValueError('wrong server debugger transport peer')
        live_identity(witness['bridge']['debugger'])
        frame_send(sock, request)
        response = frame_receive(sock, witness['deadline'])
    saved(directory, 'client-'+request['phase']+'-response.json', response)
    if (response.get('request_sha256') != launchd_reader.digest(request)
            or response.get('request_id') != request['request_id']
            or not start <= response.get('checked_monotonic', -1) <= time.monotonic() < witness['deadline']):
        raise ValueError('cached/swapped/stale bridge response')
    if response.get('error'):
        raise ValueError('kernel bridge: '+response['error'])
    return response


def validate_kernel(phase, witness, witness_sha256, selection_sha256, stopped_state):
    """Reader callback: return ONLY the fresh synchronous kernel response."""
    if (phase not in ('before', 'after') or launchd_reader.digest(witness) != witness_sha256
            or witness['selection_sha256'] != selection_sha256):
        raise ValueError('invalid callback witness/hash/phase')
    request = envelope(phase, witness, witness_sha256, selection_sha256, stopped_state)
    return exchange(witness, request)


class HeldKernel:
    """All methods execute on the stopped server GDB thread; no inferior calls."""
    def __init__(self, config, result, reader, registers, current, state):
        self.config, self.result = config, result
        self.reader, self.registers, self.current, self.state = reader, registers, current, state
        self.snapshot = copy.deepcopy(result['snapshot'])
        self.baseline_state, self.baseline_regs = state(), registers()
        self.witness = None
        self.launchd_state = None
        self.seen, self.phase, self.debugger = set(), 'register', None
        self.record = result['kernel_bridge'] = dict(samples=[], requests=[], outcome='preparing')

    def sample(self):
        record = dict(started_monotonic=time.monotonic(), reads=[])
        self.record['samples'].append(record)
        try:
            if time.monotonic() >= self.config['deadline']:
                raise ValueError('kernel read deadline')
            root = Path(__file__).resolve().parents[1]
            if any(destination.sha(root/name) != pin for name, pin in self.config['source_pins'].items()):
                raise ValueError('observer source changed while held')
            state, regs = self.state(), self.registers()
            record.update(server_state=state, registers=regs)
            if state != self.baseline_state or regs != self.baseline_regs:
                raise ValueError('server stop/frame changed')
            if regs['pc'] != next(p['address'] for p in self.result['validations'] if p['role'] == 'result'):
                raise ValueError('not held at authenticated copyin-result site')
            selection, selection_hash = destination.read_handshake(self.config['selection_path'])
            if (selection_hash != self.result['acknowledgement']['selection_sha256']
                    or selection != self.snapshot['entry']['selection']):
                raise ValueError('selection changed while held')
            rr = self.reader()
            original = rr.memory.read
            # Memory's source callable is intentionally wrapped before any read.
            def read(address, size):
                row = dict(address=address, size=size)
                record['reads'].append(row)
                try:
                    raw = original(address, size)
                    row['hex'] = bytes(raw).hex()
                    return raw
                except Exception as error:
                    row['error'] = str(error)
                    raise
            rr.memory.read = read
            fresh = destination.result_snapshot(rr, regs, self.snapshot['entry'], lambda: self.current(rr))
            record['snapshot'] = fresh
            expected = {k: v for k, v in self.snapshot.items() if k != 'monotonic_ns'}
            actual = {k: v for k, v in fresh.items() if k != 'monotonic_ns'}
            if (actual != expected or fresh.get('identity') != 'paired-copyin-success'
                    or fresh.get('unavailable') or fresh['raw_result']):
                raise ValueError('kmsg/reference/chain/owner changed or unavailable')
            chain = fresh['destination_chain']
            terminal = chain['hops'][-1]
            if (chain['stop_reason'] != 'in-space' or not chain['terminal_holder']
                    or terminal['bits'] != 0x80000000):
                raise ValueError('terminal receive holder unavailable')
            owner = terminal['receiver']
            live_identity(owner['host'])
            entry = dict(space=terminal['receiver_space'], name=terminal['receive_name'])
            record['entry_evidence'] = entry
            entry['table'] = rr.field(entry['space'], 'space_table')
            entry['table_size'] = rr.field(entry['space'], 'space_table_size', 4)
            entry['index'] = entry['name'] >> 8
            entry['generation'] = (entry['name'] & 255) << 24
            entry['stride'] = rr.layout['entry_size']
            if not 0 < entry['index'] < entry['table_size'] <= 2**24 or not entry['table']:
                raise ValueError('entry table bounds')
            entry['address'] = entry['table']+entry['index']*entry['stride']
            entry['end'] = entry['table']+entry['table_size']*entry['stride']
            entry['object'] = rr.field(entry['address'], 'entry_object')
            entry['bits'] = rr.field(entry['address'], 'entry_bits', 4)
            entry['raw'] = rr.raw(entry['address'], entry['stride']).hex()
            if (entry['bits'] & GEN_MASK != entry['generation']
                    or entry['bits'] & 0x001f0000 not in (RECEIVE, RECEIVE | 0x10000)
                    or entry['object'] != terminal['address']):
                raise ValueError('entry generation/right/object mismatch')
            if self.witness and entry != self.record['samples'][0]['entry_evidence']:
                raise ValueError('entry bytes/bounds changed')
            if state != self.state() or regs != self.registers():
                raise ValueError('server stop lost during kernel reads')
            record['completed_monotonic'] = time.monotonic()
            if record['completed_monotonic'] >= self.config['deadline']:
                raise ValueError('kernel read deadline')
            return fresh, entry, state
        except Exception as error:
            record['error'] = str(error)
            raise

    def prepare(self):
        fresh, entry, state = self.sample()
        chain = fresh['destination_chain']
        terminal, owner = chain['hops'][-1], chain['terminal_holder']['receiver']
        w = dict(schema='launchd-terminal-witness-v1',
            selection_sha256=self.result['acknowledgement']['selection_sha256'],
            nonce=self.config['kernel_bridge']['nonce'], sequence=fresh['entry']['selection']['sequence'],
            created_monotonic=time.monotonic(), deadline=self.config['deadline'],
            server=self.config['server'], launchd=owner['host'],
            provider_sha256=self.config['authentication'].get('provider_sha256', 'authored-host-fixture'),
            server_sha256=self.config['authentication']['image_sha256'],
            terminal=dict(object=terminal['address'], space=terminal['receiver_space'],
                name=terminal['receive_name'], task=owner['task'], process=owner['process'],
                io_bits=terminal['bits'], refs=terminal['references']),
            owner={k: owner[k] for k in ('space_bits', 'active', 'ipc_active', 'audit',
                'task_space', 'dtape_task', 'process_dtask', 'namespace_pid', 'saved_pid',
                'eternal_id', 'process_eternal_id')},
            retained=dict(root_object=chain['root_address'], terminal_object=terminal['address'],
                          chain_sha256=launchd_reader.digest(chain)),
            bridge=dict(directory=self.config['kernel_bridge']['directory'],
                        debugger=destination.thread_identity(os.getpid(), os.getpid())),
            hold=dict(method='all-server-threads-stopped-before-copyin-epilogue',
                      registers=self.baseline_regs, server_state=state, kmsg=fresh['entry']['kmsg'],
                      header=fresh['header'], selection=fresh['entry']['selection'],
                      entry_evidence=entry))
        self.witness = copy.deepcopy(w)
        self.record.update(witness=w, witness_sha256=launchd_reader.digest(w), outcome='held')
        return w

    def request(self, request, peer):
        self.record['requests'].append(copy.deepcopy(request))
        w = self.witness
        if (time.monotonic() >= w['deadline'] or request.get('schema') != 'launchd-kernel-request-v1'
                or request.get('phase') not in (self.phase, 'release')
                or request.get('request_id') in self.seen
                or not launchd_reader.sha256_string(request.get('request_id'))
                or any(request.get(k) != v for k, v in dict(nonce=w['nonce'], sequence=w['sequence'],
                    deadline=w['deadline'], server=w['server'], launchd=w['launchd'],
                    witness_sha256=self.record['witness_sha256'],
                    selection_sha256=w['selection_sha256']).items())):
            raise ValueError('stale/duplicate/mismatched request or phase')
        self.seen.add(request['request_id'])
        if request['debugger']['pid'] != peer:
            raise ValueError('request debugger peer mismatch')
        live_identity(request['debugger'])
        if request['phase'] == 'register':
            if not detached(w['launchd'])['verified']:
                raise ValueError('launchd already traced before registration')
            self.debugger, self.phase = request['debugger'], 'before'
            return dict(registered=True)
        if request['phase'] == 'release':
            proof = detached(w['launchd'])
            self.record['launchd_detach'] = proof
            if not proof['verified']:
                raise ValueError('launchd detach unproved')
            complete = self.phase == 'release'
            self.phase = 'released'
            self.record['outcome'] = 'attested' if complete else 'released-unproved'
            return dict(released=True, detach=proof)
        if self.debugger is not None and self.debugger != request['debugger']:
            raise ValueError('reader debugger lifetime changed')
        self.debugger = request['debugger']
        state = proc_state(w['launchd'], peer)
        if state != request['stopped_state']:
            raise ValueError('launchd stop/lifetime/state mismatch')
        if self.launchd_state is not None and state != self.launchd_state:
            raise ValueError('launchd stopped state changed between phases')
        fresh, entry, server_state = self.sample()
        if state != proc_state(w['launchd'], peer):
            raise ValueError('launchd stop changed during kernel reads')
        self.launchd_state = copy.deepcopy(state)
        self.phase = 'after' if self.phase == 'before' else 'release'
        return dict(schema='launchd-terminal-attestation-v1', phase=request['phase'],
            witness_sha256=self.record['witness_sha256'], selection_sha256=w['selection_sha256'],
            nonce=w['nonce'], sequence=w['sequence'], server=w['server'], launchd=w['launchd'],
            terminal=w['terminal'], owner=w['owner'], retained=w['retained'], deadline=w['deadline'],
            server_stopped=True, reference_retained=True,
            launchd_state_sha256=launchd_reader.digest(state),
            entry=dict(space=entry['space'], name=entry['name'], object=entry['object'], receive_right=True),
            entry_evidence=entry, server_state=server_state,
            kernel_sample_index=len(self.record['samples'])-1,
            kernel_reads=self.record['samples'][-1]['reads'])

    def cleanup(self):
        """Only the registered reader debugger is signalled, never its inferior."""
        w = self.witness
        if not w:
            return
        actions = self.record['cleanup_actions'] = []
        for sig, budget in ((None, 0), (signal.SIGINT, 1), (signal.SIGKILL, 1)):
            try:
                proof = detached(w['launchd'])
                self.record['launchd_detach'] = proof
                if proof['verified']:
                    return
                if not self.debugger:
                    raise ValueError('launchd has an unregistered tracer')
                live_identity(self.debugger)
                if sig:
                    os.kill(self.debugger['pid'], sig)
                    actions.append(dict(debugger=self.debugger, signal=int(sig)))
                until = time.monotonic()+budget
                while time.monotonic() < until:
                    proof = detached(w['launchd'])
                    self.record['launchd_detach'] = proof
                    if proof['verified']:
                        return
                    time.sleep(.02)
            except (OSError, ValueError) as error:
                actions.append(dict(error=str(error)))
        self.record.update(outcome='cleanup-unproved', error='launchd detach could not be proved')
        # Do not resume the server beneath a still-attached reader. A future
        # controller must reconcile this explicit stopped failure, never treat
        # it as permission to continue its lifecycle.
        live_identity(self.config['server'])
        os.kill(self.config['server']['pid'], signal.SIGSTOP)
        self.record['server_stop_queued'] = True


def hold(config, result, reader, registers, current):
    """Called ONLY from the matched successful-copyin stop; never resumes GDB."""
    session = launchd_reader.GDBSession()
    kernel = HeldKernel(config, result, reader, registers, current,
                        lambda: session.state(config['server']))
    directory = Path(config['kernel_bridge']['directory'])
    try:
        witness = kernel.prepare()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(directory/'kernel.sock'))
            listener.listen(1)
            listener.settimeout(.05)
            saved(directory, 'witness.json', dict(witness=witness,
                  witness_sha256=kernel.record['witness_sha256']))
            for number in range(MAX_REQUESTS):
                while True:
                    if time.monotonic() >= config['deadline'] or Path(config['stop_path']).exists():
                        raise ValueError('bridge cancelled or deadline expired')
                    try:
                        conn, _ = listener.accept()
                        break
                    except socket.timeout:
                        pass
                with conn:
                    conn.settimeout(min(1.0, max(.001, config['deadline']-time.monotonic())))
                    request = None
                    try:
                        request = frame_receive(conn, config['deadline'])
                        saved(directory, 'server-request-%d.json' % number, request)
                        peer = struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
                        response = kernel.request(request, peer)
                    except Exception as error:
                        response = dict(error=str(error))
                    response.update(request_sha256=launchd_reader.digest(request),
                                    request_id=(request or {}).get('request_id'), checked_monotonic=time.monotonic())
                    saved(directory, 'server-response-%d.json' % number, response)
                    frame_send(conn, response)
                    if response.get('error'):
                        raise ValueError(response['error'])
                    if kernel.phase == 'released':
                        break
    except (Exception, KeyboardInterrupt) as error:
        kernel.record.update(outcome='unproved', error=str(error))
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        kernel.cleanup()
        saved(directory, 'holder-result.json', kernel.record)


def render(config, source_root=None):
    """Register the owned debugger before it can attach; use the reader unchanged."""
    script = launchd_reader.render(config, 'tools.bootstrap_launchd_kernel_bridge', source_root)
    registration = ('from tools.bootstrap_launchd_kernel_bridge import exchange,envelope\n'
        'exchange('+repr(config['witness'])+',envelope("register",'+repr(config['witness'])+','+
        repr(config['witness_sha256'])+','+repr(config['selection_sha256'])+'))\n')
    return script.replace('print("XSIM_LAUNCHD_PORT ', registration+'print("XSIM_LAUNCHD_PORT ', 1)


def run_launchd(witness_packet, image_paths, output, debugger='gdb'):
    """Narrow explicit reader supervisor, to be called by a future controller.

    Supply the just-published witness, current image paths and a new evidence
    directory. No discovery, lifecycle, clock reset or historical selector.
    Caller joins this helper AND the destination observer before target cleanup.
    """
    w, wh = witness_packet['witness'], witness_packet['witness_sha256']
    if launchd_reader.digest(w) != wh:
        raise ValueError('witness packet hash mismatch')
    config = launchd_reader.configuration(w, wh, w['selection_sha256'], w['launchd'], image_paths, w['deadline'])
    output = Path(output)
    output.mkdir(exist_ok=False)
    saved(output, 'configuration.json', config)
    script = render(config)
    record = dict(script_sha256=hashlib.sha256(script.encode()).hexdigest())
    try:
        with tempfile.TemporaryDirectory(prefix='launchd-kernel-reader-') as temporary:
            path = Path(temporary)/'reader.gdb'
            path.write_text(script)
            record.update(destination.controlled_debugger([debugger, '-nx', '-q', '-batch', '-x', str(path)],
                Path(w['bridge']['directory'])/'cancel-reader', max(.001, w['deadline']-time.monotonic()),
                output/'stdout', output/'stderr'))
        rows = [json.loads(line.split(' ', 1)[1]) for line in (output/'stdout').read_text().splitlines()
                if line.startswith('XSIM_LAUNCHD_PORT ')]
        if len(rows) != 1:
            raise ValueError('missing/ambiguous reader result')
        saved(output, 'result.json', rows[0])
        record['detach'] = detached(w['launchd'])
        if (not record['detach']['verified'] or record['exit_code']
                or rows[0].get('detach', {}).get('verified') is not True
                or 'forced-kill' in record['end_reason']):
            raise ValueError('reader completion/detach unproved')
        record['release'] = exchange(w, envelope('release', w, wh, w['selection_sha256']))
        return rows[0], record
    except (Exception, KeyboardInterrupt) as error:
        record['error'] = str(error)
        raise
    finally:
        # Even a rejected reader result can release its hold once the actual
        # owned reader is detached. Expiry falls to the holder's bounded cleanup.
        if 'release' not in record and time.monotonic() < w['deadline']:
            try:
                record['detach'] = detached(w['launchd'])
                if record['detach']['verified']:
                    record['release'] = exchange(w, envelope('release', w, wh, w['selection_sha256']))
            except (Exception, KeyboardInterrupt) as error:
                record['release_error'] = str(error)
        saved(output, 'command.json', record)
