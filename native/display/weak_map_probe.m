/* Verify zeroing of the same map configurations used by Apple's SFB. */
#include <stdint.h>
@interface NSObject { Class isa; }
+ (id)alloc;
- (id)init;
- (oneway void)release;
@end
@interface NSMapTable : NSObject
- (id)initWithKeyOptions:(unsigned long)keys valueOptions:(unsigned long)values
                capacity:(unsigned long)capacity;
- (void)setObject:(id)object forKey:(id)key;
- (id)objectForKey:(id)key;
@end
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern const void *CFDictionaryCreateMutable(const void *, long, const void *, const void *);
extern void CFRelease(const void *);
extern int printf(const char *, ...);
extern unsigned long _CFRuntimeRegisterClass(const void *);
extern const void *_CFRuntimeCreateInstance(const void *, unsigned long, long, const char *);
extern unsigned char _CFIsDeallocating(const void *);
struct CFRuntimeClass {
    long version; const char *name;
    void *init, *copy;
    void (*finalize)(const void *);
    void *equal, *hash, *format, *debug, *reclaim, *refcount;
    uintptr_t alignment;
};
static NSMapTable *finalizerMap;
static int finalizerCalled, finalizerSawLiveWeak;
static void finalizeCustomCF(const void *cf)
{
    finalizerCalled = 1;
    finalizerSawLiveWeak = [finalizerMap objectForKey:(id)(uintptr_t)3] != (id)0;
    printf("Registered CF finalizer: deallocating=%u weak-live=%d\n",
           _CFIsDeallocating(cf), finalizerSawLiveWeak);
}
static const struct CFRuntimeClass cfClass = { .name = "XsimWeakMapProbe",
    .finalize = finalizeCustomCF };

int main(void)
{
    void *pool = objc_autoreleasePoolPush();
    NSMapTable *map = [[NSMapTable alloc] initWithKeyOptions:0x502 valueOptions:0x205 capacity:2];
    id object = [[NSObject alloc] init];
    [map setObject:object forKey:(id)(uintptr_t)1];
    void *inner = objc_autoreleasePoolPush();
    if ([map objectForKey:(id)(uintptr_t)1] != object) return 2;
    objc_autoreleasePoolPop(inner);
    [object release];
    if ([map objectForKey:(id)(uintptr_t)1]) return 3;
    printf("Objective-C weak map zeroed after deallocation\n");
    const void *cf = CFDictionaryCreateMutable(0, 0, 0, 0);
    [map setObject:(id)cf forKey:(id)(uintptr_t)2];
    inner = objc_autoreleasePoolPush();
    if ([map objectForKey:(id)(uintptr_t)2] != (id)cf) return 4;
    objc_autoreleasePoolPop(inner);
    CFRelease(cf);
    if ([map objectForKey:(id)(uintptr_t)2]) return 5;
    printf("CoreFoundation weak map zeroed after deallocation\n");
    finalizerMap = map;
    unsigned long type = _CFRuntimeRegisterClass(&cfClass);
    cf = _CFRuntimeCreateInstance(0, type, 0, 0);
    if (!cf) return 6;
    [map setObject:(id)cf forKey:(id)(uintptr_t)3];
    inner = objc_autoreleasePoolPush();
    if ([map objectForKey:(id)(uintptr_t)3] != (id)cf) return 7;
    objc_autoreleasePoolPop(inner);
    CFRelease(cf);
    if (!finalizerCalled || finalizerSawLiveWeak || [map objectForKey:(id)(uintptr_t)3]) return 8;
    printf("Registered CF weak lookup is nil during finalization\n");
    [map release];
    objc_autoreleasePoolPop(pool);
    return 0;
}
