/* CSStore2 copies its database into vm_allocate memory, then libdispatch
 * exports MAP_MEM_VM_COPY|VM_PROT_IS_MASK|RW. Large XPC DATA substitutes DEAD
 * when dispatch returns NULL. The file/shmem cases are separate controls.
 * An inherited seatbelt send right is only our two-process rendezvous. */
#include <stddef.h>
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int printf(const char *, ...), fflush(void *), fork(void), waitpid(int,int *,int);
extern void _exit(int);
extern int mach_port_allocate(uint32_t,int,uint32_t *), mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t), mach_port_deallocate(uint32_t,uint32_t);
extern int task_get_special_port(uint32_t,int,uint32_t *),task_set_special_port(uint32_t,int,uint32_t);
extern int mach_msg(void *,int,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int vm_allocate(uint32_t,uint64_t *,uint64_t,int), mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mkstemp(char *),ftruncate(int,long),close(int),unlink(const char *),munmap(void *,size_t);
extern long write(int,const void *,size_t);
extern void *mmap(void *,size_t,int,int,int,long), *xpc_shmem_create_readonly(void *,size_t);
extern void xpc_release(void *),dispatch_release(void *);
extern void *dispatch_data_create(const void *,size_t,void *,void *);
extern uint32_t dispatch_data_make_memory_entry(void *);
extern const void *_dispatch_data_destructor_vm_deallocate;
extern void *xpc_dictionary_create(const char *const *,void *const *,size_t);
extern void xpc_dictionary_set_value(void *,const char *,void *);
extern void *xpc_dictionary_get_value(void *,const char *),*xpc_data_create_with_dispatch_data(void *);
extern size_t xpc_data_get_length(void *);
extern const void *xpc_data_get_bytes_ptr(void *);
extern void *xpc_pipe_create_from_port(uint32_t,uint64_t);
extern int xpc_pipe_simpleroutine(void *,void *),xpc_pipe_receive(uint32_t,void **);
enum { LENGTH=0x100000, CASES=5 };
struct descriptor { uint32_t name,pad; uint16_t pad2; uint8_t disposition,type; };
struct message {
    uint32_t bits,size,remote,local,voucher,id,count;
    struct descriptor port;
    uint32_t which,make_result,make_name,expected;
    unsigned char trailer[128];
};
_Static_assert(sizeof(struct descriptor)==12,"Mach descriptor ABI");
_Static_assert(offsetof(struct message,port)==28,"descriptor offset");
static int receive(struct message *m,uint32_t port) {
    *m=(struct message){0};
    return mach_msg(m,2|0x100,0,sizeof(*m),port,30000,0);
}
static int client(void) {
    uint32_t server=0,reply=0;
    if(task_get_special_port(mach_task_self_,7,&server)||!server||mach_port_allocate(mach_task_self_,1,&reply))return 10;
    for(unsigned n=0;n<CASES;n++) {
        struct message m={.bits=19|(21<<8),.size=24,.remote=server,.local=reply,.id=n};
        int sent=mach_msg(&m,1|0x10,24,0,0,30000,0);
        if(sent||receive(&m,reply))return 11;
        printf("CLIENT case=%u received=0x%08x disposition=%u make_result=%u sender_name=0x%08x\n",
               n,m.port.name,m.port.disposition,m.make_result,m.make_name);
        uint64_t first=0,second=0;
        int cur=n==0||n==1?0x43:1,copy=n<3;
        int mapped=mach_vm_map(mach_task_self_,&first,LENGTH,0,1,m.port.name,0,copy,cur,cur,2);
        int mapped2=-1,isolated=0,bytes=0;
        if(!mapped) {
            volatile unsigned char *p=(void *)(uintptr_t)first;
            bytes=p[0]==m.expected&&p[LENGTH-1]==0x44;
            if(n<3) {
                mapped2=mach_vm_map(mach_task_self_,&second,LENGTH,0,1,m.port.name,0,1,cur,cur,2);
                if(!mapped2) {
                    if(n<2){p[0]=0x99;isolated=*(volatile unsigned char *)(uintptr_t)second==m.expected;}
                    else isolated=*(volatile unsigned char *)(uintptr_t)second==m.expected;
                }
            }
            if(n==0) {
                uint64_t a=0,b=0,c=0;
                if(mach_vm_map(mach_task_self_,&a,LENGTH,0,1,m.port.name,0,0,3,3,2)||
                   mach_vm_map(mach_task_self_,&b,LENGTH,0,1,m.port.name,0,0,3,3,2))return 17;
                *(volatile unsigned char *)(uintptr_t)a=0x88;
                int shared=*(volatile unsigned char *)(uintptr_t)b==0x88;
                int stable=p[0]==0x99&&*(volatile unsigned char *)(uintptr_t)second==m.expected;
                int later=!mach_vm_map(mach_task_self_,&c,LENGTH,0,1,m.port.name,0,1,3,3,2)&&
                    *(volatile unsigned char *)(uintptr_t)c==0x88;
                printf("COPY_MAPPING_MODES shared=%d private_stable=%d future_copy=%d\n",shared,stable,later);fflush(0);
                if(c)mach_vm_deallocate(mach_task_self_,c,LENGTH);
                mach_vm_deallocate(mach_task_self_,a,LENGTH);mach_vm_deallocate(mach_task_self_,b,LENGTH);
                if(!shared||!stable||!later)return 18;
            }
            mach_port_deallocate(mach_task_self_,m.port.name);
            bytes=bytes&&p[LENGTH-1]==0x44;
            if(second)mach_vm_deallocate(mach_task_self_,second,LENGTH);
            mach_vm_deallocate(mach_task_self_,first,LENGTH);
        }
        printf("CLIENT_MAP case=%u map=%d map2=%d bytes=%d isolated=%d\n",n,mapped,mapped2,bytes,isolated);fflush(0);
        if(m.port.disposition!=17)return 12;
        if(m.make_result==0&&m.make_name&&m.make_name!=UINT32_MAX) {
            if(mapped||!bytes||(n<3&&(mapped2||!isolated)))return 13;
        } else if(m.port.name!=UINT32_MAX||mapped==0)return 14;
    }
    struct message request={.bits=0x80000000|19|(21<<8),.size=offsetof(struct message,trailer),
        .remote=server,.local=reply,.id=CASES,.count=1,.port={.name=reply,.disposition=20}};
    if(mach_msg(&request,1|0x10,request.size,0,0,30000,0))return 15;
    void *message=0;
    int received=xpc_pipe_receive(reply,&message);
    void *data=message?xpc_dictionary_get_value(message,"store"):0;
    const unsigned char *bytes=data?xpc_data_get_bytes_ptr(data):0;
    int good=!received&&data&&xpc_data_get_length(data)==LENGTH&&bytes&&bytes[0]==0x22&&bytes[LENGTH-1]==0x44;
    printf("XPC_CLIENT receive=%d length=%llu bytes=%d original_decoder=1\n",received,
        (unsigned long long)(data?xpc_data_get_length(data):0),good);fflush(0);
    if(message)xpc_release(message);
    if(!good)return 16;
    mach_port_destroy(mach_task_self_,reply);mach_port_deallocate(mach_task_self_,server);
    return 0;
}
static int serve(uint32_t receiver,unsigned n) {
    struct message request;
    if(receive(&request,receiver))return 20;
    uint64_t source=0,size=LENGTH;uint32_t name=0;int result=0,fd=-1,expected=0x22;
    char path[]="/private/tmp/xsim-store-reply-XXXXXX";
    if(n>=2) {
        fd=mkstemp(path);if(fd<0||ftruncate(fd,LENGTH))return 21;
        unsigned char byte=0x22;
        if(write(fd,&byte,1)!=1)return 22;
        unsigned char *file=mmap(0,LENGTH,3,1,fd,0);
        if(file==(void *)-1)return 23;
        file[LENGTH-1]=0x44;munmap(file,LENGTH);
        source=(uintptr_t)mmap(0,LENGTH,1,2,fd,0);
        if(source==UINT64_MAX)return 24;
    }else {
        if(vm_allocate(mach_task_self_,&source,LENGTH,0x2b000001))return 25;
        ((unsigned char *)(uintptr_t)source)[0]=0x22;
        ((unsigned char *)(uintptr_t)source)[LENGTH-1]=0x44;
    }
    if(n==1) {
        void *data=dispatch_data_create((void *)(uintptr_t)source,LENGTH,0,(void *)_dispatch_data_destructor_vm_deallocate);
        if(!data)return 26;
        name=dispatch_data_make_memory_entry(data);
        result=name?0:46; /* direct case0 records the actual syscall result. */
        printf("DISPATCH returned=0x%08x inferred_result=%d\n",name,result);
        dispatch_release(data);source=0;
    }else if(n==4) {
        void *object=xpc_shmem_create_readonly((void *)(uintptr_t)source,LENGTH);
        printf("SHMEM object_nonnull=%d\n",object!=0);
        if(object)xpc_release(object);
        result=mach_make_memory_entry_64(mach_task_self_,&size,source,0x400041,&name,0);
    }else result=mach_make_memory_entry_64(mach_task_self_,&size,source,n==3?0x400001:0x200043,&name,0);
    printf("SENDER case=%u shape=%s flags=0x%x result=%d name=0x%08x size=%llu\n",n,
        n<2?"anonymous-copy":"readonly-private-file",n==3?0x400001:n==4?0x400041:0x200043,
        result,name,(unsigned long long)size);fflush(0);
    if(source&&n==0)((unsigned char *)(uintptr_t)source)[0]=0x66;
    if(source){if(n>=2)munmap((void *)(uintptr_t)source,LENGTH);else mach_vm_deallocate(mach_task_self_,source,LENGTH);}
    if(fd>=0){close(fd);unlink(path);}
    struct message reply={.bits=0x80000012,.size=offsetof(struct message,trailer),
        .remote=request.remote,.id=0x20000000,.count=1,.port={.name=name?name:UINT32_MAX,.disposition=17},
        .which=n,.make_result=result,.make_name=name,.expected=expected};
    int sent=mach_msg(&reply,1|0x10,reply.size,0,0,30000,0);
    printf("SEND case=%u wire_name=0x%08x disposition=17 result=0x%x\n",n,name?name:UINT32_MAX,sent);fflush(0);
    return sent?27:0;
}
static int xpc_reply(uint32_t receiver) {
    struct message request;
    if(receive(&request,receiver))return 30;
    uint64_t source=0;
    if(vm_allocate(mach_task_self_,&source,LENGTH,0x2b000001))return 31;
    ((unsigned char *)(uintptr_t)source)[0]=0x22;
    ((unsigned char *)(uintptr_t)source)[LENGTH-1]=0x44;
    void *dispatch=dispatch_data_create((void *)(uintptr_t)source,LENGTH,0,(void *)_dispatch_data_destructor_vm_deallocate);
    if(!dispatch)return 32;
    void *data=xpc_data_create_with_dispatch_data(dispatch),*message=xpc_dictionary_create(0,0,0);
    if(!data||!message)return 33;
    xpc_dictionary_set_value(message,"store",data);
    void *pipe=xpc_pipe_create_from_port(request.port.name,0);
    if(!pipe)return 34;
    int sent=xpc_pipe_simpleroutine(pipe,message);
    printf("XPC_SENDER send=%d length=%u original_serializer=1\n",sent,LENGTH);fflush(0);
    xpc_release(message);xpc_release(data);dispatch_release(dispatch);xpc_release(pipe);
    mach_port_deallocate(mach_task_self_,request.remote);
    mach_port_deallocate(mach_task_self_,request.port.name);
    return sent?35:0;
}
int main(void) {
    uint32_t receiver=0;
    if(mach_port_allocate(mach_task_self_,1,&receiver)||mach_port_insert_right(mach_task_self_,receiver,receiver,20)||
       task_set_special_port(mach_task_self_,7,receiver))return 1;
    struct message invalid={.bits=0x80000013,.size=offsetof(struct message,trailer),.remote=receiver,
        .count=1,.port={.name=0x777777ff,.disposition=17}};
    int rejected=mach_msg(&invalid,1|0x10,invalid.size,0,0,30000,0);
    printf("INVALID_NAME name=0x777777ff disposition=17 send=0x%x expected=0x1000000a\n",rejected);fflush(0);
    if(rejected!=0x1000000a)return 4;
    int pid=fork();if(pid<0)return 2;
    if(!pid)_exit(client());
    int result=0;for(unsigned n=0;n<CASES&&!result;n++)result=serve(receiver,n);
    if(!result)result=xpc_reply(receiver);
    int status=0;waitpid(pid,&status,0);mach_port_destroy(mach_task_self_,receiver);
    printf("SUMMARY server=%d child_status=%d component_only=1\n",result,status);fflush(0);
    return result?result:status?3:0;
}
