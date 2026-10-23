/* Isolated host fixture for the preference write observer. It links no project
 * adapter or recovered native code. One request mirrors the frame and register
 * layout the observer reads in original CoreFoundation and libsystem_kernel:
 * it creates a plist under its final name, resolves its path, makes a failing
 * Sandbox-style call, then deletes the empty plist. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <unistd.h>

static volatile sig_atomic_t handled;
static char *directory;
static const char *reply_text;
static int channel[2];
struct source { char reserved[0x38]; char *actual; char *basename; char pad[0x74 - 0x48]; int euid; int egid; int unused0; int dirfd; int unused; } source = {.euid = 501, .egid = 20, .dirfd = -1};
_Static_assert(offsetof(struct source, actual) == 0x38, "fixture actual path offset");
_Static_assert(offsetof(struct source, basename) == 0x40, "fixture basename offset");
_Static_assert(offsetof(struct source, dirfd) == 0x80, "fixture directory fd offset");
static void handler(int sig) { (void)sig; ++handled; }

void prepare(char *path, char *parent, char *base) {
    snprintf(path, 1024, "%s/com.apple.example.plist", directory);
    strcpy(parent, directory);
    strcpy(base, "com.apple.example.plist");
}
int open_directory(const char *path) { return open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC); }
int open_existing(int dirfd, const char *name) { return openat(dirfd, name, O_RDONLY); }
int create_file(int dirfd, const char *name) { return openat(dirfd, name, O_RDONLY | O_CREAT, 0600); }
int get_path(int fd, char *buffer) {
    char link[64];
    snprintf(link, sizeof link, "/proc/self/fd/%d", fd);
    ssize_t length = readlink(link, buffer, 1023);
    if (length < 0) return -1;
    buffer[length] = 0;
    return 0;
}
long fail_with_errno(long error) { errno = (int)error; return -1; }
void populate_error_reply(const char *text) { reply_text = text; }
int empty_regular_file(int dirfd, const char *name) {
    struct stat info;
    return fstatat(dirfd, name, &info, AT_SYMLINK_NOFOLLOW) == 0 && S_ISREG(info.st_mode) && info.st_size == 0;
}
long kernel_sandbox_ms(const char *policy, int request, void *argument);
static int sandbox_success;
static int persist_write;
long downstream_failure(void) {
    char byte = 1;
    if (send(channel[0], &byte, 1, 0) != 1 || recv(channel[1], &byte, 1, 0) != 1) _exit(84);
    if (persist_write) {
        int fd = openat(source.dirfd, "temporary.plist", O_CREAT | O_WRONLY | O_TRUNC, 0600);
        if (fd < 0 || write(fd, "data", 4) != 4 || fsync(fd) || close(fd) ||
            renameat(source.dirfd, "temporary.plist", source.dirfd, source.basename)) _exit(85);
    }
    errno = EACCES; return -1;
}
void idle_accept_fixture(void) { }
long rpc_failure(const char *policy, int request, void *argument) {
    unsigned char frame[64] = {0}, received[64] = {0};
    int64_t reply[2] = {sandbox_success ? 0 : -38, 0}, answer[2] = {0};
    memcpy(frame, &policy, sizeof policy);
    memcpy(frame + 8, &request, sizeof request);
    memcpy(frame + 16, &argument, sizeof argument);
    struct iovec vec = {.iov_base = frame, .iov_len = sizeof frame};
    struct msghdr msg = {.msg_iov = &vec, .msg_iovlen = 1};
    if (sendmsg(channel[0], &msg, 0) != sizeof frame) _exit(80);
    vec.iov_base = received;
    if (recvmsg(channel[1], &msg, 0) != sizeof received || memcmp(frame, received, sizeof frame)) _exit(81);
    vec.iov_base = reply; vec.iov_len = sizeof reply;
    if (sendmsg(channel[1], &msg, 0) != sizeof reply) _exit(82);
    vec.iov_base = answer;
    if (recvmsg(channel[0], &msg, 0) != sizeof answer) _exit(83);
    return answer[0];
}
int passthrough(int fd, uint64_t mode) {
    struct { int64_t fd; uint64_t mode; } argument = {fd, mode};
    return (int)kernel_sandbox_ms("Sandbox", 12, &argument);
}
void request(struct source *);
void accept_request(struct source *);
void cleanup(struct source *);
__asm__(
".text\n"
".global accept_request\naccept_request:\npush %rbp\nmov %rsp,%rbp\npush %r15\npush %r14\npush %rbx\nsub $0x918,%rsp\n"
"mov %rdi,%r14\nmov $0x1234,%r15\nmovq $0x5678,-0x918(%rbp)\n"
"movq $1,-0x50(%rbp)\nmovq $2,-0x48(%rbp)\nmovq $3,-0x40(%rbp)\nmovq $4,-0x38(%rbp)\nmov $501,%ecx\nmov $20,%r8d\ncall request\n"
".global accept_message_return\naccept_message_return:\nnop\nadd $0x918,%rsp\npop %rbx\npop %r14\npop %r15\npop %rbp\nret\n"
".global kernel_sandbox_ms\nkernel_sandbox_ms:\n"
".global sandbox_entry\nsandbox_entry:\nnop\npush %rbp\nmov %rsp,%rbp\ncall rpc_failure\npop %rbp\n"
".global sandbox_return\nsandbox_return:\nnop\ncmp $-0xfff,%rax\njb 1f\nmov %rax,%rdi\nneg %rdi\njmp fail_with_errno\n1:\nret\n"
".global request\nrequest:\npush %rbp\nmov %rsp,%rbp\npush %r15\npush %r14\npush %r13\npush %r12\npush %rbx\nsub $0x1118,%rsp\n"
"mov %rdi,%rbx\nmovl $1,-0x1138(%rbp)\nmovb $0,-0x1134(%rbp)\n"
"lea -0x440(%rbp),%rdi\nlea -0xc60(%rbp),%rsi\nlea -0x850(%rbp),%rdx\ncall prepare\n"
"lea -0xc60(%rbp),%rdi\ncall open_directory\nmov %eax,-0x1104(%rbp)\nmov %eax,%edi\n"
".global select_site\nselect_site:\nnop\n"
"lea -0x850(%rbp),%rsi\ncall open_existing\n"
"mov -0x1104(%rbp),%edi\nlea -0x850(%rbp),%rsi\ncall create_file\nmov %eax,%r15d\nmovb $1,-0x1134(%rbp)\n"
".global create_join\ncreate_join:\nnop\n"
"mov %r15d,%edi\nlea -0x1070(%rbp),%rsi\ncall get_path\n"
".global getpath_return\ngetpath_return:\nnop\n"
"mov -0x1104(%rbp),%eax\nmov %eax,0x80(%rbx)\nlea -0x850(%rbp),%rdi\ncall strdup\nmov %rax,0x40(%rbx)\n"
"lea -0x1070(%rbp),%rdi\ncall strdup\nmov %rax,0x38(%rbx)\n"
"mov %r15d,%edi\nmov $0x102,%esi\ncall passthrough\n"
".global cf_sandbox_return\ncf_sandbox_return:\nnop\nmov %eax,%r12d\n"
".global post_cache\npost_cache:\nnop\ncall downstream_failure\n.global access_return\naccess_return:\nnop\n"
"lea reply_message(%rip),%rdi\n"
".global reply_error\nreply_error:\ncall populate_error_reply\n"
"mov %r15d,%edi\ncall close\nmov %rbx,%rdi\ncall cleanup\n"
".global request_complete\nrequest_complete:\nnop\n"
"add $0x1118,%rsp\npop %rbx\npop %r12\npop %r13\npop %r14\npop %r15\npop %rbp\nret\n"
".global cleanup\ncleanup:\npush %rbp\nmov %rsp,%rbp\npush %rbx\nsub $8,%rsp\nmov %rdi,%rbx\n"
"mov 0x80(%rbx),%edi\nmov 0x40(%rbx),%rsi\ncall empty_regular_file\ntest %eax,%eax\nje 2f\n"
"mov 0x80(%rbx),%edi\nmov 0x40(%rbx),%rsi\nxor %edx,%edx\ncall unlinkat\n"
".global cleanup_unlink_return\ncleanup_unlink_return:\nnop\n"
"2:\nadd $8,%rsp\npop %rbx\npop %rbp\nret\n"
".section .rodata\nreply_message:\n.asciz \"No write access to parent directory (fixture)\"\n.text\n");

static void wait_for(const char *path) { while (access(path, F_OK)) usleep(10000); }

int main(int argc, char **argv) {
    if (argc != 5 && argc != 6) return 64;
    struct rlimit limit = {0, 0};
    setrlimit(RLIMIT_CORE, &limit);
    alarm(40);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
    signal(SIGRTMIN + 1, handler);
    signal(SIGTRAP, handler);
    directory = argv[3];
    sandbox_success = !strcmp(argv[4], "success");
    persist_write = !strcmp(argv[4], "persist");
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, channel)) return 79;
    FILE *out = fopen(argv[1], "w");
    fprintf(out, "%d", getpid());
    fclose(out);
    wait_for(argv[2]);
    raise(SIGRTMIN + 1);
    __asm__ volatile("int3");
    if (!strcmp(argv[4], "wait")) {
        if (argc != 6) return 64;
        wait_for(argv[5]);
    }
    accept_request(&source);
    printf("handled=%d actual=%s reply=%s exists=%d\n", handled, source.actual ? source.actual : "(nil)",
           reply_text ? reply_text : "(nil)", faccessat(source.dirfd, "com.apple.example.plist", F_OK, 0) == 0);
    fflush(stdout);
    *(volatile int *)0 = 1;
}
