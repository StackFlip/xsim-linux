"""Offline behavioral tests for IOSurface.Remote UseCount methods (15, 16, 17, 22, 23)."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class IOSurfaceUseCountTests(unittest.TestCase):
    def _compile_and_run_core_harness(self, main_body: str) -> None:
        source = (ROOT / "native/display/iosurface_remote_server.c").read_text()
        xpc_abi_src = (ROOT / "native/display/xpc_abi.h").read_text()
        decls = source[source.index("extern const void *IOSurfaceCreate") : source.index("#define BAD_ARGUMENT")]
        core = source[source.index("#define BAD_ARGUMENT") : source.index("static void event(")]
        harness = (
            r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef void *xpc_object_t;
typedef void *xpc_connection_t;
typedef void *dispatch_queue_t;

struct XpcDict {
    int kind; /* 0 = dict, 1 = uint64, 2 = bool, 3 = data */
    int has_method;
    uint64_t method;
    int has_surface_id;
    uint64_t surface_id;
    int has_category;
    int category_type; /* 1 = uint64, 3 = data */
    uint64_t category;
    int has_is_in_use;
    int is_in_use;
    uint32_t mach_port;
    int has_limits_out;
    uint32_t limits_out[10];
    int has_new_state;
    int new_state_type; /* 1 = uint64, 3 = data */
    uint64_t new_state;
    int has_old_state;
    uint64_t old_state;
};

const unsigned char _xpc_type_dictionary = 0;
const unsigned char _xpc_type_connection = 1;
const unsigned char _xpc_type_data = 3;
const unsigned char _xpc_type_uint64 = 4;
const unsigned char kCFTypeDictionaryKeyCallBacks = 0;
const unsigned char kCFTypeDictionaryValueCallBacks = 0;
const void *kCFBooleanTrue = (const void *)1;
uint32_t bootstrap_port = 1;
uint32_t mach_task_self_ = 1;

static const void *dummy_surface_ptr = (const void *)0x1234;
static uint64_t next_mapping_bytes = 4096;

const void *xpc_get_type(xpc_object_t obj) {
    struct XpcDict *d = (struct XpcDict *)obj;
    if (!d) return &_xpc_type_dictionary;
    if (d->kind == 1) return &_xpc_type_uint64;
    if (d->kind == 3) return &_xpc_type_data;
    return &_xpc_type_dictionary;
}
xpc_object_t xpc_dictionary_create(const char *const *k, const xpc_object_t *v, size_t n) {
    (void)k; (void)v; (void)n;
    return calloc(1, sizeof(struct XpcDict));
}
xpc_object_t xpc_dictionary_create_reply(xpc_object_t r) { (void)r; return xpc_dictionary_create(0, 0, 0); }
void xpc_dictionary_set_uint64(xpc_object_t obj, const char *key, uint64_t val) {
    struct XpcDict *d = (struct XpcDict *)obj;
    if (d && key && strcmp(key, "OldState") == 0) {
        d->has_old_state = 1;
        d->old_state = val;
    }
}
void xpc_dictionary_set_bool(xpc_object_t obj, const char *key, _Bool val) {
    struct XpcDict *d = (struct XpcDict *)obj;
    if (strcmp(key, "IsInUse") == 0) {
        d->has_is_in_use = 1;
        d->is_in_use = val ? 1 : 0;
    }
}
uint64_t xpc_dictionary_get_uint64(xpc_object_t obj, const char *key) {
    struct XpcDict *d = (struct XpcDict *)obj;
    if (strcmp(key, "Method") == 0) return d->method;
    if (strcmp(key, "SurfaceID") == 0) return d->surface_id;
    if (strcmp(key, "Category") == 0) return d->category;
    if (strcmp(key, "NewState") == 0) return d->new_state;
    return 0;
}
xpc_object_t xpc_dictionary_get_value(xpc_object_t obj, const char *key) {
    struct XpcDict *d = (struct XpcDict *)obj;
    static struct XpcDict tok_method = {.kind = 1};
    static struct XpcDict tok_cat_u64 = {.kind = 1};
    static struct XpcDict tok_cat_data = {.kind = 3};
    if (strcmp(key, "Method") == 0) return d->has_method ? &tok_method : NULL;
    if (strcmp(key, "Category") == 0) {
        if (!d->has_category) return NULL;
        return d->category_type == 1 ? &tok_cat_u64 : &tok_cat_data;
    }
    if (strcmp(key, "NewState") == 0) {
        if (!d->has_new_state) return NULL;
        return d->new_state_type == 1 ? &tok_cat_u64 : &tok_cat_data;
    }
    return NULL;
}
void xpc_dictionary_set_string(xpc_object_t o, const char *k, const char *v) { (void)o; (void)k; (void)v; }
void xpc_dictionary_set_data(xpc_object_t o, const char *k, const void *d, size_t n) {
    struct XpcDict *dict = (struct XpcDict *)o;
    if (dict && k && strcmp(k, "Limits") == 0 && d && n == sizeof(dict->limits_out)) {
        memcpy(dict->limits_out, d, sizeof(dict->limits_out));
        dict->has_limits_out = 1;
    }
}
const void *xpc_dictionary_get_data(xpc_object_t o, const char *k, size_t *n) { (void)o; (void)k; if (n) *n = 0; return NULL; }
const char *xpc_dictionary_get_string(xpc_object_t o, const char *k) { (void)o; (void)k; return NULL; }
void xpc_dictionary_set_value(xpc_object_t o, const char *k, xpc_object_t v) { (void)o; (void)k; (void)v; }
void xpc_dictionary_set_mach_send(xpc_object_t o, const char *k, uint32_t p) { (void)o; (void)k; (void)p; }
uint32_t xpc_dictionary_copy_mach_send(xpc_object_t o, const char *k) {
    struct XpcDict *d = (struct XpcDict *)o;
    if (d && k && strcmp(k, "MachPort") == 0) return d->mach_port;
    return 0;
}
void xpc_release(xpc_object_t o) { (void)o; }

const void *IOSurfaceCreate(const void *p) { (void)p; return dummy_surface_ptr; }
const void *IOSurfaceLookupFromMachPort(uint32_t p) { return p ? (const void *)(uintptr_t)p : NULL; }
uint32_t IOSurfaceCreateMachPort(const void *s) { (void)s; return 0; }
uint32_t IOSurfaceGetID(const void *s) {
    return s == dummy_surface_ptr ? 77u : (uint32_t)(uintptr_t)s;
}
uint32_t IOSurfaceGetSeed(const void *s) { (void)s; return 1; }
uint32_t IOSurfaceGetPixelFormat(const void *s) { (void)s; return 0x42475241u; }
unsigned long IOSurfaceGetWidth(const void *s) { (void)s; return 16; }
unsigned long IOSurfaceGetHeight(const void *s) { (void)s; return 16; }
unsigned long IOSurfaceGetBytesPerRow(const void *s) { (void)s; return 64; }
unsigned long IOSurfaceGetBytesPerElement(const void *s) { (void)s; return 4; }
unsigned long IOSurfaceGetAllocSize(const void *s) { (void)s; return 4096; }
int IOSurfaceLock(const void *s, uint32_t o, uint32_t *seed) { (void)s; (void)o; if (seed) *seed = 1; return 0; }
int IOSurfaceUnlock(const void *s, uint32_t o, uint32_t *seed) { (void)s; (void)o; if (seed) *seed = 1; return 0; }
const void *IOCFUnserializeBinary(const char *d, unsigned long l, const void *a, unsigned long o, const void **e) {
    (void)d; (void)l; (void)a; (void)o; if (e) *e = NULL; return NULL;
}
static const char *test_key_width = "IOSurfaceWidth";
static const char *test_key_colorspace = "IOSurfaceColorSpace";
static int cf_set_calls = 0;
static const void *cf_last_key = NULL;
unsigned long CFGetTypeID(const void *v) {
    return (v == test_key_width || v == test_key_colorspace) ? 2 : 1;
}
unsigned long CFDictionaryGetTypeID(void) { return 1; }
unsigned long CFStringGetTypeID(void) { return 2; }
void CFRelease(const void *v) { (void)v; }
const void *IOCFSerialize(const void *v, unsigned long o) { (void)v; (void)o; return NULL; }
const unsigned char *CFDataGetBytePtr(const void *d) { (void)d; return NULL; }
long CFDataGetLength(const void *d) { (void)d; return 0; }
void *CFDictionaryCreateMutable(const void *a, long c, const void *k, const void *v) { (void)a; (void)c; (void)k; (void)v; return NULL; }
const void *CFDictionaryGetValue(const void *d, const void *k) { (void)d; (void)k; return NULL; }
void CFDictionarySetValue(void *d, const void *k, const void *v) {
    (void)d; (void)v;
    cf_set_calls++;
    cf_last_key = k;
}
void CFDictionaryRemoveValue(void *d, const void *k) { (void)d; (void)k; }
void CFDictionaryRemoveAllValues(void *d) { (void)d; }
void CFDictionaryApplyFunction(const void *d, void (*f)(const void *, const void *, void *), void *c) { (void)d; (void)f; (void)c; }
const void *CFStringCreateWithCString(const void *a, const char *s, uint32_t e) { (void)a; (void)s; (void)e; return NULL; }
unsigned char CFStringGetCString(const void *s, char *buf, long max_len, uint32_t enc) {
    (void)enc;
    if (!s || !buf || max_len <= 0) return 0;
    const char *src = (const char *)s;
    size_t len = strlen(src);
    if ((long)(len + 1) > max_len) return 0;
    memcpy(buf, src, len + 1);
    return 1;
}
unsigned char CFEqual(const void *a, const void *b) { return a == b; }
int mach_port_deallocate(uint32_t t, uint32_t p) { (void)t; (void)p; return 0; }
struct xsim_surface_memory {
    char name[100];
    uint64_t mapping_bytes;
    uint32_t pixel_offset;
};
int xsim_iosurface_copy_memory(const void *surface, struct xsim_surface_memory *out) {
    (void)surface;
    memset(out, 0, sizeof(*out));
    out->mapping_bytes = next_mapping_bytes;
    return 0;
}
#define XSIM_FRAME_MAX_DIMENSION 16384u
#define XSIM_FRAME_MAX_BYTES (128u * 1024u * 1024u)
'''
            + core
            + r'''
static struct XpcDict make_req(uint64_t method, uint64_t sid) {
    struct XpcDict r;
    memset(&r, 0, sizeof(r));
    r.has_method = 1;
    r.method = method;
    r.has_surface_id = 1;
    r.surface_id = sid;
    return r;
}
'''
            + main_body
        )
        self.assertIn("xpc_dictionary_set_bool", xpc_abi_src)
        self.assertNotEqual(decls, "")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "use_count_test.c"
            exe = Path(tmp) / "use_count_test"
            src.write_text(harness)
            subprocess.run(
                ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(exe)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run([str(exe)], check=True, capture_output=True, text=True)

    def test_use_count_methods_categories_clamping_and_peer_release(self):
        self._compile_and_run_core_harness(
            r'''
int main(void) {
    struct Allocation *a = calloc(1, sizeof(*a));
    a->surface = dummy_surface_ptr;
    a->id = 77;
    a->bytes = 4096;
    allocations = a;
    allocated_bytes = 4096;

    struct Peer p1 = {0}, p2 = {0};
    assert(add_reference(&p1, a) == 0);
    assert(add_reference(&p1, a) == 0); /* count = 2 */
    assert(add_reference(&p2, a) == 0); /* count = 1 */

    /* Initially not in use */
    struct XpcDict reply = {0};
    struct XpcDict req17 = make_req(17, 77);
    assert(handle(&p1, &req17, &reply) == 0);
    assert(reply.has_is_in_use && reply.is_in_use == 0);

    /* Method 15 increments default category 0 */
    struct XpcDict req15 = make_req(15, 77);
    assert(handle(&p1, &req15, &reply) == 0);
    assert(a->use_count == 1);
    assert(reference(&p1, a)->use_count[0] == 1);

    memset(&reply, 0, sizeof(reply));
    assert(handle(&p2, &req17, &reply) == 0);
    assert(reply.has_is_in_use && reply.is_in_use == 1);

    /* Method 16 decrements category 0 and clamps at 0 */
    struct XpcDict req16 = make_req(16, 77);
    assert(handle(&p1, &req16, &reply) == 0);
    assert(a->use_count == 0);
    assert(handle(&p1, &req16, &reply) == 0);
    assert(a->use_count == 0);

    /* Method 22 / 23 validate Category */
    struct XpcDict bad_missing = make_req(22, 77);
    assert(handle(&p1, &bad_missing, &reply) == BAD_ARGUMENT);
    struct XpcDict bad_type = make_req(22, 77);
    bad_type.has_category = 1;
    bad_type.category_type = 3;
    bad_type.category = 0;
    assert(handle(&p1, &bad_type, &reply) == BAD_ARGUMENT);
    struct XpcDict bad_range = make_req(23, 77);
    bad_range.has_category = 1;
    bad_range.category_type = 1;
    bad_range.category = 2;
    assert(handle(&p1, &bad_range, &reply) == BAD_ARGUMENT);

    /* p1 holds cat 0 and cat 1; p2 holds cat 1 */
    struct XpcDict req22 = make_req(22, 77);
    req22.has_category = 1;
    req22.category_type = 1;
    req22.category = 1;
    assert(handle(&p1, &req15, &reply) == 0);
    assert(handle(&p1, &req22, &reply) == 0);
    assert(handle(&p2, &req22, &reply) == 0);
    assert(a->use_count == 3);

    /* Releasing first reference on p1 (count 2 -> 1) preserves p1's use count */
    struct XpcDict req3 = make_req(3, 77);
    struct XpcDict req99 = make_req(99, 77);
    assert(handle(&p1, &req3, &reply) == 0);
    assert(a->use_count == 3);

    /* Releasing final reference on p1 (count 1 -> 0) drops p1's held 2 use counts, keeping p2's 1 */
    assert(handle(&p1, &req3, &reply) == 0);
    assert(a->use_count == 1);
    memset(&reply, 0, sizeof(reply));
    assert(handle(&p2, &req17, &reply) == 0);
    assert(reply.has_is_in_use && reply.is_in_use == 1);

    /* Unsupported method still returns UNSUPPORTED */
    assert(handle(&p2, &req99, &reply) == UNSUPPORTED);

    /* p2 drops reference -> allocation released cleanly */
    assert(handle(&p2, &req3, &reply) == 0);
    assert(allocations == NULL && allocated_bytes == 0);
    (void)quiet_logging;
    cf_set_calls = 0;
    cf_last_key = NULL;
    copy_creation_property(test_key_width, dummy_surface_ptr, (void *)1);
    assert(cf_set_calls == 0);
    copy_creation_property(test_key_colorspace, dummy_surface_ptr, (void *)1);
    assert(cf_set_calls == 1 && cf_last_key == test_key_colorspace);
    return 0;
}
'''
        )

    def test_pool_cap_exceeds_single_frame_limit_and_enforces_pool_max(self):
        self._compile_and_run_core_harness(
            r'''
int main(void) {
    _Static_assert(
        XSIM_IOSURFACE_POOL_MAX_BYTES > XSIM_FRAME_MAX_BYTES,
        "global IOSurface pool cap must exceed single-frame limit"
    );
    (void)quiet_logging;
    (void)make_req;
    (void)cf_set_calls;
    (void)cf_last_key;
    (void)copy_creation_property;

    struct Peer p1 = {0};
    struct XpcDict reply = {0};

    /* Method 0 keeps single-surface max at XSIM_FRAME_MAX_BYTES (128 MiB) */
    struct XpcDict req0 = {0};
    req0.has_method = 1;
    req0.method = 0;
    assert(handle(&p1, &req0, &reply) == 0);
    assert(reply.has_limits_out == 1);
    assert(reply.limits_out[3] == XSIM_FRAME_MAX_BYTES);

    /* A single oversized surface (> pool cap) returns NO_MEMORY without underflow */
    next_mapping_bytes = XSIM_IOSURFACE_POOL_MAX_BYTES + 4096ULL;
    struct XpcDict req_big = {0};
    req_big.has_method = 1;
    req_big.method = 2;
    req_big.mach_port = 999u;
    assert(handle(&p1, &req_big, &reply) == NO_MEMORY);
    assert(allocated_bytes == 0);

    /* Creating 3 x 64 MiB surfaces (192 MiB > 128 MiB) succeeds cleanly */
    const uint64_t chunk = 64ULL * 1024ULL * 1024ULL;
    next_mapping_bytes = chunk;
    for (uint32_t sid = 101u; sid <= 103u; ++sid) {
        struct XpcDict req2 = {0};
        req2.has_method = 1;
        req2.method = 2;
        req2.mach_port = sid;
        assert(handle(&p1, &req2, &reply) == 0);
    }
    assert(allocated_bytes == 3ULL * chunk);
    assert(allocated_bytes > XSIM_FRAME_MAX_BYTES);

    /* Fill remaining chunks up to full 1 GiB pool capacity (16 x 64 MiB = 1 GiB) */
    for (uint32_t sid = 104u; sid <= 116u; ++sid) {
        struct XpcDict req2 = {0};
        req2.has_method = 1;
        req2.method = 2;
        req2.mach_port = sid;
        assert(handle(&p1, &req2, &reply) == 0);
    }
    assert(allocated_bytes == XSIM_IOSURFACE_POOL_MAX_BYTES);

    /* Next allocation pushing past 1 GiB fails with NO_MEMORY and leaves pool intact */
    next_mapping_bytes = 4096ULL;
    struct XpcDict req_over = {0};
    req_over.has_method = 1;
    req_over.method = 2;
    req_over.mach_port = 117u;
    assert(handle(&p1, &req_over, &reply) == NO_MEMORY);
    assert(allocated_bytes == XSIM_IOSURFACE_POOL_MAX_BYTES);

    /* Releasing all 16 surfaces returns allocated_bytes to 0 */
    for (uint32_t sid = 101u; sid <= 116u; ++sid) {
        struct XpcDict req3 = make_req(3, sid);
        assert(handle(&p1, &req3, &reply) == 0);
    }
    assert(allocations == NULL && allocated_bytes == 0);
    return 0;
}
'''
        )

    def test_set_purgeable_method_13_tracks_state_and_validates_new_state(self):
        self._compile_and_run_core_harness(
            r'''
int main(void) {
    (void)quiet_logging;
    (void)cf_set_calls;
    (void)cf_last_key;
    (void)copy_creation_property;

    struct Allocation *a = calloc(1, sizeof(*a));
    a->surface = dummy_surface_ptr;
    a->id = 88;
    a->bytes = 4096;
    allocations = a;
    allocated_bytes = 4096;

    struct Peer p1 = {0};
    assert(add_reference(&p1, a) == 0);
    assert(a->purgeable_state == 0);

    struct XpcDict reply = {0};
    struct XpcDict req_missing = make_req(13, 88);
    assert(handle(&p1, &req_missing, &reply) == BAD_ARGUMENT);

    struct XpcDict req_bad_type = make_req(13, 88);
    req_bad_type.has_new_state = 1;
    req_bad_type.new_state_type = 3;
    req_bad_type.new_state = 1;
    assert(handle(&p1, &req_bad_type, &reply) == BAD_ARGUMENT);

    struct XpcDict req_bad_range = make_req(13, 88);
    req_bad_range.has_new_state = 1;
    req_bad_range.new_state_type = 1;
    req_bad_range.new_state = 4;
    assert(handle(&p1, &req_bad_range, &reply) == BAD_ARGUMENT);

    /* NonVolatile (0) -> Volatile (1) returns OldState=0 */
    struct XpcDict req_v = make_req(13, 88);
    req_v.has_new_state = 1;
    req_v.new_state_type = 1;
    req_v.new_state = 1;
    memset(&reply, 0, sizeof(reply));
    assert(handle(&p1, &req_v, &reply) == 0);
    assert(reply.has_old_state && reply.old_state == 0);
    assert(a->purgeable_state == 1);

    /* KeepCurrent (3) leaves purgeable_state=1 unchanged */
    struct XpcDict req_keep = make_req(13, 88);
    req_keep.has_new_state = 1;
    req_keep.new_state_type = 1;
    req_keep.new_state = 3;
    memset(&reply, 0, sizeof(reply));
    assert(handle(&p1, &req_keep, &reply) == 0);
    assert(reply.has_old_state && reply.old_state == 1);
    assert(a->purgeable_state == 1);

    /* Volatile (1) -> Empty (2) -> NonVolatile (0) */
    struct XpcDict req_empty = make_req(13, 88);
    req_empty.has_new_state = 1;
    req_empty.new_state_type = 1;
    req_empty.new_state = 2;
    memset(&reply, 0, sizeof(reply));
    assert(handle(&p1, &req_empty, &reply) == 0);
    assert(reply.has_old_state && reply.old_state == 1);
    assert(a->purgeable_state == 2);

    struct XpcDict req_nv = make_req(13, 88);
    req_nv.has_new_state = 1;
    req_nv.new_state_type = 1;
    req_nv.new_state = 0;
    memset(&reply, 0, sizeof(reply));
    assert(handle(&p1, &req_nv, &reply) == 0);
    assert(reply.has_old_state && reply.old_state == 2);
    assert(a->purgeable_state == 0);

    struct XpcDict req3 = make_req(3, 88);
    assert(handle(&p1, &req3, &reply) == 0);
    assert(allocations == NULL && allocated_bytes == 0);
    return 0;
}
'''
        )


if __name__ == "__main__":
    unittest.main()
