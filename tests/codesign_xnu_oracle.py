"""Host oracle: compile unchanged validation functions from the read-only XNU clone.

This models x86_64/macOS blob registration, not external AMFI policy or page-in.
OpenSSL supplies independent digest implementations to XNU's hash callbacks.
"""
import ctypes
import hashlib
from pathlib import Path
import subprocess

XNU = Path('/home/sal/repo/apple-oss-distributions/xnu')
REVISION = 'f6217f891ac0bb64f3d375211650a4c1ff8ca1ea'


def function(source, name):
    """Extract a complete original function, preserving its body byte-for-byte."""
    start = source.index('\n' + name + '(') + 1
    body = source.index('\n{', start)
    end = source.index('\n}', body) + 2
    # Functions used here have no column-zero braces inside their bodies.
    declaration = source.rfind('\n\n', 0, start) + 2
    return source[declaration:end]


class XNUOracle:
    def __init__(self, directory):
        actual = subprocess.check_output(['git', '-C', str(XNU), 'rev-parse', 'HEAD'],
                                         text=True).strip()
        if actual != REVISION:
            raise RuntimeError('XNU reference revision changed: ' + actual)
        source = (XNU / 'bsd/kern/ubc_subr.c').read_text()
        self.source_hashes = {str(p.relative_to(XNU)): hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in [XNU / 'bsd/kern/ubc_subr.c',
                                        XNU / 'osfmk/kern/cs_blobs.h']}
        header = r'''
#include <arpa/inet.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <openssl/sha.h>
typedef SHA_CTX SHA1_CTX;
typedef SHA512_CTX SHA384_CTX;
typedef int errno_t;
#define BRIDGE(name, context) \
static void oracle_##name##_init(void *p) { name##_Init((context *)p); } \
static void oracle_##name##_update(void *p, const void *d, size_t n) { name##_Update((context *)p, d, n); } \
static void oracle_##name##_final(void *d, void *p) { name##_Final(d, (context *)p); }
BRIDGE(SHA1, SHA_CTX)
BRIDGE(SHA256, SHA256_CTX)
BRIDGE(SHA384, SHA512_CTX)
#define SHA1Init oracle_SHA1_init
#define SHA1Update oracle_SHA1_update
#define SHA1Final oracle_SHA1_final
#define SHA256_Init oracle_SHA256_init
#define SHA256_Update oracle_SHA256_update
#define SHA256_Final oracle_SHA256_final
#define SHA384_Init oracle_SHA384_init
#define SHA384_Update oracle_SHA384_update
#define SHA384_Final oracle_SHA384_final
#define __enum_decl(name, type, ...) typedef enum __VA_ARGS__ name
#include "osfmk/kern/cs_blobs.h"
#define EBADEXEC 85
#define EPERM 1
#define PAGE_SHIFT_4K 12
#define PAGE_SHIFT 12
#define CRYPTO_SHA2 1
#define panic(...) abort()
#define printf(...) ((void)0)
typedef uintptr_t vm_address_t;
static int cs_debug;
'''
        hashes = source[source.index('typedef void (*cs_md_init)'):
                        source.index('/*\n * Locating a page hash')]
        parts = [function(source, n) for n in
                 ['cs_validate_codedirectory', 'cs_validate_blob', 'cs_validate_csblob',
                  'csblob_find_blob_bytes']]
        shim = '''
struct cs_blob {
    const void *csb_mem_kaddr;
    size_t csb_mem_size;
    const CS_CodeDirectory *csb_cd;
    const struct cs_hash *csb_hashtype;
};
'''
        parts += [shim, function(source, 'find_special_slot'),
                  'static uint8_t cshash_zero[CS_HASH_MAX_SIZE] = {0};',
                  function(source, 'csblob_find_special_slot_blob'),
                  function(source, 'validate_auxiliary_signed_blobs')]
        # The original source has no public wrapper for the pure validation
        # stages. Reproduce only the visible glue; never stub AMFI to "pass".
        wrapper = r'''
size_t xnu_directory_size(void) { return sizeof(CS_CodeDirectory); }
int xnu_blob(const uint8_t *bytes, size_t size, uint64_t *end,
             uint8_t cdhash[20], uint8_t *type) {
    const CS_CodeDirectory *cd;
    const CS_GenericBlob *xml, *der;
    int error = cs_validate_csblob(bytes, size, &cd, &xml, &der);
    if (error) return -error;
    const struct cs_hash *md = cs_find_md(cd->hashType);
    struct cs_blob blob = {bytes, size, cd, md};
    error = validate_auxiliary_signed_blobs(&blob);
    if (error) return -error;
    union cs_hash_union ctx;
    uint8_t hash[CS_HASH_MAX_SIZE];
    md->cs_init(&ctx);
    md->cs_update(&ctx, cd, ntohl(cd->length));
    md->cs_final(hash, &ctx);
    memcpy(cdhash, hash, 20);
    *type = cd->hashType;
    uint64_t mask = (1U << cd->pageSize) - 1;
    *end = ((uint64_t)ntohl(cd->codeLimit) + mask) & ~mask;
    return 0;
}
'''
        path = Path(directory) / 'xnu-oracle.c'
        path.write_text(header + hashes + '\n'.join(parts) + wrapper)
        out = path.with_suffix('.so')
        subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                        '-Wno-deprecated-declarations', '-Wno-unused-variable',
                        '-O2', '-shared', '-fPIC',
                        '-I' + str(XNU), str(path), '-lcrypto', '-o', str(out)], check=True)
        self.library = ctypes.CDLL(str(out))
        self.library.xnu_directory_size.restype = ctypes.c_size_t
        self.library.xnu_blob.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint64), ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint8)]
        self.library.xnu_blob.restype = ctypes.c_int

    def validate(self, blob):
        end = ctypes.c_uint64()
        cdhash = ctypes.create_string_buffer(20)
        kind = ctypes.c_uint8()
        storage = ctypes.create_string_buffer(bytes(blob))
        error = self.library.xnu_blob(storage, len(blob), ctypes.byref(end),
                                      cdhash, ctypes.byref(kind))
        return error, end.value, cdhash.raw.hex(), kind.value
