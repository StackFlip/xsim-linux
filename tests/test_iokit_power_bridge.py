"""The host power bridge against an owned fake logind on a private bus.

darlingserver publishes its IOKit main port only after the bridge's HELLO and
relies on the bridge for every power event. These tests hold the bridge to that
contract: HELLO comes only with a held delay inhibitor; PrepareForSleep(true)
becomes SLEEP and only the matching ACK_SLEEP closes the inhibitor;
PrepareForSleep(false) takes a new inhibitor and becomes WAKE; test-control
events are flagged synthetic; a second server, a missing logind, a server
disconnect, a lost bus and SIGTERM each end truthfully; every inhibitor names
its owner, and a bridge without a valid owner does not start.
"""
import json
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
RECORD = struct.Struct('=IHHIiQQ')
MAGIC = 0x57504958
HELLO, SLEEP, WAKE, BUS_LOST, ACK_SLEEP = 1, 2, 3, 4, 16
SYNTHETIC = 1


def available():
    if not (shutil.which('dbus-daemon') and shutil.which('cc') and Path('/usr/include/systemd/sd-bus.h').exists()):
        return False
    probe = subprocess.run([sys.executable, '-c', 'import dbus.mainloop.glib; from gi.repository import GLib'],
                           capture_output=True, timeout=20)
    return probe.returncode == 0


