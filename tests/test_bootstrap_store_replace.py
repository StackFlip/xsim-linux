"""Qualify the replacement preflight observer on real ordinary signals/faults."""
import unittest
from unittest.mock import patch
from tools import observe_bootstrap_store_replace as observer
from tests import test_bootstrap_diagnostic_mode as signals


class StoreReplaceTests(unittest.TestCase):
    def test_bsd_path_capture_distinguishes_getxattr_from_fgetxattr(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        expression=cfg['stages']['bsd_entry']['capture']['path']
        def read(address):
            self.assertEqual(address,0x123400);return '/real/store.csstore'
        self.assertEqual(eval(expression,{'__builtins__':{}},dict(rax=234,rdi=0x123400,string=read)), '/real/store.csstore')
        self.assertIsNone(eval(expression,{'__builtins__':{}},dict(rax=235,rdi=15,string=read)))

    def test_nested_preflight_and_bsd_returns_keep_four_slots(self):
        cfg = observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        active=set(cfg['initial'])
        for name in ('store_replace','attr_entry','attrat_entry','bsd_entry','bsd_return',
                     'attrat_return','attr_return','bsd_entry','bsd_return','store_return'):
            self.assertIn(name,active); active.remove(name)
            spec=cfg['stages'][name];active.difference_update(spec.get('remove',[]))
            active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
            self.assertLessEqual(len(active),4)
        self.assertEqual(active,set())
        self.assertTrue(cfg['stages']['store_return']['finish'])

    def test_actual_signal_trap_fault_periodic_and_detach(self):
        with patch.object(signals,'controller',observer),patch.object(signals,'render',observer.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):getattr(signals.DiagnosticModeTests(),method)()


if __name__=='__main__':unittest.main()
