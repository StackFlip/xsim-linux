import importlib.util
from pathlib import Path
import tempfile
import json
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import run_display_hid_aux as m
class Isolation(unittest.TestCase):
    def test_protected_container(self):
        with self.assertRaises(ValueError):m.record('forbidden',['docker','exec','xsim-display','true'])
    def test_frozen_hash_and_mode(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'payload').write_text('x');(p/'payload').chmod(0o444)
            (p/'snapshot.json').write_text(json.dumps({'files':{'payload':m.sha(p/'payload')}}));(p/'snapshot.json').chmod(0o444)
            self.assertIn('payload',m.frozen(p)['files'])
            (p/'payload').chmod(0o644)
            with self.assertRaises(ValueError):m.frozen(p)
    def test_explicit_prefix(self):
        self.assertIn('DPREFIX='+str(m.P),m.G);self.assertIn('xsim-display-aux',m.G)

    def test_installed_verification_rejects_drift(self):
        self.assertEqual(m.compare_installed({'/a':'123'},'123  /a\n'),{'/a':'123'})
        with self.assertRaises(ValueError):m.compare_installed({'/a':'123'},'456  /a\n')

    def test_alias_refuses_mismatch_and_preserves_original(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);image=root/'ios-mount-root'/m.SUFFIX/'usr/lib/system/libsystem_sim_kernel.dylib'
            image.parent.mkdir(parents=True);image.write_bytes(b'original')
            digest=m.sha(image)
            result=m.ensure_alias(root,digest)
            self.assertTrue(result['created']);self.assertEqual(m.sha(image),digest)
            self.assertFalse(m.ensure_alias(root,digest)['created'])
            (root/'ios-mount').unlink();(root/'ios-mount').symlink_to('/wrong')
            with self.assertRaisesRegex(ValueError,'mismatching'):m.ensure_alias(root,digest)
            with self.assertRaisesRegex(ValueError,'hash mismatch'):m.ensure_alias(root,'bad')

    def test_replace_only_receipted_absolute_alias(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);alias=root/'ios-mount';alias.symlink_to('/ios-mount-root')
            receipt=root/'receipt.json';receipt.write_text(json.dumps(dict(exit_code=0,stdout=json.dumps(dict(alias=dict(created=True,target='/ios-mount-root'))))))
            m.replace_owned_absolute(root,receipt);self.assertFalse(alias.is_symlink())
            alias.symlink_to('/other')
            with self.assertRaisesRegex(ValueError,'changed'):m.replace_owned_absolute(root,receipt)

    def lifetime_fixture(self):
        server=dict(pid=10,birth='100',state='S',ppid=1,namespace='pid:[1]',exe='/usr/bin/darlingserver',sha256='a'*64,argv=['darlingserver',str(m.P),'0','0','4','0'],tracers={'10':'TracerPid: 0'})
        host=dict(pid=11,birth='101',state='S',ppid=10,namespace='pid:[2]',exe='/usr/libexec/darling/usr/libexec/darling/mldr',sha256='b'*64,argv=['/sbin/launchd',''],tracers={'11':'TracerPid: 0'})
        rows=[server,host]
        return dict(container=m.OWNER,prefix=str(m.P),identities=json.loads(json.dumps(rows))),rows

    def test_current_lifetimes_and_reuse_refusal(self):
        baseline,rows=self.lifetime_fixture()
        self.assertEqual(m.compare_lifetimes(baseline,rows),rows)
        rows[0]['birth']='999'
        with self.assertRaisesRegex(ValueError,'birth'):m.compare_lifetimes(baseline,rows)

    def test_current_wrong_prefix_refused(self):
        baseline,rows=self.lifetime_fixture();baseline['prefix']='/other'
        with self.assertRaisesRegex(ValueError,'prefix'):m.compare_lifetimes(baseline,rows)
        baseline,rows=self.lifetime_fixture()
        rows[0]['argv'][1]='/other';baseline['identities'][0]['argv'][1]='/other'
        with self.assertRaisesRegex(ValueError,'prefix'):m.compare_lifetimes(baseline,rows)

    def test_current_stale_namespace_tracer_relationship_refused(self):
        for key,value in [('namespace','pid:[9]'),('sha256','bad'),('state','Z'),('tracers',{'10':'TracerPid: 7'}),('ppid',90)]:
            baseline,rows=self.lifetime_fixture();rows[0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):m.compare_lifetimes(baseline,rows)
        baseline,rows=self.lifetime_fixture();rows[1]['ppid']=90;baseline['identities'][1]['ppid']=90
        with self.assertRaisesRegex(ValueError,'relationship'):m.compare_lifetimes(baseline,rows)
