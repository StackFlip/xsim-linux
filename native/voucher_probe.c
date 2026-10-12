/* Verify clear dispatches to the callback registered in the real host kernel. */
#include <stdint.h>

struct voucher_functions {
    unsigned long version;
    int (*set)(void *);
    void (*clear)(void *);
    void *(*adopt)(void *);
    void (*revert)(void *);
};

extern int __libkernel_voucher_init(struct voucher_functions *);
extern void voucher_mach_msg_clear(void *);
extern int printf(const char *,...);
static int cleared;

static void clear_callback(void *message) {
    *(uint32_t *)message=0x12345678;
    cleared++;
}

int main(void) {
    struct voucher_functions functions={.version=1,.clear=clear_callback};
    int result=__libkernel_voucher_init(&functions);
    uint32_t message=0;
    voucher_mach_msg_clear(&message);
    printf("register=%d clear_calls=%d message=%x\n",result,cleared,message);
    int failed=result || cleared!=1 || message!=0x12345678;
    functions.clear=0;
    result=__libkernel_voucher_init(&functions);
    voucher_mach_msg_clear(&message);
    printf("empty_register=%d clear_calls=%d\n",result,cleared);
    return failed || result || cleared!=1 ? 1 : 0;
}
