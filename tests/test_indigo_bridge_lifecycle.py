"""Run the Indigo input bridge's real source against a small XNU IPC model.

Measured on xsim-display (display-hid-registration-lifecycle-v1): the bridge took one
registration, then blocked reading Qt input while later original SimHIDSystem
registrations filled its five-message queue, and the seventh sender waited. The model
(tests/fixtures/indigo_bridge_mach_model.c) applies the cited XNU queue, copyout,
dead-name and port-deleted rules. The pre-fix source fails these checks there too."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class IndigoBridgeLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='indigo-model-')
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        flags = ['cc', '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-pthread']
        subprocess.run([*flags, '-Dmain=xsim_indigo_bridge_main', '-I', str(ROOT / 'native/display'), '-c',
                        str(ROOT / 'native/display/indigo_input_bridge.c'), '-o', str(directory / 'bridge.o')],
                       check=True, capture_output=True, timeout=60)
        subprocess.run([*flags, str(ROOT / 'tests/fixtures/indigo_bridge_mach_model.c'), str(directory / 'bridge.o'),
                        '-o', str(directory / 'harness')], check=True, capture_output=True, timeout=60)
        result = subprocess.run([str(directory / 'harness')], capture_output=True, text=True, timeout=60)
        cls.returncode, cls.output = result.returncode, result.stdout + result.stderr
        cls.lines = cls.output.splitlines()

    def model(self, prefix):
        found = [dict(re.findall(r'(\w+)=([^\s]+)', line)) for line in self.lines if line.startswith('model ' + prefix)]
        self.assertTrue(found, prefix + ' missing:\n' + self.output)
        return found

    def test_registrations_keep_arriving_while_qt_input_is_idle(self):
        self.assertEqual(self.returncode, 0, self.output)
        sequential = self.model('sequential=')
        self.assertEqual(len(sequential), 8, self.output)
        for item in sequential:
            self.assertEqual((item['send_result'], item['accepted'], item['released_after_death']), ('0x0', '1', '1'), self.output)
        self.assertLessEqual(int(self.model('space=after-sequential')[0]['listener_max_queued']), 2, self.output)

    def test_dead_clients_release_their_actual_dead_name_references(self):
        retired = [line for line in self.lines if line.startswith('Indigo client retired')]
        self.assertEqual(len(retired), 10, self.output)
        for line in retired:
            self.assertIn('cause=dead-name notification dead_refs_released=2 type_after_result=15', line)
        space = self.model('space=after-sequential')[0]
        self.assertEqual((space['client_send_rights'], space['dead_names']), ('0', '0'), self.output)

    def test_input_goes_only_to_the_current_registered_client(self):
        current = self.model('current_client=a')[0]
        self.assertEqual((current['accepted'], current['events'], current['sizes'], current['target']), ('1', '2', '192,192', '100'))
        replaced = self.model('replacement=b')[0]
        self.assertEqual((replaced['accepted'], replaced['replaced_right_released'], replaced['b_events'], replaced['b_size'],
                          replaced['a_events']), ('1', '1', '2', '352', '2'), self.output)
        self.assertEqual(self.model('replaced_and_current_dead')[0]['b_released'], '1')
        idle = self.model('no_client_input')[0]
        self.assertEqual((idle['processed'], idle['client_sends']), ('1', '0'), self.output)
        self.assertEqual(sum('Qt input not delivered: no live registered Indigo client' in line for line in self.lines), 2, self.output)

    def test_replaced_client_dying_during_its_release_leaves_no_reference(self):
        race = self.model('replacement_race ')[0]
        self.assertEqual((race['c_accepted'], race['d_accepted'], race['fired'], race['replaced_left_named']), ('1', '1', '1', '0'), self.output)
        self.assertEqual(self.model('replacement_race_current_dead')[0]['d_released'], '1', self.output)
        self.assertEqual(sum('replaced=dead' in line for line in self.lines if line.startswith('Indigo registration accepted')), 1, self.output)

    def test_refused_registrations_release_what_arrived(self):
        self.assertIn('reason=event port died before the registration was received', self.output)
        self.assertIn('reason=not an Indigo registration', self.output)
        self.assertIn('Indigo registration repeated by the current client', self.output)
        refusals = self.model('refusals')[0]
        self.assertEqual((refusals['dead_sender_named'], refusals['repeat_accepted'], refusals['repeat_send_refs']), ('0', '1', '1'))

    def test_end_of_qt_input_returns_and_releases_every_right(self):
        end = self.model('bridge_exit=')[0]
        self.assertEqual((end['bridge_exit'], end['current_released']), ('0', '1'), self.output)
        space = self.model('space=after-exit')[0]
        self.assertEqual((space['client_send_rights'], space['dead_names'], space['receive_rights'], space['port_sets']),
                         ('0', '0', '0', '0'), self.output)


if __name__ == '__main__':
    unittest.main()
