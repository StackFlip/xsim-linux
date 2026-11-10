import json
import os
from pathlib import Path
import tempfile
import unittest
from tools.display_preferences_watch import snapshot, identities, PREDICATES


class PreferencesWatchTests(unittest.TestCase):
    def test_live_self_read_only(self):
        p = Path('/proc')/str(os.getpid())
        start = p.joinpath('stat').read_text().rsplit(')', 1)[1].split()[19]
        row = snapshot(os.getpid(), start)
        self.assertIn(str(os.getpid()), row['threads'])
        self.assertIn('syscall', row['threads'][str(os.getpid())])
        self.assertIn('1', row['fds'])
        with self.assertRaises(ValueError):
            snapshot(os.getpid(), 'wrong')

    def test_snapshot_does_not_consume_pipe_output(self):
        reader, writer = os.pipe()
        try:
            os.write(writer, b"unconsumed")
            p = Path("/proc")/str(os.getpid())
            start = p.joinpath("stat").read_text().rsplit(")", 1)[1].split()[19]
            row = snapshot(os.getpid(), start)
            self.assertFalse(row["fds"][str(reader)]["regular"])
            self.assertEqual(os.read(reader, 10), b"unconsumed")
        finally:
            os.close(reader)
            os.close(writer)

    def test_census_requires_original_image(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'census'
            rows = [dict(event='start-observed',pid=4,start_ticks='5',images={'/a/Preferences':'hash'}),
                    dict(event='start-observed',pid=8,start_ticks='6',images={'/xpcproxy_sim':'hash'},argv=['Preferences'])]
            p.write_text('\n'.join(map(json.dumps, rows))+'\n{partial')
            self.assertEqual(identities(p)['Preferences']['pid'], 4)
            self.assertEqual(len(identities(p)), 1)
            self.assertEqual(len(PREDICATES), 8)
