/* Fixture-only transparent public kevent_id interposer. */
#include "workloop.h"
extern void *dlsym(void *,const char *);
extern int printf(const char *,...),fflush(void *);
typedef int (*fn)(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
static int trace_kevent(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
struct interpose {fn replacement,original;};
__attribute__((used,section("__DATA,__interpose"))) static const struct interpose interpose={trace_kevent,kevent_id};
static int trace_kevent(uint64_t id,const struct xsim_kevent_qos *changes,int nc,struct xsim_kevent_qos *events,int ne,void *data,unsigned long *available,unsigned int flags)
{
    fn real=((const volatile struct interpose *)&interpose)->original;
    static unsigned int seen;int record=__atomic_fetch_add(&seen,1,__ATOMIC_RELAXED)<80;
    for(int i=0;record && i<nc;i++)if(changes[i].filter==-17)printf("WL_ENTER id=%llx ident=%llx flags=%x fflags=%x qos=%x ext=%llx,%llx,%llx,%llx\n",(unsigned long long)id,(unsigned long long)changes[i].ident,changes[i].flags,changes[i].fflags,changes[i].qos,(unsigned long long)changes[i].ext[0],(unsigned long long)changes[i].ext[1],(unsigned long long)changes[i].ext[2],(unsigned long long)changes[i].ext[3]);
    fflush(0);int result=real(id,changes,nc,events,ne,data,available,flags);
    for(int i=0;i<result;i++)if(events[i].filter==-17)printf("WL_RETURN id=%llx flags=%x fflags=%x data=%lld\n",(unsigned long long)id,events[i].flags,events[i].fflags,(long long)events[i].data);
    fflush(0);return result;
}
