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
                                       '--min-bytes', str(MIB), '--proc', str(proc),
                                       '--receipts-root', str(base / 'none')])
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
                                       '--min-bytes', str(MIB), '--proc', str(proc), '--include-running',
                                       '--receipts-root', str(base / 'none')])
            self.assertEqual(code, 0, out)
            self.assertIn('included (--include-running)', out)
            self.assertIn('3 logs to compress', out)
            actions = {row[3]: row[2] for row in
                       (line.split('\t') for line in (receipt / 'plan.tsv').read_text().splitlines())}
            self.assertEqual(actions['cold-prefix/private/var/log/dserver.log'], 'compress')
            self.assertEqual(actions['live-prefix/private/var/log/dserver.log'], 'skip:live')
            summary = json.loads((receipt / 'summary.json').read_text())
            self.assertEqual(summary['running_server_prefixes'], [str(cache / 'cold-prefix')])

    def test_resume_skips_logs_recorded_done_unless_their_mtime_changed(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache, receipts = base / 'cache', base / 'evidence'
            cache.mkdir()
            now = time.time()
            layout = make_cache(cache, now)
            cold = 'cold-prefix/private/var/log/dserver.log'
            round_log = 'round-20261028-r1/attempt-prefix/private/var/log/dserver.log'
            kept = 'kept-prefix/private/var/log/dserver.log.1'
            stamp = lambda rel: time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(layout[rel][1]))
            (receipts / 'cache-compress-logs-20261029-1200').mkdir(parents=True)
            (receipts / 'cache-compress-logs-20261029-1200/results.tsv').write_text(
                f'0\t10.0\t{stamp(cold)}\t{cold}\n'          # done, same mtime
                f'130\t5.0\t{stamp(round_log)}\t{round_log}\n'  # interrupted: redo
                f'0\t7.0\t{kept}\n')                          # old three-column row: done
            os.utime(cache / cold, (now - 2 * 3600, now - 2 * 3600))  # cold grew since: redo
            done = cache_compress_logs.previous_results(receipts)
            self.assertEqual(set(done), {cold, kept})
            self.assertIsNone(done[kept])
            rows = cache_compress_logs.plan(cache, now, 60, MIB, [], done=done)
            actions = {path: action for _, _, action, path in rows}
            self.assertEqual(actions[cold], 'compress')
            self.assertEqual(actions[round_log], 'compress')
            self.assertEqual(actions[kept], 'skip:done')
            rows = cache_compress_logs.plan(cache, now, 60, MIB, [], done={cold: layout[cold][1]})
            self.assertEqual({p: a for _, _, a, p in rows}[cold], 'compress', 'mtime changed')
            os.utime(cache / cold, (layout[cold][1], layout[cold][1]))
            rows = cache_compress_logs.plan(cache, now, 60, MIB, [], done={cold: layout[cold][1]})
            self.assertEqual({p: a for _, _, a, p in rows}[cold], 'skip:done')

    def test_compsize_ratio_marks_already_compressed_logs_done(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache = base / 'cache'
            cache.mkdir()
            make_cache(cache, time.time())
            stub = base / 'fake-compsize.sh'
            stub.write_text('#!/bin/sh\n'
                            'case "$1" in *cold-prefix*) pct=7;; *) pct=100;; esac\n'
                            'echo "Type       Perc     Disk Usage   Uncompressed Referenced"\n'
                            'echo "TOTAL      ${pct}%      1.0M         2.0M         2.0M"\n')
            stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
            self.assertAlmostEqual(cache_compress_logs.compression_ratio(
                cache / 'cold-prefix/private/var/log/dserver.log', [str(stub)]), 0.07)
            rows = cache_compress_logs.plan(cache, time.time(), 60, MIB, [], compsize_command=[str(stub)])
            actions = {path: action for _, _, action, path in rows}
            self.assertEqual(actions['cold-prefix/private/var/log/dserver.log'], 'skip:done')
            self.assertEqual(actions['kept-prefix/private/var/log/dserver.log.1'], 'compress')
            self.assertIsNone(cache_compress_logs.compression_ratio(cache, [str(base / 'missing')]))

    def test_interrupt_records_partial_results_and_exits_130(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache, receipt = base / 'cache', base / 'receipt'
            cache.mkdir()
            make_cache(cache, time.time())
            calls = []
            real_run = cache_compress_logs.subprocess.run

            def fake_run(command, **kwargs):
                if command[0] == 'defrag':
                    calls.append(command[-1])
                    if len(calls) == 2:
                        raise KeyboardInterrupt
                    return mock.Mock(returncode=0, stderr='')
                return real_run(command, **kwargs)

            with mock.patch.object(cache_compress_logs.subprocess, 'run', fake_run):
                code, out = self.run_main(['--cache-root', str(cache), '--receipt-dir', str(receipt), '--execute',
                                           '--min-bytes', str(MIB), '--defragment-command', 'defrag',
                                           '--receipts-root', str(base / 'none'),
                                           '--compsize-command', str(base / 'missing')])
            self.assertEqual(code, 130)
            self.assertEqual(len(calls), 2)
            self.assertIn('INTERRUPTED', out)
            self.assertIn('interrupted: 1 ok, 0 failed, 2 left for the next run', out)
            results = [line.split('\t') for line in (receipt / 'results.tsv').read_text().splitlines()]
            self.assertEqual([r[0] for r in results], ['0', '130'])
            summary = json.loads((receipt / 'summary.json').read_text())
            self.assertTrue(summary['interrupted'])
            self.assertTrue((receipt / 'df-after.txt').exists())
            done = cache_compress_logs.previous_results(receipt.parent)
            self.assertEqual(set(done), set(), 'receipt dir name does not match the glob; nothing leaks')
            done = cache_compress_logs.previous_results(base / 'x')
            self.assertEqual(done, {})

    def test_plan_only_touches_nothing_and_writes_receipt(self):
        with tempfile.TemporaryDirectory(prefix='cache-compress-test-') as directory:
            base = pathlib.Path(directory)
            cache, receipt = base / 'cache', base / 'receipt'
            cache.mkdir()
            layout = make_cache(cache, time.time())
            before = {rel: os.stat(cache / rel).st_mtime for rel in layout}
            code, out = self.run_main(['--cache-root', str(cache), '--receipt-dir', str(receipt),
                                       '--min-bytes', str(MIB), '--exclude', 'kept-prefix',
                                       '--receipts-root', str(base / 'none')])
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
                                       '--defragment-command', str(stub), '--receipts-root', str(base / 'none')])
            self.assertEqual(code, 1, 'one stubbed failure must make the run exit nonzero')
            calls = sorted(record.read_text().splitlines())
            self.assertEqual(calls, sorted([str(cache / 'cold-prefix/private/var/log/dserver.log'),
                                            str(cache / 'round-20261028-r1/attempt-prefix/private/var/log/dserver.log')]))
            results = [line.split('\t') for line in (receipt / 'results.tsv').read_text().splitlines()]
            self.assertEqual(sorted((r[0], r[3]) for r in results),
                             [('0', 'cold-prefix/private/var/log/dserver.log'),
                              ('3', 'round-20261028-r1/attempt-prefix/private/var/log/dserver.log')])
            self.assertTrue(all(len(r) == 4 for r in results), results)
            for name in ('compsize-before.txt', 'df-before.txt', 'df-after.txt', 'plan.tsv'):
                self.assertTrue((receipt / name).exists(), name)
            summary = json.loads((receipt / 'summary.json').read_text())
            self.assertEqual((summary['failed'], summary['planned_files']), (1, 2))
            self.assertIn('1 failed', out)


if __name__ == '__main__':
    unittest.main()
