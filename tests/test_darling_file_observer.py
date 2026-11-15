import json
import mmap
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from tools import darling_file_observer as obs


class Collect:
    def __init__(self):
        self.rows = []

    def emit(self, row):
        self.rows.append(row)


class ParseTests(unittest.TestCase):
    def test_parse_events(self):
        buf = obs.METADATA.pack(24, 3, 0, 24, obs.FAN_OPEN, 7, 42) + \
            obs.METADATA.pack(24, 3, 0, 24, obs.FAN_OPEN_EXEC | obs.FAN_OPEN, 8, 43)
        self.assertEqual(list(obs.parse_events(buf)),
                         [(obs.FAN_OPEN, 7, 42), (obs.FAN_OPEN_EXEC | obs.FAN_OPEN, 8, 43)])

    def test_map_paths(self):
        text = ('7f00-7f01 r--p 00000000 00:2a 12 /usr/libexec/darling/usr/lib/dyld\n'
                '7f01-7f02 r-xp 00001000 00:2a 12 /usr/libexec/darling/usr/lib/dyld\n'
                '7f02-7f03 rw-p 00000000 00:00 0 \n'
                '7f03-7f04 r--p 00000000 00:2a 13 /tmp/x y (deleted)\n'
                '7f04-7f05 rw-p 00000000 00:00 0 [heap]\n')
        self.assertEqual(obs.map_paths(text), {'/usr/libexec/darling/usr/lib/dyld': True, '/tmp/x y': False})

    def test_classify(self):
        index = {'/usr/libexec/darling/usr/lib/a.dylib': ['darling-core'], '/usr/bin/darling': ['darling-core']}
        upper = {'/p/private/var/log/x'}
        lower = {'/usr/libexec/darling/usr/lib/new.dylib'}
        f = lambda p: obs.classify(p, '/p', index, upper_exists=lambda q: q in upper, lower_exists=lambda q: q in lower)
        self.assertEqual(f('/p/proc/1/mounts'), ('prefix-transient', '/usr/libexec/darling/proc/1/mounts'))
        self.assertEqual(f('/p/usr/lib/a.dylib'), ('darling', '/usr/libexec/darling/usr/lib/a.dylib'))
        self.assertEqual(f('/p/private/var/log/x'), ('prefix-upper', '/p/private/var/log/x'))
        self.assertEqual(f('/p/usr/lib/new.dylib'), ('darling-unpackaged', '/usr/libexec/darling/usr/lib/new.dylib'))
        self.assertEqual(f('/usr/bin/darling'), ('darling', '/usr/bin/darling'))
        self.assertEqual(f('/ios-mount-root/x'), ('other', '/ios-mount-root/x'))
        self.assertEqual(f(None), ('other', None))


