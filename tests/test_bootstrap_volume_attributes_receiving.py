import unittest
from tools import receive_bootstrap_volume_attributes as r
class ReceivingTests(unittest.TestCase):
    def test_complete_handoff_and_pair(self):
        _,provider,rollback=r.authenticate()
        self.assertEqual({n:provider['files'][n] for n in r.ADAPTERS},r.ADAPTERS)
        self.assertNotEqual(provider['files']['libxsim_kernel.dylib'],rollback['files']['libxsim_kernel.dylib'])
    def test_wrong_composition_refused(self):
        with self.assertRaises((AssertionError,TypeError)):
            r.guard({'names':{'prefix':'/other'}})
    def test_host_and_container_controller_routing_preserves_arguments(self):
        from unittest.mock import patch
        from pathlib import Path
        with patch.object(r,'DEPENDENCIES',[]),patch.object(r.c,'pinned_platform_state'),patch.object(r.c,'run') as run:
            r.install_routing()
            r.c.run('host',['python3',str(r.c.ROOT/'tools/run_bootstrap_lsd_user_container.py'),'--verify-restored'])
            self.assertEqual(run.call_args.args[1],['python3',str(Path(r.__file__).resolve()),'--verify-restored'])
            r.c.run('container',['docker','exec','xsim-bootstrap','python3','/workspace/tools/run_bootstrap_lsd_user_container.py','--original'])
            self.assertEqual(run.call_args.args[1][-2:],[r.SELF,'--original'])
    def test_only_completed_capture_publishes_existing_controller_completion(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
            d=Path(directory);(d/'user-resource.stdout').write_text('original result bytes')
            v=d/'observer-detach-validation.json'
            v.write_text(json.dumps(dict(completed=False,validated=True,tracer_pid=0)))
            self.assertFalse(r.publish_completion(d));self.assertFalse((d/'registration-observer.stdout').exists())
            v.write_text(json.dumps(dict(completed=True,validated=True,tracer_pid=0)))
            self.assertTrue(r.publish_completion(d));self.assertEqual((d/'registration-observer.stdout').read_bytes(),(d/'user-resource.stdout').read_bytes())
