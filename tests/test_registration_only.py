import ast
import unittest
from pathlib import Path

class RegistrationOnlyTests(unittest.TestCase):
    def test_registration_only_returns_inside_cleanup_guard(self):
        tree=ast.parse(Path('tools/measure_display_mapdb.py').read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='execute')
        guard=next(n for n in fn.body if isinstance(n,ast.Try))
        branch=next(n for n in guard.body if isinstance(n,ast.If) and 'XSIM_REGISTRATION_ONLY' in ast.unparse(n.test))
        self.assertEqual(ast.unparse(branch.body[0]),'time.sleep(60)')
        self.assertIsInstance(branch.body[1],ast.Return)
        self.assertTrue(guard.finalbody)
