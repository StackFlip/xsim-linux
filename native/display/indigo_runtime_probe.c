/* Decode real Mach-delivered Indigo data using the original SimulatorHID
 * function and original IOHIDEvent classes. This does not dispatch to apps. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
#include "indigo_wire.h"
#include "input_protocol.h"
extern void *dlopen(const char *,int), *dlsym(void *,const char *);
extern const char *dlerror(void);
extern int printf(const char *,...), fflush(void *);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t,int,uint32_t *), mach_port_allocate(uint32_t,int,uint32_t *);
extern int mach_port_deallocate(uint32_t,uint32_t), mach_port_destroy(uint32_t,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern void mach_msg_destroy(void *), CFRelease(const void *);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern long strtol(const char *,char **,int);

int main(int argc,char **argv)
{
    if(argc<3 || argc>4) { printf("Usage: indigo-runtime-probe <original-platform7-SimulatorHID> <original-IOKit> [live-event-count]\n"); return 2; }
    long count=argc==4?strtol(argv[3],0,10):3;
    if(count<1 || count>1000000) return 2;
    printf("Original SimulatorHID decoder component entered main; application input=false\n"); fflush(0);
    void *pool = objc_autoreleasePoolPush();
    void *hid = dlopen(argv[1],2), *io = dlopen(argv[2],2);
    void *class = hid ? dlsym(hid,"OBJC_CLASS_$_SimHIDSystem") : 0;
    unsigned (*type)(const void *) = io ? dlsym(io,"IOHIDEventGetType") : 0;
    long (*integer)(const void *,uint32_t) = io ? dlsym(io,"IOHIDEventGetIntegerValue") : 0;
    double (*floating)(const void *,uint32_t) = io ? dlsym(io,"IOHIDEventGetFloatValue") : 0;
    uint64_t (*timestamp)(const void *) = io ? dlsym(io,"IOHIDEventGetTimeStamp") : 0;
    if(!class || !type || !integer || !floating || !timestamp ||
       !xsim_apple_image_uuid(class,"61c8520fd96231dea5c480bcd7a4efc4") ||
       !xsim_apple_image_uuid(type,"1bf481cdb4ff359bbeeee9ec17c6ef3c")) {
        printf("Original SimulatorHID/IOKit UUID check failed: %s\n",dlerror()); return 3;
    }
    struct xsim_dl_info info = {0}; dladdr(class,&info);
    const unsigned char *entry = (const unsigned char *)info.base+0x5e3c;
    static const unsigned char gate[] = {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x48,0x81,0xec,0xd8,1,0,0,0x48,0x89,0xfb};
    for(unsigned i=0;i<sizeof(gate);++i) if(entry[i]!=gate[i]) return 3;
    void *(*decode)(unsigned char *) = (void *)entry;
    const unsigned char *target_entry=(const unsigned char *)info.base+0x8240;
    static const unsigned char target_gate[]={0x55,0x48,0x89,0xe5,0x48,0x85,0xff,0x74,0x4e,0x8b,0x0f,0xb8,0x2c,0,0,0};
    for(unsigned i=0;i<sizeof(target_gate);++i) if(target_entry[i]!=target_gate[i]) return 3;
    unsigned (*original_target)(const unsigned char *)=(void *)target_entry;
    printf("Original SimulatorHID UUID and decoder0x5e3c bytes verified; original IOKit UUID verified\n"); fflush(0);
    uint32_t bootstrap=0,registration=0,events=0;
    int bootstrap_result=task_get_special_port(mach_task_self_,4,&bootstrap);
    printf("Original Indigo task bootstrap: result=%d port=%u\n",bootstrap_result,bootstrap); fflush(0);
    if(bootstrap_result || !bootstrap) return 4;
    int result=xsim_bootstrap_legacy_lookup(bootstrap,"IndigoHIDRegistrationPort",&registration);
    printf("Original Indigo host service lookup: result=%d port=%u\n",result,registration); fflush(0);
    mach_port_deallocate(mach_task_self_,bootstrap);
    if(result || mach_port_allocate(mach_task_self_,1,&events)) return 4;
    unsigned char bytes[512] __attribute__((aligned(8))) = {0};
    xsim_write_u32(bytes,0x1413); xsim_write_u32(bytes+4,24);
    xsim_write_u32(bytes+8,registration); xsim_write_u32(bytes+12,events);
    result=mach_msg(bytes,1|0x10,24,0,0,5000,0);
    mach_port_deallocate(mach_task_self_,registration);
    if(result) return 5;
    for(long i=0;i<count;++i) {
        result=mach_msg(bytes,2|0x100,0,sizeof(bytes),events,10000,0);
        if(result) { printf("Indigo runtime receive failed: %x\n",result); return 6; }
        uint32_t size=xsim_read_u32(bytes+4),stride=xsim_read_u32(bytes+24);
        uint8_t records=bytes[28];
        int keyboard=records==1;
        if(stride!=160 || (records!=1 && records!=2) || size!=(keyboard?192u:352u) ||
           xsim_read_u32(bytes)&0x80000000u) { mach_msg_destroy(bytes); return 6; }
        if(argc==3 && records!=(i<2?1:2)) return 6;
        for(unsigned record=0;record<records;++record) {
            unsigned char *data=bytes+32+record*stride;
            unsigned target=original_target(data);
            if(target!=(keyboard?XSIM_INDIGO_KEYBOARD_TARGET:XSIM_INDIGO_MAIN_SCREEN_TARGET)) return 7;
            uint64_t time=xsim_read_u64(data+4);
            void *event=decode(data);
            if(!event || type(event)!=(keyboard?3u:11u) || timestamp(event)!=time) return 7;
            if(keyboard) {
                uint32_t page=xsim_read_u32(data+36),usage=xsim_read_u32(data+28),down=xsim_read_u32(data+20)&1;
                if(integer(event,0x30000)!=page || integer(event,0x30001)!=usage || integer(event,0x30002)!=down) return 7;
                if(argc==3 && (page!=7 || usage!=4 || down!=(i==0))) return 7;
                printf("Original Indigo decoder keyboard: page%u usage%u down=%u timestamp retained\n",page,usage,down);
            } else {
                double x=floating(event,0xb0000),y=floating(event,0xb0001);
                double expectedX=xsim_input_double(data+28),expectedY=xsim_input_double(data+36);
                uint32_t range=xsim_read_u32(data+68),touch=xsim_read_u32(data+72);
                if(x!=expectedX || y!=expectedY || integer(event,0xb0008)!=range || integer(event,0xb0009)!=touch) {
                    printf("Original Indigo touch mismatch: x=%f y=%f range=%ld touch=%ld\n",x,y,integer(event,0xb0008),integer(event,0xb0009)); return 7;
                }
                if(argc==3 && (x!=0.25 || y!=0.75 || range!=1 || touch!=1)) return 7;
                if(argc==3) printf("Original Indigo decoder touch: record%u x0.25 y0.75 range1 touch1\n",record);
                else printf("Original Indigo decoder live touch: record%u x=%f y=%f range=%u touch=%u timestamp retained\n",record,x,y,range,touch);
            }
            CFRelease(event); fflush(0);
        }
        printf("Original Indigo target selection: %s target=%u\n",keyboard?"keyboard":"touch",
               original_target(bytes+32)); fflush(0);
        mach_msg_destroy(bytes);
    }
    mach_port_destroy(mach_task_self_,events);
    objc_autoreleasePoolPop(pool);
    printf("Original Indigo Mach transport/decoder cleanup completed; application input=false\n"); fflush(0);
    return 0;
}
