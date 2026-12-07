/* Production private-anonymous conversion/fork helper qualification.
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
 * No Darling or Apple code is involved. Exit 0 only if every check passes.
 */
#define _GNU_SOURCE
/* Named-map MIG calls are not used by this Linux-only fixture. */
#define XSIM_VM_DEALLOCATE_MIG_DELTA 1
#include "../native/anonymous_vm.c"
#include <errno.h>
#include <fcntl.h>
#include <linux/userfaultfd.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { PAGES = 5, WRITERS = 3, ROUNDS = 200 };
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
uint32_t mach_task_self_=259;
static atomic_int deallocate_entered,export_attempted,export_entered;
static int deallocate_serialized,export_result;
static uint64_t deallocate_range;

int xsim_original_mach_vm_deallocate(uint32_t task,uint64_t address,uint64_t size)
{
    (void)task;
    atomic_store(&deallocate_entered,1);
    while(!atomic_load(&export_attempted)){}
    usleep(20000);
    deallocate_serialized=!atomic_load(&export_entered);
    return __linux_syscall(11,(long)address,(long)size,0,0,0,0)?1:0;
}
static void *export_during_deallocate(void *unused)
{
    (void)unused;
    while(!atomic_load(&deallocate_entered)){}
    atomic_store(&export_attempted,1);
    struct lock_token token=lock();
    atomic_store(&export_entered,1);
    export_result=share_convert(deallocate_range,PAGE);
    unlock(token);return 0;
}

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

/* Exercise production conversion and fork hooks. The unprotected copy is
 * deliberately outside the provider and must fail the lost-write check. */
long __linux_syscall(long n,long a,long b,long c,long d,long e,long f)
{
    long result=syscall(n,a,b,c,d,e,f);
    return result<0 ? -errno : result;
}
long xsim_original_sys_fork(void) { return __linux_syscall(57,0,0,0,0,0,0); }
int xsim_original_mach_make_memory_entry_64(uint32_t task,uint64_t *size,uint64_t offset,int permission,uint32_t *handle,uint32_t parent)
{
    if(task!=mach_task_self_||parent!=0||!size||!handle)return K_NOT_SUPPORTED;
    if(!xsim_share_flags_supported((unsigned int)permission))return K_NOT_SUPPORTED;
    struct share_region region;
    if(!share_region_at(offset,&region))return K_NOT_SUPPORTED;
    unsigned int granted=0;
    if(!xsim_share_grant((unsigned int)permission,(unsigned int)region.protection,&granted))return 2;
    if(!region.shared)return K_NOT_SUPPORTED;
    *handle=0x101;
    return 0;
}
static int convert(void *start,size_t length,int *file_out)
{
    if(unprotected_control){
        int file=memfd_create("unprotected-control",MFD_CLOEXEC);
        if(file<0||ftruncate(file,(off_t)length))return -1;
        void *staging=mmap(0,length,PROT_READ|PROT_WRITE,MAP_SHARED,file,0);
        if(staging==MAP_FAILED){close(file);return -2;}
        memcpy(staging,start,length);
        if(mremap(staging,length,length,MREMAP_MAYMOVE|MREMAP_FIXED,start)!=start)return -3;
        *file_out=file;return 0;
    }
    struct lock_token token=lock();
    int result=share_convert((uintptr_t)start,length);
    unlock(token);
    if(result)return result;
    struct share_region r;
    if(!share_region_at((uintptr_t)start,&r))return -4;
    char path[128];
    snprintf(path,sizeof path,"/proc/self/map_files/%lx-%lx",(unsigned long)r.address,(unsigned long)r.end);
    *file_out=open(path,O_RDWR|O_CLOEXEC);
    return *file_out<0 ? -errno : 0;
}

