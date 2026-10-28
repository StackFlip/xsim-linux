"""Authenticate the notify proxy, snapshot its current operation, then detach.

No continuation, breakpoints, inferior calls or register writes. Passive
controller samples delimit exec, wait and cleanup; each debugger run is bounded.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.observe_parent_unload import identity
from tools.observer_mapped_image import checked_image_site

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def expected_target(child):
    """Only the measured notification/container startup targets are admissible."""
    overlay = '/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-lsd-post-getattrlist-20261026-r54/overlay'
    targets = [
        (['xpcproxy_sim', 'com.apple.notifyd'], '/usr/libexec/xpcproxy_sim',
         '196575f63b6e79d56228f93f795c1b2e351d59de29625faefa044ec351fb8d36'),
        (['xpcproxy_sim', 'com.apple.containermanagerd.system'], '/usr/libexec/xpcproxy_sim',
         '196575f63b6e79d56228f93f795c1b2e351d59de29625faefa044ec351fb8d36'),
        ([overlay+'/usr/libexec/containermanagerd_system', '--runmode=privileged',
          '--user-container-mode=none', '--bundle-container-mode=per-user',
          '--bundle-container-owner=-', '--system-container-mode=per-user',
          '--system-container-owner=-'], '/usr/libexec/containermanagerd_system',
         '70b2d4aca8aa41e43ccbfe04ae149ed4323a82af7331f649288d335965a9eed4'),
        ([overlay+'/usr/libexec/lsd'], '/usr/libexec/lsd',
         'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'),
    ]
    if not any(child['argv'] == argv and child['image'].endswith('/RuntimeRoot'+suffix)
               and child['image_sha256'] == pin for argv, suffix, pin in targets):
        raise ValueError('expected an exact pinned startup service/argv/image')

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
    expected_target(child)
    if not config['parent']['image'].endswith('/RuntimeRoot/sbin/launchd_sim'):
        raise ValueError('expected the launchd_sim parent')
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
        raise ValueError('proxy/launchd_sim is outside the authenticated owner tree')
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


def observe(config):
    import gdb
    inferior = gdb.selected_inferior()
    state = dict(outcome='refused', threads=[], started_unix_time=time.time())
    def command(text):
        return gdb.execute(text, to_string=True)
    try:
        if inferior.pid != config['child']['pid']:
            raise ValueError('wrong target')
        state['authentication'] = authenticate(config, os.getpid())
        state['maps'] = Path('/proc', str(inferior.pid), 'maps').read_text()
        for thread in inferior.threads():
            thread.switch()
            values = {r: int(gdb.parse_and_eval('$'+r)) for r in
                      ('rip','rsp','rbp','rax','rdi','rsi','rdx','rcx','r8','r9','r10','r11','r12','r13','r14','r15')}
            row = next(l.split(maxsplit=5) for l in state['maps'].splitlines()
                       if int(l.split()[0].split('-')[0],16) <= values['rsp'] < int(l.split()[0].split('-')[1],16))
            size = min(8192, int(row[0].split('-')[1],16)-values['rsp'])
            state['threads'].append(dict(ptid=list(thread.ptid), registers=values,
                registers_text=command('info registers'), backtrace=command('bt 32'),
                instructions=command('x/16i $pc'),
                pc_bytes=bytes(inferior.read_memory(values['rip'],32)).hex(),
                stack=dict(address=values['rsp'], length=size,
                           hex=bytes(inferior.read_memory(values['rsp'],size)).hex())))
        authenticate(config, os.getpid())
        state['outcome'] = 'captured'
    except (Exception, KeyboardInterrupt) as error:
        state['error'] = repr(error)
    finally:
        if inferior.pid:
            try: state['detach'] = command('detach')
            except (Exception, KeyboardInterrupt) as error: state['detach_error'] = repr(error)
        state['finished_unix_time'] = time.time()
        Path(config['snapshot']).write_text(json.dumps(state,indent=2)+'\n')
        print('XSIM_NOTIFY_PROXY_RESULT '+json.dumps(dict(outcome=state['outcome'],detach=state.get('detach'))),flush=True)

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
    authenticate(config)
    config['pre_attach_linux_wait'] = {str(t.name): dict(syscall=(t/'syscall').read_text(), wchan=(t/'wchan').read_text()) for t in Path('/proc',str(config['child']['pid']),'task').iterdir()}
    args.output.mkdir(exist_ok=False)
    config['snapshot'] = str(args.output.resolve() / 'snapshot.json')
    bound_config = args.output.resolve() / 'capture-config.json'
    bound_config.write_text(json.dumps(config, indent=2)+'\n')
    argv = [args.gdb, '-q', '-nx', '-nh', '-batch', '-iex', 'set auto-load off',
            '-iex', 'set debuginfod enabled off', '-iex', 'set non-stop off',
            '-p', str(config['child']['pid']), '-x', str(Path(__file__).resolve())]
    started = time.time(); timed_out = False; killed = False
    env = dict(os.environ, XSIM_NOTIFY_PROXY_CONFIG=str(bound_config))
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
        observe(json.loads(Path(os.environ['XSIM_NOTIFY_PROXY_CONFIG']).read_text()))
    else:
        sys.exit(main())
