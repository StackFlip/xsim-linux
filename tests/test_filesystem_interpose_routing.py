"""Real native forwarding/error controls, plus exact Darwin import inventory."""
import re,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Forwarding(unittest.TestCase):
    def test_real_forwarding_preserves_records_errno_and_return(self):
        source=(ROOT/'tools/filesystem_interpose_counter.c').read_text()
        rows=re.findall(r'WRAP\((\d+),(\w+),(\([^\n]+?\)),(\([^\n]+?\))\)',source)
        self.assertEqual(len(rows),14)
        code='#include <errno.h>\n#include <string.h>\n#define __attribute__(x)\n'+source+'\n'
        calls=[]
        for ident,name,decl,args in rows:
            buf='b';out='memset(b,0x5a,96);errno=23;return -7;'
            unused=''.join('(void)'+v+';' for v in re.findall(r'\b([pnf]|flags)\b',decl))
            code+=f'int lower_{ident} {decl}{{{unused}{out}}}\n'
            actual='(b,64,2)' if name.startswith('getfsstat') else '(1,"/",b,0)' if name.startswith('fstatat') else '(1,b)' if name.startswith('f') else '("/",b)'
            calls.append(f'memset(b,0,96);errno=77;if(xsim_fs_{name}{actual}!=-7||errno!=23||b[0]!=0x5a||b[95]!=0x5a||xsim_fs_count({ident})!=1)return {int(ident)+1};')
        code+='int main(void){unsigned char b[96];'+''.join(calls)+'return 0;}\n'
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
            p=Path(directory);(p/'fixture.c').write_text(code)
            subprocess.run(['cc','-O2',str(p/'fixture.c'),'-o',str(p/'fixture')],check=True,capture_output=True)
            subprocess.run([str(p/'fixture')],check=True,capture_output=True)
    def test_all_twenty_one_explicit_imports(self):
        source=(ROOT/'tools/filesystem_interpose_fixture.c').read_text()
        names=re.findall(r' RUN\(\d+,"([^"]+)"',source)
        expected={api+suffix for api in ('getfsstat','statfs','fstatfs','stat','fstat','lstat','fstatat') for suffix in ('','64','$INODE64')}
        self.assertEqual(set(names),expected);self.assertEqual(len(names),21)
        self.assertIn('original()-0x42ebc+0x620a0',source)
