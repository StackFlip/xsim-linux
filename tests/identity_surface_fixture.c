/* Native-host bindings for testing the same surface exporter used by SFB. */
#include <stdint.h>
#include <stddef.h>
struct surface { unsigned long width, height, stride; uint32_t format; unsigned char *pixels; };
int lock_result, unlock_result, lock_count, unlock_count, write_failure;
int write_count, write_failure_after;
int IOSurfaceLock(const struct surface *s, uint32_t options, uint32_t *seed)
{ (void)s; (void)options; ++lock_count; *seed = 7; return lock_result; }
int IOSurfaceUnlock(const struct surface *s, uint32_t options, uint32_t *seed)
{ (void)s; (void)options; (void)seed; ++unlock_count; return unlock_result; }
unsigned long IOSurfaceGetWidth(const struct surface *s) { return s->width; }
unsigned long IOSurfaceGetHeight(const struct surface *s) { return s->height; }
unsigned long IOSurfaceGetBytesPerRow(const struct surface *s) { return s->stride; }
uint32_t IOSurfaceGetPixelFormat(const struct surface *s) { return s->format; }
void *IOSurfaceGetBaseAddress(const struct surface *s) { return s->pixels; }
long write(int fd, const void *p, unsigned long size)
{
    (void)fd; (void)p;
    ++write_count;
    return write_failure || (write_failure_after && write_count > write_failure_after) ? -1 : (long)size;
}
int *__error(void) { static int error = 5; return &error; }
