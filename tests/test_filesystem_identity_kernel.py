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
