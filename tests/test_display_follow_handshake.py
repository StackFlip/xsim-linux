import tempfile
import unittest
from pathlib import Path
from tools.run_display_fixedroot import follow_handshake


class FollowHandshakeTests(unittest.TestCase):
    def test_only_preferences_server_handshake_extends_window(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertFalse(follow_handshake(root))
            path = root/'ui-logs/com.apple.SpringBoard.stderr.log'
            path.parent.mkdir()
            path.write_text('received incoming handshake : process=com.apple.SpringBoard\n')
            self.assertFalse(follow_handshake(root))
            path.write_text('received incoming handshake : process=app<com.apple.Preferences>:42\n')
            self.assertTrue(follow_handshake(root))
