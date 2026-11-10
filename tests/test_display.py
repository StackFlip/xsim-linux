"""Exercise the independent Darwin/Linux frame boundary, including malformed input."""

import json
import hashlib
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import unittest


class DisplayProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cmake") or not shutil.which("ninja"):
            raise unittest.SkipTest("CMake and Ninja are required for Qt display tests")
        cls.build_directory = tempfile.TemporaryDirectory(prefix="xsim-display-build-")
        source = Path(__file__).resolve().parent.parent / "native/display"
        configured = subprocess.run(["cmake", "-S", str(source), "-B", cls.build_directory.name,
                                     "-G", "Ninja"], capture_output=True, text=True)
        if configured.returncode:
            cls.build_directory.cleanup()
            raise unittest.SkipTest("Qt5 development files are unavailable: " + configured.stderr)
        compiled = subprocess.run(["cmake", "--build", cls.build_directory.name],
                                  capture_output=True, text=True)
        if compiled.returncode:
            raise RuntimeError(compiled.stdout + compiled.stderr)
        cls.viewer = Path(cls.build_directory.name) / "xsim-display"

    @classmethod
    def tearDownClass(cls):
        cls.build_directory.cleanup()

    @staticmethod
    def header(width=3, height=2, stride=16, bytes_count=32, sequence=1):
        return struct.pack("<IIIIQIIIIQ", 0x46535358, 1, 48, 1, sequence,
                           width, height, stride, 0x42475241, bytes_count)

    def run_viewer(self, packets, *, expected_status, exit_after_frame=True):
        with tempfile.TemporaryDirectory(prefix="xsim-frame-") as folder:
            base = Path(folder)
            command = [str(self.viewer), "--socket", str(base / "socket"),
                       "--report", str(base / "frame.json"), "--save-frame", str(base / "frame.png"),
                       "--timeout", "5"]
            if exit_after_frame:
                command.append("--exit-after-frame")
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
            try:
                deadline = time.monotonic() + 5
                while not (base / "socket").exists():
                    if process.poll() is not None or time.monotonic() > deadline:
                        self.fail("Viewer did not create its socket: " + process.communicate()[1].decode())
                    time.sleep(0.01)
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sender:
                    sender.connect(str(base / "socket"))
                    for packet in packets:
                        sender.sendall(packet)
                stdout, stderr = process.communicate(timeout=10)
                self.assertEqual(process.returncode, expected_status, stderr.decode() + stdout.decode())
                report_path = base / "frame.json"
                report = json.loads(report_path.read_text()) if report_path.exists() else None
                image = (base / "frame.png").read_bytes() if (base / "frame.png").exists() else None
                return report, image, stderr.decode()
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)

    def test_fragmented_frame_with_padded_rows(self):
        pixels = bytes((17, 31, 53, 255)) * 3 + b"pad!"
        message = self.header() + pixels * 2
        report, image, _ = self.run_viewer([bytes((byte,)) for byte in message], expected_status=0)
        self.assertEqual((report["width"], report["height"], report["bytes_per_row"]), (3, 2, 16))
        self.assertTrue(report["diagnostic"])
        self.assertFalse(report["simulator_boot_verified"])
        self.assertEqual(report["payload_sha256"], hashlib.sha256(pixels * 2).hexdigest())
        self.assertEqual(report["rgba_sha256"], hashlib.sha256(bytes((53, 31, 17, 255)) * 6).hexdigest())
        self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", image[16:24]), (3, 2))

    def test_report_observes_completed_paint_for_received_pixels(self):
        with tempfile.TemporaryDirectory(dir=(Path(__file__).resolve().parents[1] / '.cache/large').resolve(),
                                         prefix='qt-paint-test-') as folder:
            base = Path(folder)
            with (base / 'viewer.log').open('w+') as log:
                process = subprocess.Popen([str(self.viewer), '--socket', str(base / 'socket'),
                    '--report', str(base / 'frame.json'), '--timeout', '5'], stdout=log, stderr=log,
                    env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen'})
                try:
                    deadline = time.monotonic() + 5
                    while not (base / 'socket').exists():
                        self.assertIsNone(process.poll())
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(.01)
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sender:
                        sender.connect(str(base / 'socket'))
                        sender.sendall(self.header() + bytes((17,31,53,255)) * 8)
                        expected = hashlib.sha256(bytes((53,31,17,255)) * 6).hexdigest()
                        marker = 'sequence=1 rgba_sha256=' + expected
                        while True:
                            text = (base / 'viewer.log').read_text()
                            if 'Qt paint observation: ' + marker in text and 'painter_end=1 stale=0 diagnostic=1' in text:
                                break
                            self.assertIsNone(process.poll(), text)
                            self.assertLess(time.monotonic(), deadline, text)
                            time.sleep(.01)
                        report = json.loads((base / 'frame.json').read_text())
                        self.assertEqual(report['rgba_sha256'], expected)
                finally:
                    if process.poll() is None: process.terminate()
                    process.wait(timeout=5)

    def test_rejects_stride_and_payload_mismatch_before_pixels(self):
        for header in (self.header(stride=4), self.header(bytes_count=31), self.header(width=0)):
            with self.subTest(header=header):
                report, image, error = self.run_viewer([header], expected_status=3)
                self.assertIsNone(report)
                self.assertIsNone(image)
                self.assertIn("invalid framebuffer header", error)

    def test_rejects_partial_frame_and_replayed_sequence(self):
        report, image, error = self.run_viewer([self.header() + b"short"], expected_status=3)
        self.assertIsNone(report)
        self.assertIsNone(image)
        self.assertIn("incomplete frame", error)
        message = self.header() + bytes((17, 31, 53, 255)) * 8
        report, image, error = self.run_viewer([message + message], expected_status=3,
                                             exit_after_frame=False)
        self.assertEqual(report["sequence"], "1")
        self.assertIsNotNone(image)
        self.assertIn("invalid framebuffer header", error)


if __name__ == "__main__":
    unittest.main()
