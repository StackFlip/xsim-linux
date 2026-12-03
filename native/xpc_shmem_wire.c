/* Opt-in native XPC shmem deserialization and Mach mapping for Darling's host
 * libxpc.dylib. Mirrors xpc_string_wire.c: macOS-host-only and never replaces
 * Apple XPC methods. Handles mode-0 @XPC v5 tag 0xc000 ({ u32 tag, u64 length,
 * mach_port_t send_right }) and maps the memory entry with VM_INHERIT_NONE. */
#include <stddef.h>
#include <stdint.h>

#define DARWIN_EINVAL 22
#define DARWIN_ENOTSUP 45
#define DARWIN_EIO 5
#define XPC_WIRE_SHMEM_TAG 0xc000u
#define XPC_WIRE_DATA_TAG 0x8000u
#define XPC_DATA_INLINE_LIMIT 0x4000u
#define MACH_MSG_TYPE_PORT_SEND 0x11u
#define VM_FLAGS_ANYWHERE 1
#define VM_PROT_IS_MASK_RW 0x43
#define VM_INHERIT_NONE 2
#define SHMEM_TABLE_CAPACITY 4096

extern uint32_t mach_task_self_;
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_vm_map(uint32_t, uint64_t *, uint64_t, uint64_t, int,
                       uint32_t, uint64_t, int, int, int, int);
extern int mach_vm_deallocate(uint32_t, uint64_t, uint64_t);

extern const unsigned char _xpc_type_shmem;
extern const void *xpc_get_type(void *);
extern void xpc_release(void *);

extern void *objc_getClass(const char *);
extern void *object_getClass(void *);
extern void *class_getSuperclass(void *);
extern void *sel_registerName(const char *);
extern void *class_getMethodImplementation(void *, void *);
extern int class_addMethod(void *, void *, void *, const char *);
extern void *class_replaceMethod(void *, void *, void *, const char *);
extern void *objc_msgSend(void *, void *, ...);

struct ImageInfo {
    const char *name;
    void *base;
    const char *symbol;
    void *address;
};
extern int dladdr(const void *, struct ImageInfo *);
extern const char *getenv(const char *);
extern int strcmp(const char *, const char *);
extern int printf(const char *, ...), fflush(void *);
extern void exit(int);
extern int *__error(void);

struct ShmemSlot {
    void *obj;
    uint32_t port;
    uint64_t length;
};

static struct ShmemSlot shmem_slots[SHMEM_TABLE_CAPACITY];
static volatile int shmem_lock;
static void (*super_dealloc)(void *, void *);

static void lock_slots(void)
{
    while (__atomic_test_and_set(&shmem_lock, __ATOMIC_ACQUIRE)) {}
}

static void unlock_slots(void)
{
    __atomic_clear(&shmem_lock, __ATOMIC_RELEASE);
}

static int track_shmem(void *obj, uint32_t port, uint64_t length)
{
    if (!obj || !port || !length) return -1;
    lock_slots();
    for (size_t i = 0; i < SHMEM_TABLE_CAPACITY; ++i) {
        if (!shmem_slots[i].obj) {
            shmem_slots[i].obj = obj;
            shmem_slots[i].port = port;
            shmem_slots[i].length = length;
            unlock_slots();
            return 0;
        }
    }
    unlock_slots();
    return -1;
}

static int lookup_shmem(const void *obj, uint32_t *out_port, uint64_t *out_length)
{
    if (!obj) return 0;
    lock_slots();
    for (size_t i = 0; i < SHMEM_TABLE_CAPACITY; ++i) {
        if (shmem_slots[i].obj == obj) {
            *out_port = shmem_slots[i].port;
            *out_length = shmem_slots[i].length;
            unlock_slots();
            return 1;
        }
    }
    unlock_slots();
    return 0;
}

static int take_shmem(const void *obj, uint32_t *out_port, uint64_t *out_length)
{
    if (!obj) return 0;
    lock_slots();
    for (size_t i = 0; i < SHMEM_TABLE_CAPACITY; ++i) {
        if (shmem_slots[i].obj == obj) {
            *out_port = shmem_slots[i].port;
            *out_length = shmem_slots[i].length;
            shmem_slots[i].obj = 0;
            shmem_slots[i].port = 0;
            shmem_slots[i].length = 0;
            unlock_slots();
            return 1;
        }
    }
    unlock_slots();
    return 0;
}