static int maps_shared(void *address)
{
    FILE *f = fopen("/proc/self/maps", "r");
    char line[512];
    int shared = -1;
    while (f && fgets(line, sizeof line, f)) {
        unsigned long lo, hi; char perms[5];
        if (sscanf(line, "%lx-%lx %4s", &lo, &hi, perms) == 3 && lo <= (uintptr_t)address && (uintptr_t)address < hi) {
            shared = perms[3] == 's';
            break;
        }
    }
    if (f) fclose(f);
    return shared;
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
    range = mmap(0, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (range == MAP_FAILED) return 10;
    memset(range, 0, 3 * PAGE); /* pages 3 and 4 start unpopulated */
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
    struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);
    atomic_store(&late_go, 1);
    int converted = convert(range, length, &file);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    uint64_t at_convert[WRITERS];
    for (int w = 0; w < WRITERS; w++) at_convert[w] = atomic_load(&passes[w]);
    while (atomic_load(&passes[0]) < at_convert[0] + 1000) ;
    int child_status = -1, child_ok = -1;
    if (fork_check && !converted && (fork_mode == 1 || fork_mode == 2)) {
        pid_t child=fork_mode==1 ? (pid_t)xsim_sys_fork() : fork();
        if(!child)_exit(child_checks());
        if(child<0)return 12;
        waitpid(child,&child_status,0);
        child_ok=WIFEXITED(child_status)&&WEXITSTATUS(child_status)==0&&
            *(volatile uint64_t *)(range+2000)!=0xc0ffee;
    }
    if (fork_check && fork_mode == 3 && early_child > 0) {
        waitpid(early_child, &child_status, 0);
        child_ok = WIFEXITED(child_status) && WEXITSTATUS(child_status) == 0 &&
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
        uint64_t *other = mmap(0, length, PROT_READ, MAP_SHARED, file, 0);
        via_file = other != MAP_FAILED && other[64 / 8] == *(volatile uint64_t *)(range + 64);
        if (other != MAP_FAILED) munmap(other, length);
        close(file);
    }
    int after_shared = maps_shared(range);
    long micros = (t1.tv_sec - t0.tv_sec) * 1000000L + (t1.tv_nsec - t0.tv_nsec) / 1000;
    if (round < 3 || converted || lost || torn || !via_file || before_shared != 0 || after_shared != 1 || (fork_check && child_ok != 1))
        printf("round=%d convert=%d micros=%ld before_shared=%d after_shared=%d lost=%d torn=%d via_file=%d fork_check=%d child_ok=%d child_status=%#x writes=%llu late_writes=%llu\n",
               round, converted, micros, before_shared, after_shared, lost, torn, via_file, fork_check, child_ok, child_status,
               (unsigned long long)atomic_load(&passes[0]), (unsigned long long)atomic_load(&late_passes));
    munmap(range, length);
    forget((uintptr_t)range,length);
    return converted || lost || torn || !via_file || before_shared != 0 || after_shared != 1 || (fork_check && child_ok != 1);
}

