/* Drives the original libsystem_trace and libdispatch firehose client in the
 * platform-7 closure: one os_log tracepoint makes libdispatch create the
 * firehose buffer (mach_vm_map, then mach_make_memory_entry_64 at libdispatch
 * +0x29dae) and register it with whoever holds "com.apple.logd". The main is
 * ours; the memory-port code path is Apple's. Not a daemon-readiness claim.
 */
#include <stdint.h>
extern uint32_t mach_task_self_,bootstrap_port;
extern int bootstrap_look_up(uint32_t,const char *,uint32_t *);
extern int task_get_special_port(uint32_t,int,uint32_t *);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int printf(const char *,...),fflush(void *),getpid(void);
extern int usleep(unsigned int);
extern void _os_log_impl(void *,void *,uint8_t,const char *,uint8_t *,uint32_t);
extern struct mach_header_64 { uint32_t magic; } __dso_handle;
extern char _os_log_default;
int main(void)
{
    uint32_t logd=0,type=0,special=0,special_type=0;
    int looked=bootstrap_look_up(bootstrap_port,"com.apple.logd",&logd);
    int typed=looked?-1:mach_port_type(mach_task_self_,logd,&type);
    int got=task_get_special_port(mach_task_self_,4,&special);
    int special_typed=got?-1:mach_port_type(mach_task_self_,special,&special_type);
    printf("os_log_probe pid=%d bootstrap_port=%u logd_lookup=%#x port=%u type=%#x task_bootstrap_special=%d name=%u type=%#x\n",getpid(),bootstrap_port,looked,logd,typed?0xffffffffU:type,got,special,special_typed?0xffffffffU:special_type);fflush(0);
    if(looked&&!got&&special){
        /* Probe-side setup only: refresh the global exactly as mach_init does. */
        bootstrap_port=special;
        looked=bootstrap_look_up(bootstrap_port,"com.apple.logd",&logd);
        typed=looked?-1:mach_port_type(mach_task_self_,logd,&type);
        printf("os_log_probe refreshed_bootstrap_port=%u logd_lookup=%#x port=%u type=%#x\n",bootstrap_port,looked,logd,typed?0xffffffffU:type);fflush(0);
    }
    for(int i=0;i<3;i++){
        uint8_t buffer[2]={0,0};
        _os_log_impl(&__dso_handle,&_os_log_default,0,"xsim firehose memory-port probe tracepoint",buffer,sizeof(buffer));
        usleep(200000);
    }
    printf("os_log_probe tracepoints=3 survived_firehose_buffer_create=1\n");fflush(0);
    return 0;
}
