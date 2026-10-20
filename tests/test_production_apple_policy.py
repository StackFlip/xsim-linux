"""The declared policy never promotes unproved/stale/signature-only inputs."""
import ctypes
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SOURCE=r'''
#include "production_apple_policy.hpp"
extern "C" int decide(unsigned missing, uint32_t *flags) {
    Xsim::ApplePlatformProof p{Xsim::AppleSignerClass::ProductionSoftwareSigning,
        "b0b1730ecbc7ff4505142c49f1295e6eda6bcaed7e2c68c5be91b5a11001f024",
        "71dbe4d4a1327749342c6d898c61b02e2c5419e0c6ff074d2dd8d16df4430f79",
        "75f2eb56f89cfce4291f8a2f035dd0d5b21e1e122d4444c998b59c32bbe2a2e9",true,true,true,true,true};
    if(missing==1)p.signer=Xsim::AppleSignerClass::Unknown;
    if(missing==2)p.productionMarker=false;
    if(missing==3)p.codeSigningEKU=false;
    if(missing==4)p.chainConstraints=false;
    if(missing==5)p.cmsAndAgility=false;
    if(missing==6)p.pageAndSpecialSlots=false;
    if(missing==7)p.rootHash="unknown";
    if(missing==8)p.cryptoPolicyHash="unknown";
    if(missing==9)p.validatorHash="unknown";
    return Xsim::productionApplePlatformStatus(p,missing!=10,*flags);
}
'''

class ProductionApplePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('c++'):raise unittest.SkipTest('C++ required')
        cls.temp=tempfile.TemporaryDirectory();path=Path(cls.temp.name)/'policy.cpp';path.write_text(SOURCE)
        target=path.with_suffix('.so')
        subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-shared','-fPIC','-I',str(ROOT/'native'),str(path),'-o',str(target)],check=True)
        cls.lib=ctypes.CDLL(str(target));cls.lib.decide.argtypes=[ctypes.c_uint,ctypes.POINTER(ctypes.c_uint32)]
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_only_current_complete_production_proof_yields_exact_flags(self):
        flags=ctypes.c_uint32(0xa5a5a5a5)
        self.assertEqual(self.lib.decide(0,ctypes.byref(flags)),1)
        self.assertEqual(flags.value,0x24000000)
    def test_each_missing_predicate_preserves_sentinel(self):
        for missing in range(1,11):
            with self.subTest(missing=missing):
                flags=ctypes.c_uint32(0xa5a5a5a5)
                self.assertEqual(self.lib.decide(missing,ctypes.byref(flags)),0)
                self.assertEqual(flags.value,0xa5a5a5a5)
