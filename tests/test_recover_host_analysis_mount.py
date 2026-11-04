"""Offline recovery checks, without mounting or contacting Docker."""
from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RecoverHostAnalysisMountTests(unittest.TestCase):
    def run_case(self, mounted=False, readonly=True, readable=True, image=True, nonempty=False):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            commands = d/'bin'
            commands.mkdir()
            mount = d/'mount'
            mount.mkdir()
            dmg = d/'runtime.dmg'
            if image:
                dmg.touch()
            runtime = mount/'root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/sbin/launchd_sim'
            if mounted and readable:
                runtime.parent.mkdir(parents=True)
                runtime.touch()
            if nonempty:
                (mount/'unrelated').touch()
            for name, body in {
                'findmnt': 'case "$*" in *"-O ro"*) test "$READONLY" = 1;; *) test "$MOUNTED" = 1;; esac',
                'systemctl': 'exit 1',
                'apfs': 'printf "%s\\n" "$@" > "$CALL_LOG"; mkdir -p "$(dirname "$RUNTIME")"; touch "$RUNTIME"; touch "$STATE"',
            }.items():
                if name == 'findmnt':
                    body = 'if [ -f "$STATE" ]; then exit 0; fi\n'+body
                file = commands/name
                file.write_text('#!/bin/bash\n'+body+'\n')
                file.chmod(0o755)
            env = dict(os.environ, PATH=str(commands)+':'+os.environ['PATH'],
                       MOUNTED=str(int(mounted)), READONLY=str(int(readonly)),
                       CALL_LOG=str(d/'calls'), RUNTIME=str(runtime), STATE=str(d/'state'))
            r = subprocess.run(['bash', str(ROOT/'tools/recover_host_analysis_mount.sh'),
                                str(commands/'apfs'), str(dmg), str(mount)], env=env,
                               capture_output=True, text=True, timeout=5)
            calls = (d/'calls').read_text().splitlines() if (d/'calls').exists() else []
            return r, calls, str(dmg), str(mount)

    def test_mounts_readonly_without_allow_other(self):
        r, calls, dmg, mount = self.run_case()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls, ['-o', 'ro', dmg, mount])

    def test_existing_readonly_mount_is_untouched_even_without_copy(self):
        r, calls, *_ = self.run_case(mounted=True, image=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('SKIP', r.stdout)
        self.assertEqual(calls, [])

    def test_missing_copy_fails_clearly(self):
        r, calls, *_ = self.run_case(image=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn('missing read-only runtime DMG copy', r.stderr)
        self.assertEqual(calls, [])

    def test_refuses_writable_unreadable_and_nonempty_mounts(self):
        for options in (dict(mounted=True, readonly=False), dict(mounted=True, readable=False), dict(nonempty=True)):
            with self.subTest(options=options):
                r, calls, *_ = self.run_case(**options)
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertEqual(calls, [])


class ScopedRecoveryTests(unittest.TestCase):
    OWNERS = ('xsim-native', 'xsim-native-aux', 'xsim-bootstrap', 'xsim-display', 'xsim-display-aux')

    def run_recovery(self, arguments, *, running=False, root_readable=True,
                     default_readable=True, repair_exit=0, repair_root_readable=True,
                     mounts_ready=False):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            cache = d/'cache'
            cache.mkdir()
            commands = d/'bin'
            commands.mkdir()
            calls = d/'docker.jsonl'
            state = d/'started'
            state.mkdir()
            for owner in self.OWNERS:
                if running:
                    (state/owner).touch()
                if mounts_ready:
                    mounts = {
                        'xsim-native': ['/ios-mount'],
                        'xsim-native-aux': [str(cache/'native-credentials-runtime-mount'),
                                            str(cache/'native-aux-runtime-mount')],
                    }.get(owner, ['/ios-mount-root'])
                    (state/(owner+'.mounts')).write_text(json.dumps(mounts))
            for mountname in ('runtime26-mount', 'host-runtime-mount'):
                runtime = cache/mountname/'root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/sbin'
                runtime.mkdir(parents=True)
                (runtime/'launchd_sim').touch()
            (cache/'runtime26-original-readonly.dmg').touch()
            dmg = d/'original.dmg'
            dmg.touch()
            apfs = commands/'apfs'
            apfs.write_text('#!/bin/bash\nexit 97\n')
            apfs.chmod(0o755)
            findmnt = commands/'findmnt'
            findmnt.write_text('#!/bin/bash\necho fuse\n')
            findmnt.chmod(0o755)
            for name, body in {'mountpoint': 'exit 1', 'sleep': 'exit 0'}.items():
                command = commands/name
                command.write_text('#!/bin/bash\n'+body+'\n')
                command.chmod(0o755)
            docker = commands/'docker'
            docker.write_text('''#!/usr/bin/python3
import os,sys,json
from pathlib import Path
with open(os.environ['CALLS'],'a') as stream:stream.write(json.dumps(sys.argv[1:])+'\\n')
args=sys.argv[1:]
state=Path(os.environ['STATE']);state.mkdir(exist_ok=True)
fixture=json.loads(os.environ['RECOVERY_FIXTURE'])
if args[0]=='inspect' and '-f' in args:print('true' if (state/args[-1]).exists() else 'false')
elif args[0]=='start':(state/args[1]).touch()
elif args[0]=='exec':
 owner=next(arg for arg in args if arg.startswith('xsim-'))
 command=args[args.index(owner)+1:]
 user=args[args.index('--user')+1] if '--user' in args else 'default'
 host_mount=os.environ['XSIM_RECOVERY_CACHE']+'/runtime26-mount'
 view_file=state/(owner+'.view')
 view=json.loads(view_file.read_text()) if view_file.exists() else dict(
  root_readable=fixture['root_readable'], default_readable=fixture['default_readable'], mounted=True)
 mounts=state/(owner+'.mounts')
 mounted=json.loads(mounts.read_text()) if mounts.exists() else []
 if Path(command[0]).name=='apfs':
  if command[-1]==host_mount:
   if fixture['repair_exit']:sys.exit(fixture['repair_exit'])
   view.update(root_readable=fixture['repair_root_readable'], default_readable=True, mounted=True)
   view_file.write_text(json.dumps(view))
  else:
   mounted.append(command[-1]);mounts.write_text(json.dumps(mounted))
 elif command[0]=='findmnt':
  if command[-1] not in mounted:sys.exit(1)
  print('fuse fixture')
 elif command[:2]==['sh','-c']:
  script=command[2]
  if host_mount in script:
   if script.startswith('umount -l '):
    view.update(root_readable=False, default_readable=False, mounted=False)
    view_file.write_text(json.dumps(view))
   elif script.startswith('ls -A '):
    if view['mounted']:print('root')
   elif 'test -r ' in script:
    sys.exit(0 if view['root_readable' if user=='root' else 'default_readable'] else 1)
   elif script.startswith('grep '):print('ro,allow_other')
   else:sys.exit('unexpected runtime-view command: '+repr(command))
  elif script.startswith('ls '):print('fuse fixture')
  else:sys.exit('unexpected container command: '+repr(command))
 else:sys.exit('unexpected exec: '+repr(command))
elif args[0] not in ('info','inspect','ps'):sys.exit('unexpected docker command: '+repr(args))
''')
            docker.chmod(0o755)
            env = dict(os.environ, PATH=str(commands)+':'+os.environ['PATH'],
                       XSIM_RECOVERY_CACHE=str(cache), XSIM_RECOVERY_CACHE_SOURCE=str(cache),
                       XSIM_RECOVERY_RESTORE_LOGS=str(d/'no-restore-logs'),
                       XSIM_RECOVERY_APFS=str(apfs), XSIM_RECOVERY_DMG=str(dmg),
                       CALLS=str(calls), STATE=str(state),
                       RECOVERY_FIXTURE=json.dumps(dict(root_readable=root_readable,
                           default_readable=default_readable, repair_exit=repair_exit,
                           repair_root_readable=repair_root_readable)))
            result = subprocess.run(['bash', str(ROOT/'tools/recover_environment.sh'), *arguments],
                                    env=env, capture_output=True, text=True, timeout=5)
            return result, [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []

    def assert_only_selected_commands(self, calls, owner):
        for call in calls:
            if call[0] in ('inspect', 'start', 'exec'):
                self.assertIn(owner, call)
                self.assertFalse(set(self.OWNERS)-{owner} & set(call))
            elif call[0] == 'ps':
                self.assertEqual(call[1:3], ['--filter', 'name='+owner])
            else:
                self.assertEqual(call, ['info'])

    def assert_bootstrap_root_repair(self, calls):
        self.assert_only_selected_commands(calls, 'xsim-bootstrap')
        repairs = [call for call in calls if call[0]=='exec'
                   and any(Path(arg).name=='apfs' for arg in call)
                   and call[-1].endswith('/runtime26-mount')]
        self.assertEqual(len(repairs), 1, calls)
        repair = repairs[0]
        self.assertEqual(repair[:5], ['exec', '-d', '--user', 'root', 'xsim-bootstrap'])
        self.assertEqual(repair[6:-1], ['-o', 'ro,allow_other', '/runtime-image.dmg'])
        probes = [call for call in calls if call[0]=='exec'
                  and 'test -r ' in call[-1] and '/runtime26-mount/' in call[-1]]
        self.assertGreaterEqual(len(probes), 3, calls)
        for probe in probes:
            self.assertEqual(probe[:4], ['exec', '--user', 'root', 'xsim-bootstrap'])
        self.assertLess(calls.index(probes[0]), calls.index(repair))
        self.assertGreater(calls.index(probes[-1], calls.index(repair)), calls.index(repair))
        return repair

    def test_host_only_never_calls_docker(self):
        result, calls = self.run_recovery(['--host-only'])
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('host recovery complete', result.stdout)
        self.assertEqual(calls, [])

    def test_each_selected_owner_starts_and_mounts_only_itself(self):
        for owner in self.OWNERS:
            with self.subTest(owner=owner):
                result, calls = self.run_recovery(['--container', owner])
                self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                self.assertEqual([call for call in calls if call[0]=='start'], [['start', owner]])
                self.assert_only_selected_commands(calls, owner)
                self.assertTrue(any(call[0]=='exec' and any(Path(arg).name=='apfs' for arg in call) for call in calls))

    def test_bootstrap_repairs_default_readable_root_denied_view(self):
        result, calls = self.run_recovery(['--container', 'xsim-bootstrap'],
                                          running=True, root_readable=False)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual([call for call in calls if call[0]=='start'], [])
        self.assert_bootstrap_root_repair(calls)

    def test_bootstrap_root_readable_view_is_untouched(self):
        result, calls = self.run_recovery(['--container', 'xsim-bootstrap'],
                                          running=True, mounts_ready=True)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assert_only_selected_commands(calls, 'xsim-bootstrap')
        self.assertFalse(any(call[0]=='start' or '-d' in call
                             or 'umount ' in call[-1] for call in calls), calls)
        probes = [call for call in calls if 'test -r ' in call[-1]]
        self.assertEqual(len(probes), 1, calls)
        self.assertEqual(probes[0][:4], ['exec', '--user', 'root', 'xsim-bootstrap'])

    def test_stopped_bootstrap_checks_root_view_after_start(self):
        result, calls = self.run_recovery(['--container', 'xsim-bootstrap'], root_readable=False)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        repair = self.assert_bootstrap_root_repair(calls)
        self.assertEqual([call for call in calls if call[0]=='start'], [['start', 'xsim-bootstrap']])
        self.assertLess(calls.index(['start', 'xsim-bootstrap']), calls.index(repair))

    def test_bootstrap_refuses_failed_root_repair(self):
        for options in (dict(repair_exit=23), dict(repair_root_readable=False)):
            with self.subTest(options=options):
                result, calls = self.run_recovery(['--container', 'xsim-bootstrap'],
                    running=True, root_readable=False, **options)
                self.assertEqual(result.returncode, 1, result.stdout+result.stderr)
                self.assertIn('FAIL  xsim-bootstrap:', result.stdout)
                self.assertNotIn('RESULT: environment restored', result.stdout)
                self.assertFalse(any(line.startswith('DONE ') and ' restored (' in line
                                     for line in result.stdout.splitlines()))
                self.assert_only_selected_commands(calls, 'xsim-bootstrap')
                if options.get('repair_exit'):
                    self.assertIn('exited 23', result.stdout)
                else:
                    self.assertIn('not readable within 20s', result.stdout)
                    self.assert_bootstrap_root_repair(calls)

    def test_other_running_owners_keep_default_user_readiness(self):
        for owner in set(self.OWNERS)-{'xsim-bootstrap'}:
            with self.subTest(owner=owner):
                result, calls = self.run_recovery(['--container', owner],
                    running=True, mounts_ready=True, root_readable=False)
                self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                self.assert_only_selected_commands(calls, owner)
                self.assertFalse(any(call[0]=='start' or '-d' in call
                                     or 'umount ' in call[-1] for call in calls), calls)
                probes = [call for call in calls if 'test -r ' in call[-1]]
                self.assertEqual(len(probes), 1, calls)
                self.assertEqual(probes[0][:2], ['exec', owner])

    def test_legacy_default_still_recovers_original_four_containers(self):
        result, calls = self.run_recovery([])
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual({call[1] for call in calls if call[0]=='start'},
                         {'xsim-native', 'xsim-native-aux', 'xsim-bootstrap', 'xsim-display'})
        self.assertFalse(any('xsim-display-aux' in call for call in calls))

    def test_invalid_or_conflicting_scope_fails_before_docker(self):
        for args in (['--container'], ['--container','foreign'], ['--host-only','--container','xsim-native'], ['--container','xsim-native','--host-only'], ['--unknown']):
            with self.subTest(args=args):
                result, calls = self.run_recovery(args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(calls, [])
