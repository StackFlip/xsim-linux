import tempfile, json, unittest
from pathlib import Path
from tools.analyze_call_timing_lifetime import events
class PhaseTests(unittest.TestCase):
    def test_empty_and_ordered_events(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'events';self.assertEqual(events(p),[])
            p.write_text('{"t":2}\n{"t":1}\n')
            self.assertEqual(events(p),[{'t':2},{'t':1}])
