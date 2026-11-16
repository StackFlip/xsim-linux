"""Run the production bounded Mach-O platform parser on synthetic images."""
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class PlatformTests(unittest.TestCase):
    def test_parser(self):
        source=r'''
#include "proc_platform.hpp"
#include <cassert>
int main() {
 std::vector<unsigned char> b(56); auto put=[&](int at,uint32_t v){std::memcpy(b.data()+at,&v,4);};
 put(0,0xfeedfacf);put(4,0x01000007);put(12,2);put(16,1);put(20,24);put(32,0x32);put(36,24);
 uint32_t p=99;
 for(uint32_t v: {1,7,42}) {put(40,v);assert(Xsim::mainPlatform(b,p)&&p==v);}
 put(52,1);assert(!Xsim::mainPlatform(b,p));put(52,0);
 put(36,25);assert(!Xsim::mainPlatform(b,p));put(36,24);
 put(40,0);assert(!Xsim::mainPlatform(b,p));
 put(32,0x24);put(36,16);put(20,16);b.resize(48);assert(Xsim::mainPlatform(b,p)&&p==1);
 put(32,0x25);assert(Xsim::mainPlatform(b,p)&&p==7);
 b.resize(31);assert(!Xsim::mainPlatform(b,p));
}
'''
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'test.cpp').write_text(source)
            subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-I',str(ROOT/'native'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)
