"""Real POSIX storage tests; opaque XPC fixtures do not prove XPC transport."""
import ctypes as C
import errno
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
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


class XPCSharedMemoryPreInitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def _load_shmem_lib(self, extra_flags=(), extra_sources=()):
        out = self.root / f"shmem_{len(list(self.root.glob('*.so')))}.so"
        subprocess.run(
            [
                "clang-19",
                "-std=c11",
                "-D_GNU_SOURCE",
                "-fPIC",
                "-shared",
                "-Wall",
                "-Wextra",
                "-Werror",
                *extra_flags,
                str(ROOT / "native/xpc_shmem.c"),
                *[str(s) for s in extra_sources],
                "-o",
                str(out),
            ],
            check=True,
        )
        lib = C.CDLL(str(out), use_errno=True)
        lib.xsim_xpc_shmem_set_api.argtypes = [C.POINTER(API)]
        lib.xsim_xpc_shmem_map.argtypes = [C.c_void_p, C.POINTER(C.c_void_p)]
        lib.xsim_xpc_shmem_map.restype = C.c_size_t
        return lib

    def test_non_interpose_map_returns_enotsup_when_api_not_ready(self):
        lib = self._load_shmem_lib()
        pointer = C.c_void_p(0xBAD)
        C.set_errno(0)
        self.assertEqual(lib.xsim_xpc_shmem_map(C.c_void_p(0x1234), C.byref(pointer)), 0)
        self.assertIsNone(pointer.value)
        self.assertEqual(C.get_errno(), errno.ENOTSUP)

    def test_interpose_map_forwards_to_original_when_api_not_ready(self):
        stub_c = self.root / "orig_stub.c"
        stub_c.write_text(
            """
#include <errno.h>
#include <stddef.h>

static int stub_calls = 0;
static void *stub_last_object = NULL;
static size_t stub_return_size = 0;
static void *stub_return_addr = NULL;
static int stub_errno = 0;

void test_stub_configure(size_t ret_size, void *ret_addr, int err)
{
    stub_return_size = ret_size;
    stub_return_addr = ret_addr;
    stub_errno = err;
}

int test_stub_calls(void) { return stub_calls; }
void *test_stub_last_object(void) { return stub_last_object; }

size_t xsim_xpc_shmem_original_map(void *object, void **address)
{
    stub_calls++;
    stub_last_object = object;
    if (stub_errno) {
        errno = stub_errno;
    }
    if (address) {
        *address = stub_return_addr;
    }
    return stub_return_size;
}
""".lstrip(),
            encoding="utf-8",
        )
        lib = self._load_shmem_lib(
            extra_flags=("-DXSIM_XPC_DYLD_INTERPOSE", "-DXSIM_XPC_NO_PUBLIC_HOOKS"),
            extra_sources=(stub_c,),
        )
        lib.test_stub_configure.argtypes = [C.c_size_t, C.c_void_p, C.c_int]
        lib.test_stub_calls.restype = C.c_int
        lib.test_stub_last_object.restype = C.c_void_p

        with self.assertRaises(AttributeError):
            _ = lib.xpc_shmem_map

        # Null arguments fail with EINVAL without forwarding.
        pointer = C.c_void_p(0xBAD)
        self.assertEqual(lib.xsim_xpc_shmem_map(None, C.byref(pointer)), 0)
        self.assertIsNone(pointer.value)
        self.assertEqual(C.get_errno(), errno.EINVAL)
        self.assertEqual(lib.xsim_xpc_shmem_map(C.c_void_p(0x1111), None), 0)
        self.assertEqual(C.get_errno(), errno.EINVAL)
        self.assertEqual(lib.test_stub_calls(), 0)

        # Success case forwards size and address even if caller errno was non-zero.
        lib.test_stub_configure(4096, C.c_void_p(0xCAFE0000), 0)
        pointer = C.c_void_p(0xBAD)
        C.set_errno(errno.EAGAIN)
        self.assertEqual(lib.xsim_xpc_shmem_map(C.c_void_p(0x1111), C.byref(pointer)), 4096)
        self.assertEqual(pointer.value, 0xCAFE0000)
        self.assertEqual(lib.test_stub_calls(), 1)
        self.assertEqual(lib.test_stub_last_object(), 0x1111)

        # Zero-return case with errno == 0 forces NULL output and ENOTSUP.
        lib.test_stub_configure(0, C.c_void_p(0xDEAD), 0)
        pointer = C.c_void_p(0xBAD)
        self.assertEqual(lib.xsim_xpc_shmem_map(C.c_void_p(0x2222), C.byref(pointer)), 0)
        self.assertIsNone(pointer.value)
        self.assertEqual(C.get_errno(), errno.ENOTSUP)
        self.assertEqual(lib.test_stub_calls(), 2)

        # Zero-return case with non-zero errno preserves errno and forces NULL output.
        lib.test_stub_configure(0, C.c_void_p(0xDEAD), errno.ENOMEM)
        pointer = C.c_void_p(0xBAD)
        self.assertEqual(lib.xsim_xpc_shmem_map(C.c_void_p(0x3333), C.byref(pointer)), 0)
        self.assertIsNone(pointer.value)
        self.assertEqual(C.get_errno(), errno.ENOMEM)
        self.assertEqual(lib.test_stub_calls(), 3)

        # Non-zero size with *address == NULL fails with EIO.
        lib.test_stub_configure(4096, None, 0)
        pointer = C.c_void_p(0xBAD)
        self.assertEqual(lib.xsim_xpc_shmem_map(C.c_void_p(0x4444), C.byref(pointer)), 0)
        self.assertIsNone(pointer.value)
        self.assertEqual(C.get_errno(), errno.EIO)
        self.assertEqual(lib.test_stub_calls(), 4)

        # Once initialized, mapping uses api.native_shmem_map rather than the pre-init fallback.
        fixture = XPCFixture()
        self.assertEqual(lib.xsim_xpc_shmem_set_api(C.byref(fixture.api)), 0)
        pointer = C.c_void_p(0xBAD)
        self.assertEqual(lib.xsim_xpc_shmem_map(fixture.object(4, None), C.byref(pointer)), 0)
        self.assertIsNone(pointer.value)
        self.assertEqual(fixture.native_calls, 1)
        self.assertEqual(lib.test_stub_calls(), 4)


