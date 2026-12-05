"""Offline behavioral tests for IOSurface.Remote UseCount methods (15, 16, 17, 22, 23)."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class IOSurfaceUseCountTests(unittest.TestCase):
    def test_use_count_methods_categories_clamping_and_peer_release(self):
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
    (void)obj; (void)key; (void)val;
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
    return NULL;
}
void xpc_dictionary_set_string(xpc_object_t o, const char *k, const char *v) { (void)o; (void)k; (void)v; }
void xpc_dictionary_set_data(xpc_object_t o, const char *k, const void *d, size_t n) { (void)o; (void)k; (void)d; (void)n; }
const void *xpc_dictionary_get_data(xpc_object_t o, const char *k, size_t *n) { (void)o; (void)k; if (n) *n = 0; return NULL; }
const char *xpc_dictionary_get_string(xpc_object_t o, const char *k) { (void)o; (void)k; return NULL; }
void xpc_dictionary_set_value(xpc_object_t o, const char *k, xpc_object_t v) { (void)o; (void)k; (void)v; }
void xpc_dictionary_set_mach_send(xpc_object_t o, const char *k, uint32_t p) { (void)o; (void)k; (void)p; }
uint32_t xpc_dictionary_copy_mach_send(xpc_object_t o, const char *k) { (void)o; (void)k; return 0; }
void xpc_release(xpc_object_t o) { (void)o; }

const void *IOSurfaceCreate(const void *p) { (void)p; return dummy_surface_ptr; }
const void *IOSurfaceLookupFromMachPort(uint32_t p) { (void)p; return NULL; }
uint32_t IOSurfaceCreateMachPort(const void *s) { (void)s; return 0; }
uint32_t IOSurfaceGetID(const void *s) { (void)s; return 77; }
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
    out->mapping_bytes = 4096;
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


if __name__ == "__main__":
    unittest.main()
