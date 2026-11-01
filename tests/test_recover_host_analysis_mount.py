"""Host-only recovery checks, without mounting or contacting Docker."""
from pathlib import Path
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
    def run_recovery(self, arguments):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            cache = d/'cache'
            cache.mkdir()
            commands = d/'bin'
            commands.mkdir()
            calls = d/'docker.jsonl'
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
            docker = commands/'docker'
            docker.write_text('''#!/usr/bin/python3
import os,sys,json
from pathlib import Path
with open(os.environ['CALLS'],'a') as stream:stream.write(json.dumps(sys.argv[1:])+'\\n')
args=sys.argv[1:]
state=Path(os.environ['STATE']);state.mkdir(exist_ok=True)
if args[0]=='inspect' and '-f' in args:print('true' if (state/args[-1]).exists() else 'false')
elif args[0]=='start':(state/args[1]).touch()
elif args[0]=='exec':
 owner=next(arg for arg in args if arg.startswith('xsim-'))
 mounts=state/(owner+'.mounts')
 mounted=json.loads(mounts.read_text()) if mounts.exists() else []
 if any(Path(arg).name=='apfs' for arg in args):
  mounted.append(args[-1]);mounts.write_text(json.dumps(mounted))
 elif 'findmnt' in args:
  if args[-1] not in mounted:sys.exit(1)
  print('fuse fixture')
 else:print('fuse fixture')
''')
            docker.chmod(0o755)
            env = dict(os.environ, PATH=str(commands)+':'+os.environ['PATH'],
                       XSIM_RECOVERY_CACHE=str(cache), XSIM_RECOVERY_CACHE_SOURCE=str(cache),
                       XSIM_RECOVERY_RESTORE_LOGS=str(d/'no-restore-logs'),
                       XSIM_RECOVERY_APFS=str(apfs), XSIM_RECOVERY_DMG=str(dmg),
                       CALLS=str(calls), STATE=str(d/'started'))
            result = subprocess.run(['bash', str(ROOT/'tools/recover_environment.sh'), *arguments],
                                    env=env, capture_output=True, text=True, timeout=5)
            import json
            return result, [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []

    def test_host_only_never_calls_docker(self):
        result, calls = self.run_recovery(['--host-only'])
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('host recovery complete', result.stdout)
        self.assertEqual(calls, [])

    def test_each_selected_owner_starts_and_mounts_only_itself(self):
        owners = ('xsim-native', 'xsim-native-aux', 'xsim-bootstrap', 'xsim-display', 'xsim-display-aux')
        for owner in owners:
            with self.subTest(owner=owner):
                result, calls = self.run_recovery(['--container', owner])
                self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                self.assertEqual([call for call in calls if call[0]=='start'], [['start', owner]])
                for call in calls:
                    if call[0] in ('inspect', 'start', 'exec'):
                        self.assertIn(owner, call)
                        self.assertFalse(set(owners)-{owner} & set(call))
                self.assertTrue(any(call[0]=='exec' and any(Path(arg).name=='apfs' for arg in call) for call in calls))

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