static void *deserialize_shmem(void *self_cls, void *selector, void *deserializer)
{
    (void)selector;
    if (!deserializer) return 0;

    signed char (*read_u32)(void *, void *, uint32_t *) = (void *)objc_msgSend;
    signed char (*read_u64)(void *, void *, uint64_t *) = (void *)objc_msgSend;
    signed char (*read_port)(void *, void *, uint32_t *, uint32_t) = (void *)objc_msgSend;
    void *(*send_void)(void *, void *) = (void *)objc_msgSend;

    uint32_t tag = 0;
    uint64_t length = 0;
    uint32_t port = 0;

    if (!read_u32(deserializer, sel_registerName("readU32:"), &tag) ||
        tag != XPC_WIRE_SHMEM_TAG ||
        !read_u64(deserializer, sel_registerName("readU64:"), &length) ||
        !length || length > (uint64_t)SIZE_MAX) {
        return 0;
    }

    if (!read_port(deserializer, sel_registerName("readPort:type:"),
                   &port, MACH_MSG_TYPE_PORT_SEND) ||
        !port) {
        if (port) mach_port_deallocate(mach_task_self_, port);
        return 0;
    }

    void *obj = send_void(self_cls, sel_registerName("alloc"));
    if (obj) obj = send_void(obj, sel_registerName("init"));
    if (!obj || track_shmem(obj, port, length)) {
        if (obj) xpc_release(obj);
        mach_port_deallocate(mach_task_self_, port);
        return 0;
    }
    return obj;
}

static void dealloc_shmem(void *self, void *selector)
{
    uint32_t port = 0;
    uint64_t length = 0;
    if (take_shmem(self, &port, &length) && port) {
        mach_port_deallocate(mach_task_self_, port);
    }
    if (super_dealloc) super_dealloc(self, selector);
}

size_t xpc_shmem_map(void *object, void **region)
{
    if (!region) {
        *__error() = DARWIN_EINVAL;
        return 0;
    }
    *region = 0;
    if (!object || xpc_get_type(object) != &_xpc_type_shmem) {
        *__error() = DARWIN_EINVAL;
        return 0;
    }
    uint32_t port = 0;
    uint64_t length = 0;
    if (!lookup_shmem(object, &port, &length) || !port || !length ||
        length > (uint64_t)SIZE_MAX) {
        *__error() = DARWIN_ENOTSUP;
        return 0;
    }
    uint64_t address = 0;
    int kr = mach_vm_map(mach_task_self_, &address, length, 0,
                         VM_FLAGS_ANYWHERE, port, 0, 0,
                         VM_PROT_IS_MASK_RW, VM_PROT_IS_MASK_RW,
                         VM_INHERIT_NONE);
    if (kr != 0 || !address) {
        printf("Host XPC shmem mach_vm_map failed kr=%d port=%u length=%llu\n",
               kr, port, (unsigned long long)length);
        fflush(0);
        *__error() = DARWIN_EIO;
        return 0;
    }
    *region = (void *)(uintptr_t)address;
    return (size_t)length;
}

size_t xpc_shmem_get_length(void *object)
{
    if (!object || xpc_get_type(object) != &_xpc_type_shmem) return 0;
    uint32_t port = 0;
    uint64_t length = 0;
    return lookup_shmem(object, &port, &length) ? (size_t)length : 0;
}

uint32_t _xpc_shmem_get_mach_port(void *object)
{
    if (!object || xpc_get_type(object) != &_xpc_type_shmem) return 0;
    uint32_t port = 0;
    uint64_t length = 0;
    return lookup_shmem(object, &port, &length) ? port : 0;
}

static void *alloc_xpc_data(void *self_cls, const void *bytes, size_t length)
{
    void *(*send_void)(void *, void *) = (void *)objc_msgSend;
    void *(*init_bytes)(void *, void *, const void *, size_t) = (void *)objc_msgSend;
    void *obj = send_void(self_cls, sel_registerName("alloc"));
    if (!obj) return 0;
    return init_bytes(obj, sel_registerName("initWithBytes:length:"), bytes, length);
}

