"""Recognition measurement reads the actual captured frame times."""
import json
import tempfile
import unittest
from pathlib import Path
from tools.summarize_workloop_round import boundaries
class BoundaryTests(unittest.TestCase):
    def test_real_frame_and_process_timestamps(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            files={'process-census.jsonl':{'event':'start-observed','start_unix':100,'images':{'/launchd_sim':'hash'}},'home-recognition.jsonl':{'stdout':'calendar search settings','frame':{'saved_unix':105}},'settings-ocr.jsonl':{'text':'Settings General Accessibility','frame':{'saved_unix':111}},'tap.json':{'unix':108}}
            for n,r in files.items():(p/n).write_text(json.dumps(r)+'\n')
            x=boundaries(p)
            self.assertEqual((x['home_seconds'],x['tap_list_seconds']),(5,3))
