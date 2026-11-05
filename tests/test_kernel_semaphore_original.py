import unittest
from pathlib import Path
from unittest.mock import patch
from tools.measure_kernel_semaphore_original import route, configure, OUT, PREFIX, run

class OwnerRouting(unittest.TestCase):
    def test_docker_owner_only(self):
        self.assertEqual(route(['docker','exec','xsim-display','echo','/xsim-display/path']),
                         ['docker','exec','xsim-native','echo','/xsim-display/path'])
        self.assertEqual(route(['echo','xsim-display']), ['echo','xsim-display'])

    def test_docker_owner_token_in_container_path(self):
        self.assertEqual(route(['docker','cp','snap','xsim-display:/usr/bin/darlingserver']),
                         ['docker','cp','snap','xsim-native:/usr/bin/darlingserver'])
        self.assertEqual(route(['docker','exec','--user','root','xsim-native','echo','xsim-display:keep']),
                         ['docker','exec','--user','root','xsim-native','echo','xsim-native:keep'])

    def test_install_mode_restores_executable(self):
        from tools.measure_kernel_semaphore_original import install_mode
        entry = {'/usr/libexec/darling/sbin/launchd': {'mode': 0o755},
                 '/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib': {'mode': 0o755}}
        self.assertEqual(install_mode(entry, '/usr/libexec/darling/sbin/launchd'), 0o755)
        self.assertEqual(install_mode(entry, '/usr/libexec/darling/usr/libexec/darling/mldr'), None)
        self.assertEqual(install_mode(None, '/x'), None)
        self.assertEqual(format(install_mode(entry, '/usr/libexec/darling/sbin/launchd'), 'o'), '755')

    def test_ls_client_bare_import_resolves(self):
        # The container observer runs via -m and inserts tools/ on sys.path
        # before run.observe; run_display_ls_client's bare sibling import
        # (from run_display_owned_server import identity) must resolve then.
        import sys
        tools_dir = str(Path(__file__).resolve().parents[1] / 'tools')
        sys.path.insert(0, tools_dir)
        try:
            import run_display_ls_client
            self.assertTrue(hasattr(run_display_ls_client, 'MainSpec'))
        finally:
            sys.path.remove(tools_dir)
            sys.modules.pop('run_display_ls_client', None)
            sys.modules.pop('run_display_owned_server', None)

    def test_separate_owned_paths(self):
        names = ('ROOT', 'PREFIX', 'V85_MODE', 'V86_MODE', 'ENUMERATION_MODE',
                 'DATAMIGRATION_MODE', 'MIGRATION_COMPLETE_MODE', 'SERVICE_LABELS', 'D')
        saved = {name: getattr(run, name) for name in names}
        try:
            configure()
            self.assertEqual(run.ROOT, OUT)
            self.assertEqual(run.PREFIX, PREFIX)
            self.assertEqual(run.D[-1], 'xsim-native')
            self.assertTrue(run.MIGRATION_COMPLETE_MODE)
        finally:
            for name, value in saved.items(): setattr(run, name, value)
