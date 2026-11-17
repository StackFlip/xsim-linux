import tempfile, json, unittest
from pathlib import Path
from tools.analyze_call_timing_lifetime import events
class PhaseTests(unittest.TestCase):
    def test_empty_and_ordered_events(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'events';self.assertEqual(events(p),[])
            p.write_text('{"t":2}\n{"t":1}\n')
            self.assertEqual(events(p),[{'t':2},{'t':1}])
    def test_spanning_suspension_has_bounds_not_invented_timing(self):
        from unittest.mock import patch
        import struct
        from tools import analyze_call_timing_lifetime as a
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);root=base/'b';root.mkdir()
            (root/'process-census.jsonl').write_text(json.dumps(dict(event='start-observed',pid=7,images={'/xpcproxy_sim':'proxy'}))+'\n'+json.dumps(dict(event='exec-observed',pid=7,images={'/SpringBoard':'hash'}))+'\n')
            (base/'b-launch.json').write_text('{"unix":0,"monotonic":0}')
            ns=lambda x:int(x*1e9)
            row=[7,7,1,ns(10),ns(10),ns(11),ns(15),ns(16),ns(3),1,4,0,0]
            (root/'call-timing.bin').write_bytes(struct.pack('<9Q',0x31544d49534d4958,1,13,ns(9),1,1,0,0,ns(17))+struct.pack('<13Q',*row))
            with patch.multiple(a,BASE=base,EVIDENCE=base),patch.object(a,'boundaries',return_value=dict(birth=12,home=14,tap=16,settings=17)),patch.object(a,'call_names',return_value={1:'receive'}):
                result=a.analyze('b')
            interval=result['interval_bounds']['home']['7']
            self.assertEqual(interval['process'],'SpringBoard')
            self.assertEqual(interval['suspended_lower_ns'],ns(1))
            self.assertEqual(interval['suspended_upper_ns'],ns(2))
            self.assertEqual(interval['service_lower_ns'],0)
            self.assertEqual(interval['service_upper_ns'],ns(1))
            self.assertEqual(interval['spanning_calls'],1)