@unittest.skipUnless(available(), 'needs dbus-daemon, libsystemd headers and python3 dbus with GLib')
class PowerBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(dir=(ROOT / '.cache/large').resolve(), prefix='power-bridge-')
        cls.addClassCleanup(cls.temp.cleanup)
        cls.bridge = Path(cls.temp.name) / 'iokit_power_bridge'
        subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'native'),
                        str(ROOT / 'native/iokit_power_bridge.c'), '-lsystemd', '-o', str(cls.bridge)],
                       check=True, capture_output=True, timeout=60)

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(dir=self.temp.name))
        self.socket_path = self.directory / 'power.sock'
        self.control_path = self.directory / 'control.sock'
        self.log_path = self.directory / 'bridge.jsonl'
        self.daemon = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--print-address=1',
                                        '--address=unix:path=' + str(self.directory / 'bus')],
                                       stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, self.daemon)
        self.address = self.daemon.stdout.readline().strip()
        self.fake = None
        self.process = None

    def stop(self, process):
        if process and process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        for stream in (process.stdin, process.stdout, process.stderr) if process else ():
            if stream:
                stream.close()

    def start_fake(self):
        self.fake = subprocess.Popen([sys.executable, str(ROOT / 'tests/fake_logind.py')], env={**os.environ, 'XSIM_TEST_BUS': self.address},
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, self.fake)
        self.assertEqual(self.fake_event()['event'], 'ready')

    def fake_event(self, timeout=5.0):
        ready, _, _ = select.select([self.fake.stdout], [], [], timeout)
        if not ready:
            return None
        return json.loads(self.fake.stdout.readline())

    def fake_command(self, command):
        self.fake.stdin.write(command + '\n')
        self.fake.stdin.flush()
        self.assertEqual(self.fake_event(), dict(event='signal', start=command == 'sleep'))

    def start_bridge(self, control=True, owner='test-owner'):
        command = [str(self.bridge), '--socket', str(self.socket_path), '--log', str(self.log_path), '--bus', self.address]
        if owner is not None:
            command += ['--owner', owner]
        if control:
            command += ['--test-control', str(self.control_path)]
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(self.stop, self.process)
        deadline = time.monotonic() + 5
        while not self.socket_path.exists() and self.process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)

    def connect(self):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(client.close)
        client.connect(str(self.socket_path))
        client.settimeout(5)
        return client

    def record(self, client):
        data = client.recv(64)
        self.assertEqual(len(data), RECORD.size, data)
        magic, version, kind, flags, status, sequence, value = RECORD.unpack(data)
        self.assertEqual((magic, version), (MAGIC, 1))
        return dict(type=kind, flags=flags, status=status, sequence=sequence, value=value)

    def send(self, client, kind, sequence):
        client.send(RECORD.pack(MAGIC, 1, kind, 0, 0, sequence, 0))

    def log(self):
        return [json.loads(line) for line in self.log_path.read_text().splitlines()]

    def control(self, command):
        sender = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(sender.close)
        sender.connect(str(self.control_path))
        sender.settimeout(5)
        sender.send(command)
        return sender.recv(96).decode()

    def test_sleep_inhibitor_is_held_until_the_matching_ack(self):
        self.start_fake()
        self.start_bridge()
        server = self.connect()
        hello = self.record(server)
        self.assertEqual((hello['type'], hello['status'], hello['value']), (HELLO, 0, 5000000))
        inhibit = self.fake_event()
        self.assertEqual((inhibit['event'], inhibit['what'], inhibit['mode'], inhibit['id']), ('inhibit', 'sleep', 'delay', 1))
        self.assertEqual(inhibit['who'], 'xsim-linux iOS power bridge: test-owner')

        self.fake_command('sleep')
        sleep = self.record(server)
        self.assertEqual((sleep['type'], sleep['flags'], sleep['sequence']), (SLEEP, 0, 1))
        self.send(server, ACK_SLEEP, 7)
        self.assertIsNone(self.fake_event(timeout=0.5), 'a stale ACK must not release the inhibitor')
        self.send(server, ACK_SLEEP, 1)
        self.assertEqual(self.fake_event(), dict(event='released', id=1))

        self.fake_command('wake')
        self.assertEqual(self.fake_event()['id'], 2)
        wake = self.record(server)
        self.assertEqual((wake['type'], wake['flags'], wake['status'], wake['sequence'], wake['value']), (WAKE, 0, 0, 2, 1))

        server.close()
        self.assertEqual(self.fake_event(), dict(event='released', id=2))
        events = [entry['event'] for entry in self.log()]
        self.assertIn('server-disconnected', events)
        self.assertEqual([entry['current'] for entry in self.log() if entry['event'] == 'server-ack-sleep'], [False, True])

    def test_test_control_events_are_flagged_synthetic(self):
        self.start_fake()
        self.start_bridge()
        server = self.connect()
        self.assertEqual(self.record(server)['type'], HELLO)
        self.assertEqual(self.fake_event()['event'], 'inhibit')
        self.assertEqual(self.control(b'S'), 'ok sequence=1 inhibitor=1')
        sleep = self.record(server)
        self.assertEqual((sleep['type'], sleep['flags']), (SLEEP, SYNTHETIC))
        self.send(server, ACK_SLEEP, sleep['sequence'])
        self.assertEqual(self.fake_event(), dict(event='released', id=1))
        self.assertEqual(self.control(b'W'), 'ok sequence=2 inhibitor=1')
        self.assertEqual(self.fake_event()['id'], 2)
        wake = self.record(server)
        self.assertEqual((wake['type'], wake['flags'], wake['value']), (WAKE, SYNTHETIC, 1))
        transitions = [entry for entry in self.log() if entry['event'] in ('sleep', 'wake')]
        self.assertEqual([entry['synthetic'] for entry in transitions], [True, True])

    def test_second_server_is_refused_without_hello(self):
        self.start_fake()
        self.start_bridge()
        first = self.connect()
        self.assertEqual(self.record(first)['type'], HELLO)
        second = self.connect()
        self.assertEqual(second.recv(64), b'')
        self.assertIn('server-refused', [entry['event'] for entry in self.log()])

    def test_owner_is_required(self):
        for owner in (None, '', 'Bootstrap', 'a' * 33, 'x"y'):
            with self.subTest(owner=owner):
                self.log_path = self.directory / f'refused-{len(owner or "")}-{abs(hash(owner))}.jsonl'
                self.start_bridge(owner=owner)
                self.assertEqual(self.process.wait(timeout=10), 2)
                self.assertFalse(self.socket_path.exists())
                self.assertIn(b'--owner NAME', self.process.stderr.read())

    def test_missing_logind_starts_nothing(self):
        self.start_bridge()
        self.assertEqual(self.process.wait(timeout=10), 2)
        self.assertFalse(self.socket_path.exists())
        logind = self.log()[0]
        self.assertEqual(logind['event'], 'logind')
        self.assertLess(logind['result'], 0)

    def test_lost_bus_reaches_the_server(self):
        self.start_fake()
        self.start_bridge(control=False)
        server = self.connect()
        self.assertEqual(self.record(server)['type'], HELLO)
        self.daemon.kill()
        lost = self.record(server)
        self.assertEqual(lost['type'], BUS_LOST)
        self.assertLess(lost['status'], 0)
        self.assertEqual(self.process.wait(timeout=10), 3)
        self.assertFalse(self.socket_path.exists())

    def test_sigterm_releases_the_inhibitor(self):
        self.start_fake()
        self.start_bridge()
        server = self.connect()
        self.assertEqual(self.record(server)['type'], HELLO)
        self.assertEqual(self.fake_event()['event'], 'inhibit')
        self.process.send_signal(signal.SIGTERM)
        self.assertEqual(self.process.wait(timeout=10), 0)
        self.assertEqual(self.fake_event(), dict(event='released', id=1))
        self.assertEqual(server.recv(64), b'')
        self.assertFalse(self.socket_path.exists())
        self.assertFalse(self.control_path.exists())


if __name__ == '__main__':
    unittest.main()
