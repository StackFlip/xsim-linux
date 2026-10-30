"""Opt-in real FUSE controls, solely in xsim-native's private namespace."""
import concurrent.futures
import hashlib
import errno
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import unittest
from tests.test_filesystem_identity import RegistryTests, ROOT
DATA=Path('/mnt/DATA/xsim-linux-cache/native-filesystem-identity-20261029-r1')

@unittest.skipUnless(os.environ.get('XSIM_FILESYSTEM_LIFECYCLE')=='1','requires owned disposable FUSE connections')
class FuseLifecycleTests(RegistryTests):
    @classmethod
    def setUpClass(cls):
        if not Path('/.dockerenv').exists():raise RuntimeError('owner container required')
        super().setUpClass()
        cls.baseline=Path('/proc/self/mountinfo').read_text()
        cls.mounts=[];cls.daemons=[]
        print(json.dumps(dict(kernel=list(os.uname()),version=Path('/proc/version').read_text(),boot_id=Path('/proc/sys/kernel/random/boot_id').read_text(),namespace=os.readlink('/proc/self/ns/mnt'))))
        cls.stage=Path(cls.work.name)
        try:
            for index in range(2):cls.attach(str(index))
        except BaseException:
            cls.tearDownClass();raise
    @classmethod
    def attach(cls,name):
        path=cls.stage/name;path.mkdir()
        subprocess.run([str(DATA.parent/'apfs-fuse/build/apfs-fuse'),'-o','ro','/runtime-image.dmg',str(path)],check=True,capture_output=True,timeout=60)
        cls.mounts.append(path)
        matches=[]
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():continue
            try:
                args=(p/'cmdline').read_bytes().split(b'\0')
                if os.fsencode(path) in args and args[0].endswith(b'/apfs-fuse'):matches.append(int(p.name))
            except (FileNotFoundError,PermissionError,ProcessLookupError):pass
        if len(matches)!=1:raise RuntimeError('ambiguous owned daemon')
        cls.daemons.append(matches[0])
        proc=Path('/proc')/str(matches[0])
        with (proc/'exe').open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        print(json.dumps(dict(attachment=str(path),device=os.stat(path).st_dev,daemon_pid=matches[0],daemon_stat=(proc/'stat').read_text(),daemon_sha256=digest)))
        return path
    @classmethod
    def tearDownClass(cls):
        for path in reversed(cls.mounts):subprocess.run(['umount','-l',str(path)],check=True,capture_output=True)
        for pid in cls.daemons:
            try:os.kill(pid,signal.SIGTERM)
            except ProcessLookupError:pass
        super().tearDownClass()
    def fd(self,index=0):return os.open(self.mounts[index],os.O_PATH|os.O_CLOEXEC)
    def test_alias_and_concurrent_first_insertion(self):
        path=self.mounts[0]; alias=self.stage/'alias';alias.mkdir(exist_ok=True)
        subprocess.run(['mount','--bind',str(path),str(alias)],check=True,capture_output=True)
        try:
            candidates=[path,alias,path/'root']*24
            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                values=list(pool.map(lambda p:self.lookup(os.open(p,os.O_PATH)),candidates))
            self.assertTrue(all(v==values[0] for v in values))
            self.assertEqual(values[0][0],0);self.assertNotEqual(values[0][2],0)
            self.assertEqual(self.lib.registry_size(self.registry),1)
        finally:subprocess.run(['umount','-l',str(alias)],check=True,capture_output=True)
    def test_distinct_connections_and_fd_closure(self):
        before=len(os.listdir('/proc/self/fd'))
        first=self.lookup(self.fd(0));second=self.lookup(self.fd(1))
        self.assertEqual(first[0],0);self.assertEqual(second[0],0)
        self.assertNotEqual(first[2],second[2])
        print(json.dumps(dict(first_device=os.stat(self.mounts[0]).st_dev,first=first,second_device=os.stat(self.mounts[1]).st_dev,second=second)))
        for _ in range(100):self.assertEqual(self.lookup(self.fd(0)),first)
        self.assertEqual(len(os.listdir('/proc/self/fd')),before+2)
        self.lib.registry_close(self.registry)
        self.assertEqual(len(os.listdir('/proc/self/fd')),before)
    def test_low_word_exhaustion_and_entry_ceiling(self):
        self.lib.registry_delete(self.registry);self.registry=self.lib.registry_new(4,1)
        self.assertEqual(self.lookup(self.fd(0))[0],0)
        self.assertEqual(self.lookup(self.fd(1)),(errno.EOVERFLOW,0,0,0))
        self.assertEqual(self.lib.registry_size(self.registry),1)
        self.lib.registry_delete(self.registry);self.registry=self.lib.registry_new(1,4)
        self.assertEqual(self.lookup(self.fd(0))[0],0)
        self.assertEqual(self.lookup(self.fd(1)),(errno.ENFILE,0,0,0))
    def test_lazy_detach_dead_daemon_keeps_anchor(self):
        path=self.attach('death')
        fd=os.open(path,os.O_PATH)
        first=self.lookup(os.dup(fd));self.assertEqual(first[0],0)
        subprocess.run(['umount','-l',str(path)],check=True,capture_output=True);self.mounts.remove(path)
        os.kill(self.daemons[-1],signal.SIGTERM)
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            result=self.lookup(os.dup(fd))
            if result[0]!=0:break
            time.sleep(.05)
        try:
            self.assertIn(result,[(errno.ENOTCONN,0,0,0),(errno.ECONNABORTED,0,0,0)])
            print("daemon_exit_lower_errno="+str(result[0]))
            self.assertEqual(self.lib.registry_size(self.registry),1)
            self.assertNotEqual(self.lookup(self.fd(0))[2],first[2])
        finally:os.close(fd)
    def test_abrupt_daemon_exit_does_not_publish_an_identity(self):
        path=self.attach('abort')
        fd=os.open(path,os.O_PATH)
        try:
            self.assertEqual(self.lookup(os.dup(fd))[0],0)
            os.kill(self.daemons[-1],signal.SIGKILL)
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                result=self.lookup(os.dup(fd))
                if result[0]:break
                time.sleep(.05)
            self.assertIn(result,[(errno.EIO,0,0,0),(errno.ECONNABORTED,0,0,0),(errno.ENOTCONN,0,0,0)])
            self.assertEqual(self.lib.registry_size(self.registry),1)
            print('daemon_abort_lower_errno='+str(result[0]))
        finally:os.close(fd)

    def test_visible_domain_retains_direct_covered_attachment_guard(self):
        import ctypes as C
        binary=Path(self.work.name)/'producers.so'
        subprocess.run(['cc','-std=c11','-shared','-fPIC','-O2','-Wall','-Wextra','-Werror','-DXSIM_TEST_IDENTITY',str(ROOT/'tests/getattrlist_common_fixture.c'),'-o',str(binary)],check=True,capture_output=True)
        lib=C.CDLL(str(binary));lib.xsim_identity_getfsstat.argtypes=[C.c_void_p,C.c_size_t,C.c_int,C.c_int];lib.xsim_identity_getfsstat.restype=C.c_long
        target=self.stage/'covered';target.mkdir()
        subprocess.run(['mount','--bind',str(self.mounts[0]),str(target)],check=True,capture_output=True)
        underlying=os.open(target,os.O_PATH)
        import re
        attachment=int(re.search(r'mnt_id:\s*(\d+)',Path('/proc/self/fdinfo/'+str(underlying)).read_text())[1])
        os.close(underlying)
        try:
            subprocess.run(['mount','--bind',str(self.mounts[1]),str(target)],check=True,capture_output=True)
            try:
                result=lib.xsim_identity_getfsstat(None,0,2,1)
                lib.fixture_visible.argtypes=[C.c_char_p,C.c_char_p,C.c_ulonglong,C.c_ulonglong]
                table=Path('/proc/self/mountinfo').read_text().encode()
                lib.fixture_attachment.argtypes=[C.c_int,C.c_ulonglong];lib.fixture_attachment.restype=C.c_long
                fd=os.open(target,os.O_PATH)
                try:
                    actual=int(re.search(r'mnt_id:\s*(\d+)',Path('/proc/self/fdinfo/'+str(fd)).read_text())[1])
                    self.assertNotEqual(actual,attachment)
                    self.assertEqual(lib.fixture_visible(table,os.fsencode(target.resolve()),attachment,actual),0)
                    self.assertEqual(lib.fixture_visible(table,os.fsencode(target.resolve()),actual,actual),1)
                    self.assertEqual(lib.fixture_attachment(fd,attachment),-70)
                finally:os.close(fd)
                print('visible_domain_covered_proof=0; actual_visible=1; table_result='+str(result)+'; direct_attachment_guard=-70')
            finally:subprocess.run(['umount',str(target)],check=True,capture_output=True)
        finally:subprocess.run(['umount',str(target)],check=True,capture_output=True)

    def test_00_actual_represented_mount_keys(self):
        import re
        table=Path('/proc/self/mountinfo').read_text();records=[]
        # The component fixture's default ceiling is deliberately tiny. This
        # measured table needs its production bound while preserving all rows.
        self.lib.registry_delete(self.registry);self.registry=self.lib.registry_new(4096,0xffffffff)
        for line in table.splitlines():
            fields=line.split();dash=fields.index('-')
            path=re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),fields[4])
            fd=os.open(path,os.O_PATH)
            actual=int(re.search(r'mnt_id:\s*(\d+)',Path('/proc/self/fdinfo/'+str(fd)).read_text())[1])
            value=self.lookup(fd)
            records.append(dict(attachment=int(fields[0]),actual=actual,path=path,type=fields[dash+1],result=value))
        print(json.dumps(dict(represented_mount_registry=records)))
        self.assertEqual(Path('/proc/self/mountinfo').read_text(),table)
        self.assertTrue(all(r['attachment']==r['actual'] for r in records))
        # Lower failures are mandatory whole-table refusal, never identities.
        # This root fixture may meet a FUSE connection owned by another UID.
        for record in records:
            if record['result'][0]:self.assertEqual(record['result'][1:],(0,0,0))
            else:self.assertNotEqual(record['result'][2],0)
        print(json.dumps(dict(complete_registry_table=all(r['result'][0]==0 for r in records),lower_failures=[r for r in records if r['result'][0]])))
