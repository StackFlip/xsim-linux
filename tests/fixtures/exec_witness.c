#define _GNU_SOURCE
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
static int release_fd;
static int retain_old_mm(void *unused) {
    (void)unused; char byte;
    /* CLONE_VM shares memory, not the FD table. Retain only the release FD. */
    for (int fd=0;fd<1024;fd++) if(fd!=release_fd) close(fd);
    if (read(release_fd,&byte,1)!=1) _exit(90);
    _exit(0);
}
static void notify(int fd,const char *phase,void *address,pid_t retainer,int value) {
    char buf[256]; int n=snprintf(buf,sizeof(buf),"%s %ld %llu %ld %d",phase,(long)getpid(),(unsigned long long)(uintptr_t)address,(long)retainer,value);
    if(n<0 || (size_t)n>=sizeof(buf) || send(fd,buf,(size_t)n,0)!=n) _exit(91);
}
int main(int argc,char **argv) {
    if(argc!=6) return 80;
    if(prctl(PR_SET_NAME,"a tricky ) name",0,0,0)) return 95;
    const char *mode=argv[1]; int fd=atoi(argv[2]),listener=atoi(argv[3]);
    release_fd=atoi(argv[4]); pid_t retainer=(pid_t)atoi(argv[5]);
    void *p=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(p==MAP_FAILED) return 81;
    *(char *)p='A';
    if(!strcmp(mode,"after")) {
        notify(fd,"after",p,retainer,0);
    } else {
        if(fcntl(listener,F_SETFD,FD_CLOEXEC)<0) return 82;
        notify(fd,"before",p,0,0);
        char go;
        if(recv(fd,&go,1,0)!=1) return 83;
        if(!strcmp(mode,"exit")) return 0;
        if(!strcmp(mode,"unmap")) {
            if(munmap(p,4096)) return 84;
            close(listener); notify(fd,"unmap",p,0,0);
        } else if(!strcmp(mode,"prot_none")) {
            if(mprotect(p,4096,PROT_NONE)) return 85;
            close(listener); notify(fd,"prot_none",p,0,0);
        } else if(!strcmp(mode,"close_only")) {
            close(listener); notify(fd,"close_only",p,0,0);
        } else if((!strcmp(mode,"failed_exec") || !strcmp(mode,"failed_exec_byte"))) {
            execl("/nonexistent/xsim-exec-witness", "xsim-exec-witness",(char *)NULL);
            int saved=errno;
            if(!strcmp(mode,"failed_exec_byte") && write(listener,"F",1)!=1) return 96;
            close(listener); notify(fd,"failed_exec",p,0,saved);
        } else {
            if(!strcmp(mode,"exec_shared_mm")) {
                size_t size=1024*1024;
                void *stack=mmap(NULL,size,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_STACK,-1,0);
                if(stack==MAP_FAILED) return 86;
                retainer=clone(retain_old_mm,(char *)stack+size,CLONE_VM|SIGCHLD,NULL);
                if(retainer<0) return 87;
            } else if(!strcmp(mode,"exec_fork_copy")) {
                retainer=fork();
                if(retainer<0) return 88;
                if(!retainer) retain_old_mm(NULL);
            } else if(strcmp(mode,"exec")) return 89;
            char a[32],b[32],c[32],d[32];
            snprintf(a,sizeof(a),"%d",fd);snprintf(b,sizeof(b),"%d",listener);
            snprintf(c,sizeof(c),"%d",release_fd);snprintf(d,sizeof(d),"%ld",(long)retainer);
            execl("/proc/self/exe","old_mm_fixture","after",a,b,c,d,(char *)NULL);
            return 92;
        }
    }
    char done;
    if(recv(fd,&done,1,0)!=1) return 93;
    if(retainer>0) { int status; if(waitpid(retainer,&status,0)!=retainer || status) return 94; }
    return 0;
}
