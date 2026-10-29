import io
import json
import os
import pathlib
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import cache_compress_logs  # noqa: E402

MIB = 2**20


def make_cache(root, now):
    """cold big, live big, cold small, cold big in an excluded prefix."""
    layout = {
        'cold-prefix/private/var/log/dserver.log': (2 * MIB, now - 3 * 3600),
        'live-prefix/private/var/log/dserver.log': (2 * MIB, now - 60),
        'tiny-prefix/private/var/log/dserver.log': (10, now - 3 * 3600),
        'kept-prefix/private/var/log/dserver.log.1': (2 * MIB, now - 3 * 3600),
        'round-20261028-r1/attempt-prefix/private/var/log/dserver.log': (3 * MIB, now - 3 * 3600),
    }
    for relative, (size, mtime) in layout.items():
        path = root / relative
        path.parent.mkdir(parents=True)
        with open(path, 'wb') as handle:
            handle.truncate(size)
        os.utime(path, (mtime, mtime))
    return layout


class CacheCompressLogsTests(unittest.TestCase):
    def run_main(self, argv):
        out = io.StringIO()
        with mock.patch('sys.stdout', out):
            code = cache_compress_logs.main(argv)
        return code, out.getvalue()

    def test_plan_classifies_live_small_excluded_and_cold(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache = base / 'cache'
            cache.mkdir()
            make_cache(cache, time.time())
            rows = cache_compress_logs.plan(cache, time.time(), idle_minutes=60, min_bytes=MIB,
                                            excludes=['kept-prefix'])
            actions = {path: action for _, _, action, path in rows}
            self.assertEqual(actions, {
                'cold-prefix/private/var/log/dserver.log': 'compress',
                'round-20261028-r1/attempt-prefix/private/var/log/dserver.log': 'compress',
                'live-prefix/private/var/log/dserver.log': 'skip:live',
                'tiny-prefix/private/var/log/dserver.log': 'skip:small',
                'kept-prefix/private/var/log/dserver.log.1': 'skip:excluded',
            })

    def test_running_darlingserver_prefix_is_skipped_even_when_its_log_is_idle(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache, proc, receipt = base / 'cache', base / 'proc', base / 'receipt'
            cache.mkdir()
            make_cache(cache, time.time())
            for pid, words in (('17', ['darlingserver', str(cache / 'cold-prefix'), '0', '0', '4', '0']),
                               ('18', ['/sbin/launchd']), ('19', ['darlingserver']), ('self', ['x'])):
                (proc / pid).mkdir(parents=True)
                (proc / pid / 'cmdline').write_bytes(b'\0'.join(w.encode() for w in words) + b'\0')
            (proc / 'meminfo').write_text('not a pid\n')
            self.assertEqual(cache_compress_logs.running_server_prefixes(proc), {cache / 'cold-prefix'})

            code, out = self.run_main(['--cache-root', str(cache), '--receipt-dir', str(receipt),
                                       '--min-bytes', str(MIB), '--proc', str(proc)])
            self.assertEqual(code, 0, out)
            self.assertIn(f'running darlingserver on {cache / "cold-prefix"}', out)
            self.assertIn('2 logs to compress', out, 'kept-prefix and the round prefix remain')
            plan_rows = [line.split('\t') for line in (receipt / 'plan.tsv').read_text().splitlines()]
            actions = {row[3]: row[2] for row in plan_rows}
            self.assertEqual(actions['cold-prefix/private/var/log/dserver.log'], 'skip:server-running')
            self.assertEqual(actions['kept-prefix/private/var/log/dserver.log.1'], 'compress')

    def test_include_running_lifts_only_the_server_rule(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache, proc, receipt = base / 'cache', base / 'proc', base / 'receipt'
            cache.mkdir()
            make_cache(cache, time.time())
            (proc / '17').mkdir(parents=True)
            (proc / '17' / 'cmdline').write_bytes(b'darlingserver\0' + str(cache / 'cold-prefix').encode() + b'\0')
            code, out = self.run_main(['--cache-root', str(cache), '--receipt-dir', str(receipt),
                                       '--min-bytes', str(MIB), '--proc', str(proc), '--include-running'])
            self.assertEqual(code, 0, out)
            self.assertIn('included (--include-running)', out)
            self.assertIn('3 logs to compress', out)
            actions = {row[3]: row[2] for row in
                       (line.split('\t') for line in (receipt / 'plan.tsv').read_text().splitlines())}
            self.assertEqual(actions['cold-prefix/private/var/log/dserver.log'], 'compress')
            self.assertEqual(actions['live-prefix/private/var/log/dserver.log'], 'skip:live')
            summary = json.loads((receipt / 'summary.json').read_text())
            self.assertEqual(summary['running_server_prefixes'], [str(cache / 'cold-prefix')])

    def test_plan_only_touches_nothing_and_writes_receipt(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache, receipt = base / 'cache', base / 'receipt'
            cache.mkdir()
            layout = make_cache(cache, time.time())
            before = {rel: os.stat(cache / rel).st_mtime for rel in layout}
            code, out = self.run_main(['--cache-root', str(cache), '--receipt-dir', str(receipt),
                                       '--min-bytes', str(MIB), '--exclude', 'kept-prefix'])
            self.assertEqual(code, 0, out)
            self.assertIn('2 logs to compress', out)
            self.assertIn('plan only', out)
            self.assertEqual({rel: os.stat(cache / rel).st_mtime for rel in layout}, before)
            self.assertTrue((receipt / 'plan.tsv').exists())
            self.assertFalse((receipt / 'results.tsv').exists())
            summary = json.loads((receipt / 'summary.json').read_text())
            self.assertEqual((summary['execute'], summary['planned_files']), (False, 2))

    def test_execute_runs_command_only_on_planned_files_and_records_results(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache, receipt, record = base / 'cache', base / 'receipt', base / 'calls.txt'
            cache.mkdir()
            make_cache(cache, time.time())
            stub = base / 'fake-defrag.sh'
            stub.write_text('#!/bin/sh\n'
                            f'echo "$@" >> "{record}"\n'
                            'case "$1" in *round-*) exit 3;; esac\n'
                            'exit 0\n')
            stub.chmod(stub.stat().st_mode | stat.S_IXUSR)

            code, out = self.run_main(['--cache-root', str(cache), '--receipt-dir', str(receipt), '--execute',
                                       '--min-bytes', str(MIB), '--exclude', 'kept-prefix',
                                       '--defragment-command', str(stub)])
            self.assertEqual(code, 1, 'one stubbed failure must make the run exit nonzero')
            calls = sorted(record.read_text().splitlines())
            self.assertEqual(calls, sorted([str(cache / 'cold-prefix/private/var/log/dserver.log'),
                                            str(cache / 'round-20261028-r1/attempt-prefix/private/var/log/dserver.log')]))
            results = [line.split('\t') for line in (receipt / 'results.tsv').read_text().splitlines()]
            self.assertEqual(sorted((r[0], r[2]) for r in results),
                             [('0', 'cold-prefix/private/var/log/dserver.log'),
                              ('3', 'round-20261028-r1/attempt-prefix/private/var/log/dserver.log')])
            for name in ('compsize-before.txt', 'df-before.txt', 'df-after.txt', 'plan.tsv'):
                self.assertTrue((receipt / name).exists(), name)
            summary = json.loads((receipt / 'summary.json').read_text())
            self.assertEqual((summary['failed'], summary['planned_files']), (1, 2))
            self.assertIn('1 failed', out)


if __name__ == '__main__':
    unittest.main()
