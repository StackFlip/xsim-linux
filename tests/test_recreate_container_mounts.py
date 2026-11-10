import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import recreate_container_mounts as m  # noqa: E402

OLD = '/media/old-uuid'
NEW = '/media/MacVM'
DMG = '/home/sal/Downloads/iOS.dmg'


def container(name, cid, running=False):
    return {
        'Id': cid * 8, 'Created': '2026-10-01T00:00:00Z', 'Name': '/' + name,
        'Image': 'sha256:' + 'b' * 64, 'Path': 'sleep', 'Args': ['infinity'],
        'State': {'Status': 'running' if running else 'exited', 'Running': running,
                  'Paused': False, 'Restarting': False, 'ExitCode': 0 if running else 137},
        'ResolvConfPath': f'/var/lib/docker/containers/{cid}/resolv.conf',
        'Config': {
            'Hostname': (cid * 12)[:12], 'Domainname': '', 'User': 'xsim', 'AttachStdin': False,
            'AttachStdout': False, 'AttachStderr': False, 'Tty': False, 'OpenStdin': False,
            'StdinOnce': False, 'Env': ['DPREFIX=/cache/' + name, 'PATH=/usr/bin:/bin'],
            'Cmd': ['sleep', 'infinity'], 'Image': 'xsim-darling:20260608', 'Volumes': None,
            'WorkingDir': '/workspace', 'Entrypoint': None,
            'Labels': {'org.opencontainers.image.version': '24.04'}},
        'HostConfig': {
            'Binds': None, 'ContainerIDFile': '', 'LogConfig': {'Type': 'json-file', 'Config': {}},
            'NetworkMode': 'bridge', 'PortBindings': {}, 'RestartPolicy': {'Name': 'no', 'MaximumRetryCount': 0},
            'AutoRemove': False, 'VolumeDriver': '', 'VolumesFrom': None, 'ConsoleSize': [0, 0],
            'CapAdd': ['CAP_SYS_ADMIN', 'CAP_SYS_PTRACE'], 'CapDrop': None, 'CgroupnsMode': 'private',
            'Dns': [], 'DnsOptions': [], 'DnsSearch': [], 'ExtraHosts': None, 'IpcMode': 'private',
            'Privileged': False, 'SecurityOpt': ['seccomp=unconfined', 'apparmor=unconfined'],
            'ShmSize': 67108864, 'Runtime': 'runc', 'Memory': 0, 'BlkioWeightDevice': [],
            'Devices': [{'PathOnHost': '/dev/fuse', 'PathInContainer': '/dev/fuse', 'CgroupPermissions': 'rwm'}],
            'DeviceCgroupRules': None, 'Ulimits': None, 'MemorySwappiness': None, 'OomKillDisable': None,
            'Mounts': [
                {'Type': 'bind', 'Source': '/home/sal/dev/xsim-linux', 'Target': '/workspace'},
                {'Type': 'bind', 'Source': '/mnt/DATA/cache', 'Target': '/mnt/DATA/cache'},
                {'Type': 'bind', 'Source': OLD + DMG, 'Target': '/runtime-image.dmg', 'ReadOnly': True}],
            'MaskedPaths': ['/proc/kcore'], 'ReadonlyPaths': ['/proc/sys']},
        'Mounts': [
            {'Type': 'bind', 'Source': OLD + DMG, 'Destination': '/runtime-image.dmg', 'RW': False},
            {'Type': 'bind', 'Source': '/home/sal/dev/xsim-linux', 'Destination': '/workspace', 'RW': True},
            {'Type': 'bind', 'Source': '/mnt/DATA/cache', 'Destination': '/mnt/DATA/cache', 'RW': True}],
        'NetworkSettings': {'SandboxID': '', 'Networks': {'bridge': {
            'IPAMConfig': None, 'Links': None, 'Aliases': None, 'DriverOpts': None,
            'NetworkID': 'n' * 64, 'EndpointID': ''}}},
    }


