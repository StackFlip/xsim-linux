import unittest
from tools.display_settings_interact import row_point


class RowPointTests(unittest.TestCase):
    def test_native_pixels_map_through_letterboxed_qt_content(self):
        tsv = 'text\tleft\ttop\twidth\theight\nGeneral\t100\t500\t200\t40\n'
        row = row_point(tsv, 'General', (1000, 2000))
        self.assertEqual(row['source_point'], [200, 520])
        self.assertEqual(row['point'], [120, 208])
        self.assertEqual(row['offset'], [40, 0])

    def test_missing_and_duplicate_rows_refuse_input(self):
        tsv = 'text\tleft\ttop\twidth\theight\nGeneral\t1\t2\t3\t4\n'
        with self.assertRaises(ValueError):
            row_point(tsv, 'About', (1000, 2000))
        with self.assertRaises(ValueError):
            row_point(tsv + 'General\t1\t2\t3\t4\n', 'General', (1000, 2000))


class InteractionTests(unittest.TestCase):
    def test_general_requires_about_and_sixty_seconds_of_changed_pixels(self):
        from tools.display_settings_interact import SettingsInteraction
        from unittest.mock import patch
        with patch('tools.display_settings_interact.capture') as capture:
            state = SettingsInteraction('/unused')
            state.consume({'payload_sha256': 'a'}, 'Settings General Accessibility', 1)
            capture.assert_called_once_with(state.root, 'general-tap', 'General')
            self.assertIsNone(state.consume({'payload_sha256': 'b'}, 'General Other', 2))
            state.consume({'payload_sha256': 'c'}, 'General About', 3)
            self.assertIsNone(state.consume({'payload_sha256': 'c'}, 'General About', 64))
            self.assertEqual(state.consume({'payload_sha256': 'd'}, 'General About', 65), 'General page and continued changing frames for 60 seconds')

    def test_second_boot_needs_settings_content(self):
        from tools.display_settings_interact import SettingsInteraction
        state = SettingsInteraction('/unused', True)
        self.assertIsNone(state.consume({}, 'Settings', 1))
        self.assertEqual(state.consume({}, 'Settings General Accessibility', 2), 'second-boot Settings first frame')


class RemapReceivingTests(unittest.TestCase):
    def test_new_remap_dependency_is_installed_from_frozen_provider(self):
        from tools.prepare_display_named_queue import update_report, PROVIDER
        from pathlib import Path
        result = update_report({'files': {}}, Path('/output'), Path('/prefix'),
                               {'files': {'libxsim_remap.dylib': 'digest', 'libxsim_process.dylib': 'host', 'libxsim_process_sim.dylib': 'sim'}})
        row = result['files']['libxsim_remap.dylib']
        self.assertEqual(row['snapshot'], str(PROVIDER/'libxsim_remap.dylib'))
        self.assertEqual(row['sha256'], 'digest')
        self.assertEqual(row['installed_path'], '/usr/libexec/darling/usr/lib/system/libxsim_remap.dylib')

        self.assertEqual(result['files']['libxsim_process_sim.dylib']['installed_path'], '/output/overlay/usr/lib/system/libxsim_process.dylib')
        self.assertEqual(result['files']['libxsim_process.dylib']['sha256'], 'host')

    def test_simulator_remap_helper_is_received_into_overlay(self):
        from tools.prepare_display_named_queue import update_report
        from pathlib import Path
        result = update_report({'files': {}}, Path('/output'), Path('/prefix'),
                               {'files': {'libxsim_remap_sim.dylib': 'sim'}})
        self.assertEqual(result['files']['libxsim_remap_sim.dylib']['installed_path'],
                         '/output/overlay/usr/lib/system/libxsim_remap.dylib')
