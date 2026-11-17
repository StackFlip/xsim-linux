import tempfile, unittest, struct
from pathlib import Path
from tools.reduce_call_timing import reduce as reference,MAGIC
from tools.reduce_call_timing_stream import reduce
class StreamTests(unittest.TestCase):
    def test_matches_reference_including_ties_and_backlog(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);header=root/'rpc.h';header.write_text('dserver_callnum_one = 1,\ndserver_callnum_two = 2,\n')
            rows=[[10,10,1,100,200,300,500,600,50,1,4,0,0],[20,20,2,101,0,0,0,0,0,0,0,0,0],[10,10,1,100,200,300,500,600,50,1,4,0,0]]
            raw=root/'raw';raw.write_bytes(struct.pack('<9Q',MAGIC,1,13,100,9,len(rows),2,3,2000000100)+b''.join(struct.pack('<13Q',*r) for r in rows))
            self.assertEqual(reduce(raw,header),reference(raw,header))
            raw.write_bytes(raw.read_bytes()[:-1])
            with self.assertRaises(ValueError):reduce(raw,header)
