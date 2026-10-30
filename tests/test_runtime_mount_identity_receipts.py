import os
import unittest
from tools import inspect_runtime_mount_identity as m

class Receipts(unittest.TestCase):
    def test_kernel_connection_required(self):
        self.assertEqual(m.connection('ino:\t11\nfuse_connection:\t126\n'),126)
        for value in ('mnt_id: 126','fuse_connection: 1\nfuse_connection: 2'):
            with self.assertRaises(ValueError):m.connection(value)
    def test_mount_attachment_separate_from_device(self):
        rows=m.mount_rows('10 1 0:99 / /a ro - fuse image ro\n11 1 0:99 / /b ro - fuse image ro')
        self.assertNotEqual(rows[0]['id'],rows[1]['id'])
        self.assertEqual(rows[0]['device'],rows[1]['device'])
    def test_real_path_and_error(self):
        r=m.linux_path('/')
        self.assertEqual(r['statfs']['result'],0)
        self.assertEqual(r['statfs']['fsid'],r['fstatfs']['fsid'])
        r=m.linux_path('/no-such-runtime-mount-identity')
        self.assertEqual(r['statfs']['errno'],2)
        self.assertEqual(r['open_error']['errno'],2)
    def test_process_birth_and_namespace(self):
        a=m.process(os.getpid());b=m.process(os.getpid())
        self.assertEqual(a['birth'],b['birth']);self.assertEqual(a['namespace'],b['namespace'])
        self.assertEqual(len(a['sha256']),64)
    def test_darwin_attribute_contract(self):
        self.assertIn('a={5,0,6,0,0,0,0}',m.DARWIN_SOURCE)
        for name in ('statfs','fstatfs','getfsstat','getattrlist'):
            self.assertIn(name+'(',m.DARWIN_SOURCE)


class VisibleNamespaceTests(__import__('unittest').TestCase):
    def test_records_all_paths_and_reports_epoch_change(self):
        from unittest.mock import patch
        from tools import inspect_runtime_mount_identity as m
        table='7 1 1:2 / /target\\040space rw - fuse none rw\n8 7 1:3 / /target\\040space rw - fuse none rw\n'
        with patch.object(m.Path,'read_text',side_effect=[table,table+'changed']),patch.object(m,'linux_path',return_value={'open_error':{'errno':13}}) as call:
            result=m.visible_namespace()
        self.assertFalse(result['unchanged'])
        self.assertEqual(len(result['records']),2)
        self.assertEqual([c.args[0] for c in call.call_args_list],['/target space','/target space'])
        self.assertEqual(result['records'][0]['descriptor']['open_error']['errno'],13)