static void *deserialize_data(void *self_cls, void *selector, void *deserializer)
{
    (void)selector;
    if (!deserializer) return 0;

    signed char (*read_u32)(void *, void *, uint32_t *) = (void *)objc_msgSend;
    signed char (*consume_region)(void *, void *, size_t, const void **) = (void *)objc_msgSend;
    signed char (*read_port)(void *, void *, uint32_t *, uint32_t) = (void *)objc_msgSend;

    uint32_t tag = 0;
    uint32_t length = 0;

    if (!read_u32(deserializer, sel_registerName("readU32:"), &tag) ||
        tag != XPC_WIRE_DATA_TAG ||
        !read_u32(deserializer, sel_registerName("readU32:"), &length)) {
        return 0;
    }

    if (length <= XPC_DATA_INLINE_LIMIT) {
        if (length == 0) {
            unsigned char dummy = 0;
            return alloc_xpc_data(self_cls, &dummy, 0);
        }
        const void *bytes = 0;
        if (!consume_region(deserializer, sel_registerName("consume:region:"),
                            (size_t)length, &bytes) || !bytes) {
            return 0;
        }
        return alloc_xpc_data(self_cls, bytes, (size_t)length);
    }

    uint32_t port = 0;
    if (!read_port(deserializer, sel_registerName("readPort:type:"),
                   &port, MACH_MSG_TYPE_PORT_SEND) ||
        !port) {
        if (port) mach_port_deallocate(mach_task_self_, port);
        return 0;
    }

    uint64_t address = 0;
    int kr = mach_vm_map(mach_task_self_, &address, (uint64_t)length, 0,
                         VM_FLAGS_ANYWHERE, port, 0, 0,
                         VM_PROT_IS_MASK_RW, VM_PROT_IS_MASK_RW,
                         VM_INHERIT_NONE);
    if (kr != 0 || !address) {
        printf("Host XPC data mach_vm_map failed kr=%d port=%u length=%u\n",
               kr, port, length);
        fflush(0);
        mach_port_deallocate(mach_task_self_, port);
        return 0;
    }

    void *obj = alloc_xpc_data(self_cls, (const void *)(uintptr_t)address, (size_t)length);
    mach_vm_deallocate(mach_task_self_, address, (uint64_t)length);
    mach_port_deallocate(mach_task_self_, port);
    return obj;
}

static void *require_libxpc_class(const char *class_name, void **out_meta, void **out_super)
{
    void *cls = objc_getClass(class_name);
    void *meta = cls ? object_getClass(cls) : 0;
    void *super_cls = cls ? class_getSuperclass(cls) : 0;
    void *inst_sel = sel_registerName("instanceSize");
    void *inst_imp = meta ? class_getMethodImplementation(meta, inst_sel) : 0;
    struct ImageInfo image = {0};

    if (!cls || !meta || (out_super && !super_cls) || !inst_imp ||
        !dladdr(inst_imp, &image) || !image.name ||
        strcmp(image.name, "/usr/lib/system/libxpc.dylib")) {
        printf("Host XPC shmem wire correction unavailable (%s provider=%s)\n",
               class_name, image.name ? image.name : "<none>");
        fflush(0);
        exit(78);
    }
    if (out_meta) *out_meta = meta;
    if (out_super) *out_super = super_cls;
    return cls;
}

__attribute__((constructor)) static void install_host_shmem_wire(void)
{
    const char *enabled = getenv("XSIM_HOST_XPC_SHMEM_WIRE");
    if (!enabled) return;
    if (strcmp(enabled, "1")) exit(78);

    void *meta = 0;
    void *super_cls = 0;
    void *cls = require_libxpc_class("OS_xpc_shmem", &meta, &super_cls);
    void *data_meta = 0;
    require_libxpc_class("OS_xpc_data", &data_meta, 0);

    void *deser_sel = sel_registerName("deserialize:");
    void *dealloc_sel = sel_registerName("dealloc");
    super_dealloc = (void (*)(void *, void *))class_getMethodImplementation(super_cls, dealloc_sel);
    if (!super_dealloc ||
        !class_addMethod(meta, deser_sel, (void *)deserialize_shmem, "@@:@") ||
        !class_addMethod(cls, dealloc_sel, (void *)dealloc_shmem, "v@:") ||
        !class_replaceMethod(data_meta, deser_sel, (void *)deserialize_data, "@@:@")) {
        printf("Host XPC shmem wire failed to register OS_xpc_shmem/OS_xpc_data methods\n");
        fflush(0);
        exit(78);
    }
    printf("Host XPC shmem+data wire enabled (0xc000 + 0x8000>16KiB -> mach_vm_map)\n");
    fflush(0);
}
