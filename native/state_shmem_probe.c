/* Public Mach probe for original QuartzCore's six-byte display-state Shmem.
 *
 * Original QuartzCore 548b9d4a, x86_64 __TEXT VM:
 *   CA::Render::Shmem::new_shmem(6)  0x44538  vm_allocate(self,&a,round_page(6),0x33000003)
 *   CA::Render::Shmem::port()        0x4425e  mach_make_memory_entry_64(self,&6,a,0x500003,&port,0)
 *   CA::Render::Shmem::new_shmem(port,6,0,3)
 *                                    0x44af4  mach_vm_map(self,&b,6,0xfff,0x33100001,port,0,
 *                                             FALSE,READ,READ,VM_INHERIT_NONE)
 * The entry right reaches a forked peer in a complex reply shaped like the
 * CA GetDisplayStateShmem reply 0x9db6: COPY_SEND sent, MOVE_SEND received.
 * No Apple code or API is replaced. "report" prints every result and never
 * asserts. The buffer's Linux backing is read from /proc/self/maps.
 */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int vm_allocate(uint32_t,uint64_t *,uint64_t,int);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_vm_protect(uint32_t,uint64_t,uint64_t,int,int);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_port_allocate(uint32_t,int,uint32_t *);
extern int mach_port_deallocate(uint32_t,uint32_t),mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_port_mod_refs(uint32_t,uint32_t,int,int);
extern int mach_port_extract_right(uint32_t,uint32_t,int,uint32_t *,uint32_t *);
extern int task_for_pid(uint32_t,int,uint32_t *);
extern int mach_msg(void *,int,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern int fork(void),waitpid(int,int *,int),getpid(void),getppid(void),pipe(int *),close(int);
extern long read(int,void *,size_t),write(int,const void *,size_t);
extern void _exit(int);
extern long __linux_syscall(long,long,long,long,long,long,long);

enum { PAGE=4096, SHARE=0x400000, DATA=0x100000, CA_ALLOCATE_FLAGS=0x33000003,
       CA_MAP_FLAGS=0x33100001, RETURN_DATA_ADDR=0x100000, CA_TAG=0x33000000,
       READ=1, RW=3, INHERIT_NONE=2, PORT_RIGHT_RECEIVE=1,
       MOVE_SEND=17, MOVE_SEND_ONCE=18, COPY_SEND=19, MAKE_SEND=20, MAKE_SEND_ONCE=21,
       SEND_MSG=1, RCV_MSG=2, RCV_TIMEOUT=0x100, BITS_COMPLEX=(int)0x80000000 };

struct header { uint32_t bits,size,remote,local,voucher;int32_t id; };
struct request { struct header h;uint32_t ndr[2];uint32_t display; };
struct reply { struct header h;uint32_t count,name,pad1;uint16_t pad2;uint8_t disposition,type;
               uint64_t ndr,length; };
_Static_assert(sizeof(struct request)==36,"request matches CA send_size 36");
_Static_assert(sizeof(struct reply)==56,"reply matches CA reply size 56");
_Static_assert(offsetof(struct reply,count)==24&&offsetof(struct reply,name)==28&&
               offsetof(struct reply,disposition)==38&&offsetof(struct reply,length)==48,"CA reply offsets");

/* Print the /proc/self/maps line holding address: s = Linux shared, p = private.
 * Darling processes have long maps files, so lines are parsed while streaming. */
static int hex(char c){return c<='9'?c-'0':c-'a'+10;}
static void backing(const char *label,uint64_t address)
{
    char buffer[8192];long held=0,got,lines=0;
    long fd=__linux_syscall(257,-100,(long)"/proc/self/maps",0,0,0,0);
    if(fd<0){printf("backing %s address=%#llx maps_error=%ld\n",label,(unsigned long long)address,fd);fflush(0);return;}
    for(;;){
        got=__linux_syscall(0,fd,(long)buffer+held,(long)sizeof(buffer)-1-held,0,0,0);
        if(got>0)held+=got;
        long consumed=0;
        for(long i=0;i<held;i++){
            if(buffer[i]!='\n'&&!(got<=0&&i==held-1))continue;
            char *line=buffer+consumed;long length=i-consumed+(buffer[i]!='\n');
            consumed=i+1;lines++;
            uint64_t first=0,last=0;long c=0;
            for(;c<length&&line[c]!='-';c++)first=first*16+(uint64_t)hex(line[c]);
            for(c++;c<length&&line[c]!=' ';c++)last=last*16+(uint64_t)hex(line[c]);
            if(first<=address&&address<last){
                line[length]=0;
                printf("backing %s address=%#llx line=%s\n",label,(unsigned long long)address,line);fflush(0);
                __linux_syscall(3,fd,0,0,0,0,0);return;
            }
        }
        for(long i=consumed;i<held;i++)buffer[i-consumed]=buffer[i];
        held-=consumed;
        if(got<=0||held>=(long)sizeof(buffer)-1)break;
    }
    __linux_syscall(3,fd,0,0,0,0,0);
    printf("backing %s address=%#llx line=absent lines_scanned=%ld\n",label,(unsigned long long)address,lines);fflush(0);
}

static int make(const char *label,uint64_t address,uint64_t bytes,int permission,uint32_t *entry)
{
    uint64_t size=bytes;*entry=0;
    int result=mach_make_memory_entry_64(mach_task_self_,&size,address,permission,entry,0);
    uint32_t type=0;int type_result=*entry?mach_port_type(mach_task_self_,*entry,&type):-1;
    printf("make %s task=%u address=%#llx size_in=%llu permission=%#x parent=0 result=%d size_out=%llu entry=%u type_result=%d type=%#x\n",
           label,mach_task_self_,(unsigned long long)address,(unsigned long long)bytes,permission,result,
           (unsigned long long)size,*entry,type_result,type);fflush(0);
    return result;
}

/* QuartzCore's client tuple and single-difference variants. */
static int map_as(const char *label,uint32_t port,uint64_t size,uint64_t mask,int flags,int prot,uint64_t *address)
{
    *address=0;
    int result=mach_vm_map(mach_task_self_,address,size,mask,flags,port,0,0,prot,prot,INHERIT_NONE);
    printf("map %s port=%u size=%llu mask=%#llx flags=%#x prot=%d inherit=2 result=%d address=%#llx in_page=%llu\n",
           label,port,(unsigned long long)size,(unsigned long long)mask,flags,prot,result,
           (unsigned long long)*address,(unsigned long long)(*address&(PAGE-1)));fflush(0);
    return result;
}

/* Peer: obtain a send right to the parent's service port, request the entry
 * in a 0x9d52-shaped message, receive the 0x9db6-shaped reply, then map it. */
static int peer(int parent,uint32_t service,const unsigned char *expect,int rounds,int to_parent,int from_parent)
{
    uint32_t task=0,send=0,kind=0,reply_port=0;
    int lookup=task_for_pid(mach_task_self_,parent,&task);
    int extract=lookup?-1:mach_port_extract_right(task,service,MAKE_SEND,&send,&kind);
    int allocate=mach_port_allocate(mach_task_self_,PORT_RIGHT_RECEIVE,&reply_port);
    printf("peer pid=%d parent=%d task_for_pid=%d extract=%d kind=%u allocate=%d\n",getpid(),parent,lookup,extract,kind,allocate);fflush(0);
    if(lookup||extract||allocate)return 40;
    int status=0;
    for(int round=0;round<rounds;round++){
        union { struct request q;struct reply r;unsigned char raw[256]; } m={0};
        m.q.h.bits=COPY_SEND|(MAKE_SEND_ONCE<<8);m.q.h.size=sizeof(m.q);m.q.h.remote=send;m.q.h.local=reply_port;
        m.q.h.id=0x9d52;m.q.ndr[0]=0;m.q.ndr[1]=1;m.q.display=1;
        int rpc=mach_msg(&m,SEND_MSG|RCV_MSG|RCV_TIMEOUT,sizeof(m.q),sizeof(m.raw),reply_port,20000,0);
        printf("peer reply round=%d mach_msg=%d bits=%#x size=%u id=%d count=%u name=%u disposition=%u type=%u length=%llu\n",
               round,rpc,m.r.h.bits,m.r.h.size,m.r.h.id,m.r.count,m.r.name,m.r.disposition,m.r.type,(unsigned long long)m.r.length);fflush(0);
        if(rpc)return 41;
        uint32_t entry=m.r.name;
        if(!entry){
            /* Null descriptor, as the measured production reply carries. */
            char token=1;
            if(write(to_parent,&token,1)!=1||read(from_parent,&token,1)!=1)return 44;
            status|=1;continue;
        }
        uint32_t type=0;mach_port_type(mach_task_self_,entry,&type);
        printf("peer entry round=%d name=%u type=%#x\n",round,entry,type);fflush(0);
        /* The exact original tuple first, then one difference at a time. */
        uint64_t original=0,variant=0;
        int exact=map_as("quartzcore-client",entry,m.r.length,0xfff,CA_MAP_FLAGS,READ,&original);
        if(!exact){
            volatile unsigned char *b=(void *)(uintptr_t)original;
            int same=1;for(int i=0;i<6;i++)same&=b[i]==expect[i];
            printf("peer read round=%d bytes=%02x%02x%02x%02x%02x%02x initial_match=%d\n",round,b[0],b[1],b[2],b[3],b[4],b[5],same);fflush(0);
            char token=1;
            if(write(to_parent,&token,1)!=1||read(from_parent,&token,1)!=1)return 42;
            printf("peer later round=%d byte1=%02x byte5=%02x\n",round,b[1],b[5]);fflush(0);
            int protect=mach_vm_protect(mach_task_self_,original&~(uint64_t)(PAGE-1),PAGE,0,RW);
            long raw=__linux_syscall(10,(long)(original&~(uint64_t)(PAGE-1)),PAGE,3,0,0,0);
            printf("peer readonly round=%d protect_rw=%d raw_mprotect_rw=%ld\n",round,protect,raw);fflush(0);
            int unmap=mach_vm_deallocate(mach_task_self_,original&~(uint64_t)(PAGE-1),(original&(PAGE-1))+m.r.length);
            printf("peer unmap round=%d result=%d\n",round,unmap);fflush(0);
        }else{
            map_as("without-return-data-addr",entry,m.r.length,0xfff,CA_TAG|1,READ,&variant);
            if(!variant)map_as("without-mask",entry,m.r.length,0,CA_MAP_FLAGS,READ,&variant);
            if(!variant)map_as("without-tag",entry,m.r.length,0xfff,RETURN_DATA_ADDR|1,READ,&variant);
            if(!variant)map_as("tag-only",entry,m.r.length,0,CA_TAG|1,READ,&variant);
            if(!variant)map_as("page-base-only",entry,m.r.length,0,1,READ,&variant);
            if(variant){
                volatile unsigned char *b=(void *)(uintptr_t)variant;
                printf("peer variant read round=%d byte0=%02x\n",round,b[0]);fflush(0);
                mach_vm_deallocate(mach_task_self_,variant,PAGE);
            }
            char token=1;
            if(write(to_parent,&token,1)!=1||read(from_parent,&token,1)!=1)return 43;
            status|=2;
        }
        mach_port_deallocate(mach_task_self_,entry);
    }
    mach_port_deallocate(mach_task_self_,send);mach_port_deallocate(mach_task_self_,task);
    mach_port_mod_refs(mach_task_self_,reply_port,PORT_RIGHT_RECEIVE,-1);
    return status;
}

/* Parent half of one request: receive, reply with entry (or null), then
 * mutate the source after the peer has read the initial bytes. */
static int serve(uint32_t service,uint32_t entry,volatile unsigned char *source,int from_peer,int to_peer)
{
    union { struct request q;struct reply r;unsigned char raw[256]; } m={0};
    int receive=mach_msg(&m,RCV_MSG|RCV_TIMEOUT,0,sizeof(m.raw),service,20000,0);
    printf("serve request mach_msg=%d id=%d size=%u reply_port=%u\n",receive,m.q.h.id,m.q.h.size,m.q.h.remote);fflush(0);
    if(receive)return 30;
    uint32_t reply_port=m.q.h.remote;
    struct reply r={0};
    r.h.bits=(uint32_t)BITS_COMPLEX|MOVE_SEND_ONCE;r.h.size=sizeof(r);r.h.remote=reply_port;r.h.id=0x9db6;
    r.count=1;r.name=entry;r.disposition=COPY_SEND;r.type=0;r.ndr=0x0000000100000000ULL;r.length=6;
    int send=mach_msg(&r,SEND_MSG,sizeof(r),0,0,0,0);
    printf("serve reply mach_msg=%d entry=%u disposition=19 length=6\n",send,entry);fflush(0);
    if(send)return 31;
    char token=0;
    if(read(from_peer,&token,1)!=1)return 32;
    source[1]=0x62;source[5]=0xa7;
    printf("serve mutated byte1=62 byte5=a7\n");fflush(0);
    if(write(to_peer,&token,1)!=1)return 33;
    return 0;
}

int main(int argc,char **argv)
{
    int unaligned=argc>1&&!strcmp(argv[1],"--unaligned");
    uint64_t delta=unaligned?PAGE-3:0,bytes=unaligned?2*PAGE:PAGE;
    printf("state_shmem_probe pid=%d task=%u mode=%s delta=%llu component_only=1\n",getpid(),mach_task_self_,unaligned?"unaligned":"aligned",(unsigned long long)delta);fflush(0);

    /* 1. QuartzCore's own allocation and export tuple. */
    uint64_t ca=0;
    int allocated=vm_allocate(mach_task_self_,&ca,bytes,CA_ALLOCATE_FLAGS);
    printf("vm_allocate flags=%#x size=%llu result=%d address=%#llx\n",CA_ALLOCATE_FLAGS,(unsigned long long)bytes,allocated,(unsigned long long)ca);fflush(0);
    if(allocated)return 2;
    backing("vm_allocate-purgeable",ca);
    volatile unsigned char *p=(void *)(uintptr_t)(ca+delta);
    p[0]=0x10;p[1]=0x41;p[2]=0x22;p[3]=0x33;p[4]=0x44;p[5]=0x96;
    uint32_t ca_entry=0;
    make("quartzcore-export",ca+delta,6,SHARE|DATA|RW,&ca_entry);

    /* 2. Same export on the adapter's shared anonymous allocation path
     * (the existing memfd backend), to separate backing from flags. */
    uint64_t shared=0;
    int shared_map=mach_vm_map(mach_task_self_,&shared,bytes,0,1,0,0,0,RW,RW,INHERIT_NONE);
    printf("mach_vm_map anonymous flags=0x1 inherit=2 size=%llu result=%d address=%#llx\n",(unsigned long long)bytes,shared_map,(unsigned long long)shared);fflush(0);
    if(shared_map)return 3;
    backing("mach_vm_map-inherit-none",shared);
    volatile unsigned char *s=(void *)(uintptr_t)(shared+delta);
    s[0]=0x10;s[1]=0x41;s[2]=0x22;s[3]=0x33;s[4]=0x44;s[5]=0x96;
    uint32_t control_entry=0;
    make("shared-control-export",shared+delta,6,SHARE|DATA|RW,&control_entry);

    /* 3. Forked peer receives each entry in a CA-shaped reply and maps it
     * with QuartzCore's client tuple. */
    uint32_t service=0;
    if(mach_port_allocate(mach_task_self_,PORT_RIGHT_RECEIVE,&service))return 4;
    int to_peer[2],from_peer[2];if(pipe(to_peer)||pipe(from_peer))return 5;
    unsigned char expect[6]={0x10,0x41,0x22,0x33,0x44,0x96};
    int parent=getpid(),child=fork();
    if(child<0)return 6;
    if(!child){
        close(to_peer[1]);close(from_peer[0]);
        int status=peer(parent,service,expect,2,from_peer[1],to_peer[0]);
        printf("peer done status=%d\n",status);fflush(0);
        _exit(status);
    }
    close(to_peer[0]);close(from_peer[1]);
    int first=serve(service,ca_entry,p,from_peer[0],to_peer[1]);
    int second=first?first:serve(service,control_entry,s,from_peer[0],to_peer[1]);
    int status=-1;int waited=waitpid(child,&status,0);
    printf("parent served first=%d second=%d waitpid=%d peer_status=%#x\n",first,second,waited==child,status);fflush(0);

    if(ca_entry)mach_port_deallocate(mach_task_self_,ca_entry);
    if(control_entry)mach_port_deallocate(mach_task_self_,control_entry);
    mach_port_mod_refs(mach_task_self_,service,PORT_RIGHT_RECEIVE,-1);
    int release_ca=mach_vm_deallocate(mach_task_self_,ca,bytes);
    int release_shared=mach_vm_deallocate(mach_task_self_,shared,bytes);
    printf("cleanup entries_released=1 vm_deallocate_ca=%d vm_deallocate_shared=%d\n",release_ca,release_shared);fflush(0);
    backing("after-cleanup-ca",ca);
    backing("after-cleanup-shared",shared);
    printf("state_shmem_probe report_complete=1\n");fflush(0);
    return 0;
}
