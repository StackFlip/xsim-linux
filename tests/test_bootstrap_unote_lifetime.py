import json
from pathlib import Path
import tempfile
import unittest
from tools.run_bootstrap_unote_lifetime import stage, lifetime, bridge_plan, host_job


class UnoteLifetimeTests(unittest.TestCase):
    def test_only_authored_path_and_prefix_relocated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';source.mkdir()
            (source/'jobs').mkdir()
            original={'config':str(source), 'prefix':'/mnt/DATA/xsim-linux-cache/bootstrap-w40-prefix',
                      'apple':'/RuntimeRoot/usr/libexec/backboardd', 'flags':402}
            (source/'jobs/job.json').write_text(json.dumps(original))
            before=(source/'jobs/job.json').read_bytes()
            pins=stage(source,root/'target','/accepted/prefix')
            actual=json.loads((root/'target/jobs/job.json').read_text())
            self.assertEqual(actual,dict(original,config=str(root/'target'),prefix='/accepted/prefix'))
            self.assertEqual((source/'jobs/job.json').read_bytes(),before)
            self.assertEqual(set(pins),{'jobs/job.json'})

    def test_refuses_source_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';source.mkdir()
            (source/'link').symlink_to('/etc/passwd')
            with self.assertRaises(ValueError):stage(source,root/'target','/accepted/prefix')

    def test_pid_reuse_changes_cleanup_identity(self):
        self.assertNotEqual(lifetime(dict(pid=1,start='11')),lifetime(dict(pid=1,start='12')))

    def test_bridge_plan_uses_accepted_prefix_and_short_sockets(self):
        from unittest.mock import patch
        plan={'launch_plan':{'host_processes_in_order':[{'command':['/mnt/DATA/xsim-linux-cache/bootstrap-w40-prefix-bridge/xsim-display']}]}}
        with patch.object(Path,'read_text',return_value=json.dumps(plan)):
            result,paths=bridge_plan('/accepted/prefix',Path('/mnt/DATA/xsim-linux-cache/bootstrap-backboardd-unote-20261028-r1'))
        self.assertEqual(result[0]['command'][0],'/accepted/prefix-bridge/xsim-display')
        self.assertLess(len(paths['<darwin frame socket>']),104)

    def test_host_job_preserves_environment_arguments_and_removes_exact_label(self):
        item=dict(name='sfb-listener',environment={'REAL':'value'},arguments=['/accepted/sfb-listener','<frame>'])
        command,remove=host_job(item,'/accepted/prefix',Path('/out'),{'<frame>':'/socket'})
        self.assertEqual(command[-3:],['REAL=value','/accepted/sfb-listener','/socket'])
        self.assertEqual(command[command.index('-l')+1],remove[-1])
        self.assertEqual(remove[1],'remove')


if __name__=='__main__':unittest.main()