int main(int argc, char **argv)
{
    const char *mode = argc > 1 ? argv[1] : "--fork-after";
    if(!strcmp(mode,"--deallocate-barrier")){
        void *p=mmap(0,PAGE,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if(p==MAP_FAILED)return 44;
        deallocate_range=(uintptr_t)p;
        pthread_t writer;
        if(pthread_create(&writer,0,export_during_deallocate,0))return 45;
        int removed=xsim_mach_vm_deallocate(mach_task_self_,deallocate_range,PAGE);
        pthread_join(writer,0);
        printf("deallocate_serialized=%d unmap=%d export_after_unmap=%d\n",deallocate_serialized,removed,export_result);
        return deallocate_serialized&&!removed&&export_result==K_NOT_SUPPORTED?0:46;
    }
    if(!strcmp(mode,"--memory-entry")){
        static const struct {int prot,perm,expected_kr,expected_prot,expected_max;} cases[]={
            {PROT_READ|PROT_WRITE,0x400043,0,3,7},
            {PROT_READ|PROT_WRITE,0x400041,0,3,7},
            {PROT_READ,0x400043,0,1,1},
            {PROT_READ,0x400041,0,1,1},
        };
        for(size_t i=0;i<sizeof(cases)/sizeof(cases[0]);i++){
            unsigned char *p=mmap(0,PAGE,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
            if(p==MAP_FAILED)return 47;
            p[0]=(unsigned char)(0x50+i);p[PAGE-1]=(unsigned char)(0xa0+i);
            if(cases[i].prot!=(PROT_READ|PROT_WRITE)&&mprotect(p,PAGE,cases[i].prot))return 48;
            uint64_t sz=PAGE;uint32_t handle=0;
            int r=xsim_mach_make_memory_entry_64(mach_task_self_,&sz,(uintptr_t)p,cases[i].perm,&handle,0);
            struct share_region reg;
            int ok=!r&&handle&&share_region_at((uintptr_t)p,&reg)&&reg.shared&&reg.protection==cases[i].expected_prot&&
                p[0]==(unsigned char)(0x50+i)&&p[PAGE-1]==(unsigned char)(0xa0+i);
            int slot_ok=0;
            for(int j=0;j<COUNT;j++)if(objects[j].converted&&objects[j].address==(uintptr_t)p&&objects[j].maximum==cases[i].expected_max)slot_ok=1;
            munmap(p,PAGE);forget((uintptr_t)p,PAGE);
            if(!ok||!slot_ok)return 49;
        }
        printf("memory_entry_share_rw_ro=1\n");
        return 0;
    }
    if(!strcmp(mode,"--file-ro-share")){
        char path[]="/tmp/xsim-file-ro-share-XXXXXX";
        int fd=mkstemp(path);
        if(fd<0)return 50;
        if(unlink(path)||ftruncate(fd,PAGE)){close(fd);return 51;}
        unsigned char b0=0x31,b1=0x9c;
        if(pwrite(fd,&b0,1,0)!=1||pwrite(fd,&b1,1,PAGE-1)!=1){close(fd);return 52;}
        unsigned char *p=mmap(0,PAGE,PROT_READ,MAP_PRIVATE,fd,0);
        if(p==MAP_FAILED){close(fd);return 53;}
        uint64_t sz=PAGE;uint32_t handle=0;
        int rc=xsim_mach_make_memory_entry_64(mach_task_self_,&sz,(uintptr_t)p,0x500041,&handle,0);
        struct share_region reg;
        int ro_ok=!rc&&handle&&share_region_at((uintptr_t)p,&reg)&&reg.shared==1&&reg.protection==1&&
            p[0]==b0&&p[PAGE-1]==b1;
        int slot_ok=0;
        for(int j=0;j<COUNT;j++){
            if(objects[j].converted&&objects[j].address==(uintptr_t)p&&objects[j].maximum==1)slot_ok=1;
        }
        unsigned char f0=0,f1=0;
        int file_ok=pread(fd,&f0,1,0)==1&&pread(fd,&f1,1,PAGE-1)==1&&f0==b0&&f1==b1;
        munmap(p,PAGE);forget((uintptr_t)p,PAGE);
        if(!ro_ok||!slot_ok||!file_ok){close(fd);return 54;}

        unsigned char *rw=mmap(0,PAGE,PROT_READ|PROT_WRITE,MAP_PRIVATE,fd,0);
        if(rw==MAP_FAILED){close(fd);return 55;}
        uint64_t rw_sz=PAGE;uint32_t rw_handle=0;
        int rw_rc=xsim_mach_make_memory_entry_64(mach_task_self_,&rw_sz,(uintptr_t)rw,0x500043,&rw_handle,0);
        struct share_region rw_reg;
        int rw_ok=rw_rc==K_NOT_SUPPORTED&&rw_handle==0&&
            share_region_at((uintptr_t)rw,&rw_reg)&&rw_reg.shared==0&&rw_reg.protection==3&&
            rw[0]==b0&&rw[PAGE-1]==b1;
        munmap(rw,PAGE);
        close(fd);
        if(!rw_ok)return 56;
        printf("file_ro_share_ok=1 file_rw_refused=%d\n",rw_rc);
        return 0;
    }
    if(!strcmp(mode,"--unsupported")){
        struct {uint32_t version;int pid;} header={0x20080522,0};
        struct {uint32_t effective,permitted,inheritable;} capabilities[2];
        if(__linux_syscall(125,(long)&header,(long)capabilities,0,0,0,0))return 40;
        capabilities[0].effective&=~(1U<<19); /* this fixture's CAP_SYS_PTRACE only */
        if(__linux_syscall(126,(long)&header,(long)capabilities,0,0,0,0))return 41;
        unsigned char *p=mmap(0,PAGE,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if(p==MAP_FAILED)return 42;
        p[0]=0x71;p[PAGE-1]=0x29;
        int result=share_convert((uintptr_t)p,PAGE);
        int intact=p[0]==0x71&&p[PAGE-1]==0x29&&maps_shared(p)==0;
        printf("unsupported result=%d source_private_and_unchanged=%d\n",result,intact);
        munmap(p,PAGE);
        return result==K_NOT_SUPPORTED&&intact?0:43;
    }
    unprotected_control = !strcmp(mode, "--no-protect");
    fork_mode = !strcmp(mode, "--fork-after") ? 1 : !strcmp(mode, "--fork-after-unfixed") ? 2 :
                !strcmp(mode, "--fork-before") ? 3 : 0;
    if (!unprotected_control && !fork_mode) { fprintf(stderr, "unknown mode %s\n", mode); return 2; }
    int failures = 0;
    for (int round = 0; round < ROUNDS; round++) failures += round_trip(round, fork_mode ? 1 : 0) != 0;
    printf("private_vm_share_fixture mode=%s rounds=%d failures=%d uid=%d\n", mode + 2, ROUNDS, failures, (int)getuid());
    return failures ? 1 : 0;
}
