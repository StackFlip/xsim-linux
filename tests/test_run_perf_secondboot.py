import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from types import SimpleNamespace
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.run_perf_secondboot import gate
class PerfGateTests(unittest.TestCase):
    def test_refuses_active_capture_high_load_and_disk_failure(self):
        for code,load,disk,expected in [(1,5,0,True),(0,1,0,False),(1,6,0,False),(1,1,1,False)]:
            with tempfile.TemporaryDirectory() as tmp,patch('tools.run_perf_secondboot.os.getloadavg',return_value=(load,0,0)),patch('tools.run_perf_secondboot.subprocess.run',side_effect=[SimpleNamespace(args=['pgrep'],returncode=code,stdout='',stderr=''),SimpleNamespace(args=['disk'],returncode=disk,stdout='',stderr='')]):
                self.assertEqual(gate(Path(tmp)),expected)
