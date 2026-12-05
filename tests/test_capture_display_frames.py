import struct
import unittest
from tools.capture_display_frames import HEADER, Schedule, decode


class FrameCaptureTests(unittest.TestCase):
    def test_padding_and_channel_order(self):
        header = HEADER.pack(0x46535358, 1, 48, 0, 37, 1, 2, 8, 0x42475241, 16)
        image, meta = decode(header, bytes([3, 2, 1, 255, 99, 99, 99, 99, 6, 5, 4, 255, 98, 98, 98, 98]))
        self.assertEqual(list(image.getdata()), [(1, 2, 3, 255), (4, 5, 6, 255)])
        self.assertEqual(meta['sequence'], 37)

    def test_reject_truncated_payload(self):
        with self.assertRaises(ValueError):
            decode(HEADER.pack(0x46535358, 1, 48, 0, 37, 1, 1, 4, 0x52474241, 4), b'abc')

    def test_periodic_and_milestone_windows(self):
        schedule = Schedule()
        self.assertTrue(schedule.due(0, False))
        self.assertFalse(schedule.due(59, False))
        self.assertTrue(schedule.due(60, False))
        self.assertTrue(schedule.trigger('migration', 62))
        self.assertFalse(schedule.trigger('migration', 68))
        self.assertTrue(schedule.due(71, True))
        self.assertFalse(schedule.due(73, True))

    def test_reused_server_log_only_reads_new_policy_calls(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tools.capture_display_frames import live_policy_reader
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'server.log'
            path.write_bytes(b'old thread_policy_get flavor=3\n')
            reader = live_policy_reader(path)
            self.assertEqual(reader.read(), [])
            with path.open('ab') as stream:
                stream.write(b'new thread_policy_get flavor=3\n')
            self.assertEqual(reader.read(), [b'new thread_policy_get flavor=3'])

class StreamRelayTests(unittest.TestCase):
    def frame(self, seq=1, count=4):
        width = 128 if count >= 512 else 1
        stride = width * 4
        return HEADER.pack(0x46535358, 1, 48, 0, seq, width, count // stride, stride, 0x52474241, count) + b'x' * count

    def test_partial_write_timeout_retains_exact_bytes(self):
        import socket
        from tools.capture_display_frames import StreamRelay
        class PartialTarget:
            data = bytearray()
            calls = 0
            def send(self, data):
                self.calls += 1
                if self.calls == 2:
                    raise socket.timeout()
                n = min(7, len(data))
                self.data.extend(data[:n])
                return n
        relay = StreamRelay([])
        target = PartialTarget()
        wire = self.frame() + self.frame(2)
        self.assertEqual(len(relay.feed(wire)), 2)
        while relay.pending:
            relay.forward(target)
        self.assertEqual(target.data, wire)

    def test_slow_unix_receiver_reproduces_sendall_loss(self):
        import socket
        from tools.capture_display_frames import StreamRelay
        wire = self.frame(count=512 * 1024)
        sender, receiver = socket.socketpair(socket.AF_UNIX)
        with sender, receiver:
            sender.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            sender.settimeout(.01)
            with self.assertRaises(socket.timeout):
                sender.sendall(wire)
            receiver.settimeout(.01)
            partial = receiver.recv(len(wire))
            self.assertGreater(len(partial), 0)
            self.assertLess(len(partial), len(wire))
        sender, receiver = socket.socketpair(socket.AF_UNIX)
        with sender, receiver:
            sender.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            sender.setblocking(False)
            receiver.setblocking(False)
            relay = StreamRelay([])
            frames = []
            for start in range(0, len(wire), 1231):
                frames.extend(relay.feed(wire[start:start + 1231]))
            self.assertEqual(len(frames), 1)
            actual = bytearray()
            for _ in range(10000):
                relay.forward(sender)
                try:
                    actual.extend(receiver.recv(997))
                except BlockingIOError:
                    pass
                if len(actual) == len(wire):
                    break
            self.assertEqual(actual, wire)
            self.assertEqual(relay.pending, b'')

    def test_parse_failure_preserves_header_offset_and_forwarding(self):
        from tools.capture_display_frames import StreamRelay
        errors = []
        relay = StreamRelay(errors)
        good = self.frame()
        bad = HEADER.pack(0x46535358, 1, 48, 0, 2, 1, 1, 4, 0x52474241, 2**40)
        self.assertEqual(len(relay.feed(good + bad[:10])), 1)
        self.assertEqual(relay.feed(bad[10:]), [])
        relay.feed(b'later stream data')
        self.assertEqual(errors, [dict(error='oversized stream frame', offset=len(good), header_hex=bad.hex())])
        self.assertEqual(relay.pending, good + bad + b'later stream data')
        self.assertFalse(relay.parsing)

    def test_main_exception_saved_in_result(self):
        import json
        import socket
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch, MagicMock
        from tools.capture_display_frames import run
        with TemporaryDirectory() as directory:
            root = Path(directory)
            viewer = MagicMock()
            viewer.poll.return_value = None
            with patch('tools.capture_display_frames.subprocess.Popen', return_value=viewer), patch('tools.capture_display_frames.signal.signal'), patch('tools.measure_display_render_present.PassiveLines.read', side_effect=RuntimeError('synthetic failure')):
                with self.assertRaisesRegex(RuntimeError, 'synthetic failure'):
                    run(root, ['viewer', '--socket', str(root / 'socket')])
            result = json.loads((root / 'frames/capture-result.json').read_text())
            self.assertIn('synthetic failure', result['errors'][0])
            self.assertFalse((root / 'socket').exists())

    def test_write_captured_frame_periodic_dedup_and_valid_png(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from PIL import Image
        from tools.capture_display_frames import write_captured_frame

        payload_a = b'\x10\x20\x30\xff' * 4
        payload_b = b'\x40\x50\x60\xff' * 4
        hdr_a = HEADER.pack(0x46535358, 1, 48, 0, 1, 2, 2, 8, 0x52474241, len(payload_a))
        hdr_b = HEADER.pack(0x46535358, 1, 48, 0, 2, 2, 2, 8, 0x52474241, len(payload_b))

        with TemporaryDirectory() as directory:
            out = Path(directory) / 'frames'
            out.mkdir()
            with patch('tools.capture_display_frames.window_capture', return_value={'exit_code': 0}) as mock_win:
                m1, last_sha = write_captured_frame(out, 1, hdr_a, payload_a, 'periodic', 100.0, None)
                self.assertEqual(mock_win.call_count, 1)
                self.assertEqual(m1['window'], {'exit_code': 0})
                with Image.open(out / m1['file']) as im:
                    self.assertEqual(im.size, (2, 2))

                m2, last_sha = write_captured_frame(out, 2, hdr_a, payload_a, 'periodic', 101.0, last_sha)
                self.assertEqual(mock_win.call_count, 1)
                self.assertEqual(m2['window']['skipped'], 'duplicate_periodic')

                m3, last_sha = write_captured_frame(out, 3, hdr_a, payload_a, 'milestone', 102.0, last_sha)
                self.assertEqual(mock_win.call_count, 2)
                self.assertEqual(m3['window'], {'exit_code': 0})

                m4, last_sha = write_captured_frame(out, 4, hdr_b, payload_b, 'periodic', 103.0, last_sha)
                self.assertEqual(mock_win.call_count, 3)
                self.assertEqual(m4['window'], {'exit_code': 0})
                self.assertEqual(last_sha, m4['payload_sha256'])

    def test_capture_on_frame_change_helper_and_debouncing(self):
        import capture_display_frames as cdf

        self.assertFalse(cdf._should_capture_frame_change(1, None, 0.1, 0.0, False))
        self.assertTrue(cdf._should_capture_frame_change(1, None, 0.1, 0.0, True))
        self.assertFalse(cdf._should_capture_frame_change(1, 1, 1.0, 0.1, True))
        self.assertFalse(cdf._should_capture_frame_change(2, 1, 0.2, 0.1, True))
        self.assertTrue(cdf._should_capture_frame_change(2, 1, 0.36, 0.1, True))

    def test_should_enqueue_periodic_skips_duplicate_when_change_capture_enabled(self):
        import capture_display_frames as cdf

        frame_a = (b'hdr-a', b'pay-a')
        frame_b = (b'hdr-b', b'pay-b')
        self.assertFalse(cdf._should_enqueue_periodic(None, None, True))
        self.assertTrue(cdf._should_enqueue_periodic(frame_a, None, True))
        self.assertFalse(cdf._should_enqueue_periodic(frame_a, frame_a, True))
        self.assertTrue(cdf._should_enqueue_periodic(frame_b, frame_a, True))
        self.assertTrue(cdf._should_enqueue_periodic(frame_a, frame_a, False))