# A stand-in docker CLI: state.json beside it holds containers and images.
FAKE_DOCKER = textwrap.dedent(r'''
    #!/usr/bin/env python3
    import copy, json, os, sys
    from pathlib import Path
    state_path = Path(__file__).with_name('state.json')
    state = json.loads(state_path.read_text())
    args = sys.argv[1:]
    state['calls'].append(args)
    fail = os.environ.get('FAKE_FAIL', '')
    def save(): state_path.write_text(json.dumps(state))
    def die(msg, code=1):
        save(); print(msg, file=sys.stderr); sys.exit(code)
    cs = state['containers']
    cmd = args[0]
    if cmd == 'inspect':
        kind, ref = args[2], args[3]
        table = cs if kind == 'container' else state['images']
        save()
        if ref not in table: die('No such object: ' + ref)
        print(json.dumps([table[ref]])); sys.exit(0)
    if cmd == 'container' and args[1] == 'diff':
        save(); print(state['diffs'].get(args[2], '')); sys.exit(0)
    if cmd == 'commit':
        if fail == 'commit': die('commit failed')
        name, image = args[1], args[2]
        state['images'][image] = {'Id': 'sha256:img-' + name, 'source': copy.deepcopy(cs[name])}
        save(); print('sha256:img-' + name); sys.exit(0)
    if cmd == 'rename':
        cs[args[2]] = cs.pop(args[1]); cs[args[2]]['Name'] = '/' + args[2]; save(); sys.exit(0)
    if cmd == 'create':
        if fail == 'create': die('create failed', 125)
        name = args[args.index('--name') + 1]
        mounts = [args[i + 1] for i, a in enumerate(args) if a == '--mount']
        image = [a for a in args if a in state['images'] or a.startswith('sha256:')][0]
        src = state['images'][image]['source'] if image in state['images'] else \
            state['originals'][name.replace('-recreate-preflight', '')]
        new = copy.deepcopy(src)
        new['Id'] = 'new-' + name; new['Name'] = '/' + name; new['Created'] = 'now'
        new['Image'] = state['images'][image]['Id'] if image in state['images'] else image
        new['Config']['Image'] = image
        if '--init' in args and fail != 'missing-init': new['HostConfig']['Init'] = True
        new['State'] = {'Status': 'created', 'Running': False, 'ExitCode': 0}
        if fail == 'drift': new['Config']['Env'] = ['DRIFT=1']
        sources = {}
        for spec, mount in zip(mounts, new['HostConfig']['Mounts']):
            fields = dict(p.partition('=')[::2] for p in spec.split(','))
            sources[mount['Source']] = fields['source']; mount['Source'] = fields['source']
        for mount in new['Mounts']: mount['Source'] = sources[mount['Source']]
        cs[name] = new; save(); print('new-' + name); sys.exit(0)
    if cmd == 'start':
        cs[args[1]]['State'] = {'Status': 'running', 'Running': True, 'ExitCode': 0}; save(); sys.exit(0)
    if cmd == 'stop':
        cs[args[1]]['State'] = {'Status': 'exited', 'Running': False, 'ExitCode': 137}; save(); sys.exit(0)
    if cmd == 'rm':
        del cs[args[1]]; save(); sys.exit(0)
    if cmd == 'exec':
        rows = sys.stdin.read() if '-i' in args else ''
        save()
        if 'stat' in args: print(state['dmg_size'])
        else:
            missing = [l for l in rows.splitlines() if l[2:] in state['missing']]
            for l in missing: print('missing ' + l[2:])
            print('checked %d' % len(rows.splitlines()))
        sys.exit(0)
    die('unexpected ' + ' '.join(args), 99)
''').lstrip()


class Mapping(unittest.TestCase):
    def test_prefix_boundary(self):
        mapping = m.parse_mapping([OLD + '/=' + NEW])
        self.assertEqual(m.map_source(OLD + DMG, mapping), NEW + DMG)
        self.assertEqual(m.map_source(OLD, mapping), NEW)
        self.assertEqual(m.map_source(OLD + 'x/file', mapping), OLD + 'x/file')
        self.assertEqual(m.map_bind_spec(OLD + '/a:/b:ro', mapping), NEW + '/a:/b:ro')
        self.assertEqual(m.map_bind_spec('named:/b', mapping), 'named:/b')
        with self.assertRaises(ValueError):
            m.parse_mapping(['relative=/x'])


