/* Exercise the real patched loader's 32/64-bit initial-stack constructors.
 * This is a Linux layout fixture, not a Darwin runtime acceptance test. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include "loader.h"
#include "elfcalls/elfcalls.h"

void setup_stack32(const char *, struct load_results *);
void setup_stack64(const char *, struct load_results *);
void elfcalls_make(struct elf_calls *calls) { memset(calls, 0, sizeof(*calls)); }

static uintptr_t word(uintptr_t address, size_t width) {
    if (width == 4) { uint32_t value; memcpy(&value, (void *)address, 4); return value; }
    uint64_t value; memcpy(&value, (void *)address, 8); return value;
}

static void run_case(size_t width, unsigned nano, unsigned argc, unsigned envc,
                     unsigned top_offset, size_t path_length) {
    const size_t size = 65536;
    unsigned char *arena = mmap(NULL, size + 8192, PROT_NONE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_32BIT, -1, 0);
    assert(arena != MAP_FAILED);
    unsigned char *memory = arena + 4096;
    assert(mprotect(memory, size, PROT_READ | PROT_WRITE) == 0);
    memset(memory, 0xa5, size);
    char *argv[] = {(char *)memory + 32, (char *)memory + 64, NULL};
    char *envp[] = {(char *)memory + 128, (char *)memory + 192, NULL};
    strcpy(argv[0], "program"); strcpy(argv[1], "argument");
    strcpy(envp[0], "MallocNanoZone=1");
    strcpy(envp[1], "__mldr_exec_spawn_flags=1");
    unsigned char original[256]; memcpy(original, memory, sizeof(original));
    char path[1024], expected[1050];
    assert(path_length > 1 && path_length < sizeof(path));
    memset(path, 'p', path_length); path[0] = '/'; path[path_length] = 0;
    snprintf(expected, sizeof(expected), "executable_path=%s", path);
    struct load_results lr = {0};
    lr.stack_top = (uintptr_t)memory + size - top_offset;
    uintptr_t top = lr.stack_top;
    lr.mh = 0x12340000; lr.kernfd = 42;
    lr.argc = argc; lr.envc = envc; lr.argv = argv; lr.envp = envp;
    lr.exec_spawn_flags = nano ? MLDR_EXEC_SPAWN_NANO : 0;
    if (width == 4) setup_stack32(path, &lr); else setup_stack64(path, &lr);
    if (nano) assert((lr.stack_top & 15) == 0);
    else {
        /* Pin the original unflagged arithmetic, including its word alignment. */
        size_t text_bytes = path_length + sizeof("executable_path=") + 12 + 27;
        size_t words = 1 + 1 + (argc + 1) + (envc + 1) + 4
            + (text_bytes + width - 1) / width;
        assert(lr.stack_top == (top & ~(width - 1)) - words * width);
    }
    uintptr_t cursor = lr.stack_top;
#define TAKE() (cursor += width, word(cursor - width, width))
    assert(TAKE() == lr.mh); assert(TAKE() == argc);
    for (unsigned i = 0; i < argc; i++) assert(TAKE() == (uintptr_t)argv[i]);
    assert(TAKE() == 0);
    for (unsigned i = 0; i < envc; i++) assert(TAKE() == (uintptr_t)envp[i]);
    assert(TAKE() == 0);
    uintptr_t entries[4];
    for (unsigned i = 0; i < 3 + nano; i++) entries[i] = TAKE();
    assert(TAKE() == 0);
    for (unsigned i = 0; i < 3 + nano; i++) {
        assert(entries[i] >= cursor && entries[i] < top);
        assert(memchr((void *)entries[i], 0, top - entries[i]));
    }
    assert(strcmp((char *)entries[0], expected) == 0);
    assert(strcmp((char *)entries[1], "kernfd=42") == 0);
    assert(strncmp((char *)entries[2], "elf_calls=", 10) == 0);
    assert(strtoul((char *)entries[2] + 10, NULL, 16) != 0);
    if (nano) assert(strcmp((char *)entries[3], "MallocNanoZone=1") == 0);
    /* The only Nano text in the newly built stack must be the requested entry.
     * Hostile environment text lies below lr.stack_top and remains unchanged. */
    unsigned occurrences = 0;
    for (uintptr_t p = lr.stack_top; p + 16 <= top; p++)
        if (!memcmp((void *)p, "MallocNanoZone=1", 16)) occurrences++;
    assert(occurrences == nano);
    assert(!memcmp(original, memory, sizeof(original)));
    for (uintptr_t p = top; p < (uintptr_t)memory + size; p++)
        assert(*(unsigned char *)p == 0xa5);
    for (uintptr_t p = (uintptr_t)memory + 256; p < lr.stack_top; p++)
        assert(*(unsigned char *)p == 0xa5);
    assert(munmap(arena, size + 8192) == 0);
#undef TAKE
}

int main(void) {
    unsigned cases = 0;
    const size_t lengths[] = {2, 17, 255, 1000};
    for (size_t width = 4; width <= 8; width += 4)
        for (unsigned nano = 0; nano <= 1; nano++)
            for (unsigned count = 0; count <= 2; count++)
                for (unsigned offset = 0; offset < 16; offset++)
                    for (unsigned p = 0; p < 4; p++) {
                        run_case(width, nano, count, 2 - count, offset, lengths[p]);
                        cases++;
                    }
    printf("PASS %u actual stack layouts: 32/64-bit, Nano on/off, hostile environment, alignment and bounds\n", cases);
    return 0;
}
