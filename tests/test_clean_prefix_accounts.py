import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from tools.clean_prefix_accounts import add_account, ensure_system_accounts, sync_resolv_conf


class AccountTests(unittest.TestCase):
    def test_real_account_added_once_preserves_root(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'private/etc';p.mkdir(parents=True)
            for n in ('passwd','master.passwd','group'):(p/n).write_text('root:*:0:0:root\n')
            with patch('pwd.getpwuid',return_value=SimpleNamespace(pw_name='test',pw_uid=1000,pw_gid=1000,pw_dir='/home/test',pw_shell='/bin/bash')):
                account = add_account(d)
                add_account(d)
            self.assertEqual(account, {'name': 'test', 'uid': 1000, 'gid': 1000})
            self.assertEqual((p/'master.passwd').read_text().count('test:*:1000:'),1)
            self.assertTrue((p/'passwd').read_text().startswith('root:'))
            for n in ('passwd', 'master.passwd', 'group'):
                text = (p / n).read_text()
                self.assertEqual(text.count('_iconservices:*:240:'), 1, n)
                self.assertEqual(text.count('_trustd:*:282:'), 1, n)
                self.assertEqual(text.count('_securityd:*:64:'), 1, n)
                self.assertEqual(text.count('_distnote:*:241:'), 1, n)
                self.assertEqual(text.count('_locationd:*:205:'), 1, n)
                self.assertTrue(text.startswith('root:'), n)
            self.assertIn('_iconservices:*:240:240:IconServices:/var/empty:/usr/bin/false', (p / 'passwd').read_text().splitlines())
            self.assertIn('_iconservices:*:240:240::0:0:IconServices:/var/empty:/usr/bin/false', (p / 'master.passwd').read_text().splitlines())
            self.assertIn('_iconservices:*:240:', (p / 'group').read_text().splitlines())
            self.assertIn('_trustd:*:282:282:Trust Evaluation Agent:/var/empty:/usr/bin/false', (p / 'passwd').read_text().splitlines())
            self.assertIn('_trustd:*:282:282::0:0:Trust Evaluation Agent:/var/empty:/usr/bin/false', (p / 'master.passwd').read_text().splitlines())
            self.assertIn('_trustd:*:282:', (p / 'group').read_text().splitlines())
            self.assertIn('_securityd:*:64:64:securityd:/var/empty:/usr/bin/false', (p / 'passwd').read_text().splitlines())
            self.assertIn('_securityd:*:64:64::0:0:securityd:/var/empty:/usr/bin/false', (p / 'master.passwd').read_text().splitlines())
            self.assertIn('_securityd:*:64:', (p / 'group').read_text().splitlines())
            self.assertIn('_distnote:*:241:241:DistNote:/var/empty:/usr/bin/false', (p / 'passwd').read_text().splitlines())
            self.assertIn('_distnote:*:241:241::0:0:DistNote:/var/empty:/usr/bin/false', (p / 'master.passwd').read_text().splitlines())
            self.assertIn('_distnote:*:241:', (p / 'group').read_text().splitlines())
            self.assertIn('_locationd:*:205:205:Location Services:/var/db/locationd:/usr/bin/false', (p / 'passwd').read_text().splitlines())
            self.assertIn('_locationd:*:205:205::0:0:Location Services:/var/db/locationd:/usr/bin/false', (p / 'master.passwd').read_text().splitlines())
            self.assertIn('_locationd:*:205:', (p / 'group').read_text().splitlines())

    def test_ensure_system_accounts_standalone_and_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'private/etc'
            p.mkdir(parents=True)
            # Only passwd and group exist (master.passwd omitted), one without trailing newline.
            (p / 'passwd').write_text('root:*:0:0:System Administrator:/var/root:/bin/sh')
            (p / 'group').write_text('wheel:*:0:root\n')

            updated1 = ensure_system_accounts(d)
            self.assertEqual(sorted(updated1), [str(p / 'group'), str(p / 'passwd')])
            self.assertFalse((p / 'master.passwd').exists())
            self.assertEqual(
                (p / 'passwd').read_text().splitlines(),
                [
                    'root:*:0:0:System Administrator:/var/root:/bin/sh',
                    '_iconservices:*:240:240:IconServices:/var/empty:/usr/bin/false',
                    '_trustd:*:282:282:Trust Evaluation Agent:/var/empty:/usr/bin/false',
                    '_securityd:*:64:64:securityd:/var/empty:/usr/bin/false',
                    '_distnote:*:241:241:DistNote:/var/empty:/usr/bin/false',
                    '_locationd:*:205:205:Location Services:/var/db/locationd:/usr/bin/false',
                ],
            )
            self.assertEqual(
                (p / 'group').read_text().splitlines(),
                [
                    'wheel:*:0:root',
                    '_iconservices:*:240:',
                    '_trustd:*:282:',
                    '_securityd:*:64:',
                    '_distnote:*:241:',
                    '_locationd:*:205:',
                ],
            )

            # Re-running is idempotent, and adding master.passwd later populates only the missing file.
            self.assertEqual(ensure_system_accounts(d), [])
            (p / 'master.passwd').write_text('root:*:0:0::0:0:System Administrator:/var/root:/bin/sh\n')
            updated2 = ensure_system_accounts(d)
            self.assertEqual(updated2, [str(p / 'master.passwd')])
            self.assertEqual((p / 'master.passwd').read_text().count('_iconservices:*:240:'), 1)
            self.assertEqual((p / 'master.passwd').read_text().count('_trustd:*:282:'), 1)
            self.assertEqual((p / 'master.passwd').read_text().count('_securityd:*:64:'), 1)
            self.assertEqual((p / 'master.passwd').read_text().count('_distnote:*:241:'), 1)
            self.assertEqual((p / 'master.passwd').read_text().count('_locationd:*:205:'), 1)

            # Matching by id (240 / 282 / 64 / 241 / 205) under custom names also prevents duplication.
            (p / 'passwd').write_text(
                'custom_i:*:240:240:Custom:/var/empty:/usr/bin/false\n'
                'custom_t:*:282:282:Custom:/var/empty:/usr/bin/false\n'
                'custom_s:*:64:64:Custom:/var/empty:/usr/bin/false\n'
                'custom_d:*:241:241:Custom:/var/empty:/usr/bin/false\n'
                'custom_l:*:205:205:Custom:/var/db/locationd:/usr/bin/false\n'
            )
            self.assertEqual(ensure_system_accounts(d), [])

    def test_sync_resolv_conf_copy_idempotent_update_and_missing_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = root / 'prefix'
            src = root / 'host_resolv.conf'

            # Missing private/etc and missing source are both safe no-ops.
            r_missing_dir = sync_resolv_conf(prefix, source=src)
            self.assertFalse(r_missing_dir['synced'])
            self.assertFalse(r_missing_dir['changed'])

            etc = prefix / 'private/etc'
            etc.mkdir(parents=True)
            r_missing_src = sync_resolv_conf(prefix, source=src)
            self.assertFalse(r_missing_src['synced'])
            self.assertFalse((etc / 'resolv.conf').exists())

            # Initial sync copies bytes and parses nameservers.
            src.write_text('search tail7479bc.ts.net\nnameserver 192.168.10.1\n')
            r1 = sync_resolv_conf(prefix, source=src)
            self.assertTrue(r1['synced'])
            self.assertTrue(r1['changed'])
            self.assertEqual(r1['nameservers'], ['192.168.10.1'])
            self.assertEqual((etc / 'resolv.conf').read_text(), 'search tail7479bc.ts.net\nnameserver 192.168.10.1\n')
            self.assertEqual((etc / 'resolv.conf').stat().st_mode & 0o777, 0o644)

            # Second sync with identical contents reports changed=False.
            r2 = sync_resolv_conf(prefix, source=src)
            self.assertTrue(r2['synced'])
            self.assertFalse(r2['changed'])

            # Updated contents overwrite cleanly.
            src.write_text('nameserver 1.1.1.1 # cloudflare\nnameserver 8.8.8.8\n')
            r3 = sync_resolv_conf(prefix, source=src)
            self.assertTrue(r3['synced'])
            self.assertTrue(r3['changed'])
            self.assertEqual(r3['nameservers'], ['1.1.1.1', '8.8.8.8'])
            self.assertEqual((etc / 'resolv.conf').read_text(), 'nameserver 1.1.1.1 # cloudflare\nnameserver 8.8.8.8\n')
