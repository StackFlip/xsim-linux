"""Qualify the exact renderer on the retained signal/trap/fault fixture."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from tests import test_lsd_registration_observer as fixture
from tools.observe_bootstrap_bundle_node import configuration, render, FILE_SYSCALLS
from tools import measure_bootstrap_bundle_node as controller


class BundleNodeObserverTests(unittest.TestCase):
    def test_publication_verifies_readonly_existing_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('user-resource.stdout','registration-observer.stdout'):
                (root/name).write_text('authenticated capture')
                (root/name).chmod(0o444)
            receipt=root/'observer-detach-validation.json'
            receipt.write_text(json.dumps(dict(completed=True,validated=True,tracer_pid=0)))
            self.assertTrue(controller.publish_completion(root))
            (root/'registration-observer.stdout').chmod(0o644)
            (root/'registration-observer.stdout').write_text('different')
            with self.assertRaises(ValueError):controller.publish_completion(root)
            receipt.write_text(json.dumps(dict(completed=False)))
            self.assertFalse(controller.publish_completion(root))

    def test_analysis_alias_fix_is_private_readonly_and_reversible(self):
        commands=controller.analysis_view_commands(42)
        self.assertEqual(len(commands),3)
        self.assertTrue(all(c[:5]==['nsenter','--target','42','--mount','--'] for c in commands))
        self.assertIn('--make-private',commands[0])
        self.assertIn('/ios-mount-root',commands[1])
        self.assertIn('remount,bind,ro',commands[2])
        self.assertEqual(controller.analysis_view_commands(42,True),[['nsenter','--target','42','--mount','--','umount','/mnt/DATA/xsim-linux-cache/host-runtime-mount']])

    def test_process_exit_during_discovery_keeps_searching(self):
        processes=[dict(pid=n,comm='mldr',state='S') for n in (1,2)]
        expected='/RuntimeRoot/usr/libexec/lsd /CoreServices.framework/CoreServices /CoreFoundation.framework/CoreFoundation /libsystem_kernel.dylib /usr/lib/system/libxpc.dylib'
        def read(pid):
            if pid==1:raise FileNotFoundError('exited child')
            return expected
        self.assertEqual(controller.select_lsd(processes,read),(processes[1],expected))
        self.assertIsNone(controller.select_lsd(processes,lambda pid:''))

    def test_kernel_mapping_uses_owned_prefix_path(self):
        path='/mnt/DATA/xsim-linux-cache/bsfr2p/usr/lib/system/libsystem_kernel.dylib'
        maps='1000-2000 r-xp 00000000 00:01 1 '+path
        cfg=configuration(dict(pid=1,start='2'),maps)
        self.assertEqual(cfg['images']['kernel']['image'],path)

    def test_signal_trap_fault(self):
        with patch.object(fixture, 'render', render):
            fixture.RegistrationObserverTests().capture('fault')

    def test_tolerated_errors_are_distinct_from_failed_resource(self):
        with patch.object(fixture, 'render', render):
            fixture.RegistrationObserverTests().capture_resource_sequence()

    def test_filter_and_four_hardware_slots(self):
        self.assertEqual(controller.ROOT.name,'bootstrap-lsd-bundle-node-20261102-r3')
        cfg=configuration(dict(pid=1,start='2'))
        self.assertEqual(cfg['initial'],['registration'])
        self.assertIn(257,FILE_SYSCALLS)
        self.assertIn(332,FILE_SYSCALLS)
        self.assertNotIn(39,FILE_SYSCALLS)
        self.assertIn("if 'condition' in spec",render(cfg))
        # Each of the three nested roles swaps its entry for one return.
        self.assertEqual(len(cfg['stages']['registration']['static_add'])+1,4)
        self.assertEqual(cfg['stages']['conversion_entry']['static_add'],['conversion_value'])
        self.assertEqual(cfg['stages']['conversion_value']['add'],['conversion_return'])
        for role in ('resource','linux'):
            self.assertEqual(cfg['stages'][role+'_entry']['add'],[role+'_return'])
            self.assertEqual(cfg['stages'][role+'_return']['static_add'],[role+'_entry'])

    def test_authored_probe_compiles(self):
        source=Path(__file__).resolve().parents[1]/'tools/bootstrap_bundle_probe.c'
        with tempfile.TemporaryDirectory() as tmp:
            result=subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-c',str(source),'-o',tmp+'/probe.o'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
