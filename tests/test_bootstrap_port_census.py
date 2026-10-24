"""Exercise the deployed census script with controlled proc maps and identities."""
import contextlib
import hashlib
import io
import json
import sys
import types
import unittest
from unittest.mock import patch

from tools.observe_original_bootstrap_ports import CLIENT_IDENTITY_SCAN


IMAGE = b'authored census fixture'
DIGEST = hashlib.sha256(IMAGE).hexdigest()


def scan_maps(maps_by_pid, pathname, suffix=None, digest=DIGEST, starts=None):
    """Run the exact embedded scanner without reading the host proc namespace."""
    reads = []
    stat_reads = {}

    class ProcPath:
        def __init__(self, value):
            self.value = str(value)
            self.name = self.value.rsplit('/', 1)[-1]

        def __truediv__(self, value):
            return ProcPath(self.value + '/' + str(value))

        def iterdir(self):
            return iter([ProcPath('/proc/non-numeric')] +
                        [ProcPath('/proc/' + str(pid)) for pid in maps_by_pid])

        def read_text(self):
            _, proc, pid, name = self.value.split('/')
            pid = int(pid)
            if name == 'maps':
                return maps_by_pid[pid]
            if name == 'status':
                return 'NSpid:\t%d\t77\nTracerPid:\t88\n' % pid
            if name == 'stat':
                index = stat_reads.get(pid, 0)
                stat_reads[pid] = index + 1
                birth = (starts or {}).get(pid, ('12345', '12345'))[min(index, 1)]
                return str(pid) + ' (fixture with spaces) S' + ' 0' * 18 + ' ' + birth
            raise OSError(self.value)

        def read_bytes(self):
            reads.append(self.value)
            if self.value == pathname:
                return IMAGE
            if self.value.endswith('/cmdline'):
                return b'fixture\0argument\0'
            raise OSError(self.value)

    output = io.StringIO()
    with patch.dict(sys.modules, pathlib=types.SimpleNamespace(Path=ProcPath)), \
            patch.object(sys, 'argv', ['scanner', suffix or pathname, digest]), \
            contextlib.redirect_stdout(output):
        exec(compile(CLIENT_IDENTITY_SCAN, '<CLIENT_IDENTITY_SCAN>', 'exec'), {})
    return json.loads(output.getvalue()), reads


def mapping(pathname, permissions='r-xp'):
    return '00400000-00401000 %s 00000000 00:01 1 %s\n' % (permissions, pathname)


class BootstrapPortCensusTests(unittest.TestCase):
    def test_path_permission_substring_does_not_select_readonly_debugger(self):
        pathname = '/synthetic/bootstrap-port-observer-xp1234/fixture'
        rows, reads = scan_maps({101: mapping(pathname),
                                 102: mapping(pathname, 'r--p')}, pathname)
        self.assertEqual([row['pid'] for row in rows], [101])
        self.assertEqual(reads.count(pathname), 1)
        self.assertEqual(rows[0]['original_path'], pathname)
        self.assertEqual(rows[0]['original_sha256'], DIGEST)
        self.assertEqual(rows[0]['namespace_pid'], 77)
        self.assertEqual(rows[0]['tracer_pid'], 88)
        self.assertEqual(rows[0]['argv'], ['fixture', 'argument'])

    def test_only_exact_read_execute_private_permission_is_selected(self):
        pathname = '/synthetic/r-xp/fixture'
        permissions = ['r--p', 'rw-p', 'rwxp', 'r-xs', '--xp', '---p', 'r-xp-extra', 'r-xp']
        rows, _ = scan_maps({101 + i: mapping(pathname, value)
                             for i, value in enumerate(permissions)}, pathname)
        self.assertEqual([row['pid'] for row in rows], [108])

    def test_path_with_spaces_suffix_and_first_executable_mapping(self):
        pathname = '/synthetic/directory with spaces/fixture'
        maps = (mapping(pathname, 'r--p') + mapping(pathname) +
                mapping('/different/fixture'))
        rows, reads = scan_maps({101: maps}, pathname, suffix='/fixture')
        self.assertEqual([row['original_path'] for row in rows], [pathname])
        self.assertEqual(reads.count(pathname), 1)
        self.assertNotIn('/different/fixture', reads)

    def test_malformed_and_missing_path_lines_do_not_hide_later_mapping(self):
        pathname = '/synthetic/fixture'
        maps = ('\n' + pathname + '\n' + 'r-xp ' + pathname + '\n' +
                '00400000-00401000 r-xp 00000000 00:01 1\n' + mapping(pathname))
        rows, _ = scan_maps({101: maps}, pathname)
        self.assertEqual([row['pid'] for row in rows], [101])

    def test_suffix_is_applied_to_pathname_without_deleted_normalization(self):
        pathname = '/synthetic/fixture'
        rows, reads = scan_maps({101: mapping(pathname + '.other'),
                                 102: mapping(pathname + ' (deleted)')}, pathname)
        self.assertEqual(rows, [])
        self.assertEqual(reads, [])

    def test_digest_and_process_birth_guards_still_reject(self):
        pathname = '/synthetic/fixture'
        rows, _ = scan_maps({101: mapping(pathname)}, pathname, digest='0' * 64)
        self.assertEqual(rows, [])
        rows, _ = scan_maps({101: mapping(pathname)}, pathname,
                            starts={101: ('12345', '54321')})
        self.assertEqual(rows, [])
