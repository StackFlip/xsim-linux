"""tools/restore_cache_from_expansion.sh: retrying rsync of the large cache
back to the internal disk, run against a synthetic source tree."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools' / 'restore_cache_from_expansion.sh'

# An rsync wrapper that fails with exit 23 the first N times it is called
# (the real drive's read-error exit), then hands over to the real rsync.
FLAKY_RSYNC = '''#!/usr/bin/env bash
count_file=$FLAKY_COUNT_FILE
n=$(cat "$count_file" 2>/dev/null || echo 0)
echo $((n + 1)) > "$count_file"
if [ "$n" -lt "$FLAKY_FAILURES" ]; then
    echo "rsync: read errors mapping \\"x\\": Input/output error (5)" >&2
    exit 23
fi
exec rsync "$@"
'''


@unittest.skipUnless(shutil.which('rsync'), 'rsync not installed')
class RestoreCacheTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='restore-cache-'))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = self.tmp / 'src'
        self.dst = self.tmp / 'dst'
        self.logs = self.tmp / 'logs'
        (self.src / 'prefix' / 'usr').mkdir(parents=True)
        (self.src / 'runtime26-original-readonly.dmg').write_bytes(b'dmg' * 1000)
        (self.src / 'prefix' / 'usr' / 'lib').write_text('lib')
        os.symlink('/mnt/DATA/xsim-linux-cache/prefix', self.src / 'link')

    def run_script(self, env_extra, timeout=60):
        env = dict(os.environ, SRC=str(self.src), DST=str(self.dst), LOG_DIR=str(self.logs),
                   MOUNT_SOURCE='0', SLEEP_SECONDS='0', WAIT_SECONDS='5', MAX_ATTEMPTS='4')
        env.update(env_extra)
        return subprocess.run(['bash', str(SCRIPT)], env=env, capture_output=True, text=True,
                              timeout=timeout)

    def assert_copied(self):
        self.assertEqual((self.dst / 'runtime26-original-readonly.dmg').read_bytes(), b'dmg' * 1000)
        self.assertEqual((self.dst / 'prefix' / 'usr' / 'lib').read_text(), 'lib')
        self.assertEqual(os.readlink(self.dst / 'link'), '/mnt/DATA/xsim-linux-cache/prefix')

    def test_clean_source_copies_in_one_attempt(self):
        proc = self.run_script({})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assert_copied()
        result = json.loads((self.logs / 'result.json').read_text())
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(result['attempts'], 1)
        self.assertEqual((self.logs / 'verify.txt').read_text(), '')
        rows = (self.logs / 'attempts.tsv').read_text().splitlines()
        self.assertEqual(rows[0], 'attempt\tstart\tend\texit\telapsed_s')
        self.assertEqual(rows[1].split('\t')[3], '0')

    def test_read_errors_are_retried_until_rsync_succeeds(self):
        flaky = self.tmp / 'flaky-rsync'
        flaky.write_text(FLAKY_RSYNC)
        flaky.chmod(0o755)
        proc = self.run_script({'RSYNC': str(flaky), 'FLAKY_FAILURES': '2',
                                'FLAKY_COUNT_FILE': str(self.tmp / 'count')})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assert_copied()
        result = json.loads((self.logs / 'result.json').read_text())
        self.assertEqual(result['attempts'], 3)
        exits = [row.split('\t')[3] for row in (self.logs / 'attempts.tsv').read_text().splitlines()[1:]]
        self.assertEqual(exits, ['23', '23', '0'])

    def test_unreadable_source_waits_and_gives_up_without_writing(self):
        proc = self.run_script({'MARKER': 'missing-file', 'MAX_ATTEMPTS': '2'})
        self.assertEqual(proc.returncode, 1)
        self.assertFalse((self.dst / 'runtime26-original-readonly.dmg').exists())
        result = json.loads((self.logs / 'result.json').read_text())
        self.assertEqual(result['status'], 'incomplete')
        exits = [row.split('\t')[3] for row in (self.logs / 'attempts.tsv').read_text().splitlines()[1:]]
        self.assertEqual(exits, ['unreadable', 'unreadable'])

    def test_source_is_never_written(self):
        before = sorted(str(p.relative_to(self.src)) for p in self.src.rglob('*'))
        self.run_script({})
        after = sorted(str(p.relative_to(self.src)) for p in self.src.rglob('*'))
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
