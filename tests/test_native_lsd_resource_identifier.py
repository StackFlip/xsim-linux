import importlib.util
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('aux_run',ROOT/'tools/run_native_lsd_resource_identifier.py')
r=importlib.util.module_from_spec(s);s.loader.exec_module(r)
class AuxControllerTests(unittest.TestCase):
    def test_generated_staging_replaces_only_aux_paths(self):
        value={'argv':[str(r.OLD/'overlay/bin/launchctl'),str(r.DATA/'gc2p')], 'RunAtLoad':False,'unrelated':'/apple/original'}
        result=r.replace(value)
        self.assertEqual(result['argv'],[str(r.OUT/'overlay/bin/launchctl'),str(r.PREFIX)])
        self.assertFalse(result['RunAtLoad'])
        self.assertEqual(result['unrelated'],'/apple/original')
        self.assertIn('revision-2',value['argv'][0])

    def test_suite_rejects_other_owner_before_exec(self):
        import sys
        from unittest.mock import patch
        with patch.object(sys,'argv',['docker','exec','xsim-display','true']):
            with self.assertRaises(AssertionError):r.suite_mode()

    def test_prepared_requires_all_parameters(self):
        from unittest.mock import patch
        with patch.object(r.sys,'argv',['controller','--prepared-input','/tmp/input']):
            with self.assertRaisesRegex(ValueError,'all prepared'):r.main()

    def test_prepared_refuses_old_receipts(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'receipt.json').write_text('{}')
            with patch.object(r.sys,'argv',['controller','--prepared-input','/tmp/prepared','--output',d,'--frozen-input','/tmp/frozen']):
                with self.assertRaisesRegex(ValueError,'fresh output'):r.main()

    def test_prepared_forwards_existing_inputs_without_cloning(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            output=Path(d)/'fresh'
            args=['controller','--prepared-input','/tmp/prepared','--output',str(output),'--frozen-input','/tmp/frozen']
            with patch.object(r.sys,'argv',args),patch.object(r,'run',return_value=0) as run:
                self.assertEqual(r.main(),0)
            calls=run.call_args_list
            self.assertEqual([c.args[0] for c in calls],['container-start','measurement','container-stop','container-final-state'])
            self.assertIn('--prepared-input',calls[1].args[1])
            self.assertIn('/tmp/prepared',calls[1].args[1])

    def test_exposure_exception_reaches_finally_before_installation(self):
        import ast
        tree=ast.parse(Path(r.__file__).read_text())
        inner=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='inner')
        transaction=next(n for n in inner.body if isinstance(n,ast.Try))
        self.assertIn('AFTER_MOUNT()',ast.unparse(transaction.body[0]))
        self.assertIn('BEFORE_RESTORE()',ast.unparse(transaction.finalbody))
        # Execute the actual finally with installed=False, as on exposure failure.
        from unittest.mock import Mock
        restore=Mock()
        node=ast.Try(body=[ast.Raise(exc=ast.Call(func=ast.Name(id='RuntimeError',ctx=ast.Load()),args=[],keywords=[]))],handlers=[],orelse=[],finalbody=transaction.finalbody)
        with self.assertRaises(RuntimeError):exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'actual-finally','exec'),dict(installed=False,BEFORE_RESTORE=restore))
        restore.assert_called_once()

    def test_failed_unwind_blocks_installed_provider_restoration(self):
        import ast
        from unittest.mock import Mock
        tree=ast.parse(Path(r.__file__).read_text())
        inner=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='inner')
        transaction=next(n for n in inner.body if isinstance(n,ast.Try))
        target=Mock()
        node=ast.Module(body=transaction.finalbody,type_ignores=[])
        env=dict(installed=True,run=Mock(),caller=[],stage=Path('/stage'),PREFIX=Path('/prefix'),processes=lambda:[],BEFORE_RESTORE=Mock(side_effect=RuntimeError('unmount failed')),target=target)
        with self.assertRaisesRegex(RuntimeError,'unmount failed'):exec(compile(ast.fix_missing_locations(node),'actual-restoration','exec'),env)
        target.write_bytes.assert_not_called()

    def test_helper_end_stops_observer_with_finite_deadline(self):
        from unittest.mock import Mock,patch
        observer=Mock();observer.is_alive.return_value=False;stop=Mock()
        with patch.object(r,'save'):
            r.finish_boundary_observer(observer,stop)
        stop.set.assert_called_once();observer.join.assert_called_once_with(15)
        observer.is_alive.return_value=True
        with patch.object(r,'save'),self.assertRaisesRegex(RuntimeError,'finite cleanup'):
            r.finish_boundary_observer(observer,stop)

    def test_successful_spawn_allows_bounded_continuation(self):
        from unittest.mock import Mock,patch,call
        observer=Mock();observer.is_alive.return_value=False
        with patch.object(r,'save'):r.finish_boundary_observer(observer,Mock(),60)
        self.assertEqual(observer.join.call_args_list,[call(60),call(15)])
        observer.reset_mock()
        with patch.object(r,'save'):r.finish_boundary_observer(observer,Mock(),180)
        self.assertEqual(observer.join.call_args_list,[call(180),call(15)])
        with self.assertRaises(ValueError):r.finish_boundary_observer(observer,Mock(),241)
