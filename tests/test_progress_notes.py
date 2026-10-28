"""Progress-note Status blocks: well formed, not duplicated, evidence present."""
from collections import defaultdict
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import status


class StatusParsingTests(unittest.TestCase):
    def test_parses_three_lines_and_ignores_later_sections(self):
        text = ('## Status\nBlocker: A fails.\nEvidence: `.cache/evidence/x/r.json`.\nNext: Fix A.\n\n'
                '## History\nBlocker: old\n')
        block = status.status_block(text)
        self.assertEqual(block['Blocker'], 'A fails.')
        self.assertEqual(status.evidence_path(block), '.cache/evidence/x/r.json')

    def test_incomplete_or_missing_block_is_none(self):
        self.assertIsNone(status.status_block('# Title\n\nBlocker: x\n'))
        self.assertIsNone(status.status_block('## Status\nBlocker: x\nNext: y\n'))

    def test_none_blocker_is_closed(self):
        block = status.status_block('## Status\nBlocker: None current; done.\nEvidence: e\nNext: n\n')
        self.assertFalse(status.is_open(block))

    def test_ledger_row_is_last_row(self):
        with tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False) as handle:
            handle.write('blockers_cleared,new_blockers,date,remaining_blockers\n1,2,d1,3\n4,5,d2,6\n')
        self.assertEqual(status.ledger_row(handle.name)['date'], 'd2')
        Path(handle.name).unlink()


class ProgressNoteTests(unittest.TestCase):
    def blocks(self):
        return [(path, block) for path, block in status.notes(ROOT/'docs') if block is not None]

    def test_open_blocker_lines_are_unique(self):
        seen = defaultdict(list)
        for path, block in self.blocks():
            if status.is_open(block):
                seen[block['Blocker']].append(path.name)
        duplicates = {line: names for line, names in seen.items() if len(names) > 1}
        self.assertEqual(duplicates, {}, 'one open blocker belongs to one note; close or merge the copies')

    @unittest.skipUnless((ROOT/'.cache/evidence').is_dir(), 'evidence store not present in this checkout')
    def test_status_evidence_exists(self):
        missing = [f'{path.name}: {status.evidence_path(block)}' for path, block in self.blocks()
                   if not (ROOT/status.evidence_path(block)).exists()]
        self.assertEqual(missing, [])


if __name__ == '__main__':
    unittest.main()
