import json
from pathlib import Path
import tempfile
import unittest
from tools import run_filesystem_identity_kernel as runner
class EvidenceRunnerTests(unittest.TestCase):
    def test_exit_streams_and_exact_command(self):
        old=runner.DATA
        with tempfile.TemporaryDirectory(dir=old.parent) as work:
            try:
                runner.DATA=Path(work)
                command=['python3','-c','import sys;print("result");sys.stderr.write("error");sys.exit(7)']
                self.assertEqual(runner.record('failed',command),7)
                p=Path(work)/'failed'
                self.assertEqual((p/'stdout').read_text(),'result\n')
                self.assertEqual((p/'stderr').read_text(),'error')
                self.assertEqual(json.loads((p/'receipt.json').read_text())['command'],command)
                with self.assertRaises(FileExistsError):runner.record('failed',command)
            finally:runner.DATA=old
    def test_server_log_tail_has_finite_extent(self):
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d:
            p=Path(d);(p/'source').write_bytes(b'old-prefix-and-new-tail')
            runner.capture_server_log(p/'source',p/'tail',8)
            self.assertEqual((p/'tail').read_bytes(),b'new-tail')
            receipt=json.loads((p/'tail.extent.json').read_text())
            self.assertEqual(receipt['length'],8);self.assertFalse(receipt['complete'])

    def test_direct_loader_is_explicit_and_has_no_other_owner(self):
        command=runner.direct_loader_command(Path('/original/lsd'),Path('/owned/overlay'),Path('/owned/prefix'))
        self.assertEqual(command[-1],'/Volumes/SystemRoot/original/lsd')
        self.assertIn('__mldr_sockpath=/owned/prefix/.darlingserver.sock',command)
        self.assertIn('__mldr_DYLD_ROOT_PATH=/usr/libexec/darling',command)
        self.assertNotIn('darling',command)
        self.assertLess(command.index('/usr/bin/env'),command.index('DYLD_ROOT_PATH=/Volumes/SystemRoot/owned/overlay'))

    def test_owner_authentication_refuses_namesakes_and_wrong_mounts(self):
        baseline=dict(Id=runner.OWNER_ID,Name='/xsim-native',State=dict(Running=False),HostConfig=dict(PidMode='',Privileged=False),Mounts=[dict(Destination='/workspace',Source='/home/sal/dev/xsim-linux',RW=True),dict(Destination='/mnt/DATA/xsim-linux-cache',Source='/mnt/DATA/xsim-linux-cache',RW=True),dict(Destination='/runtime-image.dmg',Source='/original',RW=False)])
        runner.validate_owner(baseline,False)
        import copy
        for change in ['id','running','mount','isolation','runtime']:
            candidate=copy.deepcopy(baseline)
            if change=='id':candidate['Id']='f'*64
            if change=='running':candidate['State']['Running']=True
            if change=='mount':candidate['Mounts'][0]['Source']='/other'
            if change=='isolation':candidate['HostConfig']['PidMode']='host'
            if change=='runtime':candidate['Mounts'][2]['RW']=True
            with self.subTest(change=change),self.assertRaises(RuntimeError):runner.validate_owner(candidate,False)

    def test_durable_baseline_is_exclusive_and_reverse_failure_is_fatal(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.DATA.parent) as work:
            p=Path(work)/'baseline.json'
            runner.durable_json(p,dict(value=1))
            self.assertEqual(json.loads(p.read_text()),dict(value=1))
            with self.assertRaises(FileExistsError):runner.durable_json(p,dict(value=2))
        with patch.object(runner,'record',return_value=1):
            with self.assertRaises(RuntimeError):runner.checked_reverse('failed',['umount','/owned'])

    def test_replacement_transaction_restores_existing_and_removes_new_targets(self):
        import os
        with tempfile.TemporaryDirectory(dir=runner.DATA.parent) as work:
            root=Path(work);old=root/'old';new=root/'new';source=root/'candidate'
            old.write_bytes(b'accepted');old.chmod(0o640);source.write_bytes(b'candidate')
            baseline=old.stat()
            rows=runner.backup_targets({old:source,new:source},root/'backup')
            self.assertTrue((root/'backup/baseline.json').exists())
            old.write_bytes(source.read_bytes());new.write_bytes(source.read_bytes())
            runner.restore_targets(root/'backup')
            self.assertEqual(old.read_bytes(),b'accepted');self.assertFalse(new.exists())
            self.assertEqual(old.stat().st_mode,baseline.st_mode)
            self.assertEqual(old.stat().st_mtime_ns,baseline.st_mtime_ns)
            (root/'backup/0').write_bytes(b'corrupt')
            with self.assertRaises(RuntimeError):runner.restore_targets(root/'backup')

    def test_launch_data_is_confined_and_matches_existing_producer(self):
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work)
            warning,parent=runner.prepare_launch_data(root,root/'prefix','org.test.launchd_sim')
            self.assertEqual(warning.read_bytes(),b'')
            self.assertEqual(warning.stat().st_mode&0o777,0o644)
            self.assertEqual(parent.stat().st_mode&0o777,0o700)
            with self.assertRaises(ValueError):runner.prepare_launch_data(root,root.parent/'other','test')
            with self.assertRaises(ValueError):runner.prepare_launch_data(root,root/'prefix','../other')

    def test_prefix_socket_length_refuses_before_install(self):
        runner.validate_prefix_length(Path('/mnt/DATA/xsim-linux-cache/fir2/prefix'))
        with self.assertRaises(ValueError):runner.validate_prefix_length(Path('/mnt/DATA/xsim-linux-cache/filesystem-identity-recipient-route-20261029-r2/route2/prefix'))

    def test_reuse_authenticates_prior_snapshot_and_prefix(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as work:
            root=Path(work);prefix=root/'prefix';prefix.mkdir()
            (root/'original-pins.json').write_text(json.dumps(dict(provider_snapshot_sha256=runner.CANDIDATE_PIN)))
            (root/'server-identity.json').write_text(json.dumps(dict(process=dict(argv=['darlingserver',str(prefix)]))))
            with patch.object(runner,'REUSE_RECEIPT',root),patch.object(runner,'DATA',root):
                runner.prepare_run_prefix(prefix)
                self.assertFalse(json.loads((root/'prefix-reuse.json').read_text())['new_prefix'])
                with self.assertRaises(RuntimeError):runner.prepare_run_prefix(root/'other')
            with patch.object(runner,'REUSE_RECEIPT',None):
                with self.assertRaises(RuntimeError):runner.prepare_run_prefix(prefix)

    def test_staging_requires_observer_readiness(self):
        from concurrent.futures import Future
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d:
            p=Path(d)/'armed';f=Future();f.set_result(0)
            with self.assertRaisesRegex(RuntimeError,'before arming'):runner.wait_observer_ready(p,f,1)
            p.touch();runner.wait_observer_ready(p,f,1)

    def test_bootstrap_boundary_requires_executable_parent_and_transport(self):
        suffixes=['/RuntimeRoot/sbin/launchd_sim','/RuntimeRoot/usr/lib/system/libxpc.dylib','/usr/lib/system/libsystem_kernel.dylib']
        rows=['1000-2000 r-xp 0000 00:01 1 '+s for s in suffixes]
        self.assertTrue(runner.bootstrap_maps_ready('\n'.join(rows)))
        self.assertFalse(runner.bootstrap_maps_ready('\n'.join(rows[:2])))
        self.assertFalse(runner.bootstrap_maps_ready('\n'.join(rows).replace('r-xp','r--p')))

    def test_helper_launch_preserves_original_command(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=runner.LARGE) as d:
            root=Path(d);receipt=root/'qualified.json';receipt.write_text(json.dumps(dict(successful=True,inputs=dict(observers=dict(helper='pin')))))
            command=['env','DPREFIX=/owned','darling','shell','unchanged-helper']
            with patch.object(runner,'DATA',root),patch.object(runner,'BOOTSTRAP_QUALIFICATION',receipt),patch('tools.build_filesystem_identity.sha',return_value='pin'),patch('tools.run_bootstrap_lsd_user_container.census',return_value=[dict(pid=__import__('os').getpid(),argv=['/usr/libexec/shellspawn'],state='S')]),patch.object(runner,'observe_host_launchd',return_value=0) as host,patch.object(runner,'observe_bootstrap_receiver',return_value=0),patch.object(runner,'wait_observer_ready'),patch.object(runner,'record',return_value=0) as record:
                runner.launch_bootstrap_helper(dict(helper='/owned/helper',helper_sha256='pin'),command,root/'prefix',[],root/'runtime')
            host.assert_not_called()
            self.assertIn(('original-request',command,150),[c.args for c in record.call_args_list])

    def test_live_identity_has_independent_namespace_and_mapped_bytes(self):
        import os
        result=runner.capture_process_identity(Path('/proc')/str(os.getpid()))
        self.assertEqual(result['pid_namespace'],os.readlink('/proc/self/ns/pid'))
        self.assertTrue(any(row.get('equal') for row in result['mapped_samples']))
