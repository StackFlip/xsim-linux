"""The adapter forwards pointers unchanged and cannot supply status itself."""
import ctypes
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CsopsClientTests(unittest.TestCase):
    def test_forwarding_and_transport_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            stub = path / 'stub.c'
            stub.write_text('''#include <stdint.h>
#include <stdbool.h>
int answer; uint64_t observed[6];
int xsim_csops_status_rpc(int32_t p,uint32_t op,uint64_t out,uint64_t n,uint64_t a,bool with) {
 observed[0]=p;observed[1]=op;observed[2]=out;observed[3]=n;observed[4]=a;observed[5]=with;return answer;
}
''')
            libpath = path / 'client.so'
            subprocess.run(['cc', '-shared', '-fPIC', '-Wall', '-Wextra', '-Werror',
                            str(ROOT / 'native/csops_status.c'), str(stub), '-o', str(libpath)], check=True)
            lib = ctypes.CDLL(str(libpath))
            call = lib.xsim_sys_csops_audittoken
            call.argtypes = [ctypes.c_int32, ctypes.c_uint32, ctypes.c_void_p,
                             ctypes.c_size_t, ctypes.c_void_p]
            call.restype = ctypes.c_long
            answer = ctypes.c_int.in_dll(lib, 'answer')
            values = (ctypes.c_uint64 * 6).in_dll(lib, 'observed')
            for raw, expected in [(0, 0), (-14, -14), (-45, -45), (-3, -3),
                                  (-32, -5), (-70, -5), (-74, -5), (-4095, -5), (14, -5)]:
                answer.value = raw
                self.assertEqual(call(123, 17, 1, 0, 3), expected)
                self.assertEqual(list(values), [123, 17, 1, 0, 3, 1])
