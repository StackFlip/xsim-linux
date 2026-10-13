/* Real Mach right state and original failing exec behind an observation hook.
 * The hook does not fabricate a successful spawn or substitute a port. */
#include "spawn_ports.h"
#include "spawnattr.h"
#include <stdatomic.h>
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t),mach_port_get_refs(uint32_t,uint32_t,int,unsigned *);
extern int task_get_special_port(uint32_t,int,uint32_t *),task_set_special_port(uint32_t,int,uint32_t);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int printf(const char *,...),usleep(unsigned),execve(const char *,char *const *,char *const *);
extern int *__error(void);
extern char **environ;
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *),pthread_join(pthread_t,void **);
struct action {uint32_t type,mask,port,behavior,flavor;int32_t which;};
struct block {int32_t allocated,count;struct action action[2];};
struct desc {size_t as;void *attr;size_t fs;void *files;size_t ps;void *ports;};
static uint32_t expect;
static atomic_int calls,observed;
static atomic_int entered,finish;
static int concurrent;
static long actual_failure(int *pid,const char *path,const void *description,char **args,char **env)
{
    (void)pid;(void)description;uint32_t current=0;
    calls++;int error=task_get_special_port(mach_task_self_,4,&current);
    observed=!error&&current==expect;
    if(current)mach_port_deallocate(mach_task_self_,current);
    if(concurrent) {atomic_fetch_add(&entered,1);while(!atomic_load(&finish))usleep(1000);}
    int result=execve(path,args,env);
    return result<0?-*__error():-5;
}
static int current_is(uint32_t expected)
{
    uint32_t port=0;int r=task_get_special_port(mach_task_self_,4,&port),same=!r&&port==expected;
    if(port)mach_port_deallocate(mach_task_self_,port);return same;
}
static int refs(uint32_t port)
{unsigned n=0;return mach_port_get_refs(mach_task_self_,port,0,&n)||n!=1;}
static char *arguments[]={"missing",0};
static long invoke(struct desc *d)
{int pid=-1;return xsim_spawn_ports_invoke(actual_failure,&pid,"/xsim-missing-port-transaction-target",d,arguments,environ);}
struct worker {struct desc *description;long result;};
static void *run(void *opaque){struct worker *w=opaque;w->result=invoke(w->description);return 0;}
int main(void)
{
    uint32_t old=0,a=0,b=0,c=0;
    if(task_get_special_port(mach_task_self_,4,&old))return 1;
    uint32_t *ports[]={&a,&b,&c};for(int i=0;i<3;i++)if(mach_port_allocate(mach_task_self_,1,ports[i])||mach_port_insert_right(mach_task_self_,*ports[i],*ports[i],20))return 2;
    if(task_set_special_port(mach_task_self_,4,a))return 3;
    struct xsim_spawnattr_legacy attr={.flags=0x40};struct block block={.allocated=2,.count=2,.action={{.port=b,.which=4},{.port=c,.which=4}}};
    struct desc d={sizeof(attr),&attr,0,0,sizeof(block),&block};expect=c;
    long result=invoke(&d);
    printf("ordered_duplicate result=%ld observed_last=%d calls=%d restored=%d refs=%d,%d,%d\n",result,observed,calls,current_is(a),refs(a),refs(b),refs(c));
    if(result!=-2||!observed||calls!=1||!current_is(a)||refs(a)||refs(b)||refs(c))return 4;
    calls=observed=0;block.action[1].port=0xfffffff3U;result=invoke(&d);
    printf("trailing_invalid result=%ld calls=%d unchanged=%d refs=%d,%d,%d\n",result,calls,current_is(a),refs(a),refs(b),refs(c));
    if(result!=-22||calls||!current_is(a)||refs(a)||refs(b)||refs(c))return 5;
    block.count=1;d.ps=32;block.action[0].port=0;expect=0;result=invoke(&d);
    if(result!=-2||!observed||!current_is(a)||refs(a))return 6;
    block.action[0].port=b;block.action[0].type=1;calls=0;if(invoke(&d)!=-45||calls)return 7;
    block.action[0].type=0;block.action[0].port=UINT32_MAX;if(invoke(&d)!=-45||calls)return 8;
    block.action[0].port=b;d.ps=31;if(invoke(&d)!=-22||calls)return 9;
    d.ps=32;d.ports=(void *)1;if(invoke(&d)!=-14||calls)return 10;d.ports=&block;
    /* While the first actual application is held at its real exec boundary,
     * a second wrapper request must fail without applying or rolling back. */
    expect=b;concurrent=1;calls=observed=0;struct worker worker={&d,0};pthread_t thread;
    if(pthread_create(&thread,0,run,&worker))return 11;
    while(!atomic_load(&entered))usleep(1000);
    long second=invoke(&d);
    struct desc plain=d;plain.ps=0;plain.ports=0;
    long ordinary_blocked=invoke(&plain);
    int during=current_is(b);atomic_store(&finish,1);
    if(pthread_join(thread,0))return 12;
    printf("overlap result=%ld first=%ld during_first=%d calls=%d restored=%d refs=%d,%d,%d\n",second,worker.result,during,calls,current_is(a),refs(a),refs(b),refs(c));
    if(ordinary_blocked!=-16||second!=-16||worker.result!=-2||!during||calls!=1||!current_is(a)||refs(a)||refs(b)||refs(c))return 13;
    printf("action_holds_ordinary result=%ld\n",ordinary_blocked);
    atomic_store(&entered,0);atomic_store(&finish,0);calls=observed=0;expect=a;
    worker.description=&plain;worker.result=0;
    if(pthread_create(&thread,0,run,&worker))return 16;
    while(!atomic_load(&entered))usleep(1000);
    long action_blocked=invoke(&d);during=current_is(a);atomic_store(&finish,1);
    if(pthread_join(thread,0))return 17;
    printf("ordinary_holds_action result=%ld first=%ld unchanged=%d calls=%d refs=%d,%d,%d\n",action_blocked,worker.result,during,calls,refs(a),refs(b),refs(c));
    if(action_blocked!=-16||worker.result!=-2||!during||calls!=1||!current_is(a)||refs(a)||refs(b)||refs(c))return 18;
    atomic_store(&entered,0);atomic_store(&finish,0);calls=observed=0;
    struct worker shared[2]={{&plain,0},{&plain,0}};pthread_t threads[2];
    for(int i=0;i<2;i++)if(pthread_create(&threads[i],0,run,&shared[i]))return 19;
    for(unsigned i=0;i<5000&&atomic_load(&entered)!=2;i++)usleep(1000);
    int both=atomic_load(&entered)==2;atomic_store(&finish,1);
    for(int i=0;i<2;i++)if(pthread_join(threads[i],0))return 20;
    printf("parallel_ordinary both_entered=%d results=%ld,%ld calls=%d unchanged=%d refs=%d,%d,%d\n",both,shared[0].result,shared[1].result,(int)calls,current_is(a),refs(a),refs(b),refs(c));
    if(!both||shared[0].result!=-2||shared[1].result!=-2||calls!=2||!current_is(a)||refs(a)||refs(b)||refs(c))return 21;
    if(task_set_special_port(mach_task_self_,4,old))return 14;
    if(old)mach_port_deallocate(mach_task_self_,old);
    for(int i=0;i<3;i++)if(mach_port_destroy(mach_task_self_,*ports[i]))return 15;
    return 0;
}
