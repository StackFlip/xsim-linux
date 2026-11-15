import unittest
from pathlib import Path
from tools.build_source_probe_suite import SOURCES, ROOT
class SuiteTests(unittest.TestCase):
    def test_existing_authored_sources(self):
        self.assertTrue(all((ROOT/'native'/(name+'_probe.c')).is_file() for name in SOURCES if name!='source_extra'))
