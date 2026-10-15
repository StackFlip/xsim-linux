#ifndef XSIM_DISPLAY_SIGNAL_CONTEXT_RECORD_H
#define XSIM_DISPLAY_SIGNAL_CONTEXT_RECORD_H
#if defined(XSIM_SIGNAL_CONTEXT_CONTROL) || defined(XSIM_SIGNAL_CONTEXT_TERMINATING)
/* Source-owned diagnostics only; terminating mode must be selected explicitly.
 * Pinned darling-xnu fa29287a conversion/signal/sigaction.h supplies these
 * delivered layouts. It supplies a partial, 184-byte machine context. */
#include "linux_process_identity.h"
#include <stdatomic.h>
struct xsim_signal_info {
    int signo, error, code;
    unsigned pid, uid;
    int status;
    void *address, *value;
    long band;
    unsigned long padding[7];
};
struct xsim_signal_stack { void *pointer; unsigned long size; int flags; };
struct xsim_signal_machine {
    unsigned short trap, cpu;
    unsigned error;
    unsigned long fault_address;
    uint64_t registers_before_rip[16], rip, flags, cs, fs, gs;
};
struct xsim_signal_context {
    int onstack;
    uint32_t mask;
    struct xsim_signal_stack stack;
    struct xsim_signal_context *link;
    unsigned long machine_size;
    struct xsim_signal_machine *machine;
};
typedef void (*xsim_signal_action_fn)(int, struct xsim_signal_info *, void *);
struct xsim_signal_action { xsim_signal_action_fn function; uint32_t mask; int flags; };
_Static_assert(sizeof(void *) == 8, "x86_64 only");
_Static_assert(sizeof(struct xsim_signal_action) == 16, "public sigaction ABI");
_Static_assert(sizeof(struct xsim_signal_info) == 104, "siginfo ABI");
_Static_assert(offsetof(struct xsim_signal_info, code) == 8, "siginfo code");
_Static_assert(sizeof(struct xsim_signal_context) == 56, "ucontext ABI");
_Static_assert(offsetof(struct xsim_signal_context, machine_size) == 40, "mcsize");
_Static_assert(offsetof(struct xsim_signal_context, machine) == 48, "mcontext");
_Static_assert(sizeof(struct xsim_signal_machine) == 184, "partial mcontext");
_Static_assert(offsetof(struct xsim_signal_machine, rip) == 144, "delivered RIP");
_Static_assert(__atomic_always_lock_free(sizeof(int), 0), "inline claim required");
_Static_assert(__atomic_always_lock_free(sizeof(uint64_t), 0), "inline result storage required");
_Static_assert(__atomic_always_lock_free(sizeof(xsim_linux_call_t), 0), "inline bridge storage required");

static _Atomic(xsim_linux_call_t) xsim_signal_linux;
static atomic_int xsim_signal_claimed, xsim_signal_seen, xsim_signal_done;
static atomic_int xsim_signal_number, xsim_signal_info_number, xsim_signal_code;
static atomic_int xsim_signal_rip_valid, xsim_signal_written, xsim_signal_registers_valid;
static atomic_uint xsim_signal_length;
static _Atomic(uint64_t) xsim_signal_rip, xsim_signal_rdi, xsim_signal_rsi, xsim_signal_rax, xsim_signal_rsp, xsim_signal_rbp;
static _Atomic(uint64_t) xsim_signal_si_addr, xsim_signal_fault_address, xsim_signal_machine_size;
/* Pinned x86_64 thread-state order inside the delivered partial mcontext:
 * rax, rbx, rcx, rdx, rdi, rsi, rbp, rsp, r8..r15 (xnu osfmk/mach/i386/_structs.h
 * _STRUCT_X86_THREAD_STATE64), preceded by the 16-byte exception state. */
#define XSIM_SIGNAL_REGISTER_RAX 0u
#define XSIM_SIGNAL_REGISTER_RDI 4u
#define XSIM_SIGNAL_REGISTER_RSI 5u
#define XSIM_SIGNAL_REGISTER_RBP 6u
#define XSIM_SIGNAL_REGISTER_RSP 7u
_Static_assert(offsetof(struct xsim_signal_machine, registers_before_rip) == 16, "thread state follows exception state");
_Static_assert(offsetof(struct xsim_signal_machine, fault_address) == 8, "exception faultvaddr");

