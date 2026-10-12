#include <stddef.h>
#include <stdint.h>
extern int printf(const char *, ...);
extern int *__error(void);
extern void *os_channel_attr_create(void);
extern void os_channel_attr_destroy(void *);
extern int os_channel_attr_get(void *, int, uint64_t *);
extern int os_channel_attr_set(void *, int, uint64_t);
extern void *os_channel_create(const uint8_t *, uint32_t);
extern int os_channel_advance_slot(void *, const void *);
int main(void)
{
    void *attribute = os_channel_attr_create();
    uint64_t value = 999;
    if (!attribute || os_channel_attr_get(attribute, 7, &value) || value != 1) return 1;
    if (os_channel_attr_set(attribute, 10, UINT64_MAX) ||
        os_channel_attr_get(attribute, 10, &value) || value != UINT32_MAX) return 1;
    if (os_channel_attr_set(attribute, 11, 2) != 22 ||
        os_channel_attr_get(attribute, 11, &value) || value) return 1;
    if (os_channel_attr_set(attribute, 0, 1) != 45) return 1;
    os_channel_attr_destroy(attribute);
    uint8_t uuid[16] = {0};
    void *channel = os_channel_create(uuid, 0);
    printf("attribute_allocate_set_get_free=ok channel_create=%p errno=%d expected=null,45\n",
           channel, *__error());
    if (channel || *__error() != 45 || os_channel_advance_slot(NULL, NULL) != 45) return 1;
    return 0;
}
