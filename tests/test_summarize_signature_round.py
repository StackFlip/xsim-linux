import unittest
from tools.summarize_signature_round import shadow_rows
class SummaryTests(unittest.TestCase):
    def test_extracts_query_without_inventing_response(self):
        rows=shadow_rows('prefix XSIM_CATALOG_SHADOW caller=12 target=34 op=11 shadow_result=0 image=abc\nother log')
        self.assertEqual(rows,[dict(caller='12',target='34',op='11',shadow_result='0',image='abc')])
