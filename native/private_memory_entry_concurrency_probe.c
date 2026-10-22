/* Linux-only building-block proof for exporting private anonymous pages.
 *
 * 1. Conversion: a private anonymous range that other threads keep writing is
 *    replaced in place by a shared memory file holding the same bytes. The
 *    range is write-protected with userfaultfd while it is copied, so a
 *    concurrent write either lands before the copy or waits and lands in the
 *    shared file. Each writer stores the same sequence number to slot A and
 *    then slot B on different pages; a torn copy could show A < B.
 * 2. Fork copy: a fork child replaces the shared range with a private copy
 *    taken while the parent's range is write-protected, so the child gets a
 *    snapshot and later writes on either side stay separate.
 * Calls the installed adapter through the public Darwin APIs. No Apple code is replaced. The unprotected-copy control deliberately loses writes.
 */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
extern uint32_t mach_task_self_;
extern int vm_allocate(uint32_t,uint64_t *,uint64_t,int);
extern int mach_make_memory_entry_64(uint32_t,uint64_t *,uint64_t,int,uint32_t *,uint32_t);
extern int mach_vm_map(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int,int,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t),mach_port_deallocate(uint32_t,uint32_t);
extern int pthread_create(void **,const void *,void *(*)(void *),void *),pthread_join(void *,void **);
extern int printf(const char *,...),fflush(void *),sscanf(const char *,const char *,...);
extern int fork(void),waitpid(int,int *,int),getuid(void),usleep(unsigned),strcmp(const char *,const char *);
extern void _exit(int);
extern long __linux_syscall(long,long,long,long,long,long,long);
#define MAP_FAILED ((void *)-1)
typedef int pid_t;
typedef void *pthread_t;
static void *bytes_copy(void *to,const void *from,size_t n){unsigned char *d=to;const unsigned char *s=from;for(size_t i=0;i<n;i++)d[i]=s[i];return to;}
static void bytes_zero(void *to,size_t n){unsigned char *d=to;for(size_t i=0;i<n;i++)d[i]=0;}
enum { PAGE = 4096, PAGES = 5, WRITERS = 3, ROUNDS = 200 };
static unsigned char *range;
static atomic_int stop;
static atomic_uint_least64_t last[WRITERS];
static atomic_uint_least64_t passes[WRITERS];
static atomic_int late_go;
static int unprotected_control; /* --no-protect: same copy and replace, no write protection */
/* Fork timing: 0 none, 1 after conversion with the write-protected private
 * snapshot, 2 after conversion with no snapshot (negative control: the child
 * shares), 3 before conversion (Linux copy-on-write of the private range). */
static int fork_mode;
static atomic_uint_least64_t late_last, late_passes;

/* Page 4 stays unpopulated until conversion starts; then it is written. */
static void *late_writer(void *unused)
{
    (void)unused;
    volatile uint64_t *slot = (volatile uint64_t *)(range + 4 * PAGE + 256);
    uint64_t count = 0;
    while (!atomic_load(&late_go) && !atomic_load(&stop)) ;
    while (!atomic_load(&stop)) {
        *slot = *slot + 1;
        count++;
        atomic_store(&late_last, count);
        atomic_fetch_add(&late_passes, 1);
    }
    return 0;
}

static void *writer(void *argument)
{
    int w = (int)(intptr_t)argument;
    /* Read-modify-write counters: an increment written to the replaced
     * private page is lost for good, so the shared value falls behind. */
    volatile uint64_t *a = (volatile uint64_t *)(range + w * PAGE + 64);
    volatile uint64_t *b = (volatile uint64_t *)(range + (w + 1) * PAGE + 128 + 8 * w);
    uint64_t count = 0;
    while (!atomic_load(&stop)) {
        uint64_t value = *a + 1;
        *a = value;
        *b = value;
        count++;
        atomic_store(&last[w], count);
        atomic_fetch_add(&passes[w], 1);
    }
    return 0;
}

