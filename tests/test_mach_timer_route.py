"""Execute only our provider's missing-trap route in a synthetic Linux host."""
import json
import platform
from pathlib import Path
import subprocess
import sys
import unittest

from tools.inspect_mach_timer_route import inspect, PARENT

ROOT = Path(__file__).resolve().parents[1]


class MachTimerRouteTests(unittest.TestCase):
    def test_frozen_client_has_no_leeway_transport(self):
        route = inspect()
        self.assertEqual(route['trap'], -95)
        self.assertEqual(route['slots']['95'], 0)
        self.assertTrue(all(route['slots'][str(n)] for n in range(91, 95)))
        self.assertFalse(route['leeway_reaches_server'])

    @unittest.skipUnless(platform.machine() == 'x86_64', 'x86_64 provider instructions')
    def test_actual_provider_dispatch_returns_five_without_rpc(self):
        # Copy the relevant unmodified provider machine instructions into a
        # synthetic host address space, keeping their relative addresses. Only
        # printf is replaced by RET. No Apple file, RPC, prefix or server runs.
        program = r'''
import ctypes, json, mmap
from xsim.macho import MachO
from tools.inspect_mach_timer_route import inspect, PARENT
route = inspect()
image = MachO.open(PARENT / 'libsystem_kernel.dylib')
buf = mmap.mmap(-1, 0xb0000, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)
for start, size in ((route['entry'], 11), (route['failure_function'], 0x80)):
    offset = image.file_offset(start)
    buf[start:start+size] = image.data[offset:offset+size]
# printf is the only external call on the missing-trap branch; no transport
# instructions are mapped. The zero-filled table supplies the authenticated
# value of slot 95. Any unexpected external execution faults this child.
printf = image.symbols['___simple_printf']
buf[printf:printf+1] = b'\xc3'
base = ctypes.addressof(ctypes.c_char.from_buffer(buf))
fn = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32, ctypes.c_uint64,
                      ctypes.c_uint64, ctypes.c_uint64)(base + route['entry'])
results = [fn(280347, flags, 189095361578095, 0) for flags in (0, 1, 3)]
print(json.dumps(results))
'''
        result = subprocess.run([sys.executable, '-c', program], cwd=ROOT,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [5, 5, 5])


if __name__ == '__main__':
    unittest.main()
