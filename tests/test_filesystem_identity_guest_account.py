"""Guest account consistency, conflict refusal and exact rollback."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from tools.stage_filesystem_identity_guest_account import profile,payloads,stage,restore

class AccountTests(unittest.TestCase):
    def test_named_duplicate_resolution(self):
        p=profile('ubuntu:x:1000:1000:Ubuntu:/home/ubuntu:/bin/bash\nxsim:x:1000:1000::/home/xsim:/bin/sh\n','ubuntu:x:1000:\nxsim:x:1000:\n','xsim')
        self.assertEqual(p['name'],'xsim');self.assertEqual(len(p['duplicate_uid_rows']),2)
        with self.assertRaises(ValueError):profile('ubuntu:x:1000:1000:Ubuntu:/home/ubuntu:/bin/bash','ubuntu:x:1000:','xsim')

    def test_consistent_append_rollback_and_rejection(self):
        p=profile('xsim:x:1000:1000::/home/xsim:/bin/sh','xsim:x:1000:','xsim')
        raw={'passwd':b'root:*:0:0:Root:/root:/bin/sh\n','master.passwd':b'root:*:0:0::0:0:Root:/root:/bin/sh\n','group':b'wheel:*:0:root\n'}
        data=payloads(raw,p)
        for k in raw:self.assertTrue(data[k].startswith(raw[k]));self.assertIn(b'xsim:*:1000:1000',data[k] if k!='group' else data['passwd'])
        with self.assertRaises(ValueError):payloads(data,p)
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            prefix=Path(d)/'prefix';etc=prefix/'private/etc';etc.mkdir(parents=True)
            for k,v in raw.items():(etc/k).write_bytes(v);(etc/k).chmod(0o640)
            baseline={k:((etc/k).stat().st_mode,(etc/k).stat().st_uid,(etc/k).stat().st_gid,(etc/k).stat().st_mtime_ns) for k in raw}
            stage(prefix,Path(d)/'backup',p);restore(Path(d)/'backup')
            for k in raw:
                path=etc/k;s=path.stat();self.assertEqual(path.read_bytes(),raw[k]);self.assertEqual((s.st_mode,s.st_uid,s.st_gid,s.st_mtime_ns),baseline[k])
            (etc/'passwd').unlink();(etc/'passwd').symlink_to('/etc/passwd')
            with self.assertRaises(ValueError):stage(prefix,Path(d)/'refused',p)

    def test_failure_rolls_back_all_files(self):
        p=dict(name='xsim',uid=1000,gid=1000,home='/home/xsim',shell='/bin/sh')
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            prefix=Path(d)/'prefix';etc=prefix/'private/etc';etc.mkdir(parents=True)
            for name in ['passwd','master.passwd','group']:(etc/name).write_bytes(b'# preserved\n')
            from tools.run_filesystem_identity_kernel import durable_json
            def fail(path,value):
                if path.name=='staged.json':raise OSError('injected failure after writes')
                durable_json(path,value)
            with patch('tools.run_filesystem_identity_kernel.durable_json',side_effect=fail):
                with self.assertRaises(OSError):stage(prefix,Path(d)/'backup',p)
            for name in ['passwd','master.passwd','group']:self.assertEqual((etc/name).read_bytes(),b'# preserved\n')
