"""Reader-visible publication and failure contract on the actual C publisher."""
from pathlib import Path
import os
import select
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT',
                          '/mnt/DATA/xsim-linux-cache/gate-publication-fixtures'))
TEXT = 'xsim-prelookup-v1 ' + 'a'*64 + ' 123 123456789abcdef0 before-launch_sim_spawn\n'


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BASE.mkdir(parents=True, exist_ok=True)
        cls.build = Path(tempfile.mkdtemp(dir=BASE, prefix='publication-'))
        cls.binary = cls.build/'publisher'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Wno-unused-function',
                        '-I'+str(ROOT/'native'),
                        str(ROOT/'tests/bootstrap_gate_publication_fixture.c'),
                        '-o', str(cls.binary)], check=True, capture_output=True)
        # Counterfactual verifies that the injected durability faults really
        # intercept the former path. Never rebuild a frozen runtime helper.
        former = cls.build/'former'
        former.mkdir()
        header = (ROOT/'native/bootstrap_runtime_launch_gate.h').read_text()
        (former/'bootstrap_runtime_launch_gate.h').write_text(header.replace(
            'write(fd, text, n) == (long)n;',
            'write(fd, text, n) == (long)n && !fsync(fd);'))
        cls.former = former/'publisher'
        subprocess.run(['cc', '-std=c11', '-I'+str(former),
                        str(ROOT/'tests/bootstrap_gate_publication_fixture.c'),
                        '-o', str(cls.former)], check=True, capture_output=True)

    def gate(self):
        gate = Path(tempfile.mkdtemp(dir=self.build, prefix='gate-'))
        gate.chmod(0o700)
        return gate

    def start(self, gate, mode, name):
        p = subprocess.Popen([str(self.binary), mode, str(gate), name, TEXT],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.reap, p)
        return p

    @staticmethod
    def reap(p):
        if p.poll() is None:
            p.kill()
        p.communicate()

    def finish(self, p, code):
        out, err = p.communicate(timeout=3)
        self.assertEqual(p.returncode, code, out+err)
        self.assertIn('sync_calls=0', out)
        return out

    def marker(self, p, expected):
        self.assertTrue(select.select([p.stdout], [], [], 3)[0], expected)
        self.assertEqual(p.stdout.readline().strip(), expected)

    def record(self, gate, name):
        # Open the published name independently, as a real concurrent reader.
        with (gate/name).open('rb') as f:
            self.assertEqual(f.read(), TEXT.encode())
            s = os.fstat(f.fileno())
        self.assertEqual((s.st_uid, s.st_gid, s.st_mode & 0o7777),
                         (os.geteuid(), os.getegid(), 0o600))
        return s

    def test_reader_sees_complete_same_inode_only_after_close_and_link(self):
        for name in ('ready', 'consumed'):
            for mode, marker in (('pause-write', 'half-written'),
                                 ('pause-close', 'closed'), ('pause-link', 'linked')):
                with self.subTest(name=name, mode=mode):
                    gate = self.gate()
                    p = self.start(gate, mode, name)
                    self.marker(p, marker)
                    temporary = (gate/'.publishing').stat()
                    self.assertEqual(temporary.st_size,
                                     len(TEXT)//2 if mode=='pause-write' else len(TEXT))
                    if mode=='pause-link':
                        self.assertEqual(self.record(gate,name).st_ino, temporary.st_ino)
                        self.assertEqual((gate/name).stat().st_nlink, 2)
                    else:
                        self.assertFalse((gate/name).exists())
                    p.stdin.write('x'); p.stdin.flush()
                    self.finish(p, 0)
                    self.assertEqual(self.record(gate,name).st_ino, temporary.st_ino)
                    self.assertEqual((gate/name).stat().st_nlink, 1)
                    self.assertFalse((gate/'.publishing').exists())

    def test_blocked_or_failed_durability_is_not_on_publication_path(self):
        for mode in ('sync-block', 'sync-error'):
            for name in ('ready', 'consumed'):
                with self.subTest(mode=mode, name=name):
                    gate = self.gate()
                    # stdin remains open: a called sync-block cannot escape.
                    p = self.start(gate, mode, name)
                    self.assertTrue(select.select([p.stdout], [], [], 3)[0])
                    line = p.stdout.readline()
                    self.assertIn('result=0', line)
                    self.assertIn('sync_calls=0', line)
                    self.assertEqual(p.wait(timeout=3), 0)
                    self.record(gate, name)
                    self.assertFalse((gate/'.publishing').exists())

    def test_write_close_owner_and_link_failures_publish_nothing(self):
        for mode in ('write-error', 'short-write', 'close-error', 'owner-error', 'link-error'):
            for name in ('ready', 'consumed'):
                with self.subTest(mode=mode, name=name):
                    gate = self.gate()
                    self.finish(self.start(gate,mode,name), 78)
                    self.assertEqual(list(gate.iterdir()), [])

    def test_former_path_really_blocks_and_refuses_sync_error(self):
        for mode in ('sync-block', 'sync-error'):
            gate = self.gate()
            p = subprocess.Popen([str(self.former), mode, str(gate), 'ready', TEXT],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
            self.addCleanup(self.reap, p)
            if mode == 'sync-block':
                self.marker(p, 'sync-blocked')
                self.assertFalse((gate/'ready').exists())
                self.assertEqual((gate/'.publishing').read_text(), TEXT)
                p.stdin.write('x'); p.stdin.flush()
            out, err = p.communicate(timeout=3)
            self.assertEqual(p.returncode, 0 if mode=='sync-block' else 78, out+err)
            self.assertIn('sync_calls=1', out)
            self.assertEqual((gate/'ready').exists(), mode=='sync-block')
            self.assertFalse((gate/'.publishing').exists())

    def test_exclusive_names_preserve_existing_bytes_and_inodes(self):
        for name in ('ready', 'consumed', '.publishing'):
            with self.subTest(name=name):
                gate = self.gate()
                old = gate/name
                old.write_bytes(b'existing record')
                old.chmod(0o600)
                inode = old.stat().st_ino
                self.finish(self.start(gate,'normal','consumed' if name=='consumed' else 'ready'),78)
                self.assertEqual(old.read_bytes(), b'existing record')
                self.assertEqual(old.stat().st_ino, inode)
                self.assertEqual(list(gate.iterdir()), [old])


if __name__ == '__main__':
    unittest.main()
