/* Actual Darwin provider/object and POSIX lifetime/failure checks. */
#include "xpc_shmem.h"
extern int printf(const char *, ...);
extern int *__error(void);
extern void *xpc_string_create(const char *);
extern void xpc_dictionary_set_uint64(void *, const char *, uint64_t);
extern void xpc_dictionary_set_string(void *, const char *, const char *);
extern void xpc_release(void *);

int main(void)
{
    if (xsim_xpc_shmem_use_provider("/usr/lib/system/libxpc.dylib")) return 1;
    xsim_xpc_shmem_region *owner = xsim_xpc_shmem_allocate(8192);
    if (!owner) return 2;
    uint32_t *original = xsim_xpc_shmem_region_address(owner);
    original[0] = 0x12345678;
    void *object = xsim_xpc_shmem_create(original, 8192);
    void *mapping = 0;
    if (!object || xsim_xpc_shmem_map(object, &mapping) != 8192 || !mapping ||
        mapping == original || ((uint32_t *)mapping)[0] != 0x12345678) return 3;
    ((uint32_t *)mapping)[0] = 0xABCDEF01;
    if (original[0] != 0xABCDEF01) return 4;
    printf("actual_provider_shared_writeback=abcdef01\n");

    void *bad = xpc_string_create("wrong object type");
    void *failed = (void *)(uintptr_t)0xBAD;
    if (!bad || xsim_xpc_shmem_map(bad, &failed) || failed || *__error() != 22) return 5;
    xpc_release(bad);
    printf("wrong_type=null errno22\n");
    xpc_dictionary_set_uint64(object, "Length", 8193);
    failed = (void *)(uintptr_t)0xBAD;
    if (xsim_xpc_shmem_map(object, &failed) || failed || *__error() != 22) return 6;
    xpc_dictionary_set_uint64(object, "Length", 8192);
    xpc_dictionary_set_string(object, "Offset", "wrong numeric type");
    if (xsim_xpc_shmem_map(object, &failed) || failed || *__error() != 22) return 7;
    xpc_dictionary_set_uint64(object, "Offset", 1);
    if (xsim_xpc_shmem_map(object, &failed) || failed || *__error() != 22) return 8;
    xpc_dictionary_set_uint64(object, "Offset", 0);
    printf("backing_size_numeric_type_alignment=validated\n");

    uint32_t unrelated = 0;
    if (xsim_xpc_shmem_create(&unrelated, sizeof(unrelated)) || *__error() != 45) return 9;
    printf("unregistered_create=unsupported45\n");
    if (xsim_xpc_shmem_region_release(owner)) return 10;
    if (((uint32_t *)mapping)[0] != 0xABCDEF01) return 11;
    if (xsim_xpc_shmem_map(object, &failed) || failed || *__error() != 2) return 12;
    if (xsim_xpc_shmem_unmap(mapping, 8192)) return 13;
    xpc_release(object);
    printf("mapping_survives_unlink=true later_open=enoent cleanup=true\n");
    return 0;
}
