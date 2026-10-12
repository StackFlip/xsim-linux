/* Bridge the real Apple libSystem initialization table to Darling's old ABI.
 * The ELF callback pointer comes from mldr's existing apple-vector contract.
 * No allocator or loader callback is synthesized as a successful operation.
 */
#include "kernel_init.h"

extern long __linux_syscall(long, long, long, long, long, long, long);
extern int mach_msg(void *, unsigned int, unsigned int, unsigned int,
                    unsigned int, unsigned int, unsigned int);

static struct xsim_kernel_functions translated;
static void *elf_calls;

_Static_assert(offsetof(struct xsim_kernel_functions, dyld_func_lookup) == 0x68,
               "legacy Darling callback ABI changed");

static int equal(const char *left, const char *right)
{
    while (*left && *left == *right) { ++left; ++right; }
    return *left == *right;
}

static uintptr_t elf_pointer(const char *const apple[])
{
    static const char prefix[] = "elf_calls=";
    if (!apple) return 0;
    for (size_t i = 0; apple[i]; ++i) {
        const char *value = apple[i];
        size_t j = 0;
        while (j < sizeof(prefix)-1 && value[j] == prefix[j]) ++j;
        if (j != sizeof(prefix)-1) continue;
        value += j;
        if (value[0] == '0' && (value[1] == 'x' || value[1] == 'X')) value += 2;
        uintptr_t pointer = 0;
        size_t digits = 0;
        while (*value) {
            unsigned int digit;
            if (*value >= '0' && *value <= '9') digit = *value-'0';
            else if (*value >= 'a' && *value <= 'f') digit = *value-'a'+10;
            else if (*value >= 'A' && *value <= 'F') digit = *value-'A'+10;
            else return 0;
            if (pointer > UINTPTR_MAX / 16) return 0;
            pointer = pointer*16+digit;
            ++value; ++digits;
        }
        return digits && !(pointer & (sizeof(void *)-1)) ? pointer : 0;
    }
    return 0;
}

static void *get_elf_calls(void) { return elf_calls; }

static int dyld_lookup(const char *name, void **function)
{
    if (!name || !function) return 0;
    if (!equal(name, "__dyld_get_elfcalls")) { *function = NULL; return 0; }
    *function = (void *)get_elf_calls;
    return 1;
}

const struct xsim_kernel_functions *xsim_kernel_functions_prepare(
    const struct xsim_kernel_functions *functions, const char *const apple[])
{
    if (!functions || functions->version < 5) return functions;
    uintptr_t pointer = elf_pointer(apple);
    if (!pointer) return NULL;
    translated.version = 4;
    for (size_t i = 0; i < 12; ++i) translated.callbacks[i] = functions->callbacks[i];
    translated.dyld_func_lookup = dyld_lookup;
    translated.posix_spawn_prepare = NULL;
    translated.posix_spawn_parent = NULL;
    translated.posix_spawn_child = NULL;
    elf_calls = (void *)pointer;
    return &translated;
}

#ifndef XSIM_KERNEL_INIT_TEST
#define XSIM_STRING_INNER(value) #value
#define XSIM_STRING(value) XSIM_STRING_INNER(value)
/* The builder derives this offset from the pinned binary and verifies the
 * exact eight-byte prologue before redirecting its public entry point.
 */
__attribute__((naked)) static void original_init(
    const struct xsim_kernel_functions *functions __attribute__((unused)),
    const char *const envp[] __attribute__((unused)),
    const char *const apple[] __attribute__((unused)),
    const void *vars __attribute__((unused)))
{
    __asm__("movq _mach_msg@GOTPCREL(%rip), %rax\n\t"
            "addq $" XSIM_STRING(XSIM_KERNEL_INIT_CONTINUATION_DELTA) ", %rax\n\t"
            "pushq %rbp\n\tmovq %rsp, %rbp\n\tsubq $0x30, %rsp\n\t"
            "jmpq *%rax");
}

void xsim_libkernel_init(const struct xsim_kernel_functions *functions,
                        const char *const envp[], const char *const apple[],
                        const void *vars)
{
    const struct xsim_kernel_functions *adapted = xsim_kernel_functions_prepare(functions, apple);
    if (!adapted) {
        static const char message[] = "xsim: modern kernel initialization lacks a valid mldr ELF handoff\n";
        (void)__linux_syscall(1, 2, (long)message, sizeof(message)-1, 0, 0, 0);
        (void)__linux_syscall(231, 1, 0, 0, 0, 0, 0);
        __builtin_trap();
    }
    original_init(adapted, envp, apple, vars);
}
#endif