static int maps_shared(void *address)
{
    char input[4096],line[512];size_t used=0;long got;
    long fd=__linux_syscall(257,-100,(long)"/proc/self/maps",0,0,0,0);
    if(fd<0)return -1;
    int answer=-1;
    while(answer<0&&(got=__linux_syscall(0,fd,(long)input,sizeof input,0,0,0))>0){
        for(long i=0;i<got;i++){
            if(input[i]=='\n'){
                line[used]=0;unsigned long lo=0,hi=0;char perms[5]={0};
                if(sscanf(line,"%lx-%lx %4s",&lo,&hi,perms)==3&&lo<=(uintptr_t)address&&(uintptr_t)address<hi){answer=perms[3]=='s';break;}
                used=0;
            }else if(used<sizeof line-1)line[used++]=input[i];
        }
    }
    __linux_syscall(3,fd,0,0,0,0,0);return answer;
}
static int convert(void *start,size_t length,int *port_out)
{
    if(unprotected_control){
        long file=__linux_syscall(319,(long)"negative-unprotected",1,0,0,0,0);
        if(file<0||__linux_syscall(77,file,(long)length,0,0,0,0))return -1;
        long temporary=__linux_syscall(9,0,(long)length,3,1,file,0);
        if(temporary<0)return -2;
        bytes_copy((void *)(uintptr_t)temporary,start,length);
        if(__linux_syscall(25,temporary,(long)length,(long)length,3,(long)start,0)!=(long)start)return -3;
        __linux_syscall(3,file,0,0,0,0,0);
    }
    uint64_t size=length;uint32_t port=0;
    int result=mach_make_memory_entry_64(mach_task_self_,&size,(uintptr_t)start,0x500003,&port,0);
    *port_out=(int)port;return result;
}

/* In a fork child: values must stay as copied while the parent keeps
 * writing, slots must be consistent, the range must be private, and a write
 * here must not reach the parent. */
static int child_checks(void)
{
    uint64_t a[WRITERS], b[WRITERS]; int consistent = 1;
    for (int w = 0; w < WRITERS; w++) {
        a[w] = *(volatile uint64_t *)(range + w * PAGE + 64);
        b[w] = *(volatile uint64_t *)(range + (w + 1) * PAGE + 128 + 8 * w);
        consistent &= a[w] == b[w] || a[w] == b[w] + 1;
    }
    usleep(20000);
    int unchanged = 1;
    for (int w = 0; w < WRITERS; w++) unchanged &= *(volatile uint64_t *)(range + w * PAGE + 64) == a[w];
    *(volatile uint64_t *)(range + 2000) = 0xc0ffee;
    int private_range = maps_shared(range) == 0;
    return consistent && unchanged && private_range ? 0 : 20 + consistent * 4 + unchanged * 2 + private_range;
}

