/* Instrument the real listener without changing its ownership or error paths. */
#include "../native/display/iosurface_export.h"
#include <stdint.h>
extern xsim_iosurface_ref IOSurfaceLookupFromMachPort(uint32_t);
extern uint32_t mach_task_self_;
extern int mach_port_names(uint32_t, uint32_t **, uint32_t *, uint32_t **, uint32_t *);
extern int vm_deallocate(uint32_t, uintptr_t, uintptr_t);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int printf(const char *, ...), fflush(void *);
static xsim_iosurface_ref measured_lookup(uint32_t port)
{
    static unsigned count;
    xsim_iosurface_ref result = IOSurfaceLookupFromMachPort(port);
    ++count;
    if (count == 1 || !(count % 500) || !result) {
        uint32_t *names = 0, *types = 0, n = 0, t = 0, kind = 0;
        int status = mach_port_names(mach_task_self_, &names, &n, &types, &t);
        int type_result = mach_port_type(mach_task_self_, port, &kind);
        printf("lookup_sample count=%u success=%d port=%u type_result=%d type=0x%x names_result=%d names=%u\n",
               count, !!result, port, type_result, kind, status, n); fflush(0);
        if (!status) {
            vm_deallocate(mach_task_self_, (uintptr_t)names, n * 4);
            vm_deallocate(mach_task_self_, (uintptr_t)types, t * 4);
        }
    }
    return result;
}
#define IOSurfaceLookupFromMachPort measured_lookup
#include "../native/display/sfb_listener.c"