#define XSIM_SIGNAL_RECORD_CAPACITY 512u
#ifdef XSIM_SIGNAL_CONTEXT_TERMINATING
#define XSIM_SIGNAL_RECORD_MODE " mode=diagnostic_exit211\n"
static inline __attribute__((always_inline, noreturn)) void
xsim_signal_record_exit(int code)
{
    xsim_linux_call_t call = atomic_load_explicit(&xsim_signal_linux, memory_order_relaxed);
    /* Linux x86_64 exit_group normally cannot return. If the bridge ever
     * returns, stay in this process-local termination path until the external
     * diagnostic deadline. Never fall through into the faulting context. */
    for (;;) call(231, code, 0, 0, 0, 0, 0);
}
#else
#define XSIM_SIGNAL_RECORD_MODE " mode=caught_return\n"
#endif
/* Fixed text plus signed decimal32 fields, booleans and hex64 values. */
_Static_assert(sizeof("signal_context record signal=" " info_signal="
                      " linux_code=" " rip_valid=" " delivered_rip=0x"
                      " registers_valid=" " rdi=0x" " rsi=0x" " rax=0x" " rsp=0x" " rbp=0x"
                      " si_addr=0x" " fault_address=0x" " machine_size="
                      XSIM_SIGNAL_RECORD_MODE) - 1u + 4u * 11u + 2u + 8u * 16u < XSIM_SIGNAL_RECORD_CAPACITY,
               "record format must fit the fixed buffer");
