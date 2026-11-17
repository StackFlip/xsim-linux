"""Round tools must keep build inputs immutable and change only the adapter."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import workloop_wait_round as r
class RoundBuildTests(unittest.TestCase):
    def test_compile_retargets_only_source_output_and_depfile(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=root/'logs/adapters/commands';p.mkdir(parents=True)
            original=['clang-19','-MF','/immutable/a.d','-I','/immutable/headers','-c','/immutable/workloop.c','-o','/immutable/a.o']
            (p/'019-base-workloop.json').write_text(json.dumps({'command':original}))
            with patch.object(r,'OLD',root):c=r.compile_command(root/'out',['-DXSIM_WORKLOOP_EVENT_WAIT'])
            self.assertEqual(c[c.index('-I')+1],'/immutable/headers')
            self.assertEqual(c[c.index('-c')+1],str(r.ROOT/'native/workloop.c'))
            self.assertEqual(c[c.index('-o')+1],str(root/'out/workloop.o'))
            self.assertEqual(json.loads((p/'019-base-workloop.json').read_text())['command'],original)

    def test_owned_container_is_accepted_by_frozen_controller(self):
        from tools.display_container import container_name
        r.configure('a2')
        with patch.dict('os.environ', {'XSIM_DISPLAY_CONTAINER': r.runner.CONTAINER}):
            self.assertEqual(container_name(), 'xsim-rebase-r8')
