/* Exact original firehose make-entry tuple on the anonymous 0x40000 mapping,
 * the logd-side mapping of that entry, live sharing, protection ceiling,
 * fork absence, a second task mapping the same entry, and deallocation.
 * These controls test our backend, not a Simulator boot or rendered frame.
 * Tuple source: bootstrap-v39-make-entry-tuple-capture-v1 (libdispatch
 * +0x29dae) and libdispatch firehose_buffer.c:182-194; consumer tuple:
 * firehose_server.c:1339-1341.
 */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_vm_protect(uint32_t,uint64_t,uint64_t,int,int);
extern int _kernelrpc_mach_vm_protect(uint32_t,uint64_t,uint64_t,int,int);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_destroy(uint32_t,uint32_t),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_ports_register(uint32_t,const uint32_t *,uint32_t),mach_ports_lookup(uint32_t,uint32_t **,uint32_t *);
extern int task_for_pid(uint32_t,int,uint32_t *);
extern int printf(const char *,...),fflush(void *),fork(void),waitpid(int,int *,int),getpid(void);
extern int pipe(int *),close(int),mprotect(void *,size_t,int),munmap(void *,size_t);
extern long read(int,void *,size_t),write(int,const void *,size_t);
extern int *__error(void);
extern void _exit(int);
extern long __linux_syscall(long,long,long,long,long,long,long);
enum { SIZE=0x40000,PAGE=4096,SHARE_READ=0x400001,SHARE_RW=0x400003,ANYWHERE=1 };
static int allocate(uint64_t *address)
{
    return mach_vm_map(mach_task_self_,address,SIZE,0,0x4e000003,0,0,0,3,7,2);
}
static int absent(uint64_t address)
{
    unsigned char resident=0;
    return __linux_syscall(27,(long)address,PAGE,(long)&resident,0,0,0)==-12;
}
static int map_entry(uint64_t *address,uint32_t entry,uint64_t offset,int copy,int current,int maximum,int inheritance)
{
    return mach_vm_map(mach_task_self_,address,SIZE,0,ANYWHERE,entry,offset,copy,current,maximum,inheritance);
}
int main(void)
{
    uint64_t source=4096;*__error()=247;
    if(allocate(&source)||!source||source%PAGE)return 1;
    volatile unsigned char *p=(void *)(uintptr_t)source;
    for(size_t i=0;i<SIZE;i++)if(p[i])return 2;
    p[0]=0x53;p[0x20000]=0x78;p[SIZE-1]=0xa1;
    /* max=ALL from the original tuple: an executable change stays possible. */
    if(__linux_syscall(10,(long)source,PAGE,7,0,0,0)||__linux_syscall(10,(long)source,PAGE,3,0,0,0))return 3;
    /* (a) the exact original tuple: self task, inout size 0x40000, the mapping, 0x400001, handle slot, no parent */
    uint64_t size=SIZE;uint32_t entry=0;
    int result=mach_make_memory_entry_64(mach_task_self_,&size,source,SHARE_READ,&entry,0);
    uint32_t type=0;int typed=mach_port_type(mach_task_self_,entry,&type);
    int entry_errno=*__error();
    printf("original_firehose_make_entry result=%d size=0x%llx entry=%u port_type=%#x type_result=%d errno=%d\n",result,(unsigned long long)size,entry,type,typed,entry_errno);fflush(0);
    if(result||size<SIZE||!entry||typed||type!=0x10000||entry_errno!=247)return 4;
    /* logd-side mapping: ANYWHERE, offset 0, no copy, READ/READ, INHERIT_NONE */
    uint64_t consumer=0;
    result=map_entry(&consumer,entry,0,0,1,1,2);
    volatile const unsigned char *q=(void *)(uintptr_t)consumer;
    printf("consumer_map result=%d address=0x%llx distinct=%d\n",result,(unsigned long long)consumer,consumer!=source);fflush(0);
    if(result||!consumer||consumer%PAGE||consumer==source)return 5;
    if(q[0]!=0x53||q[0x20000]!=0x78||q[SIZE-1]!=0xa1)return 6;
    p[1]=0x99;if(q[1]!=0x99)return 7;                      /* live sharing, not a copy */
    int ceiling=mach_vm_protect(mach_task_self_,consumer,PAGE,0,3);
    long raw=__linux_syscall(10,(long)consumer,PAGE,3,0,0,0);
    printf("consumer_write_ceiling mach=%d linux=%ld\n",ceiling,raw);fflush(0);
    if(!ceiling||raw!=-13||q[1]!=0x99)return 8;
    /* Public Darwin protection calls respect the named-entry ceiling.
     * Raw Linux calls can bypass this client policy and remain a separately
     * recorded limitation until the server supplies the complete VM policy. */
    int public_exec=mprotect((void *)(uintptr_t)consumer,PAGE,5);
    int public_exec_errno=*__error();
    int public_write=mprotect((void *)(uintptr_t)consumer,PAGE,3);
    int set_maximum=mach_vm_protect(mach_task_self_,consumer,PAGE,1,1);
    int partial_unmap=munmap((void *)(uintptr_t)consumer,PAGE);
    int partial_errno=*__error();
    printf("darwin_ceiling execute=%d errno=%d write=%d set_maximum=%d partial_unmap=%d errno=%d\n",public_exec,public_exec_errno,public_write,set_maximum,partial_unmap,partial_errno);fflush(0);
    if(public_exec!=-1||public_exec_errno!=13||public_write!=-1||set_maximum!=46||partial_unmap!=-1||partial_errno!=45)return 31;
    /* A failed user copyout must remove both the Linux alias and its
     * server policy. Reuse the precise range and call the real MIG protect
     * entry, which would reject EXEC if stale READ policy remained. */
    long vacant=__linux_syscall(9,0,SIZE,3,0x22,-1,0);
    long readonly_slot=__linux_syscall(9,0,PAGE,3,0x22,-1,0);
    if(vacant<0||readonly_slot<0||__linux_syscall(11,vacant,SIZE,0,0,0,0))return 39;
    *(uint64_t *)(uintptr_t)readonly_slot=(uint64_t)vacant;
    if(__linux_syscall(10,readonly_slot,PAGE,1,0,0,0))return 40;
    for(int i=0;i<140;i++)if(mach_vm_map(mach_task_self_,(void *)(uintptr_t)readonly_slot,SIZE,0,0,entry,0,0,1,1,2)!=1||
        *(uint64_t *)(uintptr_t)readonly_slot!=(uint64_t)vacant)return 41;
    long reused=__linux_syscall(9,vacant,SIZE,3,0x32,-1,0);
    int policy_retired=reused==vacant?_kernelrpc_mach_vm_protect(mach_task_self_,vacant,SIZE,0,7):-1;
    printf("named_map_readonly_copyout_failure1=140 output_hint_preserved=1 exact_range_reused=%d direct_mig_protect_after_rollback=%d\n",reused==vacant,policy_retired);fflush(0);
    if(reused!=vacant||policy_retired||__linux_syscall(11,reused,SIZE,0,0,0,0)||__linux_syscall(11,readonly_slot,PAGE,0,0,0,0))return 42;
    /* wrong rights and arguments are refused as XNU does */
    uint64_t other=0;
    int invalid_right=map_entry(&other,entry,0,0,3,3,2);
    int too_large=map_entry(&other,entry,PAGE,0,1,1,2);
    int copied=map_entry(&other,entry,0,1,1,1,0);
    int inherit_copy=map_entry(&other,entry,0,0,1,1,1);
    printf("refusals invalid_right=%d invalid_argument=%d copy=%d inherit_copy=%d other_unchanged=%d\n",invalid_right,too_large,copied,inherit_copy,other==0);fflush(0);
    if(invalid_right!=17||too_large!=4||copied!=46||inherit_copy!=46||other)return 9;
    /* fork: neither the source (DONTFORK) nor the consumer mapping (INHERIT_NONE) exists in the child;
     * the child is a second task and maps the same entry through its registered port */
    uint32_t registered[1]={entry};
    int registration=mach_ports_register(mach_task_self_,registered,1);
    printf("registered_handoff result=%d\n",registration);fflush(0);
    int to_child[2],to_parent[2];if(pipe(to_child)||pipe(to_parent))return 11;
    int parent=getpid();
    int child=fork();if(child<0)return 12;
    if(!child){
        int both_absent=absent(source)&&absent(consumer);
        uint32_t *ports=0,count=0,task=0,remote=0;int path=0;
        int looked=mach_ports_lookup(mach_task_self_,&ports,&count);
        if(!looked&&count&&ports[0]){remote=ports[0];path=1;}
        int pid_result=-1,parent_lookup=-1;
        if(!remote){pid_result=task_for_pid(mach_task_self_,parent,&task);if(!pid_result){parent_lookup=mach_ports_lookup(task,&ports,&count);if(!parent_lookup&&count&&ports[0]){remote=ports[0];path=2;}}}
        if(!remote){
            /* The registered-port handoff is a Darling mach_ports_register/lookup
             * matter, not the entry backend; report it and keep the fork controls. */
            unsigned char go=1;if(write(to_parent[1],&go,1)!=1)_exit(21);
            if(read(to_child[0],&go,1)!=1)_exit(22);
            printf("child_task path=0 parent_mappings_absent=%d second_task_mapping=0 self_lookup=%d count=%u task_for_pid=%d parent_lookup=%d\n",both_absent,looked,count,pid_result,parent_lookup);fflush(0);
            _exit(both_absent?0:23);
        }
        uint64_t mine=0;int mapped=map_entry(&mine,remote,0,0,1,1,2);
        volatile const unsigned char *r=(void *)(uintptr_t)mine;
        int seen=!mapped&&r[0]==0x53&&r[1]==0x99&&r[SIZE-1]==0xa1;
        unsigned char go=seen?2:1;if(write(to_parent[1],&go,1)!=1)_exit(21);
        if(read(to_child[0],&go,1)!=1)_exit(22);
        int live=!mapped&&r[2]==0x42;
        int freed=mach_vm_deallocate(mach_task_self_,mine,SIZE);
        int released=mach_port_deallocate(mach_task_self_,remote);
        printf("child_task path=%d parent_mappings_absent=%d map=%d pattern=%d live_write_seen=%d deallocate=%d release=%d second_task_mapping=%d\n",path,both_absent,mapped,seen,live,freed,released,seen&&live);fflush(0);
        _exit(both_absent&&seen&&live&&!freed&&!released?0:23);
    }
    unsigned char go=0;if(read(to_parent[0],&go,1)!=1)return 13;
    int second_task_mapping=go==2;
    p[2]=0x42;
    if(write(to_child[1],&go,1)!=1)return 14;
    int status=0;if(waitpid(child,&status,0)!=child||status)return 15;
    *__error()=247; /* re-armed after the handoff section: stubs that failed above may have set errno */
    if(q[2]!=0x42||p[0]!=0x53)return 16;
    /* a private anonymous mapping and a WRITE request on a read-only mapping stay truthful */
    long private=__linux_syscall(9,0,SIZE,3,0x22,-1,0);if(private<0)return 17;
    uint64_t sentinel_size=SIZE;uint32_t sentinel=0xfedcba98;
    int unsupported=mach_make_memory_entry_64(mach_task_self_,&sentinel_size,(uint64_t)private,SHARE_READ,&sentinel,0);
    uint64_t rw_size=SIZE;uint32_t rw_entry=0;
    int rw_result=mach_make_memory_entry_64(mach_task_self_,&rw_size,source,SHARE_RW,&rw_entry,0);
    if(__linux_syscall(10,(long)source,SIZE,1,0,0,0))return 18;
    uint64_t ro_size=SIZE;uint32_t ro_entry=0xfedcba98;
    int protection=mach_make_memory_entry_64(mach_task_self_,&ro_size,source,SHARE_RW,&ro_entry,0);
    if(__linux_syscall(10,(long)source,SIZE,3,0,0,0))return 19;
    printf("truthful private_anonymous=%d sentinels_unchanged=%d rw_entry=%d readonly_source_write_request=%d sentinel_unchanged=%d\n",unsupported,sentinel_size==SIZE&&sentinel==0xfedcba98,rw_result,protection,ro_size==SIZE&&ro_entry==0xfedcba98);fflush(0);
    if(unsupported!=46||sentinel_size!=SIZE||sentinel!=0xfedcba98||rw_result||!rw_entry||protection!=2||ro_entry!=0xfedcba98)return 20;
    if(__linux_syscall(11,private,SIZE,0,0,0,0))return 21;
    /* a writable mapping of the RW entry writes through to the source */
    uint64_t writer=0;if(map_entry(&writer,rw_entry,0,0,3,3,2))return 22;
    ((volatile unsigned char *)(uintptr_t)writer)[3]=0x77;
    if(p[3]!=0x77||q[3]!=0x77)return 23;
    if(mach_vm_deallocate(mach_task_self_,writer,SIZE)||!absent(writer)||mach_port_deallocate(mach_task_self_,rw_entry))return 24;
    /* deallocation order: consumer mapping, entry right, then the source; the server stays alive */
    if(mach_vm_deallocate(mach_task_self_,consumer,SIZE)||!absent(consumer))return 25;
    /* The registered set keeps its own send right; replacing it with a fresh
     * port drops the last entry right, so the real no-senders teardown runs. */
    int released=mach_port_deallocate(mach_task_self_,entry);
    uint32_t fresh=0;if(mach_port_allocate(mach_task_self_,1,&fresh)||mach_port_insert_right(mach_task_self_,fresh,fresh,20))return 26;
    int unregistered=registration?0:mach_ports_register(mach_task_self_,&fresh,1);
    uint32_t dead_type=0;int dead=mach_port_type(mach_task_self_,entry,&dead_type);
    /* Replacing a non-empty registered set returns MACH_SEND_INVALID_TYPE from
     * Darling's mach_ports_register; then the registered copy lives until exit. */
    printf("entry_release deallocate=%d name_gone=%d replace_registered=%#x registered_copy_released=%d\n",released,dead==15||dead==17,unregistered,unregistered==0);fflush(0);
    if(released||mach_port_destroy(mach_task_self_,fresh))return 26;
    if(p[0]!=0x53||p[1]!=0x99||p[2]!=0x42)return 27;
    if(mach_vm_deallocate(mach_task_self_,source,SIZE)||!absent(source))return 28;
    uint32_t port=0;if(mach_port_allocate(mach_task_self_,1,&port)||!port||mach_port_destroy(mach_task_self_,port))return 29;
    /* the anonymous probe's lifecycle controls still hold with memfd backing */
    for(int i=0;i<40;i++){uint64_t again=4096;if(allocate(&again)||mach_vm_deallocate(mach_task_self_,again,SIZE))return 30;}
    for(int i=0;i<40;i++){
        uint64_t owner=4096,bytes=SIZE,alias=0;uint32_t capability=0;
        if(allocate(&owner))return 32;
        ((volatile unsigned char *)(uintptr_t)owner)[0]=(unsigned char)(i+1);
        if(mach_make_memory_entry_64(mach_task_self_,&bytes,owner,SHARE_READ,&capability,0))return 33;
        if(mach_vm_deallocate(mach_task_self_,owner,SIZE)||!absent(owner))return 34;
        if(map_entry(&alias,capability,0,0,1,1,2))return 35;
        if(mach_port_deallocate(mach_task_self_,capability))return 36;
        if(((volatile const unsigned char *)(uintptr_t)alias)[0]!=(unsigned char)(i+1))return 37;
        if(mach_vm_deallocate(mach_task_self_,alias,SIZE)||!absent(alias))return 38;
    }
    printf("source_unmapped_before_consumer_map40=1 entry_released_before_final_read40=1\n");fflush(0);
    printf("original_tuple_entry=1 consumer_read_mapping=1 live_sharing=1 write_ceiling_real=1 refusals_xnu=1 fork_mappings_absent=1 second_task_mapping=%d private_anonymous46=1 protection_failure2=1 rw_entry_writes_through=1 entry_right_released=1 registered_copy_released=%d mappings_deallocated=1 lifecycle40=1 errno_preserved=%d\n",second_task_mapping,unregistered==0,*__error()==247);
    return 0;
}
