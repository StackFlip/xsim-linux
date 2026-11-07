import unittest
from tools.measure_display_registration import configuration
from tools.observe_lsd_registration import render

class DisplayRegistrationMeasurementTests(unittest.TestCase):
    def test_image_pins_are_full_sha256_digests(self):
        cfg=configuration(dict(pid=12,start="34"))
        for image in (cfg, *cfg["images"].values()):
            self.assertEqual(len(bytes.fromhex(image["sha256"])),32)

    def test_success_and_failure_paths_fit_hardware_slots(self):
        cfg=configuration(dict(pid=12,start='34'))
        for result in (0, -43):
            active=set(cfg['initial'])
            for role in ('fs_call','fs_return','context_return','bundle_return'):
                if role not in active: continue
                spec=cfg['stages'][role]
                active.remove(role)
                active.update(spec.get('static_add',[]))
                if 'next_stage' in spec:
                    active.add(eval(spec['next_stage'],{},dict(rax=result)))
                self.assertEqual(len(active),4)
            self.assertIn('fs_call',active)
        self.assertIn('handle SIG34 SIG35',render(cfg))
        self.assertIn('gdb.BP_HARDWARE_BREAKPOINT',render(cfg))
        self.assertEqual(cfg['stages']['fsid_return']['vm'],0x1ec15)
