import csv
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import cache_inventory  # noqa: E402


def make_cache(root):
    """A synthetic cache: two prefixes with logs, a sparse log, and a small loose file."""
    (root / 'alpha-prefix/private/var/log').mkdir(parents=True)
    (root / 'alpha-prefix/private/var/log/dserver.log').write_bytes(b'a' * 300_000)
    (root / 'beta-prefix/private/var/log').mkdir(parents=True)
    with open(root / 'beta-prefix/private/var/log/dserver.log.1', 'wb') as handle:
        handle.truncate(5_000_000)  # sparse: apparent 5 MB, allocated ~0
    (root / 'beta-prefix/other.txt').write_text('not a log')
    (root / 'loose.txt').write_text('x')
    os.symlink('/nonexistent/target', root / 'alpha-prefix/link')


class CacheInventoryTests(unittest.TestCase):
    def test_inventory_writes_receipt_and_ledger_row(self):
        with tempfile.TemporaryDirectory(prefix='cache-inventory-test-') as directory:
            base = pathlib.Path(directory)
            cache, receipt, ledger = base / 'cache', base / 'receipt', base / 'metrics/cache-size.csv'
            cache.mkdir()
            make_cache(cache)

            row, summary = cache_inventory.inventory(cache, receipt, ledger, '2026-10-29')

            self.assertEqual(row['entries'], 3)
            self.assertEqual(row['dserver_log_files'], 2)
            self.assertEqual(row['dserver_log_apparent_bytes'], 300_000 + 5_000_000)
            self.assertGreaterEqual(row['apparent_bytes'], 5_300_000)
            self.assertLess(row['allocated_bytes'], row['apparent_bytes'], 'sparse log must show the du difference')
            self.assertGreater(row['disk_used_bytes'], 0)
            self.assertTrue(all(command['exit'] == 0 for command in summary['commands']), summary)

            for name in ('du-apparent-bytes.tsv', 'du-allocated-bytes.tsv', 'dserver-logs.tsv', 'summary.json'):
                self.assertTrue((receipt / name).exists(), name)
            logs = (receipt / 'dserver-logs.tsv').read_text().splitlines()
            self.assertEqual(logs[0].split('\t')[2], 'beta-prefix/private/var/log/dserver.log.1', 'largest first')
            self.assertEqual(json.loads((receipt / 'summary.json').read_text())['row']['entries'], 3)

            with open(ledger, newline='') as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r['date'] for r in rows], ['2026-10-29'])
            self.assertEqual(list(rows[0]), list(cache_inventory.FIELDS))

    def test_same_date_replaces_row_and_other_dates_are_kept(self):
        with tempfile.TemporaryDirectory(prefix='cache-inventory-test-') as directory:
            base = pathlib.Path(directory)
            cache, ledger = base / 'cache', base / 'cache-size.csv'
            cache.mkdir()
            make_cache(cache)
            cache_inventory.inventory(cache, base / 'r1', ledger, '2026-10-28')
            cache_inventory.inventory(cache, base / 'r2', ledger, '2026-10-29')
            (cache / 'gamma').mkdir()
            cache_inventory.inventory(cache, base / 'r3', ledger, '2026-10-29')
            with open(ledger, newline='') as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([(r['date'], r['entries']) for r in rows], [('2026-10-28', '3'), ('2026-10-29', '4')])

    def test_empty_cache_root(self):
        with tempfile.TemporaryDirectory(prefix='cache-inventory-test-') as directory:
            base = pathlib.Path(directory)
            (base / 'cache').mkdir()
            row, _ = cache_inventory.inventory(base / 'cache', base / 'receipt', base / 'ledger.csv', '2026-10-29')
            self.assertEqual((row['entries'], row['apparent_bytes'], row['dserver_log_files']), (0, 0, 0))


if __name__ == '__main__':
    unittest.main()