static inline __attribute__((always_inline)) unsigned
xsim_signal_text(char *buffer, unsigned at, const char *text)
{
    while (*text && at < XSIM_SIGNAL_RECORD_CAPACITY) buffer[at++] = *text++;
    return at;
}
static inline __attribute__((always_inline)) unsigned
xsim_signal_decimal(char *buffer, unsigned at, int value)
{
    char reversed[10]; unsigned count = 0;
    uint32_t number = value < 0 ? 0u - (uint32_t)value : (uint32_t)value;
    if (value < 0 && at < XSIM_SIGNAL_RECORD_CAPACITY) buffer[at++] = '-';
    do { reversed[count++] = (char)('0' + number % 10); number /= 10; } while (number && count < 10);
    while (count && at < XSIM_SIGNAL_RECORD_CAPACITY) buffer[at++] = reversed[--count];
    return at;
}
static inline __attribute__((always_inline)) unsigned
xsim_signal_hex(char *buffer, unsigned at, uint64_t value)
{
    const char *digits = "0123456789abcdef";
    for (unsigned i = 0; i < 16 && at < XSIM_SIGNAL_RECORD_CAPACITY; ++i)
        buffer[at++] = digits[(value >> (60 - i * 4)) & 15];
    return at;
}
static __attribute__((noinline)) void
xsim_signal_record_handler(int number, struct xsim_signal_info *info, void *opaque)
{
    atomic_fetch_add_explicit(&xsim_signal_seen, 1, memory_order_relaxed);
    if (atomic_exchange_explicit(&xsim_signal_claimed, 1, memory_order_relaxed)) {
#ifdef XSIM_SIGNAL_CONTEXT_TERMINATING
        xsim_signal_record_exit(212);
#else
        return;
#endif
    }
    const struct xsim_signal_context *context = opaque;
    xsim_signal_number = number;
    xsim_signal_info_number = info ? info->signo : -1;
    xsim_signal_code = info ? info->code : 0;
    xsim_signal_rip_valid = context && context->machine &&
        context->machine_size >= offsetof(struct xsim_signal_machine, rip) + sizeof(uint64_t);
    xsim_signal_rip = xsim_signal_rip_valid ? context->machine->rip : 0;
    /* General registers precede RIP in the same pinned layout; they are valid
     * whenever RIP is. The fault address is the exception-state faultvaddr the
     * adapter supplied; si_addr is the supplied siginfo address. Only reads. */
    xsim_signal_registers_valid = xsim_signal_rip_valid;
    xsim_signal_machine_size = context ? context->machine_size : 0;
    xsim_signal_rdi = xsim_signal_rip_valid ? context->machine->registers_before_rip[XSIM_SIGNAL_REGISTER_RDI] : 0;
    xsim_signal_rsi = xsim_signal_rip_valid ? context->machine->registers_before_rip[XSIM_SIGNAL_REGISTER_RSI] : 0;
    xsim_signal_rax = xsim_signal_rip_valid ? context->machine->registers_before_rip[XSIM_SIGNAL_REGISTER_RAX] : 0;
    xsim_signal_rsp = xsim_signal_rip_valid ? context->machine->registers_before_rip[XSIM_SIGNAL_REGISTER_RSP] : 0;
    xsim_signal_rbp = xsim_signal_rip_valid ? context->machine->registers_before_rip[XSIM_SIGNAL_REGISTER_RBP] : 0;
    xsim_signal_fault_address = xsim_signal_rip_valid ? context->machine->fault_address : 0;
    xsim_signal_si_addr = info ? (uint64_t)(uintptr_t)info->address : 0;
    char buffer[XSIM_SIGNAL_RECORD_CAPACITY]; unsigned at = 0;
    at = xsim_signal_text(buffer, at, "signal_context record signal=");
    at = xsim_signal_decimal(buffer, at, number);
    at = xsim_signal_text(buffer, at, " info_signal=");
    at = xsim_signal_decimal(buffer, at, xsim_signal_info_number);
    at = xsim_signal_text(buffer, at, " linux_code=");
    at = xsim_signal_decimal(buffer, at, xsim_signal_code);
    at = xsim_signal_text(buffer, at, " rip_valid=");
    at = xsim_signal_decimal(buffer, at, xsim_signal_rip_valid);
    at = xsim_signal_text(buffer, at, " delivered_rip=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_rip);
    at = xsim_signal_text(buffer, at, " registers_valid=");
    at = xsim_signal_decimal(buffer, at, xsim_signal_registers_valid);
    at = xsim_signal_text(buffer, at, " rdi=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_rdi);
    at = xsim_signal_text(buffer, at, " rsi=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_rsi);
    at = xsim_signal_text(buffer, at, " rax=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_rax);
    at = xsim_signal_text(buffer, at, " rsp=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_rsp);
    at = xsim_signal_text(buffer, at, " rbp=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_rbp);
    at = xsim_signal_text(buffer, at, " si_addr=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_si_addr);
    at = xsim_signal_text(buffer, at, " fault_address=0x");
    at = xsim_signal_hex(buffer, at, xsim_signal_fault_address);
    at = xsim_signal_text(buffer, at, " machine_size=");
    at = xsim_signal_decimal(buffer, at, (int)xsim_signal_machine_size);
    at = xsim_signal_text(buffer, at, XSIM_SIGNAL_RECORD_MODE);
    xsim_signal_length = at;
    /* Exactly one direct Linux write. No libc errno, formatting, loader or
     * Mach operations occur here; context and its registers are unchanged. */
    xsim_linux_call_t call = atomic_load_explicit(&xsim_signal_linux, memory_order_relaxed);
    xsim_signal_written = call(1, 2, (long)buffer, at, 0, 0, 0);
    atomic_store_explicit(&xsim_signal_done, 1, memory_order_release);
#ifdef XSIM_SIGNAL_CONTEXT_TERMINATING
    xsim_signal_record_exit(211);
#endif
}
static int xsim_signal_record_prepare(void)
{
    xsim_linux_call_t call = dlsym((void *)(intptr_t)-2, "__linux_syscall");
    if (!call || !xsim_apple_image_uuid(call, "ada05cf3acfd380b8c1a3444bab7b1a4")) return 1;
    atomic_store_explicit(&xsim_signal_linux, call, memory_order_relaxed);
    return 0;
}
#endif
#endif
