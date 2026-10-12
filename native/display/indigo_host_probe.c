/* Host component check of the actual legacy Indigo registration/send rights. */
#include "indigo_wire.h"
#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_, bootstrap_port;
extern int mach_port_allocate(uint32_t, int, uint32_t *), mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_deallocate(uint32_t,uint32_t), mach_port_destroy(uint32_t,uint32_t);
extern int bootstrap_register(uint32_t,const char *,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern void mach_msg_destroy(void *);
extern uint64_t mach_absolute_time(void);
extern int printf(const char *,...), fflush(void *);

int main(void)
{
    uint32_t listener = 0;
    if (mach_port_allocate(mach_task_self_,1,&listener) || mach_port_insert_right(mach_task_self_,listener,listener,20)) return 2;
    uint32_t context = 0;
    int registration = xsim_bootstrap_legacy_user_context(bootstrap_port, &context);
    if (!registration) registration = bootstrap_register(context,"IndigoHIDRegistrationPort",listener);
    if (context) mach_port_deallocate(mach_task_self_, context);
    if (registration) return 2;
    printf("Indigo real registration listener ready; actual HID-system delivery=false\n"); fflush(0);
    unsigned char message[512] __attribute__((aligned(8))) = {0};
    int result = mach_msg(message, 2|0x100,0,sizeof(message),listener,30000,0);
    if (result) { printf("Indigo registration receive failed: %x\n",result); return 3; }
    uint32_t port = xsim_read_u32(message + 8);
    if (xsim_read_u32(message + 4) != 24 || !port || xsim_read_u32(message + 20) ||
        (xsim_read_u32(message)&0xff) != 17 || (xsim_read_u32(message)&0x80000000u)) {
        mach_msg_destroy(message); return 4;
    }
    printf("Indigo original24-byte handshake produced real guest send right%u\n",port); fflush(0);
    for (unsigned i=0;i<3;++i) {
        uint64_t time = mach_absolute_time();
        if (i<2) xsim_indigo_keyboard(message,port,time,7,4,i==0);
        else xsim_indigo_touch(message,port,time,0.25,0.75,1,0);
        uint32_t size = i<2 ? XSIM_INDIGO_KEYBOARD_SIZE : XSIM_INDIGO_TOUCH_SIZE;
        result = mach_msg(message,1|0x10,size,0,0,5000,0);
        if (result) { printf("Indigo event send failed: %x\n",result); return 5; }
        printf("Indigo actual Mach event delivered: index=%u bytes=%u\n",i,size); fflush(0);
    }
    mach_port_deallocate(mach_task_self_,port);
    mach_port_destroy(mach_task_self_,listener);
    return 0;
}
