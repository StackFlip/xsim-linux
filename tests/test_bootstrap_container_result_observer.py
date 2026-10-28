import unittest
from tools.observe_bootstrap_container_result import compare_samples

class PassiveJoinTests(unittest.TestCase):
    def row(self,pid,when,data,action):
        return dict(pid=pid,start='7',tid=pid,call={'generation':2},line='Successfully '+action,
                    unix_time=when,hex=data.hex(),logged_size=len(data))
    def test_exact_complete_cross_process_payload_is_only_a_byte_match(self):
        body=b'ReplyContainerSet\0'+b'x'*40
        rows=[self.row(1,1,body,'read'),self.row(2,2,b'header'+body+b'trailer','wrote')]
        result=compare_samples(rows)
        self.assertEqual(result['byte_matches'][0]['payload_offset'],6)
        self.assertEqual(result['outer_api_result'],'unmeasured')
    def test_partial_or_stale_or_same_process_cannot_join(self):
        body=b'ReplyContainerSet\0'+b'x'*40
        for pid,when,partial in [(1,2,False),(2,12,False),(2,2,True)]:
            send=self.row(1,1,body,'read')
            if partial:send['logged_size']+=1
            self.assertEqual(compare_samples([send,self.row(pid,when,body,'wrote')])['byte_matches'],[])

    def test_headers_are_joined_only_with_same_thread_generation(self):
        import struct
        body=b'ReplyContainerSet\0'+b'x'*40
        header=struct.pack('<7I',19,len(body)+24,123,456,0,0x40000000,0)
        rows=[self.row(1,0,header,'read'),self.row(1,1,body,'read'),
              self.row(2,2,header[:24]+body,'wrote')]
        result=compare_samples(rows)['byte_matches'][0]
        self.assertEqual(result['sender_header']['local'],456)
        self.assertEqual(result['receiver_header']['id'],0x40000000)
        rows[1]['call']={'generation':3}
        self.assertIsNone(compare_samples(rows)['byte_matches'][0]['sender_header'])


class ControllerTests(unittest.TestCase):
    def test_owner_request_interrupts_only_debugger_child(self):
        import tempfile
        import subprocess
        import sys
        from pathlib import Path
        from tools.observe_bootstrap_container_result import controlled_debugger
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'stop').touch()
            result=controlled_debugger([sys.executable,'-c','import time; time.sleep(30)'],root/'stop',10,root/'out',root/'err')
            self.assertEqual(result['end_reason'],'owner-cleanup')
            self.assertNotIn('forced',result['end_reason'])

    def test_phases_keep_native_outer_return_and_public_error_separate(self):
        import json
        from pathlib import Path
        from tools.observe_bootstrap_container_result import user_resource_config
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        result=user_resource_config(original)
        stages=result['stages']
        self.assertEqual(stages['user_entry']['vm'],0xc15ac)
        self.assertEqual(stages['user_entry']['next_address'],'word(rsp)')
        self.assertEqual(stages['user_path']['vm'],0xc1687)
        self.assertEqual(stages['url_entry']['capture']['error_out'],'rcx')
        self.assertIn("saved['url_entry']['error_out']",stages['url_return']['capture']['error'])
        self.assertEqual(stages['returned']['static_add'] if 'static_add' in stages['returned'] else [],[])
        self.assertTrue(stages['returned']['finish'])
        self.assertNotIn('helper_directory',result)
        self.assertEqual(original['initial'],['path','call','volume_property_call'])


# Exercise the reused staged renderer against real signals, traps, faults,
# dynamic return sites, image refusals, attribute results and bounded detach.
from tests.test_lsd_registration_observer import RegistrationObserverTests

class ImageRefusalTests(unittest.TestCase):
    def test_missing_actual_executable_mapping_refuses(self):
        import os
        from tools.observer_mapped_image import checked_image_site
        with self.assertRaisesRegex(ValueError,'no executable image'):
            checked_image_site(os.getpid(),'','missing',0,'0'*64,lambda a,n:b'')
