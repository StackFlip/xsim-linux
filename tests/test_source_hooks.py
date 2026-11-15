"""Offline checks for the M1 binding verifier."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('source_hooks',Path(__file__).resolve().parents[1]/'tools/check_source_hooks.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class HookVerifierTests(unittest.TestCase):
    def test_exact_table_slot_required(self):
        class Image:
            symbols={'___bsd_syscall_table':0x1000}
        row={'row':84,'kind':'syscall table','entry':'BSD syscall [336]','symbol':'_xsim_sys_proc_info'}
        with patch.object(m.MachO,'open',return_value=Image()):
            correct='__DATA __data 0x1a80 pointer 0 libxsim_kernel _xsim_sys_proc_info'
            self.assertEqual(m.check('unused',[row],correct)[0]['row'],84)
            with self.assertRaises(ValueError):m.check('unused',[row],correct.replace('0x1a80','0x1a88'))
    def test_entry_must_jump_to_expected_import(self):
        class Image:
            symbols={'_sys_kill':0x1000}
            data=b'\xff\x25\xfa\x0f\x00\x00'
            def file_offset(self,address):return 0
        row={'row':38,'kind':'redirect','entry':'_sys_kill','symbol':'_xsim_process_kill'}
        with patch.object(m.MachO,'open',return_value=Image()):
            bind='__DATA __got 0x2000 pointer 0 libxsim_process _xsim_process_kill'
            self.assertTrue(m.check('unused',[row],bind)[0]['verified'])
            with self.assertRaises(ValueError):m.check('unused',[row],bind.replace('_kill','_info'))
class WeakEntryTests(unittest.TestCase):
    def test_coalescing_contract(self):
        lines = '\n'.join('0000 (__TEXT,__text) weak external '+n for n in m.WEAK_ENTRIES)
        m.check_weak_entries(lines)
        with self.assertRaises(ValueError):
            m.check_weak_entries(lines.replace('weak external', 'external', 1))
if __name__=='__main__':unittest.main()

class LibcCoalescingTests(unittest.TestCase):
    def test_requires_all_strong_records(self):
        lines='\n'.join('strong '+n for n in m.WEAK_ENTRIES[:6])
        m.check_libc_coalescing(lines)
        with self.assertRaises(ValueError):m.check_libc_coalescing(lines.replace('strong _kqueue_impl','_kqueue_impl'))

class ExtraProbeTests(unittest.TestCase):
    def test_extra_probe_compiles(self):
        import subprocess, tempfile
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-c',str(Path(__file__).resolve().parents[1]/'tools/source_extra_probe.c'),'-o',folder+'/probe.o'],check=True)

class PthreadHookTests(unittest.TestCase):
    def test_requires_effective_imports(self):
        imports='\n'.join('pointer libsystem_kernel '+n for n in m.PTHREAD_IMPORTS)
        m.check_pthread_imports(imports)
        with self.assertRaises(ValueError):m.check_pthread_imports('')

class SpawnAliasTests(unittest.TestCase):
    def test_raw_helpers_enter_public_hooks(self):
        from tools.check_source_hooks import check_spawn_aliases
        symbols={}
        for i,n in enumerate(('fork','getgid','getuid','setgid','setuid')):
            symbols['_sys_'+n]=i*16
            symbols['_xsim_raw_sys_'+n]=i*16
            symbols['_xsim_original_sys_'+n]=100+i*16
        check_spawn_aliases(symbols)
        symbols['_xsim_raw_sys_fork']=symbols['_xsim_original_sys_fork']
        with self.assertRaises(ValueError):check_spawn_aliases(symbols)
