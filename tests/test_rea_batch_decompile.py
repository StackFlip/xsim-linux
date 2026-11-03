"""The batch driver retains notifications, failures and exact requests."""
import io
import json
from pathlib import Path
import tempfile
import types
import unittest

from tools.rea_batch_decompile import exchange


class ReaBatchDecompileTests(unittest.TestCase):
    def test_response_id_and_notifications_are_preserved(self):
        process = types.SimpleNamespace(stdin=io.StringIO(), stdout=iter([
            '{"jsonrpc":"2.0","method":"notifications/progress"}\n',
            '{"jsonrpc":"2.0","id":7,"result":{"ok":true}}\n']))
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'call'
            self.assertEqual(exchange(process, output, 7, 'tools/call', {'name': 'decompile'}), {'ok': True})
            self.assertEqual(json.loads(process.stdin.getvalue())['params']['name'], 'decompile')
            self.assertEqual(len(json.loads(output.with_suffix('.response.json').read_text())['messages']), 2)

    def test_tool_error_is_retained_and_refused(self):
        process = types.SimpleNamespace(stdin=io.StringIO(), stdout=iter([
            '{"id":7,"result":{"isError":true,"content":[]}}\n']))
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'call'
            with self.assertRaises(RuntimeError):
                exchange(process, output, 7, 'tools/call', {})
            self.assertTrue(output.with_suffix('.response.json').exists())


if __name__ == '__main__':
    unittest.main()