class CreateCommand(unittest.TestCase):
    mapping = [(OLD, NEW)]

    def test_reproduces_config_with_only_source_mapped(self):
        info = container('xsim-native', 'a')
        argv = m.create_command(info, 'xsim-native', 'xsim-preserve/xsim-native:t', self.mapping)
        joined = ' '.join(argv)
        for expected in ('--hostname aaaaaaaaaaaa', '--user xsim', '--workdir /workspace',
                         '--env DPREFIX=/cache/xsim-native', '--env PATH=/usr/bin:/bin',
                         '--label org.opencontainers.image.version=24.04',
                         '--mount type=bind,source=/home/sal/dev/xsim-linux,target=/workspace',
                         '--mount type=bind,source=/mnt/DATA/cache,target=/mnt/DATA/cache',
                         f'--mount type=bind,source={NEW}{DMG},target=/runtime-image.dmg,readonly',
                         '--network bridge', '--restart no', '--cap-add CAP_SYS_ADMIN',
                         '--cap-add CAP_SYS_PTRACE', '--security-opt seccomp=unconfined',
                         '--security-opt apparmor=unconfined', '--device /dev/fuse:/dev/fuse:rwm',
                         '--ipc private', '--cgroupns private', '--runtime runc',
                         '--shm-size 67108864', '--log-driver json-file'):
            self.assertIn(expected, joined)
        self.assertNotIn(OLD, joined)
        self.assertEqual(argv[-3:], ['xsim-preserve/xsim-native:t', 'sleep', 'infinity'])

    def test_env_duplicates_keep_order_strict(self):
        old = container('c', 'a')
        old['Config']['Env'] = ['A=1', 'A=2']
        new = copy.deepcopy(old)
        new['Config']['Env'] = ['A=2', 'A=1']
        _, equivalent, _, unexpected = m.inspect_diff(old, new, [(OLD, NEW)])
        self.assertEqual(equivalent, [])
        self.assertIn('Config.Env.0', [p for p, *_ in unexpected])

    def test_optional_settings(self):
        info = container('c', 'a')
        info['HostConfig'].update(Ulimits=[{'Name': 'nofile', 'Soft': 1024, 'Hard': 4096}],
                                  Sysctls={'net.core.somaxconn': '1024'}, Init=True,
                                  ExtraHosts=['h:1.2.3.4'], Tmpfs={'/run': 'size=64m'},
                                  Binds=[OLD + '/x:/x:ro'], PidMode='host',
                                  PortBindings={'80/tcp': [{'HostIp': '', 'HostPort': '8080'}]})
        info['Config']['Entrypoint'] = ['/init']
        joined = ' '.join(m.create_command(info, 'c', 'img', self.mapping))
        for expected in ('--ulimit nofile=1024:4096', '--sysctl net.core.somaxconn=1024', '--init',
                         '--add-host h:1.2.3.4', '--tmpfs /run:size=64m', f'--volume {NEW}/x:/x:ro',
                         '--pid host', '--publish 8080:80/tcp', '--entrypoint /init'):
            self.assertIn(expected, joined)

    def test_refuses_what_it_cannot_reproduce(self):
        cases = [
            lambda i: i['Config'].update(Volumes={'/data': {}}),
            lambda i: i['Config'].update(Entrypoint=['/bin/sh', '-c']),
            lambda i: i['HostConfig'].update(Links=['/a:/b/a']),
            lambda i: i['HostConfig'].update(DeviceRequests=[{'Driver': 'nvidia'}]),
            lambda i: i['HostConfig'].update(BlkioWeight=10),
            lambda i: i['HostConfig']['Mounts'][0].update(BindOptions={'CreateMountpoint': True}),
            lambda i: i['HostConfig']['Mounts'][0].update(Source='/a,b'),
            lambda i: i['NetworkSettings']['Networks'].update(other={}),
            lambda i: i['NetworkSettings']['Networks']['bridge'].update(Aliases=['x']),
        ]
        for mutate in cases:
            info = container('c', 'a')
            mutate(info)
            with self.assertRaises(m.Unsupported):
                m.create_command(info, 'c', 'img', self.mapping)


