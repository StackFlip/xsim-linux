import struct
import tempfile
from pathlib import Path
import subprocess
import unittest
from tools import measure_bootstrap_filetype as probe

class FiletypeTests(unittest.TestCase):
    def test_type_offset_and_rejection(self):
        for common,extra in [(0x80000008,b''),(0x8000000d,b'\0'*16)]:
            data=struct.pack('<6I',28+len(extra),common,0,0,0,0)+extra+struct.pack('<I',1)
            self.assertEqual(probe.decode_type(data.hex()),1)
        with self.assertRaises(ValueError):probe.decode_type('00')
        with self.assertRaises(ValueError):probe.decode_type(struct.pack('<7I',28,0x80000000,0,0,0,0,1).hex())
    def test_synthetic_command_scoped_to_owner(self):
        cmd=probe.command(probe.WORK/'build/probe')
        self.assertEqual(cmd[cmd.index('--user')+1],'root')
        source=(probe.ROOT/'tools/bootstrap_filetype_probe.c').read_text()
        self.assertIn('setgroups(1,groups)||setgid(1000)||setuid(1000)',source)
        self.assertIn('DPREFIX=/mnt/DATA/xsim-linux-cache/bgs5p',cmd)
        self.assertIn('xsim-bootstrap',cmd)
        self.assertNotIn('launchctl',str(cmd));self.assertNotIn('prepared/device',str(cmd))
        self.assertTrue(cmd[-2].endswith('/(12345678~).csstore'))
    def test_darwin_compilation(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(probe.ROOT/'tools/bootstrap_filetype_probe.c'),'-o',str(Path(d)/'probe.o')],check=True,capture_output=True)

    def test_server_lifetime_validation_rejects_wrong_owner_and_reuse(self):
        saved=dict(argv=['darlingserver',str(probe.CACHE/'bgs5p'),'0','0','4','0'],start='99')
        raw='1 (darlingserver) '+ ' '.join(['S']+['0']*18+['99'])
        probe.validate_server(saved,raw,saved['argv'])
        with self.assertRaises(ValueError):probe.validate_server(saved,raw.replace('99','98'),saved['argv'])
        with self.assertRaises(ValueError):probe.validate_server(saved,raw,['other'])

    def test_round_cannot_overwrite_three_retained_attempts(self):
        with tempfile.TemporaryDirectory() as d:
            evidence=Path(d)
            probe.require_unused_attempts(evidence)
            (evidence/'live3.json').write_text('{}')
            with self.assertRaises(RuntimeError):probe.require_unused_attempts(evidence)

    def test_system_results_survive_corefoundation_load_failure(self):
        mock = r'''#include <stdint.h>
#include <stddef.h>
#include <string.h>
long listxattr(const char *p,char *b,size_t n,int o){(void)p;(void)b;(void)n;(void)o;return 0;}
long flistxattr(int f,char *b,size_t n,int o){(void)f;(void)b;(void)n;(void)o;return 0;}
long getxattr(const char *p,const char *k,void *b,size_t n,unsigned pos,int o){(void)p;(void)k;(void)b;(void)n;(void)pos;(void)o;return -1;}
int setxattr(const char *p,const char *k,const void *b,size_t n,unsigned pos,int o){(void)p;(void)k;(void)b;(void)n;(void)pos;(void)o;return -1;}
static int error;
int *__error(void){return &error;}
int setgroups(int n,const unsigned *g){(void)n;(void)g;return 0;}
int setgid(unsigned n){(void)n;return 0;}
int setuid(unsigned n){(void)n;return 0;}
int getuid(void){return 1000;}
int stat(const char *p,void *b){uint16_t m=p[0]=='d'?0040755:0100660;memcpy((char *)b+4,&m,2);return 0;}
int lstat(const char *p,void *b){return stat(p,b);}
int getattrlist(const char *p,void *a,void *b,size_t n,unsigned long o){(void)a;(void)n;(void)o;uint32_t r[]={28,0x80000008,0,0,0,0,p[0]=='d'?2:1};memcpy(b,r,sizeof(r));return 0;}
int getattrlistbulk(int fd,void *a,void *b,size_t n,uint64_t o){(void)fd;getattrlist("file",a,b,n,o);return 1;}
int open(const char *p,int f,...){(void)p;(void)f;return 99;}
int close(int fd){(void)fd;return 0;}
void *dlopen(const char *p,int f){(void)p;(void)f;return NULL;}
char *dlerror(void){return "synthetic missing dependency";}
void *dlsym(void *h,const char *s){(void)h;(void)s;return NULL;}
'''
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'mock.c').write_text(mock)
            subprocess.run(['cc','-std=c11',str(probe.ROOT/'tools/bootstrap_filetype_probe.c'),str(root/'mock.c'),'-o',str(root/'probe')],check=True,capture_output=True)
            r=subprocess.run([str(root/'probe'),'file','temporary','directory'],capture_output=True,text=True)
            self.assertEqual(r.returncode,3)
            self.assertEqual(r.stdout.count('STAT path='),6)
            self.assertEqual(r.stdout.count('ATTR tag='),6)
            self.assertIn('mode=100660',r.stdout)
            self.assertIn('mode=40755',r.stdout)
            self.assertLess(r.stdout.index('BULK tuple=0 rc=1'),r.stdout.index('CF load failed: synthetic missing dependency'))
            r=subprocess.run([str(root/'probe'),'file','temporary','directory','--xattr'],capture_output=True,text=True)
            self.assertEqual(r.returncode,0)
            self.assertIn('XATTR list path=file size=512 options=1 rc=0 errno=2',r.stdout)
            self.assertIn('XATTR flist fd=99 rc=0 errno=2',r.stdout)
            self.assertNotIn('CF_LOAD',r.stderr)
