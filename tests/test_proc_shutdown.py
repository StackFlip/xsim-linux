"""Production dirty state/task policy plus real pidfd/masked-signal recipients."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def resulting_section(patch, name):
    section = patch.split('--- a/' + name + '\n', 1)[1].split('\n--- a/', 1)[0]
    return '\n'.join(line[1:] for line in section.splitlines()
                     if line.startswith(('+', ' ')) and not line.startswith('+++'))


class ProcShutdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.temp.name)
        patch = (ROOT/'native/patches/darlingserver-signal-count-composition.patch').read_text()
        source = resulting_section(patch, 'src/kqchan.cpp')
        start = source.index('void DarlingServer::Kqchan::Process::_notify(')
        end = source.index('\n\tEvent newEvent;', start)
        (cls.path/'actual_note.inc').write_text(source[start:end].replace(
            'DarlingServer::Kqchan::Process::_notify', 'Note::notify')+'\n}\n')
        (cls.path/'actual_terminate.inc').write_text((ROOT/'native/proc_terminate_task.h').read_text())
        cls.binary = cls.path/'shutdown'
        subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-pthread',
                        '-I'+str(ROOT/'native'),'-I'+str(cls.path),
                        str(ROOT/'tests/proc_shutdown_fixture.cpp'),'-o',str(cls.binary)],
                       check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_fixture(self, mode):
        result = subprocess.run([str(self.binary), mode], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_blocked_signal_count_pending_and_no_double_delivery(self):
        self.run_fixture('notes')

    def test_dirty_track_set_get_clear_and_errors(self):
        self.run_fixture('state')

    def test_actual_wait_signals_and_policy_rollback(self):
        self.run_fixture('terminate')

    def test_client_wire_errors_and_existing_proc_info_continuation(self):
        binary = self.path/'client'
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                        '-I'+str(ROOT/'native'),str(ROOT/'tests/proc_lifecycle_client_fixture.c'),
                        '-o',str(binary)],check=True,capture_output=True,text=True)
        subprocess.run([str(binary)],check=True,timeout=10)

    def test_client_binding_preserves_existing_syscall_table(self):
        from tools.build_proc_shutdown import PARENT, bind_client
        from xsim.macho import MachO
        import struct
        if not (PARENT/'snapshot.json').exists():
            self.skipTest('pinned provider unavailable')
        target = self.path/'bound.dylib'
        info = bind_client(PARENT/'libsystem_kernel.dylib',target)
        old = MachO.open(PARENT/'libsystem_kernel.dylib')
        new = MachO.open(target)
        for symbol in ('___bsd_syscall_table','___mach_syscall_table'):
            offset = old.file_offset(old.symbols[symbol])
            self.assertEqual(old.data[offset:offset+4096],new.data[offset:offset+4096])
        for symbol,slot in [('_sys_kill',info['kill_slot']),('_sys_proc_info',info['info_slot'])]:
            address=old.symbols[symbol];offset=old.file_offset(address)
            self.assertEqual(new.data[offset:offset+2],b'\xff\x25')
            self.assertEqual(struct.unpack_from('<i',new.data,offset+2)[0]+address+6,slot)


if __name__ == '__main__':
    unittest.main()
