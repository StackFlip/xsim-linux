"""Real POSIX storage tests; opaque XPC fixtures do not prove XPC transport."""
import ctypes as C
import errno
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TYPE = C.CFUNCTYPE(C.c_void_p, C.c_void_p)
CREATE = C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_void_p, C.c_size_t)
SET_UINT = C.CFUNCTYPE(None, C.c_void_p, C.c_char_p, C.c_uint64)
SET_STRING = C.CFUNCTYPE(None, C.c_void_p, C.c_char_p, C.c_char_p)
GET_UINT = C.CFUNCTYPE(C.c_uint64, C.c_void_p, C.c_char_p)
GET_OBJECT = C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_char_p)
MAP = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.POINTER(C.c_void_p))


class API(C.Structure):
    _fields_ = [("version", C.c_uint32), ("size", C.c_uint32),
                ("dictionary_type", C.c_void_p), ("uint64_type", C.c_void_p),
                ("string_type", C.c_void_p), ("shmem_type", C.c_void_p),
                ("get_type", TYPE), ("dictionary_create", CREATE),
                ("dictionary_set_uint64", SET_UINT), ("dictionary_set_string", SET_STRING),
                ("dictionary_get_uint64", GET_UINT), ("dictionary_get_string", GET_OBJECT),
                ("dictionary_get_value", GET_OBJECT), ("native_shmem_map", MAP)]


class XPCFixture:
    """A public-accessor fixture with deliberately opaque object identities."""
    def __init__(self):
        self.objects = {}
        self.native_calls = 0
        self.fail_creation = False
        self.callbacks = [TYPE(lambda obj: self.objects.get(obj, (0, None))[0]),
            CREATE(lambda *_: None if self.fail_creation else self.object(1, {})),
            SET_UINT(lambda obj, key, value: self.set(obj, key, 2, value)),
            SET_STRING(lambda obj, key, value: self.set(obj, key, 3, C.create_string_buffer(value))),
            GET_UINT(lambda obj, key: self.value(obj, key, 2) or 0),
            GET_OBJECT(lambda obj, key: self.string(obj, key)),
            GET_OBJECT(lambda obj, key: self.objects[obj][1].get(key)), MAP(self.native_map)]
        self.api = API(1, C.sizeof(API), 1, 2, 3, 4, *self.callbacks)

    def object(self, kind, value):
        key = 0x1000 + len(self.objects) * 16
        self.objects[key] = kind, value
        return key

    def set(self, obj, key, kind, value):
        self.objects[obj][1][key] = self.object(kind, value)

    def value(self, obj, key, kind):
        handle = self.objects[obj][1].get(key)
        if not handle or self.objects[handle][0] != kind:
            return None
        return self.objects[handle][1]

    def string(self, obj, key):
        value = self.value(obj, key, 3)
        return C.addressof(value) if value is not None else None

    def native_map(self, _obj, output):
        self.native_calls += 1
        output[0] = None
        return 0


class XPCSharedMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        path = Path(self.temp.name) / "shmem.so"
        subprocess.run(["clang-19", "-std=c11", "-D_GNU_SOURCE", "-fPIC", "-shared",
                        "-Wall", "-Wextra", "-Werror", str(ROOT / "native/xpc_shmem.c"),
                        "-o", str(path)], check=True)
        self.lib = C.CDLL(str(path), use_errno=True)
        self.lib.xsim_xpc_shmem_set_api.argtypes = [C.POINTER(API)]
        self.lib.xsim_xpc_shmem_allocate.argtypes = [C.c_size_t]
        self.lib.xsim_xpc_shmem_allocate.restype = C.c_void_p
        self.lib.xsim_xpc_shmem_region_address.argtypes = [C.c_void_p]
        self.lib.xsim_xpc_shmem_region_address.restype = C.c_void_p
        self.lib.xsim_xpc_shmem_region_name.argtypes = [C.c_void_p]
        self.lib.xsim_xpc_shmem_region_name.restype = C.c_char_p
        self.lib.xsim_xpc_shmem_region_release.argtypes = [C.c_void_p]
        self.lib.xsim_xpc_shmem_create_posix.argtypes = [C.c_char_p, C.c_size_t]
        self.lib.xsim_xpc_shmem_create_posix.restype = C.c_void_p
        self.lib.xsim_xpc_shmem_create_posix_slice.argtypes = [C.c_char_p, C.c_uint64, C.c_size_t]
        self.lib.xsim_xpc_shmem_create_posix_slice.restype = C.c_void_p
        self.lib.xsim_xpc_shmem_create.argtypes = [C.c_void_p, C.c_size_t]
        self.lib.xsim_xpc_shmem_create.restype = C.c_void_p
        self.lib.xsim_xpc_shmem_map.argtypes = [C.c_void_p, C.POINTER(C.c_void_p)]
        self.lib.xsim_xpc_shmem_map.restype = C.c_size_t
        self.lib.xsim_xpc_shmem_unmap.argtypes = [C.c_void_p, C.c_size_t]
        self.fixture = XPCFixture()
        self.assertEqual(self.lib.xsim_xpc_shmem_set_api(C.byref(self.fixture.api)), 0)

    def allocate(self, length=8192):
        owner = self.lib.xsim_xpc_shmem_allocate(length)
        self.assertTrue(owner)
        self.addCleanup(self.lib.xsim_xpc_shmem_region_release, owner)
        return owner, self.lib.xsim_xpc_shmem_region_address(owner), self.lib.xsim_xpc_shmem_region_name(owner)

    def map(self, obj):
        pointer = C.c_void_p(0xBAD)
        length = self.lib.xsim_xpc_shmem_map(obj, C.byref(pointer))
        if length:
            self.addCleanup(self.lib.xsim_xpc_shmem_unmap, pointer, length)
        return length, pointer.value

    def test_bidirectional_shared_writeback_and_mapping_outlives_owner(self):
        owner, original, name = self.allocate()
        C.c_uint32.from_address(original).value = 0x12345678
        obj = self.lib.xsim_xpc_shmem_create_posix(name, 8192)
        length, mapped = self.map(obj)
        self.assertEqual(length, 8192)
        self.assertNotEqual(mapped, original)
        self.assertEqual(C.c_uint32.from_address(mapped).value, 0x12345678)
        C.c_uint32.from_address(mapped).value = 0xABCDEF01
        self.assertEqual(C.c_uint32.from_address(original).value, 0xABCDEF01)
        self.assertEqual(self.lib.xsim_xpc_shmem_region_release(owner), 0)
        self.assertEqual(C.c_uint32.from_address(mapped).value, 0xABCDEF01)
        self.assertEqual(self.map(obj), (0, None))
        self.assertEqual(C.get_errno(), errno.ENOENT)

    def test_registered_create_shares_existing_page_slice_without_copy(self):
        _owner, original, _name = self.allocate()
        obj = self.lib.xsim_xpc_shmem_create(original + 4096, 4096)
        self.assertTrue(obj)
        length, mapped = self.map(obj)
        self.assertEqual(length, 4096)
        C.c_uint8.from_address(original + 4096).value = 77
        self.assertEqual(C.c_uint8.from_address(mapped).value, 77)
        C.c_uint8.from_address(mapped).value = 99
        self.assertEqual(C.c_uint8.from_address(original + 4096).value, 99)
        self.assertFalse(self.lib.xsim_xpc_shmem_create(original + 1, 64))
        self.assertEqual(C.get_errno(), errno.EINVAL)
        unrelated = C.create_string_buffer(64)
        self.assertFalse(self.lib.xsim_xpc_shmem_create(C.addressof(unrelated), 64))
        self.assertEqual(C.get_errno(), errno.ENOTSUP)

    def test_descriptor_claim_cannot_exceed_actual_backing_or_alignment(self):
        _owner, _original, name = self.allocate()
        for offset, length in [(0, 8193), (4096, 4097), (1, 4096), (2**64 - 4096, 4096)]:
            self.assertFalse(self.lib.xsim_xpc_shmem_create_posix_slice(name, offset, length))
            self.assertEqual(C.get_errno(), errno.EINVAL)
        obj = self.lib.xsim_xpc_shmem_create_posix(name, 8192)
        self.fixture.set(obj, b"Length", 2, 8193)
        self.assertEqual(self.map(obj), (0, None))
        self.assertEqual(C.get_errno(), errno.EINVAL)

    def test_wrong_types_tag_and_unsafe_names_fail_with_null_output(self):
        _owner, _original, name = self.allocate()
        self.assertEqual(self.map(self.fixture.object(2, 1)), (0, None))
        self.assertEqual(C.get_errno(), errno.EINVAL)
        for key, kind, value in [(b"XsimPOSIXSharedMemory", 2, 2),
                                 (b"Length", 3, C.create_string_buffer(b"8192")),
                                 (b"Offset", 3, C.create_string_buffer(b"0")),
                                 (b"Name", 3, C.create_string_buffer(b"/xsim-iosurface-../bad"))]:
            obj = self.lib.xsim_xpc_shmem_create_posix(name, 8192)
            self.fixture.set(obj, key, kind, value)
            self.assertEqual(self.map(obj), (0, None))
            self.assertEqual(C.get_errno(), errno.EINVAL)

    def test_native_shmem_fallback_is_provider_callback_only(self):
        obj = self.fixture.object(4, None)
        self.assertEqual(self.map(obj), (0, None))
        self.assertEqual(self.fixture.native_calls, 1)
        self.assertEqual(self.map(self.fixture.object(3, C.create_string_buffer(b"bad"))), (0, None))
        self.assertEqual(self.fixture.native_calls, 1)

    def test_provider_is_fixed_and_invalid_allocation_does_not_succeed(self):
        self.assertEqual(self.lib.xsim_xpc_shmem_set_api(C.byref(self.fixture.api)), -1)
        self.assertEqual(C.get_errno(), errno.EALREADY)
        for length in (0, 128 * 1024 * 1024 + 4097):
            self.assertFalse(self.lib.xsim_xpc_shmem_allocate(length))
            self.assertEqual(C.get_errno(), errno.EINVAL)
        self.fixture.fail_creation = True
        _owner, _original, name = self.allocate()
        self.assertFalse(self.lib.xsim_xpc_shmem_create_posix(name, 8192))
        self.assertEqual(C.get_errno(), errno.ENOMEM)


if __name__ == "__main__":
    unittest.main()
