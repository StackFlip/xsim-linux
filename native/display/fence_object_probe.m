/* Reproduce Apple's fence block ownership around a real Mach send-dead source. */
#include <stdint.h>
@interface NSObject { Class isa; }
+ (id)alloc;
- (id)init;
- (id)retain;
- (oneway void)release;
- (void)dealloc;
@end
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_mod_refs(uint32_t, uint32_t, int, int);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern const unsigned char _dispatch_source_type_mach_send;
extern void *dispatch_source_create(const void *, uintptr_t, unsigned long, void *);
extern void dispatch_source_set_event_handler(void *, void (^)(void));
extern void dispatch_source_set_cancel_handler(void *, void (^)(void));
extern void dispatch_source_cancel(void *);
extern void dispatch_activate(void *);
extern void *dispatch_group_create(void);
extern void dispatch_group_enter(void *);
extern void dispatch_group_leave(void *);
extern long dispatch_group_wait(void *, uint64_t);
extern uint64_t dispatch_time(uint64_t, int64_t);
extern void dispatch_release(void *);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern int printf(const char *, ...);
static void *retired;
@interface XsimFenceLifetime : NSObject @end
@implementation XsimFenceLifetime
- (void)dealloc {
    printf("Fence object deallocated after cancellation\n");
    dispatch_group_leave(retired);
    [super dealloc];
}
@end

int main(void)
{
    void *pool = objc_autoreleasePoolPush();
    uint32_t port;
    if (mach_port_allocate(mach_task_self_, 1, &port) ||
        mach_port_insert_right(mach_task_self_, port, port, 20)) return 2;
    void *dead = dispatch_group_create(); retired = dispatch_group_create();
    dispatch_group_enter(dead); dispatch_group_enter(retired);
    void *source = dispatch_source_create(&_dispatch_source_type_mach_send, port, 1, 0);
    XsimFenceLifetime *object = [[XsimFenceLifetime alloc] init];
    [object retain]; /* Apple's additional ownership until cancellation. */
    dispatch_source_set_event_handler(source, ^{
        dispatch_group_leave(dead);
        dispatch_source_cancel(source);
    });
    dispatch_source_set_cancel_handler(source, ^{
        printf("Object cancel handler entered\n");
        [object release];
    });
    dispatch_activate(source);
    [object release];
    if (mach_port_mod_refs(mach_task_self_, port, 1, -1)) return 4;
    if (dispatch_group_wait(dead, dispatch_time(0, 2000000000))) return 5;
    if (dispatch_group_wait(retired, dispatch_time(0, 2000000000))) return 6;
    mach_port_deallocate(mach_task_self_, port);
    dispatch_release(source); dispatch_release(dead); dispatch_release(retired);
    objc_autoreleasePoolPop(pool);
    return 0;
}