class Diff(unittest.TestCase):
    def test_init_transition_is_intended_only_when_requested(self):
        for before in (None, False, True, '<absent>'):
            with self.subTest(before=before):
                old = container('c', 'a')
                if before != '<absent>':
                    old['HostConfig']['Init'] = before
                new = copy.deepcopy(old)
                new['HostConfig']['Init'] = True
                intended, _, _, unexpected = m.inspect_diff(old, new, [], init=True)
                self.assertEqual(unexpected, [])
                self.assertEqual([p for p, *_ in intended], [] if before is True else ['HostConfig.Init'])
                if before is not True:
                    self.assertIn('HostConfig.Init', [p for p, *_ in m.inspect_diff(old, new, [])[3]])

    def test_requested_init_must_be_enabled_even_if_config_is_unchanged(self):
        for before in (None, False, True):
            old = container('c', 'a')
            old['HostConfig']['Init'] = before
            new = copy.deepcopy(old)
            new['HostConfig']['Init'] = False
            self.assertIn('HostConfig.Init', [p for p, *_ in m.inspect_diff(old, new, [], init=True)[3]])

    def test_classifies_changes(self):
        old = container('c', 'a')
        new = copy.deepcopy(old)
        new.update(Id='new', Created='later', Image='sha256:other')
        new['Config']['Image'] = 'xsim-preserve/c:t'
        new['HostConfig']['Mounts'][2]['Source'] = NEW + DMG
        new['Mounts'] = list(reversed(new['Mounts']))
        new['Mounts'][-1]['Source'] = NEW + DMG
        new['Config'].update(AttachStdout=True, AttachStderr=True)
        new['HostConfig'].update(Dns=None, OomKillDisable=False)
        intended, equivalent, ignored, unexpected = m.inspect_diff(old, new, [(OLD, NEW)])
        self.assertEqual(sorted(p for p, *_ in intended), ['HostConfig.Mounts.2.Source', 'Mounts.1.Source'])
        new['Config']['Env'] = list(reversed(old['Config']['Env']))
        intended, equivalent, ignored, unexpected = m.inspect_diff(old, new, [(OLD, NEW)])
        self.assertEqual(sorted(p for p, *_ in equivalent),
                         ['Config.AttachStderr', 'Config.AttachStdout', 'Config.Env<order>',
                          'HostConfig.Dns', 'HostConfig.OomKillDisable'])
        self.assertIn('Id', [p for p, *_ in ignored])
        self.assertEqual(unexpected, [])
        new['Config']['Env'] = ['X=1', 'PATH=/usr/bin:/bin']
        new['Config']['AttachStdin'] = True
        new['HostConfig']['Dns'] = ['8.8.8.8']
        new['HostConfig']['Mounts'][0]['Source'] = '/elsewhere'
        _, _, _, unexpected = m.inspect_diff(old, new, [(OLD, NEW)])
        paths = [p for p, *_ in unexpected]
        for path in ('Config.Env.0', 'Config.AttachStdin', 'HostConfig.Dns.0', 'HostConfig.Mounts.0.Source'):
            self.assertIn(path, paths)


class FakeCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.docker = self.dir / 'docker'
        self.docker.write_text(FAKE_DOCKER)
        self.docker.chmod(0o755)
        originals = {'one': container('one', '1'), 'two': container('two', '2'),
                     'live': container('live', '3', running=True)}
        self.write({'containers': copy.deepcopy(originals), 'originals': originals, 'images': {},
                    'diffs': {'one': 'C /etc\nA /etc/kept\nD /etc/gone', 'two': 'A /opt/x'},
                    'missing': [], 'dmg_size': 10597197700, 'calls': []})
        self.evidence = self.dir / 'evidence'
        os.environ.pop('FAKE_FAIL', None)

    def tearDown(self):
        os.environ.pop('FAKE_FAIL', None)
        self.tmp.cleanup()

    def write(self, state):
        (self.dir / 'state.json').write_text(json.dumps(state))

    def state(self):
        return json.loads((self.dir / 'state.json').read_text())

    def run_tool(self, *extra, names=('one', 'two'), mapping=True):
        out = io.StringIO()
        maps = ['--map', f'{OLD}={NEW}'] if mapping else []
        code = m.main([*names, *maps, '--evidence', str(self.evidence),
                       '--docker', str(self.docker), '--tag', 't',
                       '--check-path', '/runtime-image.dmg', '--check-size', '10597197700', *extra], out)
        return code, out.getvalue()

    def mutations(self):
        return [c for c in self.state()['calls'] if c[0] not in ('inspect', 'container')]

    def test_dry_run_prints_commands_and_changes_nothing(self):
        before = self.state()['containers']
        code, out = self.run_tool('--dry-run')
        self.assertEqual(code, 0, out)
        self.assertEqual(self.mutations(), [])
        self.assertEqual(self.state()['containers'], before)
        self.assertIn('docker commit one xsim-preserve/one:t', out)
        self.assertIn('docker rename one one-pre-macvm', out)
        self.assertIn(f'source={NEW}{DMG},target=/runtime-image.dmg,readonly', out)
        self.assertIn('docker stop two', out)
        self.assertTrue((self.evidence / 'inspect-one-before.json').exists())
        self.assertTrue((self.evidence / 'dry-run-log.jsonl').exists())

    def test_real_run_preserves_old_container_and_verifies(self):
        code, out = self.run_tool()
        self.assertEqual(code, 0, out)
        cs = self.state()['containers']
        for name in ('one', 'two'):
            self.assertEqual(cs[name]['Id'], 'new-' + name)
            self.assertEqual(cs[name]['State']['Status'], 'exited')
            self.assertIn(name + '-pre-macvm', cs)
            self.assertEqual(cs[name]['HostConfig']['Mounts'][2]['Source'], NEW + DMG)
        self.assertIn(f'xsim-preserve/one:t', self.state()['images'])
        result = json.loads((self.evidence / 'result.json').read_text())
        verify = result['containers']['one']['verify']
        self.assertTrue(verify['ok'])
        self.assertEqual(verify['check_size'], 10597197700)
        self.assertEqual(verify['layer_paths_checked'], 3)
        self.assertEqual(verify['unexpected'], [])
        log = [json.loads(l) for l in (self.evidence / 'run-log.jsonl').read_text().splitlines()]
        self.assertTrue(all('elapsed_s' in r and 'exit' in r for r in log))

    def test_init_only_recreation_preserves_mounts_and_verifies_init(self):
        before = self.state()['containers']['one']
        code, out = self.run_tool('--init', mapping=False, names=('one',))
        self.assertEqual(code, 0, out)
        after = self.state()['containers']['one']
        self.assertTrue(after['HostConfig']['Init'])
        self.assertEqual(after['HostConfig']['Mounts'], before['HostConfig']['Mounts'])
        self.assertEqual(after['Config']['Env'], before['Config']['Env'])
        result = json.loads((self.evidence / 'result.json').read_text())
        self.assertEqual(result['containers']['one']['verify']['intended'],
                         [['HostConfig.Init', '<absent>', True]])

    def test_init_dry_run_never_mutates_a_container(self):
        before = self.state()['containers']
        code, out = self.run_tool('--init', '--dry-run', mapping=False)
        self.assertEqual(code, 0, out)
        self.assertIn('--init', out)
        self.assertEqual(self.mutations(), [])
        self.assertEqual(self.state()['containers'], before)

    def test_init_request_never_recreates_a_running_container(self):
        before = self.state()['containers']
        code, out = self.run_tool('--init', mapping=False, names=('live',))
        self.assertEqual(code, 1, out)
        self.assertIn('SKIP live', out)
        self.assertEqual(self.mutations(), [])
        self.assertEqual(self.state()['containers'], before)

    def test_missing_requested_init_refuses_before_start(self):
        os.environ['FAKE_FAIL'] = 'missing-init'
        code, _ = self.run_tool('--init', names=('one',))
        self.assertEqual(code, 1)
        self.assertFalse(any(c[0] == 'start' for c in self.state()['calls']))
        result = json.loads((self.evidence / 'result.json').read_text())
        self.assertIn('HostConfig.Init', [p for p, *_ in result['containers']['one']['verify']['unexpected']])

    def test_init_preflight_validates_only_the_requested_transition(self):
        before = self.state()['containers']
        code, out = self.run_tool('--init', '--preflight', mapping=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.state()['containers'], before)
        self.assertEqual([c[0] for c in self.mutations()], ['create', 'rm', 'create', 'rm'])
        result = json.loads((self.evidence / 'preflight.json').read_text())
        self.assertTrue(all(c['ok'] for c in result['containers'].values()))

    def test_create_failure_restores_name_and_stops(self):
        os.environ['FAKE_FAIL'] = 'create'
        code, out = self.run_tool()
        self.assertEqual(code, 1, out)
        cs = self.state()['containers']
        self.assertEqual(cs['one']['Id'], '1' * 8)
        self.assertNotIn('one-pre-macvm', cs)
        self.assertNotIn('two-pre-macvm', cs)
        self.assertNotIn(['commit', 'two', 'xsim-preserve/two:t'], self.state()['calls'])
        result = json.loads((self.evidence / 'result.json').read_text())
        self.assertTrue(result['containers']['one']['restored_name'])

    def test_commit_failure_renames_nothing(self):
        os.environ['FAKE_FAIL'] = 'commit'
        code, _ = self.run_tool()
        self.assertEqual(code, 1)
        self.assertFalse([c for c in self.state()['calls'] if c[0] == 'rename'])

    def test_config_drift_fails_verification_before_start(self):
        os.environ['FAKE_FAIL'] = 'drift'
        code, _ = self.run_tool()
        self.assertEqual(code, 1)
        calls = self.state()['calls']
        self.assertFalse([c for c in calls if c[0] == 'start'])
        self.assertNotIn('two-pre-macvm', self.state()['containers'])

    def test_missing_layer_path_fails_verification(self):
        state = self.state()
        state['missing'] = ['/etc/kept']
        self.write(state)
        code, _ = self.run_tool(names=('one',))
        self.assertEqual(code, 1)
        verify = json.loads((self.evidence / 'result.json').read_text())['containers']['one']['verify']
        self.assertEqual(verify['layer_problems'], ['missing /etc/kept'])
        self.assertEqual(self.state()['containers']['one']['State']['Status'], 'exited')

    def test_running_container_is_skipped_untouched(self):
        code, out = self.run_tool(names=('live', 'one'))
        self.assertEqual(code, 1)
        self.assertIn('SKIP live', out)
        self.assertFalse([c for c in self.mutations() if 'live' in c])
        self.assertTrue(self.state()['containers']['live']['State']['Running'])

    def test_existing_backup_refuses_before_change(self):
        state = self.state()
        state['containers']['one-pre-macvm'] = container('one-pre-macvm', '9')
        self.write(state)
        code, out = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn('refused before any change', out)
        self.assertEqual(self.mutations(), [])

    def test_preflight_creates_and_removes_probe(self):
        code, out = self.run_tool('--preflight')
        self.assertEqual(code, 0, out)
        kinds = [c[0] for c in self.mutations()]
        self.assertEqual(kinds, ['create', 'rm', 'create', 'rm'])
        cs = self.state()['containers']
        self.assertNotIn('one-recreate-preflight', cs)
        self.assertEqual(cs['one']['Id'], '1' * 8)
        result = json.loads((self.evidence / 'preflight.json').read_text())
        self.assertTrue(result['containers']['one']['ok'])


if __name__ == '__main__':
    unittest.main()
