"""Read one pending launchctl header at an attachment stop, then detach.

No breakpoint, inferior call, register write, fork following or continuation.
The controller supplies a fresh same-run log offset and authenticated identities.
This module supplies no original runner, authority or readiness gate.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.observe_parent_unload import identity
from tools.observer_mapped_image import checked_image_site

MAX_LOG_BYTES = 8 << 20
MAX_STACK_BYTES = 4096


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def pending(config):
    """Refuse a changed/completed call; discover its pointer only from this log."""
    child = config['child']; pid = child['pid']; dpid = config['darwin_pid']
    tid = config['tid']; dtid = config['darwin_tid']
    with Path(config['log']).open('rb') as stream:
        st = os.fstat(stream.fileno())
        if [st.st_dev, st.st_ino] != config['log_identity']:
            raise ValueError('same-run log backing changed')
        stream.seek(config['call_offset'])
        raw = stream.read(MAX_LOG_BYTES + 1)
    if len(raw) > MAX_LOG_BYTES or not raw.endswith(b'\n'):
        raise ValueError('log exceeds bound or has an incomplete final line')
    lines = raw.decode().splitlines()
    expected = ('Received call #38 (dserver_callnum_mach_msg_overwrite) '
                f'from PID {pid} ({dpid}), TID {tid} ({dtid})')
    if not lines or not lines[0].endswith(expected) or sha_line(lines[0]) != config['call_sha256']:
        raise ValueError('call offset/hash/identity mismatch')
    when = float(lines[0].split(']', 1)[0][1:])
    if not config['run_started_unix_time'] <= when <= time.time():
        raise ValueError('call is outside this run')
    tag = f'[P:{pid}({dpid})][T:{tid}({dtid})]'
    actor = [line for line in lines[1:] if tag in line]
    # Any later entry on this thread, including an interrupt, invalidates the join.
    if any(re.search(rf'Received call #.*from PID {pid} \({dpid}\), TID {tid} \({dtid}\)$', l)
           for l in lines[1:]) or any('Replying to call #' in l for l in actor):
        raise ValueError('call completed or another call entered')
    reads = [re.search(r'Successfully read (\d+) byte\(s\) at (0x[0-9a-fA-F]+)', l)
             for l in actor if 'Successfully read' in l]
    if len(reads) != 2 or any(m is None for m in reads):
        raise ValueError('missing or ambiguous header/body reads')
    sizes = [int(m[1]) for m in reads]; addresses = [int(m[2], 16) for m in reads]
    if sizes != [24, 0] or addresses[1] != addresses[0] + 24:
        raise ValueError('expected exactly 24 header bytes and zero body bytes')
    receiver = config['parent']; rdpid = config['receiver_darwin_pid']
    if not any(re.search(rf'sending kmsg 0x[0-9a-f]+ to pid {rdpid}$', l) for l in actor):
        raise ValueError('destination task join absent')
    channels = {int(m[1]) for l in actor if (m := re.search(
        rf'\[KQ:(\d+):\[P:{receiver["pid"]}\({rdpid}\)\]\]', l))}
    if len(channels) != 1:
        raise ValueError('destination channel join absent or ambiguous')
    return dict(address=addresses[0], bytes=24, call=lines[0], call_offset=config['call_offset'],
                call_sha256=config['call_sha256'], log_identity=config['log_identity'],
                destination_pid=receiver['pid'], destination_darwin_pid=rdpid,
                channel=channels.pop(), log_bytes_checked=len(raw), log_sha256=hashlib.sha256(raw).hexdigest())


def sha_line(line):
    return hashlib.sha256((line + '\n').encode()).hexdigest()


def authenticate(config, tracer=0):
    """Reuse the nested owner contract and its mapped-inode/mount resolution."""
    child = config['child']
    if config.get('synthetic_only') is True:
        # Portable host qualification has no Darling owner tree.
        p = Path('/proc') / str(child['pid'])
        result = identity(child['pid'], child['start'])
        if result['ppid'] != child['ppid'] or result['state'] in ('Z', 'X'):
            raise ValueError('fixture lifetime changed')
        if (p / 'cmdline').read_bytes().split(b'\0')[:-1] != [a.encode() for a in child['argv']]:
            raise ValueError('fixture argv changed')
        if sha(p / 'exe') != child['image_sha256'] or (p / 'exe').read_bytes()[:4] != b'\x7fELF':
            raise ValueError('fixture must be the pinned synthetic ELF')
        if {int(next(l.split()[1] for l in (t / 'status').read_text().splitlines()
                     if l.startswith('TracerPid:'))) for t in (p / 'task').iterdir()} != {tracer}:
            raise ValueError('fixture tracer mismatch')
        return dict(synthetic_only=True, identity=result)
    binding = config['owner_auth']
    if sha(binding['path']) != binding['sha256']:
        raise ValueError('nested owner authenticator changed')
    spec = importlib.util.spec_from_file_location('launchctl_owner_auth', binding['path'])
    auth = importlib.util.module_from_spec(spec); spec.loader.exec_module(auth)
    context = config['owner_context']
    if sha(context['path']) != context['sha256']:
        raise ValueError('owner context changed')
    owner = json.loads(Path(context['path']).read_text())
    if (not child['image'].endswith('/RuntimeRoot/bin/launchctl') or
            not config['parent']['image'].endswith('/RuntimeRoot/sbin/launchd_sim') or
            child['argv'][-2:] != ['start', 'com.apple.lsd']):
        raise ValueError('expected the original launchctl request and launchd_sim parent')
    # The requester may exit while its spawned launchctl remains blocked.
    # Authenticate the live server/init ancestry, not that retired helper tree.
    if owner['schema'] != 'nested-helper-owner-v1' or owner['owner'] != 'xsim-bootstrap':
        raise ValueError('wrong owner contract')
    if sha(owner['startup']) != owner['startup_sha256']:
        raise ValueError('server startup receipt changed')
    receipt = json.loads(Path(owner['startup']).read_text())
    roles = owner['roles']
    if (receipt['owner'] != owner['owner'] or receipt['prefix'] != owner['prefix'] or
            receipt['server'] != roles['server'] or
            receipt['provider_snapshot_sha256'] != owner['provider_snapshot_sha256'] or
            Path(owner['prefix'], '.init.pid').read_text().strip() != str(roles['server']['pid'])):
        raise ValueError('wrong server/startup receipt or prefix')
    observer = auth.process_identity(owner['observer']['pid'], owner['observer']['start'])
    view = owner['observer']['namespaces']
    if (observer['state'] in ('Z', 'X') or
            auth._namespace_links(owner['observer']['pid'], Path('/proc')) != view or
            any(os.readlink('/proc/self/ns/'+n) != view[n] for n in ('pid', 'mnt'))):
        raise ValueError('observer lifetime/namespace changed')
    if tracer and (tracer != os.getpid() or sha('/proc/self/exe') != owner['debugger']['sha256'] or
                   os.readlink('/proc/self/exe') != owner['debugger']['path']):
        raise ValueError('unauthenticated debugger tracer')
    server = auth._stable_member(roles['server'])
    init = auth._stable_member(roles['init'])
    if (server['namespaces'] != receipt['namespaces'] or server['namespaces']['pid'] != view['pid'] or
            server['nspid'] != [str(server['pid'])] or
            init['namespaces']['pid'] == server['namespaces']['pid'] or
            init['namespaces']['mnt'] != server['namespaces']['mnt'] or
            init['nspid'] != [str(init['pid']), '1'] or init['ppid'] != server['pid']):
        raise ValueError('foreign server/init ancestry or namespace')
    parent = auth._stable_member(config['parent'])
    target = auth._stable_member(child, tracer)
    if target['ppid'] != parent['pid'] or parent['ppid'] != init['pid']:
        raise ValueError('launchctl/launchd_sim is outside the authenticated owner tree')
    for predecessor, member in ((server, init), (init, parent), (parent, target)):
        if int(member['start']) < int(predecessor['start']):
            raise ValueError('member predates its parent')
    for member in (server, init, parent, target):
        if (member['root'] != owner['root'] or member['root'] != receipt['root'] or
                (member is not server and member['namespaces'] != init['namespaces'])):
            raise ValueError('foreign nested target view')
        rows = [l.split() for l in Path('/proc', str(member['pid']), 'mountinfo').read_text().splitlines()
                if l.split()[4] == owner['overlay']['mountpoint']]
        if len(rows) != 1:
            raise ValueError('missing or ambiguous prefix mount')
        row = rows[0]; i = row.index('-')
        opts = dict(v.split('=', 1) for v in row[i+3].split(',') if '=' in v)
        if row[i+1] != 'overlay' or owner['overlay']['upperdir'] != owner['prefix'] or any(opts.get(k) != owner['overlay'][k]
                                      for k in ('lowerdir', 'upperdir', 'workdir')):
            raise ValueError('foreign prefix backing')
        # Our init belongs to the prefix. Apple images resolve to the separate
        # read-only runtime; _stable_member already checks their mapped backing
        # inode, image hash and live bytes through checked_image_site.
        if member is init and member['image']['mapping'].split(maxsplit=5)[3] != '%02x:%02x' % tuple(map(int, row[2].split(':'))):
            raise ValueError('mapped image outside prefix mount')
    if target['nspid'] != [str(child['pid']), str(config['darwin_pid'])] or parent['nspid'] != [str(parent['pid']), str(config['receiver_darwin_pid'])]:
        raise ValueError('nested PID translation changed')
    if sha(context['path']) != context['sha256']:
        raise ValueError('owner context changed during authentication')
    proof = dict(members=dict(server=server, init=init), startup_sha256=owner['startup_sha256'],
                 owner_context_sha256=context['sha256'], retired_helper_required=False)
    return dict(owner=proof, parent=parent, child=target)


def wait_sample(config, stopped=False):
    root = Path('/proc', str(config['child']['pid']), 'task', str(config['tid']))
    syscall = (root / 'syscall').read_text()
    if not stopped and not config.get('synthetic_only') and syscall.split()[0] != '47':
        raise ValueError('child is not sampled in the pending recvmsg wait')
    return dict(syscall=syscall, wchan=(root / 'wchan').read_text(), unix_time=time.time())


def observe(config):
    import gdb
    inferior = gdb.selected_inferior()
    state = dict(schema='launchctl-pending-header-v1', outcome='observer-error',
                 observation_point='attachment stop after Mach entry, during pending transport',
                 entry_bytes_captured=False, started_unix_time=time.time(), config=config)
    def command(text):
        return gdb.execute(text, to_string=True)
    try:
        if sha(__file__) != config['source_sha256'] or inferior.pid != config['child']['pid']:
            raise ValueError('observer bytes or inferior changed')
        command('set pagination off'); command('set confirm off')
        command('handle all nostop noprint pass')
        # No software breakpoints or single steps exist in this observer.
        command('handle SIGTRAP SIGSEGV SIGBUS SIGILL SIGABRT stop print pass')
        if gdb.breakpoints():
            raise ValueError('capture requires zero breakpoints')
        state['authentication'] = authenticate(config, os.getpid())
        before = pending(config)
        state['stopped_linux_wait'] = wait_sample(config, stopped=True)
        thread = next(t for t in inferior.threads() if t.ptid[1] == config['tid'])
        thread.switch()
        state['thread'] = list(thread.ptid)
        p = Path('/proc') / str(inferior.pid)
        state['maps'] = (p / 'maps').read_text()
        row = next(l.split(maxsplit=5) for l in state['maps'].splitlines()
                   if len(l.split(maxsplit=5)) == 6 and l.split(maxsplit=5)[5] == config['child']['image'] and 'x' in l.split()[1])
        state['image'] = checked_image_site(inferior.pid, state['maps'], row[5],
            int(row[0].split('-')[0], 16), config['child']['image_sha256'], inferior.read_memory)
        state['snapshot_unix_time'] = time.time()
        wire = bytes(inferior.read_memory(before['address'], 24))
        if len(wire) != 24:
            raise ValueError('short header read')
        state['header'] = dict(address=before['address'], length=24, hex=wire.hex(),
                               scope='bytes at stopped pending-call buffer; not entry-time bytes')
        state['registers'] = command('info registers')
        state['backtrace'] = command('bt 24')
        state['register_values'] = {r: int(gdb.parse_and_eval('$'+r)) for r in ('rip', 'rsp', 'rbp')}
        stack = state['register_values']['rsp']
        end = next(int(l.split()[0].split('-')[1], 16) for l in state['maps'].splitlines()
                   if int(l.split()[0].split('-')[0], 16) <= stack < int(l.split()[0].split('-')[1], 16) and 'r' in l.split()[1])
        size = min(MAX_STACK_BYTES, end - stack)
        state['stack'] = dict(address=stack, length=size, hex=bytes(inferior.read_memory(stack, size)).hex())
        after = pending(config)
        if any(before[k] != after[k] for k in ('address', 'call_sha256', 'log_identity', 'destination_pid', 'channel')):
            raise ValueError('outstanding call changed during capture')
        state['pending_before'] = before; state['pending_after'] = after
        authenticate(config, os.getpid())
        state['outcome'] = 'captured'
    except (Exception, KeyboardInterrupt) as error:
        state['error'] = repr(error)
    finally:
        if inferior.pid:
            try:
                state['detach'] = command('detach')
            except (Exception, KeyboardInterrupt) as error:
                state['detach_error'] = repr(error)
        state['finished_unix_time'] = time.time()
        Path(config['snapshot']).write_text(json.dumps(state, indent=2)+'\n')
        print('XSIM_MACH_HEADER_RESULT '+json.dumps(dict(outcome=state['outcome'], detach=state.get('detach'))), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--gdb', required=True)
    parser.add_argument('--gdb-sha256', required=True)
    parser.add_argument('--seconds', type=float, default=8)
    args = parser.parse_args()
    if not 0 < args.seconds <= 15 or sha(args.gdb) != args.gdb_sha256:
        raise ValueError('invalid debugger pin or bound')
    config = json.loads(args.config.read_text())
    if sha(__file__) != config['source_sha256']:
        raise ValueError('source changed')
    authenticate(config); pending(config)
    config['pre_attach_linux_wait'] = wait_sample(config)
    args.output.mkdir(exist_ok=False)
    config['snapshot'] = str(args.output.resolve() / 'snapshot.json')
    bound_config = args.output.resolve() / 'capture-config.json'
    bound_config.write_text(json.dumps(config, indent=2)+'\n')
    argv = [args.gdb, '-q', '-nx', '-nh', '-batch', '-iex', 'set auto-load off',
            '-iex', 'set debuginfod enabled off', '-iex', 'set non-stop off',
            '-p', str(config['child']['pid']), '-x', str(Path(__file__).resolve())]
    started = time.time(); timed_out = False; killed = False
    env = dict(os.environ, XSIM_MACH_HEADER_CONFIG=str(bound_config))
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        stdout, stderr = process.communicate(timeout=args.seconds)
    except subprocess.TimeoutExpired:
        timed_out = True; process.send_signal(signal.SIGINT)
        try:
            stdout, stderr = process.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            killed = True; process.kill(); stdout, stderr = process.communicate(timeout=2)
    (args.output / 'gdb.stdout').write_text(stdout); (args.output / 'gdb.stderr').write_text(stderr)
    # Read only. Never send SIGCONT or another signal to an original target.
    tracers = []
    p = Path('/proc') / str(config['child']['pid'])
    try:
        identity(config['child']['pid'], config['child']['start'])
        tracers = [l for t in (p/'task').iterdir() for l in (t/'status').read_text().splitlines()
                   if l.startswith('TracerPid:') and l.split()[1] != '0']
    except FileNotFoundError:
        pass
    snapshot = Path(config['snapshot'])
    ok = (not timed_out and process.returncode == 0 and not tracers and snapshot.exists()
          and json.loads(snapshot.read_text())['outcome'] == 'captured'
          and 'detached' in json.loads(snapshot.read_text()).get('detach', '').lower())
    receipt = dict(command=argv, config_sha256=sha(bound_config), source_sha256=sha(__file__),
        input_config=str(args.config.resolve()), input_config_sha256=sha(args.config),
        gdb_sha256=sha(args.gdb), exit_code=process.returncode, successful=ok,
        timed_out=timed_out, debugger_killed=killed, remaining_tracers=tracers,
        started_unix_time=started, finished_unix_time=time.time(), elapsed_seconds=time.time()-started,
        stdout_sha256=sha(args.output/'gdb.stdout'), stderr_sha256=sha(args.output/'gdb.stderr'))
    (args.output/'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
    return 0 if ok else 1


if __name__ == '__main__':
    if 'gdb' in sys.modules:
        observe(json.loads(Path(os.environ['XSIM_MACH_HEADER_CONFIG']).read_text()))
    else:
        sys.exit(main())
