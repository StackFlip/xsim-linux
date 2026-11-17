import unittest
from tools.summarize_token_round import rows
class SummaryTests(unittest.TestCase):
 def test_empty_fields_and_paths(self):
  text='log XSIM_TOKEN call=5 pid=190 birth=10 generation=2 class=com.apple.sandbox.system-group path=/a path/b flags=196608 target=1092:139 predicted=0 publish=0\nlog XSIM_TOKEN call=6 pid=1092 birth=11 generation=2 class= path= flags=0 target=0:0 predicted=-22 publish=1'
  result=rows(text)
  self.assertEqual(len(result),2)
  self.assertEqual(result[0]['path'],'/a path/b')
  self.assertEqual(result[0]['flags'],0x30000)
  self.assertEqual(result[1]['class'],'')
  self.assertEqual(result[1]['predicted'],-22)