static int round_trip(int round, int fork_check)
{
    size_t length = PAGES * PAGE;
    uint64_t allocated=0;
    if(vm_allocate(mach_task_self_,&allocated,length,0x33000003))return 10;
    range=(void *)(uintptr_t)allocated;
    bytes_zero(range,3*PAGE); /* pages 3 and 4 start unpopulated */
    atomic_store(&stop, 0); atomic_store(&late_go, 0);
    atomic_store(&late_last, 0); atomic_store(&late_passes, 0);
    for (int w = 0; w < WRITERS; w++) { atomic_store(&last[w], 0); atomic_store(&passes[w], 0); }
    pthread_t threads[WRITERS], late;
    for (int w = 0; w < WRITERS; w++) pthread_create(&threads[w], 0, writer, (void *)(intptr_t)w);
    pthread_create(&late, 0, late_writer, 0);
    while (atomic_load(&passes[WRITERS - 1]) < 1000) ;
    int before_shared = maps_shared(range), file = -1;
    pid_t early_child = -1;
    if (fork_check && fork_mode == 3) {
        early_child = fork(); /* the range is still private here */
        if (!early_child) _exit(child_checks());
    }

    atomic_store(&late_go, 1);
    int converted = convert(range, length, &file);

    uint64_t at_convert[WRITERS];
    for (int w = 0; w < WRITERS; w++) at_convert[w] = atomic_load(&passes[w]);
    while (atomic_load(&passes[0]) < at_convert[0] + 1000) ;
    int child_status = -1, child_ok = -1;
    if (fork_check && !converted && (fork_mode == 1 || fork_mode == 2)) {
        pid_t child=fork();
        if(!child)_exit(child_checks());
        if(child<0)return 12;
        waitpid(child,&child_status,0);
        child_ok=((child_status&0xff)==0)&&((child_status>>8)&0xff)==0&&
            *(volatile uint64_t *)(range+2000)!=0xc0ffee;
    }
    if (fork_check && fork_mode == 3 && early_child > 0) {
        waitpid(early_child, &child_status, 0);
        child_ok = ((child_status&0xff)==0) && ((child_status>>8)&0xff) == 0 &&
                   *(volatile uint64_t *)(range + 2000) != 0xc0ffee;
    }
    atomic_store(&stop, 1);
    for (int w = 0; w < WRITERS; w++) pthread_join(threads[w], 0);
    pthread_join(late, 0);
    int lost = *(volatile uint64_t *)(range + 4 * PAGE + 256) != atomic_load(&late_last), torn = 0;
    for (int w = 0; w < WRITERS; w++) {
        uint64_t a = *(volatile uint64_t *)(range + w * PAGE + 64);
        uint64_t b = *(volatile uint64_t *)(range + (w + 1) * PAGE + 128 + 8 * w);
        lost += a != atomic_load(&last[w]) || b != atomic_load(&last[w]);
        torn += a != b;
    }
    /* A second mapping of the file proves the writes reached shared backing. */
    int via_file = 0;
    if (!converted) {
        uint64_t alias=0;
        int mapped=mach_vm_map(mach_task_self_,&alias,length,0xfff,0x33100001,(uint32_t)file,0,0,1,1,2);
        via_file=!mapped&&((volatile uint64_t *)(uintptr_t)alias)[64/8]==*(volatile uint64_t *)(range+64);
        if(!mapped)mach_vm_deallocate(mach_task_self_,alias,length);
        mach_port_deallocate(mach_task_self_,(uint32_t)file);
    }
    int after_shared = maps_shared(range);

    if (round < 3 || converted || lost || torn || !via_file || before_shared != 0 || after_shared != 1 || (fork_check && child_ok != 1))
        printf("round=%d convert=%d before_shared=%d after_shared=%d lost=%d torn=%d via_file=%d fork_check=%d child_ok=%d child_status=%#x writes=%llu late_writes=%llu\n",
               round, converted, before_shared, after_shared, lost, torn, via_file, fork_check, child_ok, child_status,
               (unsigned long long)atomic_load(&passes[0]), (unsigned long long)atomic_load(&late_passes));
    if(mach_vm_deallocate(mach_task_self_,(uintptr_t)range,length))return 13;
    return converted || lost || torn || !via_file || before_shared != 0 || after_shared != 1 || (fork_check && child_ok != 1);
}

int main(int argc, char **argv)
{
    const char *mode = argc > 1 ? argv[1] : "--fork-after";
    unprotected_control = !strcmp(mode, "--no-protect");
    fork_mode = !strcmp(mode, "--fork-after") ? 1 : !strcmp(mode, "--no-protect") ? 0 :
                !strcmp(mode, "--fork-before") ? 3 : 0;
    if(!unprotected_control&&!fork_mode)return 2;
    int failures = 0;
    for (int round = 0; round < ROUNDS; round++) failures += round_trip(round, fork_mode ? 1 : 0) != 0;
    printf("private_memory_entry_concurrency_probe mode=%s rounds=%d failures=%d uid=%d\n", mode + 2, ROUNDS, failures, (int)getuid());
    fflush(0);return failures?1:0;
}
