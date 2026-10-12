/* Invoke the supplied Apple SimFramebuffer library, without CoreSimulator. */
#include <stdint.h>

extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern const char *dlerror(void);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_mod_refs(uint32_t, uint32_t, int, int);
extern int open(const char *, int, ...);
extern long write(int, const void *, unsigned long);
extern int close(int);
extern int printf(const char *, ...);

struct MachHeader { uint32_t bits, size, remote, local, voucher; int32_t id; };

int main(int argc, char **argv)
{
    if (argc != 3) {
        printf("Usage: sfb-probe <Apple-SimFramebuffer-path> <output-message-path>\n");
        return 2;
    }
    void *library = dlopen(argv[1], 2);
    if (!library) { printf("Apple SimFramebuffer load failed: %s\n", dlerror()); return 3; }
    void *(*create)(int, const void *) = dlsym(library, "simFramebufferMessageCreate");
    void (*checkin)(void *, const char *, uint32_t) = dlsym(library, "simFramebufferMessageAddCheckin");
    struct MachHeader *(*header)(void *) = dlsym(library, "simFramebufferMessageGetMachHeader");
    const char *(*typeName)(unsigned) = dlsym(library, "simFramebufferGetStructName");
    void (*deallocate)(void *, int, int) = dlsym(library, "simFramebufferMessageDealloc");
    if (!create || !checkin || !header || !typeName || !deallocate) return 4;
    for (unsigned i = 4; i <= 22; ++i) printf("SFB type %u: %s\n", i, typeName(i));
    uint32_t receive = 0;
    if (mach_port_allocate(mach_task_self_, 1, &receive)) return 5;
    void *message = create(1, 0);
    checkin(message, "LinuxDisplayProbe", receive);
    struct MachHeader *wire = header(message);
    printf("Apple check-in message: id=%d, size=%u, bits=%x\n", wire->id, wire->size, wire->bits);
    int fd = open(argv[2], 1 | 0x200 | 0x400, 0600); /* WRONLY, CREAT, TRUNC */
    int result = fd < 0 || write(fd, wire, wire->size) != wire->size;
    if (fd >= 0) close(fd);
    deallocate(message, 0, 1);
    mach_port_mod_refs(mach_task_self_, receive, 1, -1);
    return result ? 6 : 0;
}
