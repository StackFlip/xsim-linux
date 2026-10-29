"""Host acquisition refuses publication before authority is established."""
import pathlib
import subprocess
import unittest
from unittest.mock import Mock, patch
import tempfile
from tools.observe_display_bootstrap_owner import host_context_config
from tools import stage_display_host_endpoint
class HostContextTests(unittest.TestCase):
    def test_host_protocol_is_explicit_and_untriggered(self):
        c=host_context_config()
        self.assertEqual(len(c['initial']),2)
        for s in c['stages'].values():
            self.assertIn('None,(418,518,404,504)',s['capture']['owner'])
    def test_controller_is_part_of_qualified_inputs(self):
        self.assertTrue(callable(stage_display_host_endpoint.run))

    def test_acquisition_compiles_and_has_no_registration(self):
        p=pathlib.Path(__file__).resolve().parents[1]/'tools/display_host_endpoint_registrar.c'
        subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-fsyntax-only',str(p)],check=True,capture_output=True)
        text=p.read_text()
        self.assertNotIn('launch_sim_register_endpoint',text)
        self.assertIn('context(parent,0,&root)',text)
        self.assertIn('registration_attempted=0',text)

    def test_detach_failure_still_restores_accepted_owner(self):
        observer=Mock()
        observer.wait.side_effect=RuntimeError('detach deadline')
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            with patch.object(stage_display_host_endpoint.owner,'host_restore') as restore:
                with self.assertRaisesRegex(RuntimeError,'detach deadline'):
                    stage_display_host_endpoint.finish_acquisition(observer,pathlib.Path(tmp),[],pathlib.Path(tmp))
                restore.assert_called_once_with()

class RegistrarOrderTests(unittest.TestCase):
    def test_real_registration_precedes_request_and_removal_precedes_unload(self):
        from tools.run_display_owned_server import Command
        class Base:
            def __init__(self):self.state={};self.calls=[]
            def helper(self,command,cleanup=False):
                self.calls.append((command.name,cleanup));return dict(successful=True)
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            out=pathlib.Path(tmp);(out/'domain-observer/1').mkdir(parents=True);(out/'domain-observer/1/ready.json').touch()
            controller=stage_display_host_endpoint.registrar_controller(Base,out)()
            controller.helper(Command('original-api-client',('true',)))
            controller.helper(Command('unload',('true',)),cleanup=True)
            self.assertEqual(controller.calls,[('host-register-parent',False),('original-api-client',False),('host-unregister-parent',True),('unload',True)])
            self.assertTrue(controller.state['managed_registration_completed'])

class NamespaceWatcherTests(unittest.TestCase):
    def test_substitution_is_only_selected_domain_observer(self):
        import os
        root=pathlib.Path('/frozen')
        original=Mock()
        launch=stage_display_host_endpoint.namespace_popen(original,root)
        command=['python3',str(root/'tools/observe_display_notifyd.py'),'--service','bootstrap-domain']
        with patch.dict(os.environ,{'XSIM_DISPLAY_INSTALLATION_NAMESPACE':'1'}):
            launch(command,stdout=1)
            self.assertEqual(original.call_args.args[0][1],str(root/'tools/observe_display_installation_namespace.py'))
            other=command[:-1]+['cfprefsd'];launch(other)
            self.assertEqual(original.call_args.args[0],other)
        self.assertEqual(command[1],str(root/'tools/observe_display_notifyd.py'))

