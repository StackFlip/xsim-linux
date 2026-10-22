/* Isolated host fixture. It links no project adapter or recovered native code. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>

static volatile sig_atomic_t handled;
static char *directory;
struct source { char reserved[56]; char *actual; } source;
_Static_assert(offsetof(struct source, actual)==0x38,"fixture source layout");
static void handler(int sig) { (void)sig; ++handled; }
void prepare(char *path,char *parent,char *base) {
    snprintf(path,1024,"%s/com.apple.migration.plist",directory);
    strcpy(parent,directory);
    strcpy(base,"com.apple.migration.plist");
}
void request(struct source *);
__asm__(
".text\n.global request\nrequest:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %r14\nsub $0x1120,%rsp\n"
"mov %rdi,%rbx\nmov %rdi,%r14\nlea -0x440(%rbp),%rdi\nlea -0xc60(%rbp),%rsi\nlea -0x850(%rbp),%rdx\ncall prepare\nmov $1,%eax\n"
".global path_ready\npath_ready:\nnop\nlea -0xc60(%rbp),%rdi\nmov $0x10000,%esi\nxor %eax,%eax\ncall open\n"
".global directory_return\ndirectory_return:\nnop\nmov %eax,-0x1104(%rbp)\nmov %eax,%edi\nlea -0x850(%rbp),%rsi\nxor %edx,%edx\nxor %eax,%eax\ncall openat\n"
".global file_return\nfile_return:\nnop\nmov %eax,%r12d\nmov -0x1104(%rbp),%edi\ncall close\ncall __errno_location\n"
".global darwin_error\ndarwin_error:\nnop\n"
".global accept_result\naccept_result:\nnop\nadd $0x1120,%rsp\npop %r14\npop %rbx\nleave\nret\n"
".global fcntl_return\nfcntl_return:\nnop\nret\n");

int main(int argc,char **argv) {
    if(argc!=4)return 64;
    struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);
    alarm(25);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
    signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);directory=argv[3];
    FILE *out=fopen(argv[1],"w");fprintf(out,"%d",getpid());fclose(out);
    while(access(argv[2],F_OK))usleep(10000);
    raise(SIGRTMIN+1);__asm__ volatile("int3");
    request(&source);
    printf("handled=%d actual=%p\n",handled,(void *)source.actual);fflush(stdout);
    *(volatile int *)0=1;
}
