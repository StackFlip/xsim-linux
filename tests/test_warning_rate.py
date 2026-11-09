from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
class WarningRateTests(unittest.TestCase):
    def test_concurrent_exact_counts_and_process_lifetimes(self):
        code=r'''
#include "warning-rate.hpp"
#include <cassert>
#include <thread>
#include <vector>
#include <atomic>
#include <sched.h>
int main(){
 cpu_set_t allowed, limited; sched_getaffinity(0,sizeof allowed,&allowed);CPU_ZERO(&limited);
 for(int i=0,n=0;i<CPU_SETSIZE&&n<2;i++)if(CPU_ISSET(i,&allowed)){CPU_SET(i,&limited);n++;}
 assert(sched_setaffinity(0,sizeof limited,&limited)==0);
 XsimWarningRate rate;auto a=std::make_shared<int>(1),b=std::make_shared<int>(2);
 std::atomic<int> lines{0}; std::vector<std::thread> threads;
 for(int i=0;i<12;i++)threads.emplace_back([&]{for(int n=0;n<10000;n++)if(rate.emit(rate.count(a,0)))lines++;});
 for(auto &t:threads)t.join();assert(lines==17);assert(rate.count(a,0)==120001);
 assert(rate.count(a,1)==1);assert(rate.count(b,0)==1);a.reset();
 assert(rate.count(std::make_shared<int>(3),0)==1);assert(rate.count({},0)==1);assert(rate.count({},0)==2);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'a.cpp').write_text(code)
            subprocess.run(['c++','-std=c++17','-pthread','-I',str(ROOT/'native/darlingserver'),str(p/'a.cpp'),'-o',str(p/'a')],check=True,capture_output=True)
            subprocess.run([str(p/'a')],check=True,timeout=20)