class LifecycleWatcherTests(unittest.TestCase):
    def test_lifecycle_substitution_does_not_change_other_watchers(self):
        import os
        root=pathlib.Path('/frozen'); original=Mock()
        launch=stage_display_host_endpoint.namespace_popen(original,root)
        argv=['python3',str(root/'tools/observe_display_notifyd.py'),'--service','bootstrap-domain']
        with patch.dict(os.environ,{'XSIM_DISPLAY_INSTALLATION_LIFECYCLE':'1'}):
            launch(argv)
            self.assertIn(str(root/'tools/observe_display_installation_lifecycle.py'),original.call_args.args[0])
            other=argv[:-1]+['cfprefsd'];launch(other)
            self.assertEqual(original.call_args.args[0],other)

    def test_container_environment_uses_docker_option_pair(self):
        import os
        original=Mock();launch=stage_display_host_endpoint.namespace_popen(original,pathlib.Path('/frozen'))
        argv=['docker','exec','--env','XSIM_DISPLAY_REGISTER_HOST=1','xsim-display','env','XSIM_DISPLAY_REGISTER_HOST=1','python3','--container-original']
        with patch.dict(os.environ,{'XSIM_DISPLAY_INSTALLATION_LIFECYCLE':'1'}):launch(argv)
        self.assertEqual(original.call_args.args[0][:4],['docker','exec','--env','XSIM_DISPLAY_INSTALLATION_LIFECYCLE=1'])
        self.assertEqual(original.call_args.args[0][4:],argv[2:])

class InstallationImportOrderTests(unittest.TestCase):
    def test_lifecycle_observation_follows_successful_real_registration(self):
        import os
        from tools.run_display_owned_server import Command
        class Base:
            def __init__(self): self.state={}; self.calls=[]
            def helper(self, command, cleanup=False):
                self.calls.append(command.name); return dict(successful=True)
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            out=pathlib.Path(tmp); (out/'domain-observer/1').mkdir(parents=True)
            (out/'domain-observer/1/ready.json').touch()
            controller=stage_display_host_endpoint.registrar_controller(Base,out)()
            def observed(path):
                self.assertEqual(controller.calls,['host-register-parent'])
                raise RuntimeError('measured boundary')
            with patch.dict(os.environ,{'XSIM_DISPLAY_INSTALLATION_LIFECYCLE':'1'}), patch.object(stage_display_host_endpoint,'observe_installation_before_lookup',side_effect=observed):
                with self.assertRaisesRegex(RuntimeError,'measured boundary'):
                    controller.helper(Command('original-api-client',('true',)))
            self.assertTrue(controller.state['managed_registration_completed'])
            self.assertEqual(controller.calls,['host-register-parent'])

    def test_constructor_is_insufficient_and_lookup_stays_withheld(self):
        import json
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            out=pathlib.Path(tmp); (out/'domain-observer/1').mkdir(parents=True)
            (out/'domain-observer/1/gdb.stdout').write_text('admission_return inserted')
            with self.assertRaisesRegex(RuntimeError,'repeat lookup withheld'):
                stage_display_host_endpoint.observe_installation_before_lookup(out,seconds=0)
            row=json.loads((out/'installation-before-lookup.json').read_text())
            self.assertFalse(row['demand_permitted']); self.assertFalse(row['lookup_repeated'])

    def test_fresh_ownership_permits_demand_without_daemon_birth(self):
        import json,time
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            out=pathlib.Path(tmp); d=out/'domain-observer/1';d.mkdir(parents=True)
            row=dict(kind='ownership',unix_time=time.time(),result=0,record=123,
                     import_record=123,import_error=0,owner=123,service=456,bucket=456,domain=789)
            (d/'gdb.stdout').write_text('XSIM_REGISTRATION_EVENT '+json.dumps(row)+'\n')
            (d/'authentication.json').write_text(json.dumps(dict(pid=1,birth='2',main_sha256='8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3')))
            with patch.object(stage_display_host_endpoint.owner,'identity',return_value=dict(birth='2')):
                result=stage_display_host_endpoint.observe_installation_before_lookup(out,seconds=0)
            self.assertTrue(result['demand_permitted'])
            self.assertFalse(result['birth_required_before_demand'])
            row['owner']=0
            (d/'gdb.stdout').write_text('XSIM_REGISTRATION_EVENT '+json.dumps(row)+'\n')
            with patch.object(stage_display_host_endpoint.owner,'identity',return_value=dict(birth='2')):
                with self.assertRaisesRegex(RuntimeError,'ownership authentication failed'):
                    stage_display_host_endpoint.observe_installation_before_lookup(out,seconds=0)
