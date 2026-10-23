"""Exercise real exporter code with synthetic surface storage and socket writes."""
import ctypes as C
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
U32 = C.c_uint32
class Surface(C.Structure):
    _fields_ = [('width', C.c_ulong), ('height', C.c_ulong), ('stride', C.c_ulong),
                ('format', U32), ('pixels', C.c_void_p)]
class Canvas(C.Structure):
    _fields_ = [('pixels', C.c_void_p), ('width', C.c_ulong), ('height', C.c_ulong),
                ('stride', C.c_ulong), ('format', U32)]
class Trace(C.Structure):
    _fields_ = [('sequence', C.c_uint64), ('payload_bytes', C.c_uint64),
                ('width', C.c_ulong), ('height', C.c_ulong), ('stride', C.c_ulong),
                ('format', U32), ('flags', U32), ('seed', U32),
                ('payload_sha256', C.c_ubyte * 32), ('transfer_result', C.c_int),
                ('identity_canvas', C.c_int)]
CALLBACK = C.CFUNCTYPE(None, C.POINTER(Trace), C.c_void_p)

class IdentitySurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='identity-test-')
        output = Path(cls.tmp.name) / 'export.so'
        result = subprocess.run(['cc', '-shared', '-fPIC', '-Wall', '-Wextra', '-Werror',
            '-Wl,-Bsymbolic', '-I', str(ROOT / 'native/display'),
            str(ROOT / 'native/display/iosurface_export.c'),
            str(ROOT / 'tests/identity_surface_fixture.c'), '-o', str(output)],
            capture_output=True, text=True)
        if result.returncode: raise RuntimeError(result.stderr)
        cls.lib = C.CDLL(str(output))
        cls.lib.xsim_display_send_surface_identity_observed.argtypes = [C.c_int,
            C.POINTER(Surface), C.c_uint64, U32, C.POINTER(Canvas),
            C.POINTER(U32), C.POINTER(U32), C.c_uint64, CALLBACK, C.c_void_p]
        cls.lib.xsim_display_clear_canvas.argtypes = [C.POINTER(Canvas)]
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def setUp(self):
        for name in ('lock_result', 'unlock_result', 'lock_count', 'unlock_count',
                     'write_failure', 'write_count', 'write_failure_after'):
            C.c_int.in_dll(self.lib, name).value = 0
        self.storage = (C.c_ubyte * 80)(*range(80))
        self.surface = Surface(4, 4, 20, 0x42475241, C.addressof(self.storage))
        self.canvas = Canvas()
        self.observations = []
        def observed(ptr, _):
            t = ptr.contents
            self.observations.append((bytes(t.payload_sha256), t.transfer_result, t.identity_canvas))
        self.observer = CALLBACK(observed)
    def tearDown(self): self.lib.xsim_display_clear_canvas(C.byref(self.canvas))
    def send(self, a=(0,0,4,4), b=None, flags=24):
        return self.lib.xsim_display_send_surface_identity_observed(-1, C.byref(self.surface),
            1, 0, C.byref(self.canvas), (U32 * 4)(*a), (U32 * 4)(*(b or a)),
            flags, self.observer, None)
    def pixels(self): return C.string_at(self.canvas.pixels, 80)
    def test_successive_patches_preserve_outside_pixels_and_padding(self):
        self.assertEqual(self.send(), 0)
        expected = bytearray(range(80))
        self.assertEqual(self.pixels(), expected)
        for size, value in [((2,3), 192), ((3,1), 85)]:
            self.storage[:] = bytes([value]) * 80
            self.assertEqual(self.send((0,0,*size)), 0)
            for row in range(size[1]): expected[row*20:row*20+size[0]*4] = bytes([value])*size[0]*4
            self.assertEqual(self.pixels(), expected)
            self.assertEqual(self.observations[-1], (hashlib.sha256(expected).digest(), 0, 1))
        self.assertEqual(C.c_int.in_dll(self.lib, 'lock_count').value, 3)
        self.assertEqual(C.c_int.in_dll(self.lib, 'unlock_count').value, 3)
    def test_nonzero_patches_copy_the_same_source_position(self):
        self.assertEqual(self.send(), 0)
        expected = bytearray(range(80))
        for rect, value in [((1,1,2,2),192), ((3,3,1,1),85),
                            ((1,0,3,1),63), ((0,1,1,3),17)]:
            self.storage[:] = bytes([value]) * 80
            self.assertEqual(self.send(rect), 0)
            x,y,width,height = rect
            for row in range(y,y+height):
                start = row*20+x*4
                expected[start:start+width*4] = bytes([value])*width*4
            self.assertEqual(self.pixels(), expected)
            self.assertEqual(self.observations[-1], (hashlib.sha256(expected).digest(),0,1))
    def test_captured_progress_rectangle_on_a_full_surface(self):
        size = 4864*2532
        self.storage = (C.c_ubyte * size).from_buffer_copy(bytes([37])*size)
        self.surface = Surface(1170,2532,4864,0x42475241,C.addressof(self.storage))
        full,rect = (0,0,1170,2532),(226,1230,718,12)
        self.assertEqual(self.send(rect), -1)
        self.assertFalse(self.canvas.pixels)
        self.assertEqual(self.send(full), 0)
        self.storage[:] = bytes([211])*size
        self.assertEqual(self.send(rect), 0)
        actual = C.string_at(self.canvas.pixels,size)
        expected = bytearray(bytes([37])*size)
        for row in range(1230,1242):
            start = row*4864+226*4
            expected[start:start+718*4] = bytes([211])*(718*4)
        self.assertEqual(actual,expected)
        self.assertEqual(actual.count(211),718*12*4)
        self.assertEqual(self.observations[-1],(hashlib.sha256(expected).digest(),0,1))
    def test_invalid_rectangles_and_unknown_flags_never_mutate_seed(self):
        self.assertEqual(self.send(), 0)
        before = self.pixels()
        self.storage[:] = bytes([222]) * 80
        for a,b,f in [((3,0,2,2),None,24), ((0,3,2,2),None,24),
            ((4,0,1,1),None,24), ((0,4,1,1),None,24),
            ((0xffffffff,0,2,2),None,24), ((0,0xffffffff,2,2),None,24),
            ((1,1,2,2),(0,1,2,2),24), ((1,1,2,2),(1,0,2,2),24),
            ((0,0,0,2),None,24), ((0,0,2,0),None,24), ((0,0,5,2),None,24),
            ((0,0,2,5),None,24), ((0,0,0xffffffff,2),None,24),
            ((0,0,2,2),(0,0,3,2),24), ((0,0,2,2),None,8)]:
            with self.subTest(a=a,b=b,flags=f):
                self.assertEqual(self.send(a,b,f), -1)
                self.assertEqual(self.pixels(), before)
        self.assertEqual(len(self.observations), 1)
        self.assertEqual(C.c_int.in_dll(self.lib, 'write_count').value, 2)
    def test_partial_first_rejected_and_new_swapchain_must_seed(self):
        self.assertEqual(self.send((0,0,2,2)), -1)
        self.assertFalse(self.canvas.pixels)
        self.assertEqual(self.send(), 0)
        self.lib.xsim_display_clear_canvas(C.byref(self.canvas))
        self.assertEqual(self.send((0,0,2,2)), -1)
        self.assertFalse(self.canvas.pixels)
    def test_changed_or_overflowing_layout_rejected_without_canvas_write(self):
        self.assertEqual(self.send(), 0)
        before = self.pixels()
        for key,value in [('width',5), ('height',5), ('stride',24), ('stride',1),
                          ('stride',0xffffffff), ('height',0xffffffff), ('format',0x52474241)]:
            old = getattr(self.surface,key)
            setattr(self.surface,key,value)
            self.assertEqual(self.send(), -1)
            self.assertEqual(self.pixels(), before)
            setattr(self.surface,key,old)
    def test_lock_and_transport_failures_do_not_report_success(self):
        C.c_int.in_dll(self.lib, 'lock_result').value = 1
        self.assertEqual(self.send(), -2)
        self.assertFalse(self.canvas.pixels)
        self.assertEqual(C.c_int.in_dll(self.lib, 'unlock_count').value, 0)
        C.c_int.in_dll(self.lib, 'lock_result').value = 0
        C.c_int.in_dll(self.lib, 'write_failure').value = 1
        self.assertEqual(self.send(), -2)
        self.assertEqual(self.observations[-1][1], -2)
        self.assertEqual(C.c_int.in_dll(self.lib, 'unlock_count').value, 1)
    def test_incomplete_transport_is_terminal(self):
        # The header reaches the receiver, then the payload write fails.
        C.c_int.in_dll(self.lib, 'write_failure_after').value = 1
        self.assertEqual(self.send(), -2)
        self.assertEqual(C.c_int.in_dll(self.lib, 'write_count').value, 2)
        self.assertEqual(self.observations[-1][1], -2)
        self.assertEqual(C.c_int.in_dll(self.lib, 'unlock_count').value, 1)
    def test_unlock_failure_is_terminal(self):
        C.c_int.in_dll(self.lib, 'unlock_result').value = 1
        self.assertEqual(self.send(), -2)
        self.assertEqual(C.c_int.in_dll(self.lib, 'write_count').value, 2)
        self.assertEqual(C.c_int.in_dll(self.lib, 'unlock_count').value, 1)

if __name__ == '__main__': unittest.main()
