import unittest
from tools.analyze_container_cpu import words
class AnalyzeContainerCPUTests(unittest.TestCase):
    def test_recognition_case(self):self.assertTrue({'settings','general','accessibility'} <= words('Settings\nGeneral Accessibility'))
