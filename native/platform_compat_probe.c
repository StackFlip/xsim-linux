#include "platform_compat.h"
extern int printf(const char *, ...);
int main(void)
{
    uint64_t words[9] = {0};
    if (_platform_memcmp_zero_aligned8(NULL, 0) ||
        _platform_memcmp_zero_aligned8(words, sizeof(words))) return 1;
    for (unsigned int index = 0; index < 9; index++) {
        words[index] = (uint64_t)1 << (index * 7);
        if (_platform_memcmp_zero_aligned8(words, sizeof(words)) != 1) return 1;
        words[index] = 0;
    }
    const char *apple[] = {"unrelated=1", "security_config=0x0", NULL};
    xsim_platform_config_init(apple);
    if (os_security_config_get()) return 1;
    _os_log_simple(NULL, NULL, NULL, 0, 16, "xsim.probe", "value=%d text=%s", 42, "readback");
    printf("zero_compare=ok security_config=none_requested log_sink=stderr\n");
    return 0;
}
