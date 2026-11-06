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
        sequence = ('store_replace','linux_entry','linux_return','amkrtemp','amkrtemp_return',
                    'metadata','filtered','linux_entry','linux_return','filtered_return',
                    'setter','linux_entry','linux_return','setter_return','metadata_return',
                    'move_selector','swap_ready','swap','linux_entry','linux_return','swap_return','store_return')
        for name in sequence:
            self.assertIn(name,active); active.remove(name)
            spec=cfg['stages'][name];active.difference_update(spec.get('remove',[]))
            active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
            if name == 'move_selector': active.add('swap_ready')
            self.assertLessEqual(len(active),4, (name, active))
        self.assertEqual(active,set())
        self.assertTrue(cfg['stages']['store_return']['finish'])

    def test_fallback_and_removal_banks_keep_four_slots(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        for tail in [('move_selector','fallback_ready','link','link_return','rename','rename_return',
                      'removefile','removefile_return','remove_late_done'),
                     ('removefile','removefile_return','remove_preflight_done','move_selector',
                      'swap_ready','swap','swap_return')]:
            active={'store_return','linux_entry','move_selector','removefile'}
            for name in tail:
                self.assertIn(name,active);active.remove(name)
                spec=cfg['stages'][name];active.difference_update(spec.get('remove',[]))
                active.update(spec.get('add',[]));active.update(spec.get('static_add',[]))
                if 'next_stage' in spec:active.add(tail[tail.index(name)+1])
                self.assertLessEqual(len(active),4,(name,active))

    def test_only_the_owned_server_descendants_are_selected(self):
        rows=[dict(pid=1,ppid=0,comm='darlingserver',argv=['darlingserver','/owned']),
              dict(pid=2,ppid=1,comm='mldr'),dict(pid=3,ppid=2,comm='mldr'),
              dict(pid=4,ppid=0,comm='darlingserver',argv=['darlingserver','/other']),
              dict(pid=5,ppid=4,comm='mldr')]
        self.assertEqual([p['pid'] for p in observer.owned_processes(rows,'/owned')],[1,2,3])

    def test_linux_paths_distinguish_swap_at_from_link(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        expressions=cfg['stages']['linux_entry']['capture']
        regs=dict(rdi=316,rsi=-100,rdx=1,rcx=-100,r8=2,string=lambda p:{1:'/expanded/new',2:'/expanded/old'}[p])
        self.assertEqual(eval(expressions['path'],{'__builtins__':{}},regs),'/expanded/new')
        self.assertEqual(eval(expressions['second_path'],{'__builtins__':{}},regs),'/expanded/old')

    def test_candidate_arguments_and_errno_are_passive(self):
        cfg=observer.configure(dict(images={'kernel':dict(sha256='host'),
            'adapter':dict(sha256='09ec68890e8a05bbbe2dd23b3eb3b8696ba85279083824a81afabe60466f790b')}))
        for name, address in [('filtered',0x1b170),('setter',0x1be30),
                              ('amkrtemp',0x2384a),('swap',0x2449b),('removefile',0x24f76),
                              ('link',0x25062),('rename',0x24c45)]:
            self.assertEqual(cfg['stages'][name]['vm'],address)
            self.assertEqual(cfg['stages'][name]['capture']['path'],'string(rdi)')
        expr=cfg['stages']['setter_return']['capture']['errno']
        self.assertEqual(eval(expr, {'__builtins__':{}}, dict(tsd_errno=lambda:2)),2)

    def test_actual_signal_trap_fault_periodic_and_detach(self):
        with patch.object(signals,'controller',observer),patch.object(signals,'render',observer.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method):getattr(signals.DiagnosticModeTests(),method)()


if __name__=='__main__':unittest.main()
