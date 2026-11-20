import os
import pathlib
import tempfile
import unittest
from tools import token_path_walk as w


class WalkTests(unittest.TestCase):
    def test_plain_symlink_and_xattr(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / 'a/b').mkdir(parents=True)
            (p / 'link').symlink_to('a')
            rows = w.walk(d, '/Volumes/SystemRoot/a/b')
            self.assertEqual([r['component'] for r in rows], ['/', 'a', 'b'])
            self.assertTrue(rows[-1]['final'])
            self.assertIsNone(w.first_refusal(rows))
            rows = w.walk(d, '/Volumes/SystemRoot/link/b')
            self.assertEqual(w.first_refusal(rows), ('link', 'open errno %d' % __import__('errno').ELOOP))
            self.assertEqual(w.first_refusal(w.walk(d, '/a/../a', vroot='')), ('..', 'dotdot'))
            try:
                os.setxattr(p / 'a', 'user.probe', b'1')
            except OSError:
                self.skipTest('user xattrs unsupported here')
            self.assertEqual(w.first_refusal(w.walk(d, '/Volumes/SystemRoot/a/b')), ('a', 'xattrs user.probe'))

    def test_relative_refused(self):
        with self.assertRaises(ValueError):
            w.host_path('a/b')


if __name__ == '__main__':
    unittest.main()
