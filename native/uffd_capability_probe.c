/* Report whether this Darwin process (under Darling) can use Linux
 * userfaultfd write protection: open without UFFD_USER_MODE_ONLY, negotiate
 * WP_UNPOPULATED and WP_HUGETLBFS_SHMEM, register and write-protect one
 * private anonymous page and one shared memory-file page, then clear it.
 * Also prints this task's Linux capability and seccomp lines. Raw Linux
 * syscalls only; nothing is shared or exported.
 */
#include <stdint.h>
#include <stddef.h>
extern long __linux_syscall(long,long,long,long,long,long,long);
extern int printf(const char *,...),fflush(void *),getpid(void);
enum { SYS_READ=0, SYS_CLOSE=3, SYS_MMAP=9, SYS_MUNMAP=11, SYS_IOCTL=16, SYS_FTRUNCATE=77,
       SYS_OPENAT=257, SYS_USERFAULTFD=323, SYS_MEMFD_CREATE=319, O_CLOEXEC=0x80000, PAGE=4096 };
#define UFFD_API 0xAAULL
#define UFFDIO_API 0xc018aa3fUL
#define UFFDIO_REGISTER 0xc020aa00UL
#define UFFDIO_UNREGISTER 0x8010aa01UL
#define UFFDIO_WRITEPROTECT 0xc018aa06UL
#define FEATURE_WP_HUGETLBFS_SHMEM (1ULL<<12)
#define FEATURE_WP_UNPOPULATED (1ULL<<13)
struct api { uint64_t api,features,ioctls; };
struct range { uint64_t start,len; };
struct reg { struct range range;uint64_t mode,ioctls; };
struct wp { struct range range;uint64_t mode; };

static void status_lines(void)
{
    char text[4096];long fd=__linux_syscall(SYS_OPENAT,-100,(long)"/proc/self/status",0,0,0,0),n=0,got;
    if(fd<0){printf("status_error=%ld\n",fd);return;}
    while(n<(long)sizeof(text)-1&&(got=__linux_syscall(SYS_READ,fd,(long)text+n,sizeof(text)-1-n,0,0,0))>0)n+=got;
    __linux_syscall(SYS_CLOSE,fd,0,0,0,0,0);text[n]=0;
    for(char *line=text;*line;){
        char *end=line;while(*end&&*end!='\n')end++;
        char saved=*end;*end=0;
        if((line[0]=='C'&&line[1]=='a'&&line[2]=='p'&&line[3]=='E')||(line[0]=='S'&&line[1]=='e'&&line[2]=='c')||
           (line[0]=='U'&&line[1]=='i'&&line[2]=='d')||(line[0]=='N'&&line[1]=='S'&&line[2]=='p'))
            printf("status %s\n",line);
        *end=saved;line=*end?end+1:end;
    }
}

static long try_page(long uffd,uint64_t address,const char *label)
{
    struct reg r={{address,PAGE},2,0};
    long registered=__linux_syscall(SYS_IOCTL,uffd,(long)UFFDIO_REGISTER,(long)&r,0,0,0);
    struct wp w={{address,PAGE},1};
    long protect=registered?-1:__linux_syscall(SYS_IOCTL,uffd,(long)UFFDIO_WRITEPROTECT,(long)&w,0,0,0);
    struct wp clear={{address,PAGE},0};
    long cleared=protect?-1:__linux_syscall(SYS_IOCTL,uffd,(long)UFFDIO_WRITEPROTECT,(long)&clear,0,0,0);
    struct range u={address,PAGE};
    long unregistered=registered?-1:__linux_syscall(SYS_IOCTL,uffd,(long)UFFDIO_UNREGISTER,(long)&u,0,0,0);
    printf("page %s register=%ld register_ioctls=%#llx writeprotect=%ld clear=%ld unregister=%ld\n",
           label,registered,(unsigned long long)r.ioctls,protect,cleared,unregistered);
    return registered||protect||cleared||unregistered;
}

int main(void)
{
    printf("uffd_capability_probe pid=%d\n",getpid());
    status_lines();
    long uffd=__linux_syscall(SYS_USERFAULTFD,O_CLOEXEC,0,0,0,0,0);
    printf("userfaultfd flags=O_CLOEXEC result=%ld\n",uffd);
    if(uffd<0){printf("uffd_capability=absent\n");fflush(0);return 0;}
    struct api a={UFFD_API,FEATURE_WP_UNPOPULATED|FEATURE_WP_HUGETLBFS_SHMEM,0};
    long api=__linux_syscall(SYS_IOCTL,uffd,(long)UFFDIO_API,(long)&a,0,0,0);
    printf("uffdio_api result=%ld features=%#llx ioctls=%#llx wp_unpopulated=%d wp_shmem=%d\n",api,
           (unsigned long long)a.features,(unsigned long long)a.ioctls,
           !!(a.features&FEATURE_WP_UNPOPULATED),!!(a.features&FEATURE_WP_HUGETLBFS_SHMEM));
    long anon=__linux_syscall(SYS_MMAP,0,PAGE,3,0x22,-1,0);
    long file=__linux_syscall(SYS_MEMFD_CREATE,(long)"xsim-uffd-capability",1,0,0,0,0);
    long sized=file<0?-1:__linux_syscall(SYS_FTRUNCATE,file,PAGE,0,0,0,0);
    long shared=sized?-1:__linux_syscall(SYS_MMAP,0,PAGE,3,1,file,0);
    int failed=api!=0||anon<0||shared<0;
    if(!failed){
        failed|=try_page(uffd,(uint64_t)anon,"private-anonymous")!=0;
        failed|=try_page(uffd,(uint64_t)shared,"shared-memory-file")!=0;
    }
    if(anon>=0)__linux_syscall(SYS_MUNMAP,anon,PAGE,0,0,0,0);
    if(shared>=0)__linux_syscall(SYS_MUNMAP,shared,PAGE,0,0,0,0);
    if(file>=0)__linux_syscall(SYS_CLOSE,file,0,0,0,0,0);
    __linux_syscall(SYS_CLOSE,uffd,0,0,0,0,0);
    printf("uffd_capability=%s\n",failed?"incomplete":"write-protect-available");fflush(0);
    return 0;
}
