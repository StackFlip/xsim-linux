/* Reconstruct launchd_sim's App trampoline attributes; never exec a child. */
#include <stdint.h>
extern int printf(const char *, ...);
extern int posix_spawnattr_init(void *), posix_spawnattr_destroy(void *);
extern int posix_spawnattr_setflags(void *, short);
extern int posix_spawnattr_setprocesstype_np(void *, int);
extern int posix_spawnattr_setsigdefault(void *, const uint32_t *);
extern int posix_spawnattr_setsigmask(void *, const uint32_t *);
extern int posix_spawnattr_set_importancewatch_port_np(void *, int, uint32_t *);
extern int posix_spawn(int *, const char *, const void *, const void *, char *const *, char *const *);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_destroy(uint32_t, uint32_t);
int main(void) {
    uint32_t port=0, mask=0, defaults=UINT32_MAX;
    if (mach_port_allocate(mach_task_self_,1,&port) ||
        mach_port_insert_right(mach_task_self_,port,port,20)) return 1;
    int failed=0;
    for (int watched=0;watched<2;watched++) {
        void *attr=0;
        if (posix_spawnattr_init(&attr) || posix_spawnattr_setflags(&attr,0x400c) ||
            posix_spawnattr_setprocesstype_np(&attr,0x100) ||
            posix_spawnattr_setsigdefault(&attr,&defaults) ||
            posix_spawnattr_setsigmask(&attr,&mask) ||
            posix_spawnattr_set_importancewatch_port_np(&attr,watched,&port)) return 2;
        char *argv[]={"/xsim-systemstatus-spawn-missing",0}, *env[]={0};
        int pid=717;
        int result=posix_spawn(&pid,argv[0],0,&attr,argv,env);
        printf("apptype=0x100 flags=0x400c watches=%d result=%d pid=%d\n",watched,result,pid);
        if (result!=(watched?45:2) || (watched && pid!=717)) failed=1;
        if (posix_spawnattr_destroy(&attr)) return 3;
    }
    if (mach_port_destroy(mach_task_self_,port)) return 4;
    return failed;
}
