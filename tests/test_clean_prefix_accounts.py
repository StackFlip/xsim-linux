import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from tools.clean_prefix_accounts import add_account
class AccountTests(unittest.TestCase):
    def test_real_account_added_once_preserves_root(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'private/etc';p.mkdir(parents=True)
            for n in ('passwd','master.passwd','group'):(p/n).write_text('root:*:0:0:root\n')
            with patch('pwd.getpwuid',return_value=SimpleNamespace(pw_name='test',pw_uid=1000,pw_gid=1000,pw_dir='/home/test',pw_shell='/bin/bash')):
                add_account(d);add_account(d)
            self.assertEqual((p/'master.passwd').read_text().count('test:*:1000:'),1)
            self.assertTrue((p/'passwd').read_text().startswith('root:'))
