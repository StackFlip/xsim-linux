#!/usr/bin/env python3
"""Recreate stopped containers with bind sources rewritten or a reaping init.

Usage:
    python3 tools/recreate_container_mounts.py [--map OLD=NEW] [--init] --evidence DIR
        [--tag TAG] [--repo REPO] [--backup-suffix SUFFIX]
        [--check-path PATH --check-size BYTES]
        [--dry-run | --preflight] NAME...

Docker cannot change a bind source on an existing container, so for each NAME
this tool:

1. saves `docker inspect` and `docker container diff` into DIR;
2. `docker commit`s the container to REPO/NAME:TAG, keeping its writable layer;
3. renames the old container to NAME+SUFFIX (it is never deleted);
4. `docker create`s NAME from the committed image with the original Config and
   HostConfig, changing bind sources under OLD to NEW and enabling Docker's
   reaping init when --init is supplied;
5. verifies: the inspect diff old/new holds only the rewritten sources plus
   the requested Init change, ids, timestamps, image and state; then `docker
   start`, every path in the old container's diff is present (deleted paths
   stay absent), CHECK_PATH has
   CHECK_SIZE bytes, and `docker stop`.

Before anything mutates, every container is planned: a running container is
skipped and reported, and a config field this tool cannot reproduce through
`docker create` refuses the whole run. A failed commit, rename or create stops
the run; when create fails the old name is restored. A failed verification
stops the remaining containers and rolls nothing back.

--dry-run prints the exact commands and changes nothing. --preflight creates
NAME-recreate-preflight from the ORIGINAL image with the same flags, diffs its
inspect against the original and removes it, without commit or rename.

Every command, exit code, output and elapsed time goes to DIR/run-log.jsonl
(preflight-log.jsonl for --preflight); the per-container outcome goes to
DIR/result.json (preflight.json).
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time


class Unsupported(ValueError):
    """A container setting this tool cannot reproduce faithfully."""


class StepFailed(RuntimeError):
    pass


EMPTY = (None, '', 0, False, [], {})


def parse_mapping(items):
    mapping = []
    for item in items:
        old, sep, new = item.partition('=')
        if not sep or not old.startswith('/') or not new.startswith('/'):
            raise ValueError(f'--map needs absolute OLD=NEW, got {item!r}')
        mapping.append((old.rstrip('/') or '/', new.rstrip('/') or '/'))
    return mapping


def map_source(source, mapping):
    for old, new in mapping:
        if source == old or source.startswith(old + '/'):
            return new + source[len(old):]
    return source


def map_bind_spec(spec, mapping):
    source, sep, rest = spec.partition(':')
    return map_source(source, mapping) + sep + rest if source.startswith('/') else spec


def affected(inspect, mapping):
    host = inspect['HostConfig']
    sources = [m.get('Source', '') for m in host.get('Mounts') or []]
    sources += [b.partition(':')[0] for b in host.get('Binds') or []]
    return [s for s in sources if map_source(s, mapping) != s]


def _csv_value(value):
    value = str(value)
    if ',' in value or '"' in value:
        raise Unsupported(f'mount value needs CSV quoting: {value!r}')
    return value


def mount_arg(mount, mapping):
    known = {'Type', 'Source', 'Target', 'ReadOnly', 'Consistency',
             'BindOptions', 'VolumeOptions', 'TmpfsOptions'}
    extra = set(mount) - known
    if extra:
        raise Unsupported(f'mount keys {sorted(extra)}')
    kind = mount['Type']
    if kind not in ('bind', 'volume', 'tmpfs'):
        raise Unsupported(f'mount type {kind}')
    parts = [f'type={kind}']
    source = mount.get('Source', '')
    if kind == 'bind':
        source = map_source(source, mapping)
    if source:
        parts.append('source=' + _csv_value(source))
    parts.append('target=' + _csv_value(mount['Target']))
    if mount.get('ReadOnly'):
        parts.append('readonly')
    if mount.get('Consistency'):
        parts.append('consistency=' + _csv_value(mount['Consistency']))
    bind = dict(mount.get('BindOptions') or {})
    if bind.pop('Propagation', ''):
        parts.append('bind-propagation=' + _csv_value(mount['BindOptions']['Propagation']))
    if bind.pop('NonRecursive', False):
        parts.append('bind-recursive=disabled')
    volume = dict(mount.get('VolumeOptions') or {})
    if volume.pop('NoCopy', False):
        parts.append('volume-nocopy')
    for key, value in sorted((volume.pop('Labels', None) or {}).items()):
        parts.append(f'volume-label={_csv_value(key)}={_csv_value(value)}')
    if volume.pop('Subpath', ''):
        parts.append('volume-subpath=' + _csv_value(mount['VolumeOptions']['Subpath']))
    driver = volume.pop('DriverConfig', None) or {}
    if driver.get('Name'):
        parts.append('volume-driver=' + _csv_value(driver['Name']))
    for key, value in sorted((driver.get('Options') or {}).items()):
        parts.append(f'volume-opt={_csv_value(key)}={_csv_value(value)}')
    tmpfs = dict(mount.get('TmpfsOptions') or {})
    if tmpfs.pop('SizeBytes', 0):
        parts.append(f"tmpfs-size={mount['TmpfsOptions']['SizeBytes']}")
    if tmpfs.pop('Mode', 0):
        parts.append(f"tmpfs-mode={mount['TmpfsOptions']['Mode']:o}")
    leftover = {k: v for k, v in {**bind, **volume, **tmpfs}.items() if v not in EMPTY}
    if leftover:
        raise Unsupported(f'mount options {sorted(leftover)}')
    return ','.join(parts)


# HostConfig keys reproduced below, plus keys that are derived or irrelevant
# to a stopped container's identity (verified by the inspect diff instead).
HOST_HANDLED = {
    'Binds', 'Mounts', 'Tmpfs', 'NetworkMode', 'PortBindings', 'PublishAllPorts',
    'RestartPolicy', 'AutoRemove', 'CapAdd', 'CapDrop', 'Privileged', 'SecurityOpt',
    'Devices', 'DeviceCgroupRules', 'IpcMode', 'PidMode', 'CgroupnsMode', 'UTSMode',
    'UsernsMode', 'ShmSize', 'Ulimits', 'Init', 'ExtraHosts', 'Sysctls', 'Dns',
    'DnsOptions', 'DnsSearch', 'GroupAdd', 'OomScoreAdj', 'ReadonlyRootfs', 'Runtime',
    'LogConfig', 'CgroupParent', 'Memory', 'MemorySwap', 'MemoryReservation',
    'CpuShares', 'CpusetCpus', 'CpusetMems', 'NanoCpus', 'PidsLimit',
    'ContainerIDFile', 'ConsoleSize', 'MaskedPaths', 'ReadonlyPaths',
}
CONFIG_HANDLED = {
    'Hostname', 'Domainname', 'User', 'Env', 'Cmd', 'Entrypoint', 'WorkingDir',
    'Labels', 'Image', 'Tty', 'OpenStdin', 'AttachStdin', 'AttachStdout',
    'AttachStderr', 'StdinOnce', 'ExposedPorts', 'StopSignal', 'StopTimeout',
}


def create_command(inspect, name, image, mapping, *, init=False):
    """Reproduce inspect with bind sources mapped and optionally enable init."""
    config, host = inspect['Config'], inspect['HostConfig']
    for key, value in config.items():
        if key not in CONFIG_HANDLED and value not in EMPTY:
            raise Unsupported(f'Config.{key}={value!r}')
    for key, value in host.items():
        if key not in HOST_HANDLED and value not in EMPTY:
            raise Unsupported(f'HostConfig.{key}={value!r}')
    mode = host.get('NetworkMode') or 'default'
    networks = (inspect.get('NetworkSettings') or {}).get('Networks') or {}
    expected = {'bridge' if mode == 'default' else mode}
    if mode not in ('none', 'host') and not mode.startswith('container:') and set(networks) - expected:
        raise Unsupported(f'extra networks {sorted(set(networks) - expected)}')
    for net, endpoint in networks.items():
        for key in ('IPAMConfig', 'Links', 'Aliases', 'DriverOpts'):
            if (endpoint or {}).get(key) not in EMPTY:
                raise Unsupported(f'network {net} endpoint {key}')

    argv = ['docker', 'create', '--name', name]
    add = argv.extend
    add(['--hostname', config['Hostname']])
    if config.get('Domainname'):
        add(['--domainname', config['Domainname']])
    if config.get('User'):
        add(['--user', config['User']])
    if config.get('WorkingDir'):
        add(['--workdir', config['WorkingDir']])
    for item in config.get('Env') or []:
        add(['--env', item])
    for key, value in sorted((config.get('Labels') or {}).items()):
        add(['--label', f'{key}={value}'])
    if config.get('Tty'):
        argv.append('--tty')
    if config.get('OpenStdin'):
        argv.append('--interactive')
    for port in sorted(config.get('ExposedPorts') or {}):
        add(['--expose', port])
    if config.get('StopSignal'):
        add(['--stop-signal', config['StopSignal']])
    if config.get('StopTimeout') is not None:
        add(['--stop-timeout', str(config['StopTimeout'])])
    entrypoint = config.get('Entrypoint')
    if entrypoint:
        if len(entrypoint) != 1:
            raise Unsupported(f'multi-element Entrypoint {entrypoint!r}')
        add(['--entrypoint', entrypoint[0]])

    for spec in host.get('Binds') or []:
        add(['--volume', map_bind_spec(spec, mapping)])
    for mount in host.get('Mounts') or []:
        add(['--mount', mount_arg(mount, mapping)])
    for target, options in sorted((host.get('Tmpfs') or {}).items()):
        add(['--tmpfs', target + (':' + options if options else '')])
    if host.get('NetworkMode'):
        add(['--network', host['NetworkMode']])
    for port, bindings in sorted((host.get('PortBindings') or {}).items()):
        for binding in bindings or [{}]:
            ip, hport = binding.get('HostIp', ''), binding.get('HostPort', '')
            add(['--publish', f'{ip}:{hport}:{port}' if ip else f'{hport}:{port}' if hport else port])
    if host.get('PublishAllPorts'):
        argv.append('--publish-all')
    restart = host.get('RestartPolicy') or {}
    if restart.get('Name'):
        count = restart.get('MaximumRetryCount') or 0
        add(['--restart', restart['Name'] + (f':{count}' if count else '')])
    if host.get('AutoRemove'):
        argv.append('--rm')
    for cap in host.get('CapAdd') or []:
        add(['--cap-add', cap])
    for cap in host.get('CapDrop') or []:
        add(['--cap-drop', cap])
    if host.get('Privileged'):
        argv.append('--privileged')
    for option in host.get('SecurityOpt') or []:
        add(['--security-opt', option])
    for device in host.get('Devices') or []:
        add(['--device', ':'.join([device['PathOnHost'], device['PathInContainer'],
                                   device.get('CgroupPermissions') or 'rwm'])])
    for rule in host.get('DeviceCgroupRules') or []:
        add(['--device-cgroup-rule', rule])
    for key, flag in (('IpcMode', '--ipc'), ('PidMode', '--pid'), ('CgroupnsMode', '--cgroupns'),
                      ('UTSMode', '--uts'), ('UsernsMode', '--userns'), ('Runtime', '--runtime'),
                      ('CgroupParent', '--cgroup-parent'), ('CpusetCpus', '--cpuset-cpus'),
                      ('CpusetMems', '--cpuset-mems')):
        if host.get(key):
            add([flag, host[key]])
    for key, flag in (('ShmSize', '--shm-size'), ('Memory', '--memory'),
                      ('MemorySwap', '--memory-swap'), ('MemoryReservation', '--memory-reservation'),
                      ('CpuShares', '--cpu-shares'), ('OomScoreAdj', '--oom-score-adj'),
                      ('PidsLimit', '--pids-limit')):
        if host.get(key):
            add([flag, str(host[key])])
    if host.get('NanoCpus'):
        add(['--cpus', f"{host['NanoCpus'] / 1e9:g}"])
    for limit in host.get('Ulimits') or []:
        add(['--ulimit', f"{limit['Name']}={limit['Soft']}:{limit['Hard']}"])
    if init or host.get('Init'):
        argv.append('--init')
    for entry in host.get('ExtraHosts') or []:
        add(['--add-host', entry])
    for key, value in sorted((host.get('Sysctls') or {}).items()):
        add(['--sysctl', f'{key}={value}'])
    for key, flag in (('Dns', '--dns'), ('DnsOptions', '--dns-option'),
                      ('DnsSearch', '--dns-search'), ('GroupAdd', '--group-add')):
        for value in host.get(key) or []:
            add([flag, value])
    if host.get('ReadonlyRootfs'):
        argv.append('--read-only')
    log = host.get('LogConfig') or {}
    if log.get('Type'):
        add(['--log-driver', log['Type']])
    for key, value in sorted((log.get('Config') or {}).items()):
        add(['--log-opt', f'{key}={value}'])
    argv.append(image)
    argv.extend(config.get('Cmd') or [])
    return argv


def flatten(value, prefix=''):
    if isinstance(value, dict) and value:
        out = {}
        for key, item in value.items():
            out.update(flatten(item, f'{prefix}.{key}' if prefix else key))
        return out
    if isinstance(value, list) and value:
        out = {}
        for index, item in enumerate(value):
            out.update(flatten(item, f'{prefix}.{index}'))
        return out
    return {prefix: value}


IGNORED = re.compile(r'^(Id|Created|Image|Config\.Image|State|State\..*|ResolvConfPath|'
                     r'HostnamePath|HostsPath|LogPath|GraphDriver\..*|Driver|RestartCount|'
                     r'Platform|ProcessLabel|MountLabel|AppArmorProfile|ExecIDs|SizeRw|SizeRootFs|'
                     r'Storage\..*|ImageManifestDescriptor\..*|'
                     r'NetworkSettings\.(?!Networks\.[^.]+\.(IPAMConfig|Links|Aliases|DriverOpts)\b).*)$')
# Values `docker create` (CLI 29) cannot express that the daemon treats alike:
# without -a the CLI always sets AttachStdout/AttachStderr (`docker run -d`
# clears them; they only steer client attach on run), and it sends Dns null and
# OomKillDisable false where older clients sent [] and null. Only these exact
# old->new pairs are accepted; they are reported separately as `equivalent`.
# Docker 29 also orders --env values non-deterministically between identical
# creates, so Config.Env compares as a set when every key is unique.
EQUIVALENT = {
    ('Config.AttachStdout', False, True), ('Config.AttachStderr', False, True),
    ('HostConfig.Dns', (), None), ('HostConfig.OomKillDisable', None, False),
}
INTENDED = re.compile(r'^(HostConfig\.Mounts\.\d+\.Source|Mounts\.\d+\.Source|HostConfig\.Binds\.\d+)$')


def _normalized(inspect):
    data = json.loads(json.dumps(inspect))
    data['Mounts'] = sorted(data.get('Mounts') or [], key=lambda m: m.get('Destination', ''))
    return data


def inspect_diff(old, new, mapping, *, init=False):
    """Classify changes, accepting Init=True only when explicitly requested."""
    old, new = _normalized(old), _normalized(new)
    intended, equivalent, ignored, unexpected = [], [], [], []
    if init and new['HostConfig'].get('Init') is not True:
        unexpected.append(('HostConfig.Init', True, new['HostConfig'].get('Init')))
    env_old, env_new = old['Config'].get('Env') or [], new['Config'].get('Env') or []
    keys = [e.partition('=')[0] for e in env_old]
    if env_old != env_new and sorted(env_old) == sorted(env_new) and len(set(keys)) == len(keys):
        equivalent.append(('Config.Env<order>', env_old, env_new))
        new['Config']['Env'] = env_old
    a, b = flatten(old), flatten(new)
    for path in sorted(set(a) | set(b)):
        before, after = a.get(path, '<absent>'), b.get(path, '<absent>')
        if before == after:
            continue
        row = (path, before, after)
        if init and path == 'HostConfig.Init' and before in (None, False, '<absent>') and after is True:
            intended.append(row)
        elif INTENDED.match(path) and isinstance(before, str) and before != after and (
                map_source(before, mapping) == after or map_bind_spec(before, mapping) == after):
            intended.append(row)
        elif (path, tuple(before) if isinstance(before, list) else before, after) in EQUIVALENT:
            equivalent.append(row)
        elif IGNORED.match(path):
            ignored.append(row)
        else:
            unexpected.append(row)
    old_nets = set((old.get('NetworkSettings') or {}).get('Networks') or {})
    new_nets = set((new.get('NetworkSettings') or {}).get('Networks') or {})
    if old_nets != new_nets:
        unexpected.append(('NetworkSettings.Networks<keys>', sorted(old_nets), sorted(new_nets)))
    return intended, equivalent, ignored, unexpected


def parse_container_diff(text):
    rows = []
    for line in text.splitlines():
        if line[:2] in ('A ', 'C ', 'D '):
            rows.append((line[0], line[2:]))
    return rows


PRESENCE_SCRIPT = ('n=0; while IFS= read -r line; do k=${line%% *}; p=${line#* }; '
                   'if [ "$k" = D ]; then if [ -e "$p" ] || [ -L "$p" ]; then echo "present $p"; fi; '
                   'elif [ ! -e "$p" ] && [ ! -L "$p" ]; then echo "missing $p"; fi; n=$((n+1)); '
                   'done; echo "checked $n"')


class Runner:
    def __init__(self, docker='docker', log=None, dry_run=False, out=sys.stdout):
        self.docker, self.log, self.dry_run, self.out = docker, log, dry_run, out

    def __call__(self, argv, mutating=True, stdin=None, check=True):
        argv = list(argv)
        shown = shlex.join(argv)
        if self.dry_run and mutating:
            print(shown, file=self.out)
            return subprocess.CompletedProcess(argv, 0, '<dry-run>', '')
        started = datetime.now(timezone.utc).isoformat()
        begin = time.monotonic()
        done = subprocess.run([self.docker] + argv[1:], input=stdin, capture_output=True, text=True)
        elapsed = time.monotonic() - begin
        if self.log is not None:
            with open(self.log, 'a') as handle:
                handle.write(json.dumps({'started_utc': started, 'command': shown, 'exit': done.returncode,
                                         'elapsed_s': round(elapsed, 6), 'stdout': done.stdout[-20000:],
                                         'stderr': done.stderr[-20000:],
                                         'stdin_lines': stdin.count('\n') if stdin else 0}) + '\n')
        if self.dry_run:
            print(f'# read-only: {shown}  -> exit {done.returncode}', file=self.out)
        if check and done.returncode != 0:
            raise StepFailed(f'{shown} exited {done.returncode}: {done.stderr.strip()}')
        return done


def inspect_one(run, ref, kind='container'):
    done = run(['docker', 'inspect', '--type', kind, ref], mutating=False, check=False)
    if done.returncode != 0:
        return None
    return json.loads(done.stdout)[0]


def plan(run, names, mapping, args, evidence):
    plans, skipped = [], {}
    for name in names:
        info = inspect_one(run, name)
        if info is None:
            raise StepFailed(f'container {name} not found')
        (evidence / f'inspect-{name}-before.json').write_text(json.dumps([info], indent=2) + '\n')
        if info['State'].get('Running') or info['State'].get('Paused') or info['State'].get('Restarting'):
            skipped[name] = f"state {info['State'].get('Status')}: not touched"
            continue
        if not affected(info, mapping) and not (args.init and info['HostConfig'].get('Init') is not True):
            skipped[name] = 'no bind source or init setting needs changing'
            continue
        backup, image = name + args.backup_suffix, f'{args.repo}/{name}:{args.tag}'
        create = create_command(info, name, image, mapping, init=args.init)
        if not args.preflight:
            if inspect_one(run, backup) is not None:
                raise StepFailed(f'{backup} already exists')
            if inspect_one(run, image, 'image') is not None:
                raise StepFailed(f'image {image} already exists')
        diff = run(['docker', 'container', 'diff', name], mutating=False).stdout
        (evidence / f'container-diff-{name}.txt').write_text(diff)
        plans.append(dict(name=name, info=info, backup=backup, image=image, create=create,
                          diff=parse_container_diff(diff)))
    return plans, skipped


def verify(run, entry, mapping, args, evidence):
    name, old = entry['name'], entry['info']
    new = inspect_one(run, name)
    (evidence / f'inspect-{name}-after-create.json').write_text(json.dumps([new], indent=2) + '\n')
    intended, equivalent, ignored, unexpected = inspect_diff(old, new, mapping, init=args.init)
    report = dict(new_id=new['Id'], intended=intended, equivalent=equivalent,
                  ignored=[r[0] for r in ignored], unexpected=unexpected)
    if unexpected:
        report['ok'] = False
        return report
    problems = []
    run(['docker', 'start', name])
    try:
        rows = ''.join(f'{kind} {path}\n' for kind, path in entry['diff'])
        presence = run(['docker', 'exec', '-i', '--user', 'root', name, 'sh', '-c', PRESENCE_SCRIPT],
                       stdin=rows).stdout
        problems = [l for l in presence.splitlines() if not l.startswith('checked ')]
        report['layer_paths_checked'] = len(entry['diff'])
        report['layer_problems'] = problems
        if args.check_path:
            size = run(['docker', 'exec', name, 'stat', '-L', '-c', '%s', args.check_path]).stdout.strip()
            report['check_path'], report['check_size'] = args.check_path, int(size)
    finally:
        run(['docker', 'stop', name])
    final = inspect_one(run, name)
    report['final_state'] = dict(Status=final['State']['Status'], ExitCode=final['State']['ExitCode'])
    report['ok'] = (not problems and final['State']['Status'] == 'exited'
                    and (not args.check_path or report['check_size'] == args.check_size))
    return report


def preflight(run, plans, mapping, evidence, *, init=False):
    results = {}
    for entry in plans:
        name = entry['name'] + '-recreate-preflight'
        if inspect_one(run, name) is not None:
            raise StepFailed(f'{name} already exists')
        argv = create_command(entry['info'], name, entry['info']['Image'], mapping, init=init)
        run(argv)
        try:
            new = inspect_one(run, name)
            expected = json.loads(json.dumps(entry['info']))
            expected['Name'] = '/' + name
            (evidence / f'inspect-{name}.json').write_text(json.dumps([new], indent=2) + '\n')
            intended, equivalent, ignored, unexpected = inspect_diff(expected, new, mapping, init=init)
        finally:
            run(['docker', 'rm', name])
        results[entry['name']] = dict(command=shlex.join(argv), intended=intended,
                                      equivalent=equivalent, ignored=[r[0] for r in ignored],
                                      unexpected=unexpected, ok=not unexpected)
    return results


def execute(run, plans, mapping, args, evidence):
    results = {}
    for entry in plans:
        name, began = entry['name'], time.monotonic()
        result = results[name] = dict(old_id=entry['info']['Id'], backup=entry['backup'],
                                      image=entry['image'], create=shlex.join(entry['create']))
        try:
            commit = run(['docker', 'commit', name, entry['image']])
            result['image_id'] = commit.stdout.strip()
            run(['docker', 'rename', name, entry['backup']])
            try:
                result['new_id'] = run(entry['create']).stdout.strip()
            except StepFailed:
                if inspect_one(run, name) is None:
                    run(['docker', 'rename', entry['backup'], name])
                    result['restored_name'] = True
                raise
        except StepFailed as error:
            result['error'] = str(error)
            result['elapsed_s'] = round(time.monotonic() - began, 3)
            return results, False
        if not args.dry_run:
            result['verify'] = verify(run, entry, mapping, args, evidence)
            result['elapsed_s'] = round(time.monotonic() - began, 3)
            if not result['verify']['ok']:
                return results, False
        else:
            for argv in (['docker', 'start', name],
                         ['docker', 'exec', '-i', '--user', 'root', name, 'sh', '-c', PRESENCE_SCRIPT],
                         ['docker', 'exec', name, 'stat', '-L', '-c', '%s', args.check_path or '<path>'],
                         ['docker', 'stop', name]):
                run(argv)
    return results, True


def main(argv=None, out=sys.stdout):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('names', nargs='+')
    parser.add_argument('--map', action='append', default=[], metavar='OLD=NEW')
    parser.add_argument('--init', action='store_true',
                        help='enable Docker init to reap orphaned children (also allows init-only recreation)')
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--tag', default='pre-macvm-20261031')
    parser.add_argument('--repo', default='xsim-preserve')
    parser.add_argument('--backup-suffix', default='-pre-macvm')
    parser.add_argument('--check-path')
    parser.add_argument('--check-size', type=int)
    parser.add_argument('--docker', default='docker')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--preflight', action='store_true')
    args = parser.parse_args(argv)
    if not args.map and not args.init:
        parser.error('at least one --map or --init is required')
    mapping = parse_mapping(args.map)
    args.evidence.mkdir(parents=True, exist_ok=True)
    stem = 'dry-run' if args.dry_run else 'preflight' if args.preflight else 'run'
    run = Runner(args.docker, args.evidence / f'{stem}-log.jsonl', args.dry_run, out)
    try:
        plans, skipped = plan(run, args.names, mapping, args, args.evidence)
    except (StepFailed, Unsupported) as error:
        print(f'refused before any change: {error}', file=out)
        return 2
    for name, reason in skipped.items():
        print(f'SKIP {name}: {reason}', file=out)
    if args.preflight:
        results = preflight(run, plans, mapping, args.evidence, init=args.init)
        ok = all(r['ok'] for r in results.values())
        target = 'preflight.json'
    else:
        results, ok = execute(run, plans, mapping, args, args.evidence)
        target = 'dry-run.json' if args.dry_run else 'result.json'
    summary = dict(mapping=mapping, init=args.init, skipped=skipped, ok=ok, containers=results)
    (args.evidence / target).write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({n: {k: v for k, v in r.items() if k not in ('create', 'command', 'intended')}
                      for n, r in results.items()}, indent=2), file=out)
    print('OK' if ok and not skipped else 'INCOMPLETE' if ok else 'FAILED', file=out)
    return 0 if ok and not skipped else 1


if __name__ == '__main__':
    sys.exit(main())
