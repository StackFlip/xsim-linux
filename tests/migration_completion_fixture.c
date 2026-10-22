/* Standalone Linux fixture; links no project adapters or kernel candidate. */
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>

struct constant_string { void *isa; unsigned long flags; const char *chars; unsigned long length; };
struct constant_string key={0,0x7c8,"LastSystemVersion",17};
struct constant_string domain={0,0x7c8,"com.apple.migration",19};
struct constant_string user={0,0x7c8,"fixture-user",12};
struct constant_string host={0,0x7c8,"fixture-host",12};
char build_value[256]="fixture-build";
char request_value[256]="fixture-request";
char reply_value[256]="fixture-reply";
char description[]="fixture write rejected";
volatile sig_atomic_t handled;
int failmode;
static void handler(int sig) { (void)sig; ++handled; }
void complete(void);
__asm__(
".text\n.global complete\ncomplete:\n.global completion_entry\ncompletion_entry:\n"
"push %rbp\nmov %rsp,%rbp\n"
"lea key(%rip),%rdi\nlea build_value(%rip),%rsi\nlea domain(%rip),%rdx\nlea user(%rip),%rcx\nlea host(%rip),%r8\n"
".global set_call\nset_call:\ncall fixture_set\n.global set_return\nset_return:\nnop\n"
"lea domain(%rip),%rdi\nlea user(%rip),%rsi\nlea host(%rip),%rdx\n"
".global sync_call\nsync_call:\ncall fixture_sync\n.global sync_return\nsync_return:\nnop\nleave\nret\n"
"fixture_set:\npush %rbp\nmov %rsp,%rbp\npush %r14\nsub $8,%rsp\n"
"mov $0x111,%edi\nlea request_value(%rip),%rsi\n"
".global send_call\nsend_call:\ncall fixture_reply\n.global send_reply\nsend_reply:\nnop\n"
"mov %rax,%r14\nmov $7,%eax\n.global error_type\nerror_type:\nnop\n"
"lea description(%rip),%rax\n.global error_description\nerror_description:\nnop\n"
"add $8,%rsp\npop %r14\nleave\nret\n"
"fixture_reply:\ncmpl $2,failmode(%rip)\nje fixture_fault\nlea reply_value(%rip),%rax\nret\n"
"fixture_fault:\nxor %eax,%eax\nmovl $1,(%rax)\nret\n"
"fixture_sync:\n.global source_flags\nsource_flags:\nnop\nxor %eax,%eax\nret\n");

int main(int argc,char **argv) {
    if(argc!=4)return 64;
    struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);
    alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
    signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
    FILE *out=fopen(argv[1],"w");fprintf(out,"%d",getpid());fclose(out);
    while(access(argv[2],F_OK))usleep(10000);
    raise(SIGRTMIN+1);__asm__ volatile("int3");
    printf("handled=%d before request\n",handled);fflush(stdout);
    failmode=atoi(argv[3]);if(failmode==1)sleep(4);
    complete();
    printf("handled=%d\n",handled);fflush(stdout);
    *(volatile int *)0=1;
}
