import ast
from pathlib import Path
import unittest
class SourceAdapterRecipeTests(unittest.TestCase):
    def test_no_unconditional_fixed_address_codegen(self):
        source=(Path(__file__).resolve().parents[1]/'tools/build_source_adapter.py').read_text()
        ast.parse(source)
        self.assertNotIn("'-bind_at_load'",source)
        self.assertNotIn("command.insert(1,'-ldyld')",source)
        self.assertIn("name='xsim_platform_unfair_lock'",source)
        self.assertIn("mapping['XSIM_PROC_INFO_POINTER_DELTA']='sys_proc_info'",source)
