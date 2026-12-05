import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from tools.clean_prefix_accounts import add_account, ensure_system_accounts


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
                self.assertTrue(text.startswith('root:'), n)
            self.assertIn('_iconservices:*:240:240:IconServices:/var/empty:/usr/bin/false', (p / 'passwd').read_text().splitlines())
            self.assertIn('_iconservices:*:240:240::0:0:IconServices:/var/empty:/usr/bin/false', (p / 'master.passwd').read_text().splitlines())
            self.assertIn('_iconservices:*:240:', (p / 'group').read_text().splitlines())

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
                ],
            )
            self.assertEqual(
                (p / 'group').read_text().splitlines(),
                ['wheel:*:0:root', '_iconservices:*:240:'],
            )

            # Re-running is idempotent, and adding master.passwd later populates only the missing file.
            self.assertEqual(ensure_system_accounts(d), [])
            (p / 'master.passwd').write_text('root:*:0:0::0:0:System Administrator:/var/root:/bin/sh\n')
            updated2 = ensure_system_accounts(d)
            self.assertEqual(updated2, [str(p / 'master.passwd')])
            self.assertEqual((p / 'master.passwd').read_text().count('_iconservices:*:240:'), 1)

            # Matching by id 240 under a different name also prevents duplication.
            (p / 'passwd').write_text('custom:*:240:240:Custom:/var/empty:/usr/bin/false\n')
            self.assertEqual(ensure_system_accounts(d), [])