WIRE_STUB_C = r"""
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

struct TestImageInfo {
    const char *name;
    void *base;
    const char *symbol;
    void *address;
};

struct FakeClass {
    char name[64];
    struct FakeClass *meta;
    struct FakeClass *super_cls;
    void *instance_size_imp;
    void *deserialize_imp;
    void *dealloc_imp;
    void *init_without_header_imp;
};

struct FakeObj {
    struct FakeClass *cls;
    int refcount;
};

struct FakeDeserializer {
    struct FakeObj base;
    void *mach_msg;
    size_t length;
    size_t offset;
    const void *buffer;
    uint32_t ports[8];
    size_t port_count;
    size_t port_cursor;
};

_Static_assert(offsetof(struct FakeDeserializer, mach_msg) == 0x10, "mach_msg offset");
_Static_assert(offsetof(struct FakeDeserializer, length) == 0x18, "length offset");
_Static_assert(offsetof(struct FakeDeserializer, offset) == 0x20, "offset offset");
_Static_assert(offsetof(struct FakeDeserializer, buffer) == 0x28, "buffer offset");

struct FakeDataObj {
    struct FakeObj base;
    size_t length;
    uint8_t *bytes;
};

struct FakeDispatchMachMsg {
    const void *msg;
    size_t size;
};

#pragma pack(push, 4)
struct TestMachMsgHeader {
    uint32_t msgh_bits;
    uint32_t msgh_size;
    uint32_t msgh_remote_port;
    uint32_t msgh_local_port;
    uint32_t msgh_voucher_port;
    int32_t msgh_id;
};

struct TestMachMsgBase {
    struct TestMachMsgHeader header;
    uint32_t msgh_descriptor_count;
};

struct TestMachPortDesc {
    uint32_t name;
    uint32_t pad1;
    uint16_t pad2;
    uint8_t disposition;
    uint8_t type;
};

struct TestMachOolDesc {
    uint64_t address;
    uint8_t deallocate;
    uint8_t copy;
    uint8_t pad1;
    uint8_t type;
    uint32_t size;
};
#pragma pack(pop)

uint32_t mach_task_self_ = 0x103u;
const unsigned char _xpc_type_shmem = 1;
static int test_errno_val = 0;

static struct FakeClass cls_object;
static struct FakeClass cls_object_meta;
static struct FakeClass cls_shmem;
static struct FakeClass cls_shmem_meta;
static struct FakeClass cls_data;
static struct FakeClass cls_data_meta;
static struct FakeClass cls_deser;
static struct FakeClass cls_deser_meta;

static const char *provider_path = "/usr/lib/system/libxpc.dylib";

struct VmDeallocRecord {
    uint64_t addr;
    uint64_t size;
};

static struct VmDeallocRecord vm_deallocs[4096];
static int vm_dealloc_count = 0;
static int vm_dealloc_seen_in_orig_dealloc = 0;
static int orig_dealloc_count = 0;
static uint32_t port_deallocs[256];
static int port_dealloc_count = 0;

static int vm_map_kr = 0;
static uint64_t vm_map_addr = 0;
static int force_init_null = 0;
static int force_shmem_alloc_null = 0;
static int force_data_alloc_null = 0;
static int force_read_port_fail = 0;
static uint32_t forced_port_value = 0;
static int last_orig_saw_desc0_deallocate = -1;

static size_t stub_instance_size(void *self, void *sel)
{
    (void)self;
    (void)sel;
    return sizeof(struct FakeDeserializer);
}

static void stub_object_dealloc(void *self, void *sel)
{
    (void)sel;
    free(self);
}

static void *stub_orig_data_deserialize(void *self, void *sel, void *deser)
{
    (void)self;
    (void)sel;
    (void)deser;
    return NULL;
}

static void *stub_orig_init_without_header(void *self, void *sel, void *message)
{
    (void)sel;
    if (force_init_null) {
        free(self);
        return NULL;
    }
    struct FakeDeserializer *deser = (struct FakeDeserializer *)self;
    struct FakeDispatchMachMsg *dmsg = (struct FakeDispatchMachMsg *)message;
    const unsigned char *base = (const unsigned char *)dmsg->msg;
    size_t msg_size = dmsg->size;
    const struct TestMachMsgBase *hdr = (const struct TestMachMsgBase *)base;
    const unsigned char *body = (hdr->header.msgh_bits & 0x80000000u)
                                    ? (base + sizeof(struct TestMachMsgBase))
                                    : (base + sizeof(struct TestMachMsgHeader));

    deser->mach_msg = message;
    deser->port_count = 0;
    deser->port_cursor = 0;
    last_orig_saw_desc0_deallocate = -1;

    if (hdr->header.msgh_bits & 0x80000000u) {
        for (uint32_t i = 0; i < hdr->msgh_descriptor_count; ++i) {
            uint8_t type = body[11];
            if (type == 0) {
                const struct TestMachPortDesc *p = (const struct TestMachPortDesc *)body;
                if (deser->port_count < 8) {
                    deser->ports[deser->port_count++] = p->name;
                }
                body += sizeof(struct TestMachPortDesc);
            } else if (type == 1 || type == 3) {
                const struct TestMachOolDesc *ool = (const struct TestMachOolDesc *)body;
                if (i == 0) {
                    last_orig_saw_desc0_deallocate = (int)ool->deallocate;
                }
                if (ool->deallocate && vm_dealloc_count < 4096) {
                    vm_deallocs[vm_dealloc_count].addr = ool->address;
                    vm_deallocs[vm_dealloc_count].size = ool->size;
                    vm_dealloc_count++;
                }
                body += sizeof(struct TestMachOolDesc);
            } else {
                body += 16;
            }
        }
    }

    deser->buffer = body;
    deser->length = msg_size - (size_t)(body - base);
    deser->offset = 0;
    return deser;
}

static void stub_orig_deserializer_dealloc(void *self, void *sel)
{
    (void)sel;
    orig_dealloc_count++;
    if (vm_dealloc_count > 0) {
        vm_dealloc_seen_in_orig_dealloc = vm_dealloc_count;
    }
    free(self);
}

__attribute__((constructor(101))) static void init_mock_runtime(void)
{
    const char *prov = getenv("XSIM_TEST_PROVIDER");
    if (prov && prov[0]) {
        provider_path = prov;
    }
    memset(&cls_object, 0, sizeof(cls_object));
    memset(&cls_object_meta, 0, sizeof(cls_object_meta));
    memset(&cls_shmem, 0, sizeof(cls_shmem));
    memset(&cls_shmem_meta, 0, sizeof(cls_shmem_meta));
    memset(&cls_data, 0, sizeof(cls_data));
    memset(&cls_data_meta, 0, sizeof(cls_data_meta));
    memset(&cls_deser, 0, sizeof(cls_deser));
    memset(&cls_deser_meta, 0, sizeof(cls_deser_meta));

    strcpy(cls_object.name, "OS_xpc_object");
    cls_object.meta = &cls_object_meta;
    cls_object.dealloc_imp = (void *)stub_object_dealloc;

    strcpy(cls_shmem.name, "OS_xpc_shmem");
    cls_shmem.meta = &cls_shmem_meta;
    cls_shmem.super_cls = &cls_object;
    cls_shmem_meta.instance_size_imp = (void *)stub_instance_size;

    strcpy(cls_data.name, "OS_xpc_data");
    cls_data.meta = &cls_data_meta;
    cls_data.super_cls = &cls_object;
    cls_data_meta.instance_size_imp = (void *)stub_instance_size;
    cls_data_meta.deserialize_imp = (void *)stub_orig_data_deserialize;

    strcpy(cls_deser.name, "OS_xpc_deserializer");
    cls_deser.meta = &cls_deser_meta;
    cls_deser.super_cls = &cls_object;
    cls_deser.init_without_header_imp = (void *)stub_orig_init_without_header;
    cls_deser.dealloc_imp = (void *)stub_orig_deserializer_dealloc;
    cls_deser_meta.instance_size_imp = (void *)stub_instance_size;
}

int *__error(void)
{
    return &test_errno_val;
}

int dladdr(const void *addr, struct TestImageInfo *info)
{
    if (!info) return 0;
    info->name = NULL;
    info->base = NULL;
    info->symbol = NULL;
    info->address = NULL;
    if (addr == (void *)stub_instance_size) {
        info->name = provider_path;
        return 1;
    }
    return 0;
}

const void *dispatch_mach_msg_get_msg(void *message, size_t *size_ptr)
{
    struct FakeDispatchMachMsg *dmsg = (struct FakeDispatchMachMsg *)message;
    if (!dmsg) return NULL;
    if (size_ptr) *size_ptr = dmsg->size;
    return dmsg->msg;
}

int mach_port_deallocate(uint32_t task, uint32_t port)
{
    (void)task;
    if (port_dealloc_count < 256) {
        port_deallocs[port_dealloc_count++] = port;
    }
    return 0;
}

int mach_vm_map(uint32_t task, uint64_t *address, uint64_t size, uint64_t mask,
                int flags, uint32_t port, uint64_t offset, int copy,
                int cur_prot, int max_prot, int inherit)
{
    (void)task; (void)size; (void)mask; (void)flags; (void)port;
    (void)offset; (void)copy; (void)cur_prot; (void)max_prot; (void)inherit;
    if (vm_map_kr == 0 && address) {
        *address = vm_map_addr;
    }
    return vm_map_kr;
}

int mach_vm_deallocate(uint32_t task, uint64_t addr, uint64_t size)
{
    (void)task;
    if (vm_dealloc_count < 4096) {
        vm_deallocs[vm_dealloc_count].addr = addr;
        vm_deallocs[vm_dealloc_count].size = size;
        vm_dealloc_count++;
    }
    return 0;
}

const void *xpc_get_type(void *obj)
{
    struct FakeObj *o = (struct FakeObj *)obj;
    if (o && o->cls == &cls_shmem) {
        return &_xpc_type_shmem;
    }
    return NULL;
}

void xpc_release(void *obj)
{
    if (!obj) return;
    struct FakeObj *o = (struct FakeObj *)obj;
    if (--o->refcount > 0) return;
    if (o->cls == &cls_data) {
        struct FakeDataObj *d = (struct FakeDataObj *)o;
        free(d->bytes);
        free(d);
        return;
    }
    if (o->cls && o->cls->dealloc_imp) {
        void (*dealloc_fn)(void *, void *) = (void (*)(void *, void *))o->cls->dealloc_imp;
        dealloc_fn(obj, "dealloc");
    } else {
        free(obj);
    }
}

void *objc_getClass(const char *name)
{
    if (!strcmp(name, "OS_xpc_shmem")) return &cls_shmem;
    if (!strcmp(name, "OS_xpc_data")) return &cls_data;
    if (!strcmp(name, "OS_xpc_deserializer")) return &cls_deser;
    if (!strcmp(name, "OS_xpc_object")) return &cls_object;
    return NULL;
}

void *object_getClass(void *cls)
{
    struct FakeClass *c = (struct FakeClass *)cls;
    return c ? c->meta : NULL;
}

void *class_getSuperclass(void *cls)
{
    struct FakeClass *c = (struct FakeClass *)cls;
    return c ? c->super_cls : NULL;
}

void *sel_registerName(const char *name)
{
    return (void *)(uintptr_t)name;
}

static void **slot_for_selector(struct FakeClass *c, const char *sel)
{
    if (!c || !sel) return NULL;
    if (!strcmp(sel, "instanceSize")) return &c->instance_size_imp;
    if (!strcmp(sel, "deserialize:")) return &c->deserialize_imp;
    if (!strcmp(sel, "dealloc")) return &c->dealloc_imp;
    if (!strcmp(sel, "initWithoutHeaderWithMessage:")) return &c->init_without_header_imp;
    return NULL;
}

void *class_getMethodImplementation(void *cls, void *sel)
{
    void **slot = slot_for_selector((struct FakeClass *)cls, (const char *)sel);
    return slot ? *slot : NULL;
}

int class_addMethod(void *cls, void *sel, void *imp, const char *types)
{
    (void)types;
    void **slot = slot_for_selector((struct FakeClass *)cls, (const char *)sel);
    if (!slot || *slot) return 0;
    *slot = imp;
    return 1;
}

void *class_replaceMethod(void *cls, void *sel, void *imp, const char *types)
{
    (void)types;
    void **slot = slot_for_selector((struct FakeClass *)cls, (const char *)sel);
    if (!slot || !*slot) return NULL;
    void *prev = *slot;
    *slot = imp;
    return prev;
}

static int deser_read_raw(struct FakeDeserializer *d, void *out, size_t len)
{
    size_t padded = (len + 3u) & ~(size_t)3u;
    if (!d || !d->buffer || padded > d->length - d->offset) return 0;
    if (out) {
        memcpy(out, (const unsigned char *)d->buffer + d->offset, len);
    }
    d->offset += padded;
    return 1;
}

void *objc_msgSend(void *self, void *sel, uintptr_t a1, uintptr_t a2)
{
    const char *sname = (const char *)sel;
    if (!self || !sname) return NULL;

    if (!strcmp(sname, "alloc")) {
        struct FakeClass *c = (struct FakeClass *)self;
        if (c == &cls_shmem) {
            if (force_shmem_alloc_null) return NULL;
            struct FakeObj *o = (struct FakeObj *)calloc(1, sizeof(*o));
            if (o) {
                o->cls = c;
                o->refcount = 1;
            }
            return o;
        }
        if (c == &cls_data) {
            if (force_data_alloc_null) return NULL;
            struct FakeDataObj *d = (struct FakeDataObj *)calloc(1, sizeof(*d));
            if (d) {
                d->base.cls = c;
                d->base.refcount = 1;
            }
            return d;
        }
        return NULL;
    }
    if (!strcmp(sname, "init")) {
        return self;
    }
    if (!strcmp(sname, "initWithBytes:length:")) {
        struct FakeDataObj *d = (struct FakeDataObj *)self;
        const void *bytes = (const void *)a1;
        size_t length = (size_t)a2;
        d->length = length;
        if (length > 0) {
            d->bytes = (uint8_t *)malloc(length);
            if (!d->bytes) {
                free(d);
                return NULL;
            }
            memcpy(d->bytes, bytes, length);
        }
        return d;
    }
    if (!strcmp(sname, "readU32:")) {
        uint32_t *out = (uint32_t *)a1;
        return (void *)(uintptr_t)deser_read_raw((struct FakeDeserializer *)self, out, sizeof(uint32_t));
    }
    if (!strcmp(sname, "readU64:")) {
        uint64_t *out = (uint64_t *)a1;
        return (void *)(uintptr_t)deser_read_raw((struct FakeDeserializer *)self, out, sizeof(uint64_t));
    }
    if (!strcmp(sname, "consume:region:")) {
        size_t len = (size_t)a1;
        const void **region = (const void **)a2;
        struct FakeDeserializer *d = (struct FakeDeserializer *)self;
        const void *ptr = (d && d->buffer) ? ((const unsigned char *)d->buffer + d->offset) : NULL;
        if (!deser_read_raw(d, NULL, len)) return NULL;
        if (region) *region = ptr;
        return (void *)(uintptr_t)1;
    }
    if (!strcmp(sname, "readPort:type:")) {
        uint32_t *port_out = (uint32_t *)a1;
        struct FakeDeserializer *d = (struct FakeDeserializer *)self;
        if (force_read_port_fail) {
            if (port_out) *port_out = forced_port_value;
            return NULL;
        }
        if (!d || d->port_cursor >= d->port_count) {
            if (port_out) *port_out = 0;
            return NULL;
        }
        if (port_out) *port_out = d->ports[d->port_cursor];
        d->port_cursor++;
        return (void *)(uintptr_t)1;
    }
    return NULL;
}

void test_wire_reset(void)
{
    vm_dealloc_count = 0;
    vm_dealloc_seen_in_orig_dealloc = 0;
    orig_dealloc_count = 0;
    port_dealloc_count = 0;
    vm_map_kr = 0;
    vm_map_addr = 0;
    force_init_null = 0;
    force_shmem_alloc_null = 0;
    force_data_alloc_null = 0;
    force_read_port_fail = 0;
    forced_port_value = 0;
    last_orig_saw_desc0_deallocate = -1;
}

void test_wire_set_vm_map(int kr, uint64_t addr)
{
    vm_map_kr = kr;
    vm_map_addr = addr;
}

void test_wire_set_fail_flags(int init_null, int shmem_null, int data_null,
                              int read_port_fail, uint32_t forced_port)
{
    force_init_null = init_null;
    force_shmem_alloc_null = shmem_null;
    force_data_alloc_null = data_null;
    force_read_port_fail = read_port_fail;
    forced_port_value = forced_port;
}

int test_wire_vm_dealloc_count(void) { return vm_dealloc_count; }
uint64_t test_wire_vm_dealloc_addr(int i) { return vm_deallocs[i].addr; }
uint64_t test_wire_vm_dealloc_size(int i) { return vm_deallocs[i].size; }
int test_wire_vm_dealloc_seen_before_orig_dealloc(void) { return vm_dealloc_seen_in_orig_dealloc; }
int test_wire_orig_dealloc_count(void) { return orig_dealloc_count; }
int test_wire_port_dealloc_count(void) { return port_dealloc_count; }
uint32_t test_wire_port_dealloc_at(int i) { return port_deallocs[i]; }
int test_wire_last_orig_saw_desc0_deallocate(void) { return last_orig_saw_desc0_deallocate; }

void *test_wire_create_deser(void *msg)
{
    struct FakeDeserializer *d = (struct FakeDeserializer *)calloc(1, sizeof(*d));
    if (!d) return NULL;
    d->base.cls = &cls_deser;
    d->base.refcount = 1;
    void *(*fn)(void *, void *, void *) = (void *(*)(void *, void *, void *))cls_deser.init_without_header_imp;
    return fn(d, "initWithoutHeaderWithMessage:", msg);
}

void *test_wire_create_buffer_deser(const void *buf, size_t len, uint32_t port0)
{
    struct FakeDeserializer *d = (struct FakeDeserializer *)calloc(1, sizeof(*d));
    if (!d) return NULL;
    d->base.cls = &cls_deser;
    d->base.refcount = 1;
    d->buffer = buf;
    d->length = len;
    d->offset = 0;
    if (port0) {
        d->ports[0] = port0;
        d->port_count = 1;
    }
    return d;
}

size_t test_wire_deser_length(void *p) { return ((struct FakeDeserializer *)p)->length; }
size_t test_wire_deser_offset(void *p) { return ((struct FakeDeserializer *)p)->offset; }
const void *test_wire_deser_buffer(void *p) { return ((struct FakeDeserializer *)p)->buffer; }
size_t test_wire_deser_port_count(void *p) { return ((struct FakeDeserializer *)p)->port_count; }
uint32_t test_wire_deser_port(void *p, size_t i) { return ((struct FakeDeserializer *)p)->ports[i]; }

int test_wire_read_u32(void *p, uint32_t *out)
{
    return (int)(intptr_t)objc_msgSend(p, "readU32:", (uintptr_t)out, 0);
}

int test_wire_read_u64(void *p, uint64_t *out)
{
    return (int)(intptr_t)objc_msgSend(p, "readU64:", (uintptr_t)out, 0);
}

void *test_wire_deserialize_shmem(void *deser)
{
    void *(*fn)(void *, void *, void *) = (void *(*)(void *, void *, void *))cls_shmem_meta.deserialize_imp;
    return fn(&cls_shmem, "deserialize:", deser);
}

void *test_wire_deserialize_data(void *deser)
{
    void *(*fn)(void *, void *, void *) = (void *(*)(void *, void *, void *))cls_data_meta.deserialize_imp;
    return fn(&cls_data, "deserialize:", deser);
}

size_t test_wire_data_length(void *obj) { return ((struct FakeDataObj *)obj)->length; }
const void *test_wire_data_bytes(void *obj) { return ((struct FakeDataObj *)obj)->bytes; }

void test_wire_release(void *obj)
{
    xpc_release(obj);
}
"""


class XPCShmemWireTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._temp.name)
        cls.stub_c = cls.root / "wire_stub.c"
        cls.stub_c.write_text(WIRE_STUB_C.lstrip(), encoding="utf-8")
        cls.so_path = cls.root / "xpc_shmem_wire_test.so"
        subprocess.run(
            [
                "clang-19",
                "-std=c11",
                "-D_GNU_SOURCE",
                "-fPIC",
                "-shared",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Wl,-Bsymbolic",
                str(ROOT / "native/xpc_shmem_wire.c"),
                str(cls.stub_c),
                "-o",
                str(cls.so_path),
            ],
            check=True,
        )

    @classmethod
    def tearDownClass(cls):
        cls._temp.cleanup()

    def _run_in_helper(self, script: str, extra_env: dict[str, str] | None = None):
        env = os.environ.copy()
        env["XSIM_TEST_SO"] = str(self.so_path)
        env.pop("XSIM_HOST_XPC_SHMEM_WIRE", None)
        env.pop("XSIM_TEST_PROVIDER", None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, "-c", script],
            env=env,
            capture_output=True,
            text=True,
        )

    def test_macos_target_compiles_cleanly(self):
        obj = self.root / "xpc_shmem_wire_macos.o"
        subprocess.run(
            [
                "clang-19",
                "--target=x86_64-apple-macos11.0",
                "-ffreestanding",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fno-stack-protector",
                "-c",
                str(ROOT / "native/xpc_shmem_wire.c"),
                "-o",
                str(obj),
            ],
            check=True,
        )
        self.assertTrue(obj.is_file())

    def test_constructor_rejects_invalid_env_or_wrong_provider(self):
        bad_env = self._run_in_helper(
            "import ctypes, os; ctypes.CDLL(os.environ['XSIM_TEST_SO'])",
            {"XSIM_HOST_XPC_SHMEM_WIRE": "2"},
        )
        self.assertEqual(bad_env.returncode, 78)

        bad_prov = self._run_in_helper(
            "import ctypes, os; ctypes.CDLL(os.environ['XSIM_TEST_SO'])",
            {
                "XSIM_HOST_XPC_SHMEM_WIRE": "1",
                "XSIM_TEST_PROVIDER": "/tmp/not-libxpc.dylib",
            },
        )
        self.assertEqual(bad_prov.returncode, 78)
        self.assertIn("Host XPC shmem wire correction unavailable", bad_prov.stdout)

    def test_ool_xpc_v5_unpack_preserves_ports_and_deallocates_on_release(self):
        script = r"""
import ctypes as C
import json, os, struct

lib = C.CDLL(os.environ["XSIM_TEST_SO"])
lib.test_wire_create_deser.argtypes = [C.c_void_p]
lib.test_wire_create_deser.restype = C.c_void_p
lib.test_wire_deser_length.argtypes = [C.c_void_p]
lib.test_wire_deser_length.restype = C.c_size_t
lib.test_wire_deser_offset.argtypes = [C.c_void_p]
lib.test_wire_deser_offset.restype = C.c_size_t
lib.test_wire_deser_buffer.argtypes = [C.c_void_p]
lib.test_wire_deser_buffer.restype = C.c_void_p
lib.test_wire_deser_port_count.argtypes = [C.c_void_p]
lib.test_wire_deser_port_count.restype = C.c_size_t
lib.test_wire_deser_port.argtypes = [C.c_void_p, C.c_size_t]
lib.test_wire_deser_port.restype = C.c_uint32
lib.test_wire_read_u32.argtypes = [C.c_void_p, C.POINTER(C.c_uint32)]
lib.test_wire_read_u64.argtypes = [C.c_void_p, C.POINTER(C.c_uint64)]
lib.test_wire_deserialize_shmem.argtypes = [C.c_void_p]
lib.test_wire_deserialize_shmem.restype = C.c_void_p
lib.test_wire_deserialize_data.argtypes = [C.c_void_p]
lib.test_wire_deserialize_data.restype = C.c_void_p
lib.xpc_shmem_get_length.argtypes = [C.c_void_p]
lib.xpc_shmem_get_length.restype = C.c_size_t
lib._xpc_shmem_get_mach_port.argtypes = [C.c_void_p]
lib._xpc_shmem_get_mach_port.restype = C.c_uint32
lib.test_wire_data_length.argtypes = [C.c_void_p]
lib.test_wire_data_length.restype = C.c_size_t
lib.test_wire_data_bytes.argtypes = [C.c_void_p]
lib.test_wire_data_bytes.restype = C.c_void_p
lib.test_wire_release.argtypes = [C.c_void_p]
lib.test_wire_vm_dealloc_addr.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_addr.restype = C.c_uint64
lib.test_wire_vm_dealloc_size.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_size.restype = C.c_uint64
lib.test_wire_set_vm_map.argtypes = [C.c_int, C.c_uint64]

class FakeDMsg(C.Structure):
    _fields_ = [("msg", C.c_void_p), ("size", C.c_size_t)]

def make_ool_case(desc_type):
    lib.test_wire_reset()
    # OOL @XPC v5 payload: magic("@XPC" LE 0x40585043), version=5,
    # shmem tag 0xc000 + u64 len(8192), large data tag 0x8000 + u32 len(20480).
    ool_payload = struct.pack("<II IQ II", 0x40585043, 5, 0xC000, 8192, 0x8000, 20480)
    ool_buf = C.create_string_buffer(ool_payload, len(ool_payload))
    ool_addr = C.addressof(ool_buf)

    mapped_src = C.create_string_buffer(b"Z" * 20480, 20480)
    lib.test_wire_set_vm_map(0, C.addressof(mapped_src))

    # Complex Mach msg: 28B base + 16B OOL desc0 + 12B port desc1 + 12B port desc2, inline_len == 0
    msg_size = 28 + 16 + 12 + 12
    raw = bytearray(msg_size)
    struct.pack_into("<IIIIII I", raw, 0, 0x80000013, msg_size, 0x101, 0, 0, 0x10000000, 3)
    struct.pack_into("<QBBBBI", raw, 28, ool_addr, 1, 1, 0, desc_type, len(ool_payload))
    struct.pack_into("<IIHBB", raw, 44, 0x5555, 0, 0, 0x11, 0)
    struct.pack_into("<IIHBB", raw, 56, 0x6666, 0, 0, 0x11, 0)
    msg_buf = (C.c_ubyte * len(raw)).from_buffer(raw)
    dmsg = FakeDMsg(C.addressof(msg_buf), len(raw))

    deser = lib.test_wire_create_deser(C.byref(dmsg))
    assert deser
    saw_dealloc_inside_orig = lib.test_wire_last_orig_saw_desc0_deallocate()
    restored_dealloc = raw[28 + 8]
    vm_before_release = lib.test_wire_vm_dealloc_count()
    deser_len = lib.test_wire_deser_length(deser)
    deser_off = lib.test_wire_deser_offset(deser)
    deser_buf = lib.test_wire_deser_buffer(deser)
    port_cnt = lib.test_wire_deser_port_count(deser)
    p0 = lib.test_wire_deser_port(deser, 0)
    p1 = lib.test_wire_deser_port(deser, 1)

    magic, ver = C.c_uint32(), C.c_uint32()
    assert lib.test_wire_read_u32(deser, C.byref(magic)) == 1
    assert lib.test_wire_read_u32(deser, C.byref(ver)) == 1
    shmem_obj = lib.test_wire_deserialize_shmem(deser)
    assert shmem_obj
    shmem_len = lib.xpc_shmem_get_length(shmem_obj)
    shmem_port = lib._xpc_shmem_get_mach_port(shmem_obj)
    data_obj = lib.test_wire_deserialize_data(deser)
    assert data_obj
    data_len = lib.test_wire_data_length(data_obj)
    data_first = C.c_ubyte.from_address(lib.test_wire_data_bytes(data_obj)).value
    lib.test_wire_release(shmem_obj)
    lib.test_wire_release(data_obj)

    vm_before_deser_release = lib.test_wire_vm_dealloc_count()
    lib.test_wire_release(deser)
    vm_after_release = lib.test_wire_vm_dealloc_count()
    vm_seen_before_orig = lib.test_wire_vm_dealloc_seen_before_orig_dealloc()
    dealloced_addrs = [
        (lib.test_wire_vm_dealloc_addr(i), lib.test_wire_vm_dealloc_size(i))
        for i in range(vm_after_release)
    ]
    return {
        "saw_dealloc_inside_orig": saw_dealloc_inside_orig,
        "restored_dealloc": restored_dealloc,
        "vm_before_release": vm_before_release,
        "deser_len": deser_len,
        "deser_off": deser_off,
        "deser_buf_matches": deser_buf == ool_addr,
        "ool_len": len(ool_payload),
        "ool_addr": ool_addr,
        "port_cnt": port_cnt,
        "ports": [p0, p1],
        "magic": magic.value,
        "ver": ver.value,
        "shmem_len": shmem_len,
        "shmem_port": shmem_port,
        "data_len": data_len,
        "data_first": data_first,
        "vm_before_deser_release": vm_before_deser_release,
        "vm_after_release": vm_after_release,
        "vm_seen_before_orig": vm_seen_before_orig,
        "dealloced_addrs": dealloced_addrs,
        "orig_dealloc_count": lib.test_wire_orig_dealloc_count(),
    }

res_ool = make_ool_case(1)
res_volatile = make_ool_case(3)

# Run 8 more OOL unpacks to verify log cap at 8
for _ in range(8):
    buf = C.create_string_buffer(b"\x43\x50\x58\x40\x05\x00\x00\x00", 8)
    raw = bytearray(28 + 16)
    struct.pack_into("<IIIIII I", raw, 0, 0x80000013, len(raw), 0, 0, 0, 0, 1)
    struct.pack_into("<QBBBBI", raw, 28, C.addressof(buf), 1, 1, 0, 1, 8)
    mb = (C.c_ubyte * len(raw)).from_buffer(raw)
    dm = FakeDMsg(C.addressof(mb), len(raw))
    d = lib.test_wire_create_deser(C.byref(dm))
    assert d
    lib.test_wire_release(d)

print("JSON:" + json.dumps({"ool": res_ool, "volatile": res_volatile}))
"""
        proc = self._run_in_helper(script, {"XSIM_HOST_XPC_SHMEM_WIRE": "1"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        json_line = [ln for ln in proc.stdout.splitlines() if ln.startswith("JSON:")][0]
        data = json.loads(json_line[5:])

        for key in ("ool", "volatile"):
            r = data[key]
            self.assertEqual(r["saw_dealloc_inside_orig"], 0)
            self.assertEqual(r["restored_dealloc"], 0)
            self.assertEqual(r["vm_before_release"], 0)
            self.assertEqual(r["deser_len"], r["ool_len"])
            self.assertEqual(r["deser_off"], 0)
            self.assertTrue(r["deser_buf_matches"])
            self.assertEqual(r["port_cnt"], 2)
            self.assertEqual(r["ports"], [0x5555, 0x6666])
            self.assertEqual(r["magic"], 0x40585043)
            self.assertEqual(r["ver"], 5)
            self.assertEqual(r["shmem_len"], 8192)
            self.assertEqual(r["shmem_port"], 0x5555)
            self.assertEqual(r["data_len"], 20480)
            self.assertEqual(r["data_first"], ord("Z"))
            # 1 dealloc from deserialize_data (mapped_src) before deser release;
            # 1 more for ool_addr on deser release BEFORE orig_deserializer_dealloc.
            self.assertEqual(r["vm_before_deser_release"], 1)
            self.assertEqual(r["vm_after_release"], 2)
            self.assertEqual(r["vm_seen_before_orig"], 2)
            self.assertEqual(r["orig_dealloc_count"], 1)
            self.assertEqual(r["dealloced_addrs"][1], [r["ool_addr"], r["ool_len"]])

        unpack_logs = [ln for ln in proc.stdout.splitlines() if "Host XPC OOL body unpacked" in ln]
        self.assertEqual(len(unpack_logs), 8)
        self.assertIn("size=28", unpack_logs[0])

    def test_inline_and_non_ool_messages_preserve_original_behavior(self):
        script = r"""
import ctypes as C
import json, os, struct

lib = C.CDLL(os.environ["XSIM_TEST_SO"])
lib.test_wire_create_deser.argtypes = [C.c_void_p]
lib.test_wire_create_deser.restype = C.c_void_p
lib.test_wire_deser_length.argtypes = [C.c_void_p]
lib.test_wire_deser_length.restype = C.c_size_t
lib.test_wire_deser_buffer.argtypes = [C.c_void_p]
lib.test_wire_deser_buffer.restype = C.c_void_p
lib.test_wire_deser_port_count.argtypes = [C.c_void_p]
lib.test_wire_deser_port_count.restype = C.c_size_t
lib.test_wire_deser_port.argtypes = [C.c_void_p, C.c_size_t]
lib.test_wire_deser_port.restype = C.c_uint32
lib.test_wire_release.argtypes = [C.c_void_p]
lib.test_wire_vm_dealloc_addr.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_addr.restype = C.c_uint64
lib.test_wire_vm_dealloc_size.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_size.restype = C.c_uint64
lib.test_wire_set_fail_flags.argtypes = [C.c_int, C.c_int, C.c_int, C.c_int, C.c_uint32]

class FakeDMsg(C.Structure):
    _fields_ = [("msg", C.c_void_p), ("size", C.c_size_t)]

# 1. Complex message with desc0 OOL (deallocate=1) AND inline_len=16 (> 0)
lib.test_wire_reset()
ool_buf = C.create_string_buffer(b"A" * 64, 64)
raw = bytearray(28 + 16 + 16)
struct.pack_into("<IIIIII I", raw, 0, 0x80000013, len(raw), 0, 0, 0, 0, 1)
struct.pack_into("<QBBBBI", raw, 28, C.addressof(ool_buf), 1, 1, 0, 1, 64)
struct.pack_into("<IIII", raw, 44, 0x40585043, 5, 1, 2)
mb = (C.c_ubyte * len(raw)).from_buffer(raw)
dm = FakeDMsg(C.addressof(mb), len(raw))
d = lib.test_wire_create_deser(C.byref(dm))
assert d
inline_len = lib.test_wire_deser_length(d)
inline_buf = lib.test_wire_deser_buffer(d)
vm_during_init = lib.test_wire_vm_dealloc_count()
vm_addr = lib.test_wire_vm_dealloc_addr(0)
vm_size = lib.test_wire_vm_dealloc_size(0)
lib.test_wire_release(d)
vm_after_rel = lib.test_wire_vm_dealloc_count()

# 2. Same inline_len=16 with desc0 deallocate=0 -> no vm_deallocate at all
lib.test_wire_reset()
raw2 = bytearray(28 + 16 + 16)
struct.pack_into("<IIIIII I", raw2, 0, 0x80000013, len(raw2), 0, 0, 0, 0, 1)
struct.pack_into("<QBBBBI", raw2, 28, C.addressof(ool_buf), 0, 0, 0, 1, 64)
mb2 = (C.c_ubyte * len(raw2)).from_buffer(raw2)
dm2 = FakeDMsg(C.addressof(mb2), len(raw2))
d2 = lib.test_wire_create_deser(C.byref(dm2))
assert d2
vm_no_dealloc = lib.test_wire_vm_dealloc_count()
lib.test_wire_release(d2)
vm_no_dealloc_after = lib.test_wire_vm_dealloc_count()

# 3. orig_init_without_header returning NULL with desc0 deallocate=1
lib.test_wire_reset()
lib.test_wire_set_fail_flags(1, 0, 0, 0, 0)
raw3 = bytearray(28 + 16)
struct.pack_into("<IIIIII I", raw3, 0, 0x80000013, len(raw3), 0, 0, 0, 0, 1)
struct.pack_into("<QBBBBI", raw3, 28, C.addressof(ool_buf), 1, 1, 0, 1, 64)
mb3 = (C.c_ubyte * len(raw3)).from_buffer(raw3)
dm3 = FakeDMsg(C.addressof(mb3), len(raw3))
d3 = lib.test_wire_create_deser(C.byref(dm3))
assert d3 is None
null_restored_dealloc = raw3[28 + 8]
null_vm_count = lib.test_wire_vm_dealloc_count()

# 4. Complex port-only checkin message (desc0 = PORT_DESCRIPTOR, inline_len=0)
lib.test_wire_reset()
raw4 = bytearray(28 + 12)
struct.pack_into("<IIIIII I", raw4, 0, 0x80000013, len(raw4), 0, 0, 0, 0, 1)
struct.pack_into("<IIHBB", raw4, 28, 0x7777, 0, 0, 0x11, 0)
mb4 = (C.c_ubyte * len(raw4)).from_buffer(raw4)
dm4 = FakeDMsg(C.addressof(mb4), len(raw4))
d4 = lib.test_wire_create_deser(C.byref(dm4))
assert d4
port_only_len = lib.test_wire_deser_length(d4)
port_only_cnt = lib.test_wire_deser_port_count(d4)
port_only_val = lib.test_wire_deser_port(d4, 0)
lib.test_wire_release(d4)
port_only_vm = lib.test_wire_vm_dealloc_count()

# 5. Non-complex inline message
lib.test_wire_reset()
raw5 = bytearray(24 + 12)
struct.pack_into("<IIIIII", raw5, 0, 0x00000013, len(raw5), 0, 0, 0, 0)
mb5 = (C.c_ubyte * len(raw5)).from_buffer(raw5)
dm5 = FakeDMsg(C.addressof(mb5), len(raw5))
d5 = lib.test_wire_create_deser(C.byref(dm5))
assert d5
simple_len = lib.test_wire_deser_length(d5)
lib.test_wire_release(d5)

print("JSON:" + json.dumps({
    "inline_len": inline_len,
    "inline_buf_matches": inline_buf == C.addressof(mb) + 44,
    "vm_during_init": vm_during_init,
    "vm_addr": vm_addr,
    "ool_addr": C.addressof(ool_buf),
    "vm_size": vm_size,
    "vm_after_rel": vm_after_rel,
    "vm_no_dealloc": vm_no_dealloc,
    "vm_no_dealloc_after": vm_no_dealloc_after,
    "null_restored_dealloc": null_restored_dealloc,
    "null_vm_count": null_vm_count,
    "port_only_len": port_only_len,
    "port_only_cnt": port_only_cnt,
    "port_only_val": port_only_val,
    "port_only_vm": port_only_vm,
    "simple_len": simple_len,
}))
"""
        proc = self._run_in_helper(script, {"XSIM_HOST_XPC_SHMEM_WIRE": "1"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        json_line = [ln for ln in proc.stdout.splitlines() if ln.startswith("JSON:")][0]
        r = json.loads(json_line[5:])
        self.assertEqual(r["inline_len"], 16)
        self.assertTrue(r["inline_buf_matches"])
        self.assertEqual(r["vm_during_init"], 1)
        self.assertEqual(r["vm_addr"], r["ool_addr"])
        self.assertEqual(r["vm_size"], 64)
        self.assertEqual(r["vm_after_rel"], 1)
        self.assertEqual(r["vm_no_dealloc"], 0)
        self.assertEqual(r["vm_no_dealloc_after"], 0)
        self.assertEqual(r["null_restored_dealloc"], 1)
        self.assertEqual(r["null_vm_count"], 1)
        self.assertEqual(r["port_only_len"], 0)
        self.assertEqual(r["port_only_cnt"], 1)
        self.assertEqual(r["port_only_val"], 0x7777)
        self.assertEqual(r["port_only_vm"], 0)
        self.assertEqual(r["simple_len"], 12)

    def test_ool_table_capacity_overflow_and_slot_reuse(self):
        script = r"""
import ctypes as C
import json, os, struct

lib = C.CDLL(os.environ["XSIM_TEST_SO"])
lib.test_wire_create_deser.argtypes = [C.c_void_p]
lib.test_wire_create_deser.restype = C.c_void_p
lib.test_wire_release.argtypes = [C.c_void_p]
lib.test_wire_vm_dealloc_addr.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_addr.restype = C.c_uint64
lib.test_wire_vm_dealloc_size.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_size.restype = C.c_uint64

class FakeDMsg(C.Structure):
    _fields_ = [("msg", C.c_void_p), ("size", C.c_size_t)]

lib.test_wire_reset()
live = []
msgs = []
ool_buf = C.create_string_buffer(b"X" * 32, 32)
for i in range(1024):
    raw = bytearray(28 + 16)
    struct.pack_into("<IIIIII I", raw, 0, 0x80000013, len(raw), 0, 0, 0, 0, 1)
    struct.pack_into("<QBBBBI", raw, 28, C.addressof(ool_buf), 1, 1, 0, 1, 32)
    mb = (C.c_ubyte * len(raw)).from_buffer(raw)
    dm = FakeDMsg(C.addressof(mb), len(raw))
    d = lib.test_wire_create_deser(C.byref(dm))
    assert d, f"failed at {i}"
    live.append(d)
    msgs.append((raw, mb, dm))

vm_before_overflow = lib.test_wire_vm_dealloc_count()
orig_before_overflow = lib.test_wire_orig_dealloc_count()

overflow_buf = C.create_string_buffer(b"Y" * 48, 48)
raw_ov = bytearray(28 + 16)
struct.pack_into("<IIIIII I", raw_ov, 0, 0x80000013, len(raw_ov), 0, 0, 0, 0, 1)
struct.pack_into("<QBBBBI", raw_ov, 28, C.addressof(overflow_buf), 1, 1, 0, 1, 48)
mb_ov = (C.c_ubyte * len(raw_ov)).from_buffer(raw_ov)
dm_ov = FakeDMsg(C.addressof(mb_ov), len(raw_ov))
d_ov = lib.test_wire_create_deser(C.byref(dm_ov))
assert d_ov is None
vm_after_overflow = lib.test_wire_vm_dealloc_count()
ov_addr = lib.test_wire_vm_dealloc_addr(0)
ov_size = lib.test_wire_vm_dealloc_size(0)
orig_after_overflow = lib.test_wire_orig_dealloc_count()

for d in live:
    lib.test_wire_release(d)
vm_after_release_all = lib.test_wire_vm_dealloc_count()

# Verify freed slots are reusable immediately
d_reused = lib.test_wire_create_deser(C.byref(dm_ov))
assert d_reused
lib.test_wire_release(d_reused)
vm_after_reuse = lib.test_wire_vm_dealloc_count()

print("JSON:" + json.dumps({
    "vm_before_overflow": vm_before_overflow,
    "orig_before_overflow": orig_before_overflow,
    "vm_after_overflow": vm_after_overflow,
    "ov_addr_matches": ov_addr == C.addressof(overflow_buf),
    "ov_size": ov_size,
    "orig_after_overflow": orig_after_overflow,
    "vm_after_release_all": vm_after_release_all,
    "vm_after_reuse": vm_after_reuse,
}))
"""
        proc = self._run_in_helper(script, {"XSIM_HOST_XPC_SHMEM_WIRE": "1"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        json_line = [ln for ln in proc.stdout.splitlines() if ln.startswith("JSON:")][0]
        r = json.loads(json_line[5:])
        self.assertEqual(r["vm_before_overflow"], 0)
        self.assertEqual(r["orig_before_overflow"], 0)
        self.assertEqual(r["vm_after_overflow"], 1)
        self.assertTrue(r["ov_addr_matches"])
        self.assertEqual(r["ov_size"], 48)
        self.assertEqual(r["orig_after_overflow"], 1)
        self.assertEqual(r["vm_after_release_all"], 1025)
        self.assertEqual(r["vm_after_reuse"], 1026)
        self.assertIn("Host XPC OOL table full; dropping OOL body size=48", proc.stdout)

    def test_silent_null_failure_paths_log_diagnostics_and_cap_at_64(self):
        script = r"""
import ctypes as C
import json, os, struct

lib = C.CDLL(os.environ["XSIM_TEST_SO"])
lib.test_wire_create_buffer_deser.argtypes = [C.c_void_p, C.c_size_t, C.c_uint32]
lib.test_wire_create_buffer_deser.restype = C.c_void_p
lib.test_wire_deserialize_shmem.argtypes = [C.c_void_p]
lib.test_wire_deserialize_shmem.restype = C.c_void_p
lib.test_wire_deserialize_data.argtypes = [C.c_void_p]
lib.test_wire_deserialize_data.restype = C.c_void_p
lib.test_wire_release.argtypes = [C.c_void_p]
lib.test_wire_set_fail_flags.argtypes = [C.c_int, C.c_int, C.c_int, C.c_int, C.c_uint32]
lib.test_wire_set_vm_map.argtypes = [C.c_int, C.c_uint64]
lib.test_wire_port_dealloc_at.argtypes = [C.c_int]
lib.test_wire_port_dealloc_at.restype = C.c_uint32

lib.test_wire_reset()

# shmem NULL deserializer
assert lib.test_wire_deserialize_shmem(None) is None
# shmem short buffer (readU32 fails)
empty = C.create_string_buffer(b"", 0)
d = lib.test_wire_create_buffer_deser(C.addressof(empty), 0, 0)
assert lib.test_wire_deserialize_shmem(d) is None
lib.test_wire_release(d)
# shmem wrong tag
b_bad_tag = C.create_string_buffer(struct.pack("<IQ", 0x9000, 4096), 12)
d = lib.test_wire_create_buffer_deser(C.addressof(b_bad_tag), 12, 0)
assert lib.test_wire_deserialize_shmem(d) is None
lib.test_wire_release(d)
# shmem length == 0
b_zero_len = C.create_string_buffer(struct.pack("<IQ", 0xC000, 0), 12)
d = lib.test_wire_create_buffer_deser(C.addressof(b_zero_len), 12, 0)
assert lib.test_wire_deserialize_shmem(d) is None
lib.test_wire_release(d)
# shmem readPort fails with non-zero stale port -> must deallocate port
b_ok_hdr = C.create_string_buffer(struct.pack("<IQ", 0xC000, 4096), 12)
d = lib.test_wire_create_buffer_deser(C.addressof(b_ok_hdr), 12, 0)
lib.test_wire_set_fail_flags(0, 0, 0, 1, 0x3333)
assert lib.test_wire_deserialize_shmem(d) is None
lib.test_wire_release(d)
# shmem alloc fails -> must deallocate port
lib.test_wire_set_fail_flags(0, 1, 0, 0, 0)
d = lib.test_wire_create_buffer_deser(C.addressof(b_ok_hdr), 12, 0x4444)
assert lib.test_wire_deserialize_shmem(d) is None
lib.test_wire_release(d)

# data NULL deserializer
lib.test_wire_set_fail_flags(0, 0, 0, 0, 0)
assert lib.test_wire_deserialize_data(None) is None
# data wrong tag
d = lib.test_wire_create_buffer_deser(C.addressof(b_zero_len), 12, 0)
assert lib.test_wire_deserialize_data(d) is None
lib.test_wire_release(d)
# data truncated length
b_tag_only = C.create_string_buffer(struct.pack("<I", 0x8000), 4)
d = lib.test_wire_create_buffer_deser(C.addressof(b_tag_only), 4, 0)
assert lib.test_wire_deserialize_data(d) is None
lib.test_wire_release(d)
# data consume:region: failure (claims 100 inline bytes, only 4 present)
b_trunc_inline = C.create_string_buffer(struct.pack("<III", 0x8000, 100, 0x11223344), 12)
d = lib.test_wire_create_buffer_deser(C.addressof(b_trunc_inline), 12, 0)
assert lib.test_wire_deserialize_data(d) is None
lib.test_wire_release(d)
# data >16KiB readPort failure with non-zero port -> must deallocate port
b_ool_data = C.create_string_buffer(struct.pack("<II", 0x8000, 0x5000), 8)
d = lib.test_wire_create_buffer_deser(C.addressof(b_ool_data), 8, 0)
lib.test_wire_set_fail_flags(0, 0, 0, 1, 0x5555)
assert lib.test_wire_deserialize_data(d) is None
lib.test_wire_release(d)

# Trigger 70 more failures to prove log cap at 64
lib.test_wire_set_fail_flags(0, 0, 0, 0, 0)
for _ in range(70):
    assert lib.test_wire_deserialize_data(None) is None

ports = [lib.test_wire_port_dealloc_at(i) for i in range(lib.test_wire_port_dealloc_count())]
print("JSON:" + json.dumps({"dealloc_ports": ports}))
"""
        proc = self._run_in_helper(script, {"XSIM_HOST_XPC_SHMEM_WIRE": "1"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        json_line = [ln for ln in proc.stdout.splitlines() if ln.startswith("JSON:")][0]
        r = json.loads(json_line[5:])
        self.assertEqual(r["dealloc_ports"], [0x3333, 0x4444, 0x5555])

        lines = proc.stdout.splitlines()
        self.assertTrue(any("Host XPC shmem deserialize failed: null deserializer" in ln for ln in lines))
        self.assertTrue(any("Host XPC shmem deserialize failed: tag_ok=0" in ln for ln in lines))
        self.assertTrue(any("Host XPC shmem deserialize failed: tag_ok=1 tag=0x9000" in ln for ln in lines))
        self.assertTrue(any("Host XPC shmem deserialize failed: tag_ok=1 tag=0xc000 len_ok=1 length=0" in ln for ln in lines))
        self.assertTrue(any("Host XPC shmem readPort failed: ok=0 port=0x3333 tag=0xc000 length=4096" in ln for ln in lines))
        self.assertTrue(any("Host XPC shmem alloc/track failed:" in ln and "port=0x4444 tag=0xc000 length=4096" in ln for ln in lines))
        self.assertTrue(any("Host XPC data deserialize failed: null deserializer" in ln for ln in lines))
        self.assertTrue(any("Host XPC data deserialize failed: tag_ok=1 tag=0xc000" in ln for ln in lines))
        self.assertTrue(any("Host XPC data deserialize failed: tag_ok=1 tag=0x8000 len_ok=0" in ln for ln in lines))
        self.assertTrue(any("Host XPC data consume failed: ok=0" in ln and "length=100" in ln for ln in lines))
        self.assertTrue(any("Host XPC data readPort failed: ok=0 port=0x5555 tag=0x8000 length=20480" in ln for ln in lines))

        fail_logs = [
            ln for ln in lines
            if ln.startswith("Host XPC shmem ") or ln.startswith("Host XPC data ")
        ]
        # Constructor line does not match "Host XPC shmem " / "Host XPC data "
        self.assertEqual(len(fail_logs), 64)

    def test_ool_xpc_v5_unpack_handles_libdispatch_mach_trailer(self):
        script = r"""
import ctypes as C
import json, os, struct

lib = C.CDLL(os.environ["XSIM_TEST_SO"])
lib.test_wire_create_deser.argtypes = [C.c_void_p]
lib.test_wire_create_deser.restype = C.c_void_p
lib.test_wire_deser_length.argtypes = [C.c_void_p]
lib.test_wire_deser_length.restype = C.c_size_t
lib.test_wire_deser_offset.argtypes = [C.c_void_p]
lib.test_wire_deser_offset.restype = C.c_size_t
lib.test_wire_deser_buffer.argtypes = [C.c_void_p]
lib.test_wire_deser_buffer.restype = C.c_void_p
lib.test_wire_read_u32.argtypes = [C.c_void_p, C.POINTER(C.c_uint32)]
lib.test_wire_release.argtypes = [C.c_void_p]
lib.test_wire_vm_dealloc_addr.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_addr.restype = C.c_uint64
lib.test_wire_vm_dealloc_size.argtypes = [C.c_int]
lib.test_wire_vm_dealloc_size.restype = C.c_uint64

class FakeDMsg(C.Structure):
    _fields_ = [("msg", C.c_void_p), ("size", C.c_size_t)]

trailer_size = 52

# Case A: Real libdispatch receive appends DISPATCH_MACH_TRAILER_SIZE to dmsg_size
# so orig_init_without_header sees buffer == base + msgh_size and length == 52.
lib.test_wire_reset()
ool_payload = struct.pack("<IIII", 0x40585043, 5, 0x1000, 0x2000)
ool_buf = C.create_string_buffer(ool_payload, len(ool_payload))
ool_addr = C.addressof(ool_buf)
msgh_size_a = 28 + 16
raw_a = bytearray(msgh_size_a + trailer_size)
struct.pack_into("<IIIIII I", raw_a, 0, 0x80000013, msgh_size_a, 0x101, 0, 0, 0x10000000, 1)
struct.pack_into("<QBBBBI", raw_a, 28, ool_addr, 1, 1, 0, 1, len(ool_payload))
mb_a = (C.c_ubyte * len(raw_a)).from_buffer(raw_a)
dm_a = FakeDMsg(C.addressof(mb_a), len(raw_a))
deser_a = lib.test_wire_create_deser(C.byref(dm_a))
assert deser_a
len_a = lib.test_wire_deser_length(deser_a)
off_a = lib.test_wire_deser_offset(deser_a)
buf_a = lib.test_wire_deser_buffer(deser_a)
dealloc_after_init_a = raw_a[28 + 8]
vm_before_release_a = lib.test_wire_vm_dealloc_count()
magic_a, ver_a = C.c_uint32(), C.c_uint32()
assert lib.test_wire_read_u32(deser_a, C.byref(magic_a)) == 1
assert lib.test_wire_read_u32(deser_a, C.byref(ver_a)) == 1
lib.test_wire_release(deser_a)
vm_after_release_a = lib.test_wire_vm_dealloc_count()
vm_addr_a = lib.test_wire_vm_dealloc_addr(0)
vm_size_a = lib.test_wire_vm_dealloc_size(0)

# Case B: Non-empty inline body (16 bytes) + 52-byte Mach trailer -> keeps inline buffer
lib.test_wire_reset()
ool_buf_b = C.create_string_buffer(b"B" * 64, 64)
ool_addr_b = C.addressof(ool_buf_b)
msgh_size_b = 28 + 16 + 16
raw_b = bytearray(msgh_size_b + trailer_size)
struct.pack_into("<IIIIII I", raw_b, 0, 0x80000013, msgh_size_b, 0x101, 0, 0, 0x10000000, 1)
struct.pack_into("<QBBBBI", raw_b, 28, ool_addr_b, 1, 1, 0, 1, 64)
struct.pack_into("<IIII", raw_b, 44, 0x40585043, 5, 1, 2)
mb_b = (C.c_ubyte * len(raw_b)).from_buffer(raw_b)
dm_b = FakeDMsg(C.addressof(mb_b), len(raw_b))
deser_b = lib.test_wire_create_deser(C.byref(dm_b))
assert deser_b
len_b = lib.test_wire_deser_length(deser_b)
buf_b = lib.test_wire_deser_buffer(deser_b)
dealloc_restored_b = raw_b[28 + 8]
vm_during_init_b = lib.test_wire_vm_dealloc_count()
vm_addr_b = lib.test_wire_vm_dealloc_addr(0)
vm_size_b = lib.test_wire_vm_dealloc_size(0)
lib.test_wire_release(deser_b)
vm_after_release_b = lib.test_wire_vm_dealloc_count()

print("JSON:" + json.dumps({
    "case_a": {
        "len": len_a,
        "off": off_a,
        "buf_matches_ool": buf_a == ool_addr,
        "ool_len": len(ool_payload),
        "dealloc_after_init": dealloc_after_init_a,
        "vm_before_release": vm_before_release_a,
        "vm_after_release": vm_after_release_a,
        "vm_addr_matches": vm_addr_a == ool_addr,
        "vm_size": vm_size_a,
        "magic": magic_a.value,
        "ver": ver_a.value,
    },
    "case_b": {
        "len": len_b,
        "buf_matches_inline": buf_b == C.addressof(mb_b) + 44,
        "dealloc_restored": dealloc_restored_b,
        "vm_during_init": vm_during_init_b,
        "vm_addr_matches": vm_addr_b == ool_addr_b,
        "vm_size": vm_size_b,
        "vm_after_release": vm_after_release_b,
    },
}))
"""
        proc = self._run_in_helper(script, {"XSIM_HOST_XPC_SHMEM_WIRE": "1"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        json_line = [ln for ln in proc.stdout.splitlines() if ln.startswith("JSON:")][0]
        r = json.loads(json_line[5:])
        ca, cb = r["case_a"], r["case_b"]
        self.assertEqual(ca["len"], ca["ool_len"])
        self.assertEqual(ca["off"], 0)
        self.assertTrue(ca["buf_matches_ool"])
        self.assertEqual(ca["dealloc_after_init"], 0)
        self.assertEqual(ca["vm_before_release"], 0)
        self.assertEqual(ca["vm_after_release"], 1)
        self.assertTrue(ca["vm_addr_matches"])
        self.assertEqual(ca["vm_size"], ca["ool_len"])
        self.assertEqual(ca["magic"], 0x40585043)
        self.assertEqual(ca["ver"], 5)
        self.assertIn(f"Host XPC OOL body unpacked size={ca['ool_len']}", proc.stdout)

        self.assertEqual(cb["len"], 16 + 52)
        self.assertTrue(cb["buf_matches_inline"])
        self.assertEqual(cb["dealloc_restored"], 1)
        self.assertEqual(cb["vm_during_init"], 1)
        self.assertTrue(cb["vm_addr_matches"])
        self.assertEqual(cb["vm_size"], 64)
        self.assertEqual(cb["vm_after_release"], 1)


if __name__ == "__main__":
    unittest.main()
