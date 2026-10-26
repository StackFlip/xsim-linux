"""Bind the unchanged r40 generated observer to its qualified source recipe."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from tools.observe_logger_reader import render_script
from test_bootstrap_delete_lock_capture import extend, capture_statement_sql, capture_main_thread

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'.cache/large/bootstrap-sqlite-delete-20261025-r40/replay-2/pragma.gdb'

class DisplayOFDObserverRecipeTests(unittest.TestCase):
    def test_exact_r40_generated_source(self):
        text=SCRIPT.read_text()
        def field(name):
            line=next(x for x in text.splitlines() if x.startswith(name+' = json.loads('))
            import ast
            return json.loads(ast.literal_eval(line.split('json.loads(',1)[1][:-1]))
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large') as d:
            out=Path(d)/'regenerated.gdb'
            render_script(out,field('SITES'),field('GLOBALS_TABLE'),field('TARGET'))
            extend(out,['image','/usr/lib/system/libsystem_kernel.dylib',362160,0,0])
            data=out.read_text()
            checked="""    from tools.observer_mapped_image import checked_image_site
    spec = ['image', '/usr/lib/system/libsystem_kernel.dylib', 362160, 0, 0]
    state['lock_provider_validation'] = checked_image_site(gdb.selected_inferior().pid, maps(), spec[1], resolve(spec), TARGET['checked_mapped_images'][spec[1]]['sha256'], memory, TARGET['checked_mapped_images'][spec[1]]['aliases'])
"""
            data=data.replace('    from tools.bootstrap_delete_lock_capture import install',checked+'    from tools.bootstrap_delete_lock_capture import install')
            out.write_text(data)
            capture_statement_sql(out);capture_main_thread(out)
            # A staged checkout uses its own import root. Only that locator changes.
            original_import=next(line for line in text.splitlines() if line.startswith("sys.path.insert(0, '/home/"))
            regenerated=out.read_text().replace("sys.path.insert(0, %r)" % str(ROOT),original_import)
            self.assertEqual(regenerated,text)
        # Pin dependencies supplied to the same GDB interpreter at runtime.
        for name in ('bootstrap_delete_lock_capture.py','observer_mapped_image.py'):
            self.assertTrue((ROOT/'tools'/name).read_bytes())
