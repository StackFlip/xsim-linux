#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <dirent.h>
#include <errno.h>
typedef int kern_return_t;
typedef int vm_prot_t;
typedef uint64_t memory_object_size_t;
typedef uint64_t memory_object_offset_t;
typedef uint64_t mach_vm_offset_t;
typedef uint64_t mach_vm_size_t;
typedef uint64_t vm_object_offset_t;
typedef int boolean_t;
typedef int vm_inherit_t;
typedef int dtape_memory_flags_t;
#define FALSE 0
#define TRUE 1
#define KERN_SUCCESS 0
#define KERN_INVALID_ARGUMENT 4
#define KERN_FAILURE 5
#define KERN_RESOURCE_SHORTAGE 6
#define KERN_NO_SPACE 3
#define KERN_INVALID_RIGHT 17
#define KERN_NOT_SUPPORTED 46
#define VM_PROT_READ 1
#define VM_PROT_WRITE 2
#define VM_PROT_ALL 7
#define VM_PROT_IS_MASK 0x40
#define MAP_MEM_NAMED_CREATE 0x20000
#define MAP_MEM_PURGABLE 0x40000
#define VM_PURGABLE_NONVOLATILE 0
#define VM_PURGABLE_DENY 3
#define VM_FLAGS_ANYWHERE 1
#define VM_FLAGS_FIXED 0
#define VM_FLAGS_ALIAS_MASK 0xff000000
#define VM_FLAGS_RETURN_DATA_ADDR 0x100000
#define VM_INHERIT_SHARE 0
#define IKOT_NAMED_ENTRY 19
#define IPC_KOBJECT_ALLOC_MAKE_SEND 1
#define IPC_KOBJECT_ALLOC_NSREQUEST 2
#define VM_MAP_COPY_NULL NULL
#define IPC_PORT_NULL NULL
#define IP_VALID(p) ((p)!=NULL)
struct vm_named_entry {
    struct {void *copy; void *map;} backing;
    bool internal, is_copy, is_sub_map, is_object;
    int protection, ref_count, dtape_backing_fd, dtape_purgable_state;
    uint64_t offset, data_offset, size, dtape_backing_offset;
};
typedef struct vm_named_entry *vm_named_entry_t;
typedef struct vm_named_entry *ipc_port_t;
typedef void *ipc_kobject_t;
struct task {void *context;};
struct map {struct task *dtape_task;};
typedef struct map *vm_map_t;
#define VM_MAP_NULL NULL
static struct map kernel_map_value;
static vm_map_t kernel_map = &kernel_map_value;
static int alloc_fail;
static void *kalloc(size_t n) {return alloc_fail ? NULL : malloc(n);}
static void named_entry_lock_init(vm_named_entry_t e) {(void)e;}
static ipc_port_t ipc_kobject_alloc_port(ipc_kobject_t obj, int kind, int flags) {
    assert(kind==IKOT_NAMED_ENTRY && flags==3); return obj;
}
static int ip_kotype(ipc_port_t p) {(void)p; return IKOT_NAMED_ENTRY;}
static void *ip_get_kobject(ipc_port_t p) {return p;}
static int dtape_linux_protection(int prot) {return prot;}
#define dtape_memory_flag_none 0
#define dtape_memory_flag_fixed 1
static int dtape_reopen_descriptor_readonly(int fd) {
    char path[64];snprintf(path,sizeof(path),"/proc/self/fd/%d",fd);
    return open(path,O_RDONLY|O_CLOEXEC);
}
static int dtape_named_copy_clone(int fd,uint64_t off,uint64_t size) {
    (void)fd;(void)off;(void)size;assert(0);return -1;
}
static uintptr_t map_file(void *ctx,int fd,size_t pages,int prot,uintptr_t hint,size_t off,int flags) {
    (void)ctx;
    void *p=mmap((void*)hint,pages*4096,prot,MAP_SHARED|(flags?MAP_FIXED_NOREPLACE:0),fd,off*4096);
    return p==MAP_FAILED?0:(uintptr_t)p;
}
static struct {uintptr_t (*task_map_file)(void*,int,size_t,int,uintptr_t,size_t,int);} hooks={map_file}, *dtape_hooks=&hooks;
#define __DARLING__ 1
static void named_entry_lock(vm_named_entry_t e) {(void)e;}
static void named_entry_unlock(vm_named_entry_t e) {(void)e;}
static void named_entry_lock_destroy(vm_named_entry_t e) {(void)e;}
static void vm_map_deallocate(void *p) {(void)p;assert(0);}
static void vm_map_copy_discard(void *p) {(void)p;assert(0);}
#define kfree(p,n) free(p)
typedef int vm_purgable_t;
/* PRODUCTION_CREATE */
/* PRODUCTION_DESTROY */
/* PRODUCTION_CONTROLS */
/* PRODUCTION_MAP */
static int fd_count(void) {
    DIR *d=opendir("/proc/self/fd");assert(d);int n=0;
    while(readdir(d))n++;
    closedir(d);return n;
}
static uintptr_t map_entry(vm_map_t task,ipc_port_t entry,int current,int maximum,int expected) {
    uintptr_t p=0;
    int r=mach_vm_map_external_xsim_unlocked(task,&p,8192,0,VM_FLAGS_ANYWHERE,entry,0,0,current,maximum,VM_INHERIT_SHARE);
    assert(r==expected);return p;
}
static void send_entry(int sock,vm_named_entry_t e) {
    /* Host stand-in for the kernel port's object reference: metadata plus an
     * SCM_RIGHTS reference to the exact object, never copied page contents. */
    struct iovec iov={e,sizeof(*e)};
    char control[CMSG_SPACE(sizeof(int))]={0};
    struct msghdr msg={.msg_iov=&iov,.msg_iovlen=1,.msg_control=control,.msg_controllen=sizeof(control)};
    struct cmsghdr *c=CMSG_FIRSTHDR(&msg);c->cmsg_level=SOL_SOCKET;c->cmsg_type=SCM_RIGHTS;c->cmsg_len=CMSG_LEN(sizeof(int));
    memcpy(CMSG_DATA(c),&e->dtape_backing_fd,sizeof(int));assert(sendmsg(sock,&msg,0)==sizeof(*e));
}
static void receive_entry(int sock,struct vm_named_entry *e) {
    struct iovec iov={e,sizeof(*e)};char control[CMSG_SPACE(sizeof(int))]={0};
    struct msghdr msg={.msg_iov=&iov,.msg_iovlen=1,.msg_control=control,.msg_controllen=sizeof(control)};
    assert(recvmsg(sock,&msg,0)==sizeof(*e));struct cmsghdr *c=CMSG_FIRSTHDR(&msg);
    assert(c && c->cmsg_type==SCM_RIGHTS);memcpy(&e->dtape_backing_fd,CMSG_DATA(c),sizeof(int));
}
int main(void) {
    assert(sysconf(_SC_PAGESIZE)==4096);
    struct task t={0};struct map m={&t};
    int initial=fd_count();
    uint64_t size=0;ipc_port_t entry=NULL;
    assert(dtape_named_create(4097,0,0x60003,&size,&entry)==0 && size==8192);
    assert(entry->dtape_purgable_state==VM_PURGABLE_NONVOLATILE);
    unsigned char *a=(void*)map_entry(&m,entry,3,3,0);
    for(int i=0;i<8192;i++)assert(a[i]==0);
    a[0]=0x31;a[8191]=0x93;
    int socks[2];assert(socketpair(AF_UNIX,SOCK_SEQPACKET,0,socks)==0);
    pid_t pid=fork();assert(pid>=0);
    if(!pid) {
        close(socks[0]);close(entry->dtape_backing_fd);assert(munmap(a,8192)==0);
        struct vm_named_entry remote;receive_entry(socks[1],&remote);
        unsigned char *b=(void*)map_entry(&m,&remote,3,3,0);
        close(remote.dtape_backing_fd);
        assert(b[0]==0x31 && b[8191]==0x93);b[4096]=0x72;
        assert(write(socks[1],"y",1)==1);char ack;assert(read(socks[1],&ack,1)==1);
        assert(b[0]==0x51); /* survives creator dropping both handle and mapping */
        assert(munmap(b,8192)==0);close(socks[1]);_exit(0);
    }
    close(socks[1]);send_entry(socks[0],entry);
    mach_destroy_memory_entry(entry);char ack;assert(read(socks[0],&ack,1)==1);
    assert(a[4096]==0x72);a[0]=0x51;assert(munmap(a,8192)==0);
    assert(write(socks[0],"y",1)==1);int status;assert(waitpid(pid,&status,0)==pid && status==0);close(socks[0]);
    assert(fd_count()==initial);
    assert(dtape_named_create(4097,0,0x20001,&size,&entry)==0);
    map_entry(&m,entry,3,3,KERN_INVALID_RIGHT);
    unsigned char *ro=(void*)map_entry(&m,entry,1,1,0);
    assert(mprotect(ro,8192,3)==-1 && errno==EACCES);
    mach_destroy_memory_entry(entry);assert(ro[0]==0);assert(munmap(ro,8192)==0);
    int state=0x1234;
    assert(mach_vm_purgable_control(&m,0,0,&state)==46 && state==0x1234);
    assert(mach_memory_entry_purgable_control(NULL,0,&state)==46 && state==0x1234);
    assert(dtape_named_create(0x100000000ULL*4096,0,0x60003,&size,&entry)==5 && !entry);
    int bad[]={0x60003|0x400000,0x60003|0x200000,0x60003|0x100000,0x60043};
    for(unsigned i=0;i<sizeof(bad)/sizeof(*bad);i++) {
        size=7;entry=(void*)1;
        assert(dtape_named_create(4097,0,bad[i],&size,&entry)==46 && !size && !entry);
    }
    assert(dtape_named_create(4096,0,0x60001,&size,&entry)==4 && !entry);
    assert(dtape_named_create(4096,UINT64_MAX,0x60003,&size,&entry)==4 && !entry);
    assert(dtape_named_create(0,0,0x60003,&size,&entry)==0 && !entry && !size);
    assert(dtape_named_create(4096,1,0x20003,&size,&entry)==0 && size==8192);
    mach_destroy_memory_entry(entry);
    alloc_fail=1;assert(dtape_named_create(4096,0,0x60003,&size,&entry)==6 && !entry && !size);
    assert(fd_count()==initial);
    puts("named_create zero_fill=1 round=8192 cross_process_shared_pages=1 protections=1 lifetime=1 flags_refused=1 allocation_rollback=1");
}
