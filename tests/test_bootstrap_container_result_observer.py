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