class SamplerTests(unittest.TestCase):
    def test_sampler_sees_child_mapping_and_fd_and_exit(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'lib.dylib'
            target.write_bytes(b'\0' * 8192)
            ready = Path(d) / 'ready'
            code = ('import mmap,os,sys,time;f=open(sys.argv[1],"rb");m=mmap.mmap(f.fileno(),0,prot=mmap.PROT_READ);'
                    'open(sys.argv[2],"w").close();time.sleep(30)')
            child = subprocess.Popen([sys.executable, '-c', code, str(target), str(ready)])
            try:
                while not ready.exists():
                    time.sleep(0.01)
                c = Collect()
                s = obs.ProcSampler(c)
                s.scan()
                mine = [r for r in c.rows if r.get('pid') == child.pid]
                kinds = {(r['ev'], r.get('path')) for r in mine}
                self.assertIn(('map', str(target)), kinds)
                self.assertIn(('fd', str(target)), kinds)
                self.assertTrue(any(r['ev'] == 'start' for r in mine))
                n = len(c.rows)
                s.scan()
                self.assertFalse([r for r in c.rows[n:] if r.get('pid') == child.pid])
            finally:
                child.kill()
                child.wait()
            s.scan()
            self.assertTrue(any(r['ev'] == 'exit' and r['pid'] == child.pid for r in c.rows))


class AnalyzeTests(unittest.TestCase):
    def test_analyze_packages_stage_and_ours(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            root = d / 'root'
            for rel, data in (('usr/libexec/darling/usr/lib/a.dylib', b'a'), ('usr/libexec/darling/usr/lib/b.dylib', b'b'),
                              ('usr/libexec/darling/usr/lib/mine.dylib', b'm'), ('usr/libexec/darling/usr/lib/c.dylib', b'C')):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(data)
            (root / 'q/private').mkdir(parents=True)
            (root / 'q/private/log').write_text('x')
            stock = d / 'stock'
            for pkg, rel, data in (('darling-core', 'usr/libexec/darling/usr/lib/a.dylib', b'a'),
                                   ('darling-system', 'usr/libexec/darling/usr/lib/b.dylib', b'b'),
                                   ('darling-system', 'usr/libexec/darling/usr/lib/c.dylib', b'c'),
                                   ('darling-system', 'usr/libexec/darling/usr/lib/unused', b'u')):
                (stock / pkg / rel).parent.mkdir(parents=True, exist_ok=True)
                (stock / pkg / rel).write_bytes(data)
            os.symlink('a.dylib', stock / 'darling-system/usr/libexec/darling/usr/lib/alias.dylib')
            stage = d / 'stage'
            (stage / 'usr/libexec/darling/usr/lib').mkdir(parents=True)
            (stage / 'usr/libexec/darling/usr/lib/a.dylib').write_bytes(b'a')
            prefix = '/q'
            events = [dict(src='proc', ev='start', pid=5, argv=['/bin/launchd']),
                      dict(src='proc', ev='mapx', pid=5, path=prefix + '/usr/lib/a.dylib'),
                      dict(src='fan', ev='open', pid=5, path=prefix + '/usr/lib/b.dylib'),
                      dict(src='fan', ev='open', pid=5, path=prefix + '/usr/lib/c.dylib'),
                      dict(src='fan', ev='open', pid=5, path=prefix + '/usr/lib/mine.dylib'),
                      dict(src='proc', ev='fd', pid=5, path=prefix + '/private/log'),
                      dict(src='fan', ev='open', pid=6, path='/ios-mount-root/x'),
                      dict(src='fan', ev='mount', mnt=99, info=dict(internal=True)),
                      dict(src='fan', ev='open', pid=5, path='/usr/lib/a.dylib', mnt=99, dev=7),
                      dict(src='fan', ev='open', pid=5, path='/private/log', mnt=99, dev=8),
                      dict(src='fan', ev='mount', mnt=50, info=dict(root='/', mount_point='/q', devno='0:9', fstype='overlay')),
                      dict(src='fan', ev='mount', mnt=51, info=dict(root='/', mount_point='/v', devno='0:9', fstype='overlay')),
                      dict(src='proc', ev='map', pid=5, path='/v/usr/lib/b.dylib')]
            res = obs.analyze(events, prefix, str(stock), str(stage), [], root=str(root), root_dev=7)
            self.assertEqual(res['internal_mount_events'], dict(lower=1, other=1))
            self.assertEqual(res['prefix_aliases'], ['/v'])
            self.assertIn('mapped', res['darling_files']['/usr/libexec/darling/usr/lib/b.dylib']['uses'])
            self.assertIn('opened', res['darling_files']['/usr/libexec/darling/usr/lib/a.dylib']['uses'])
            if True:
                self.assertEqual(sorted(res['darling_files']), ['/usr/libexec/darling/usr/lib/a.dylib', '/usr/libexec/darling/usr/lib/b.dylib'])
                self.assertEqual(res['not_in_darling_core'], ['/usr/libexec/darling/usr/lib/b.dylib'])
                self.assertEqual(res['not_in_core_stage'], ['/usr/libexec/darling/usr/lib/b.dylib'])
                self.assertEqual(sorted(res['ours']), ['/usr/libexec/darling/usr/lib/c.dylib', '/usr/libexec/darling/usr/lib/mine.dylib'])
                self.assertEqual(res['per_package']['darling-system'], dict(used=1, shipped=4))
                self.assertEqual(res['symlinks_to_used_files'], {'/usr/libexec/darling/usr/lib/alias.dylib': dict(
                    packages=['darling-system'], target='/usr/libexec/darling/usr/lib/a.dylib')})
                self.assertEqual(res['other_files'], 2)
                self.assertEqual(res['fan_only_pids'], [6])
            self.assertEqual(res['prefix_upper_files'], 1)


class InstallDiffTests(unittest.TestCase):
    def test_diff(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            stock, root = d / 'stock', d / 'root'
            for base in (stock / 'darling-core', root):
                (base / 'usr/libexec/darling/usr/lib').mkdir(parents=True)
                (base / 'usr/libexec/darling/usr/lib/same').write_text('s')
                os.symlink('same', base / 'usr/libexec/darling/usr/lib/link')
            (stock / 'darling-core/usr/libexec/darling/usr/lib/changed').write_text('a')
            (root / 'usr/libexec/darling/usr/lib/changed').write_text('b')
            (stock / 'darling-core/usr/libexec/darling/usr/lib/gone').write_text('g')
            (root / 'usr/libexec/darling/usr/lib/extra').write_text('e')
            r = obs.installation_diff(str(stock), root=str(root))
            self.assertEqual(sorted(r['differ']), ['/usr/libexec/darling/usr/lib/changed'])
            self.assertEqual([a['path'] for a in r['added']], ['/usr/libexec/darling/usr/lib/extra'])
            self.assertEqual(r['missing_count'], 1)
            self.assertEqual(r['shipped'], {'darling-core': 4})


@unittest.skipUnless(os.geteuid() == 0, 'fanotify open-event qualification requires CAP_SYS_ADMIN')
class FanotifyTests(unittest.TestCase):
    def test_open_is_reported(self):
        with tempfile.TemporaryDirectory(dir='/var/tmp') as d:
            target = Path(d) / 'f'
            target.write_text('x')
            fan = obs.Fanotify()
            fan.mark(d)
            c = Collect()
            reader = obs.FanotifyReader(fan, c, -1)
            import threading
            threading.Thread(target=reader.run, daemon=True).start()
            subprocess.run(['cat', str(target)], check=True, capture_output=True)
            deadline = time.time() + 5
            while time.time() < deadline and not any(r.get('path') == str(target) for r in c.rows):
                time.sleep(0.05)
            reader.stop = True
            self.assertTrue(any(r.get('path') == str(target) and r['ev'] == 'open' for r in c.rows))


if __name__ == '__main__':
    unittest.main()

class IdentityTests(unittest.TestCase):
    def test_opt_in_mapping_hash_uses_process_view(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'mapped';target.write_bytes(b'x'*4096)
            with target.open('rb') as stream, mmap.mmap(stream.fileno(),0,prot=mmap.PROT_READ) as mapped:
                c=Collect()
                with patch.dict(os.environ,XSIM_FILE_IDENTITIES='1'):
                    sampler=obs.ProcSampler(c,skip=[int(p.name) for p in Path('/proc').iterdir() if p.name.isdigit() and int(p.name)!=os.getpid()]);sampler.scan()
                rows=[r for r in c.rows if r.get('path')==str(target) and r.get('ev') in ('map','mapx') and r['pid']==os.getpid()]
                self.assertTrue(rows)
                self.assertEqual(rows[0]['sha256'],obs.sha256(target))
                self.assertEqual(rows[0]['mapped_inode'],target.stat().st_ino)
