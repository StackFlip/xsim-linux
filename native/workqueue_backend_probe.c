/* Check real Linux-backed kqueue and Mach notification before advertising a
 * modern pthread workqueue event backend. No feature bitmap is changed. */
#include "mach_msg2.h"
#include <stdint.h>
extern int printf(const char *,...);
extern int pipe(int *);
extern int close(int);
extern long write(int,const void *,unsigned long);
extern long read(int,void *,unsigned long);
extern int *__error(void);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_destroy(uint32_t,uint32_t);
struct timespec { long sec,nsec; };
struct event64 { uint64_t ident; int16_t filter; uint16_t flags; uint32_t fflags; int64_t data; uint64_t udata,ext[2]; };
extern int kqueue(void);
extern int kevent64(int,const struct event64 *,int,struct event64 *,int,unsigned int,const struct timespec *);
static uint64_t pack(uint32_t low,uint32_t high) { return low|((uint64_t)high<<32); }
int main(void)
{
    int descriptor=kqueue(), pair[2];
    printf("kqueue=%d errno=%d\n",descriptor,*__error());
    if (descriptor<0 || pipe(pair)) return 1;
    struct event64 change={.ident=pair[0],.filter=-1,.flags=1|0x20,.udata=0x1234},event={0};
    if (kevent64(descriptor,&change,1,0,0,0,0)) return 2;
    if (write(pair[1],"X",1)!=1) return 3;
    struct timespec timeout={1,0};
    int result=kevent64(descriptor,0,0,&event,1,0,&timeout);
    printf("pipe_event=%d filter=%d ident=%llu data=%lld udata=%llx errno=%d\n",result,event.filter,(unsigned long long)event.ident,(long long)event.data,(unsigned long long)event.udata,*__error());
    if (result!=1 || event.filter!=-1 || event.ident!=(uint64_t)pair[0] || event.udata!=0x1234) return 4;
    char value=0;if (read(pair[0],&value,1)!=1 || value!='X') return 5;
    close(pair[0]);close(pair[1]);
    uint32_t port=0;
    if (mach_port_allocate(mach_task_self_,1,&port) || mach_port_insert_right(mach_task_self_,port,port,20)) return 6;
    unsigned char received[256]={0};
    change=(struct event64){.ident=port,.filter=-8,.flags=1|0x20,.fflags=2|4,.udata=0x5678,.ext={(uintptr_t)received,sizeof(received)}};
    result=kevent64(descriptor,&change,1,0,0,0,0);
    printf("mach_register=%d errno=%d\n",result,*__error());
    if (result) return 7;
    struct { struct xsim_mach_header header; uint32_t value; } message={.value=0xabcdef01};
    result=mach_msg2_internal(&message,1|(4ULL<<32),pack(19,sizeof(message)),pack(port,0),pack(0,987),0,0,0);
    printf("mach_send=%d\n",result);if (result) return 8;
    event=(struct event64){0};
    result=kevent64(descriptor,0,0,&event,1,0,&timeout);
    struct xsim_mach_header *header=(void*)received;
    printf("mach_event=%d filter=%d data=%lld ext0=%llx ext1=%llu id=%d payload=%x errno=%d\n",result,event.filter,(long long)event.data,(unsigned long long)event.ext[0],(unsigned long long)event.ext[1],header->id,*(uint32_t *)(received+sizeof(*header)),*__error());
    int failed=result!=1 || event.filter!=-8 || event.udata!=0x5678 || header->id!=987 || *(uint32_t *)(received+sizeof(*header))!=0xabcdef01;
    close(descriptor);result=mach_port_destroy(mach_task_self_,port);
    printf("destroy=%d\n",result);
    return failed || result ? 9:0;
}
