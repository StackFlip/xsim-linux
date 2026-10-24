#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...),snprintf(char *,size_t,const char *,...),strcmp(const char *,const char *);
extern int open(const char *,int,...),close(int),mkdir(const char *,unsigned),chmod(const char *,unsigned),unlink(const char *),rmdir(const char *),pipe(int *),fcntl(int,int,...),*__error(void);
extern int __linux_syscall(int,long,long,long,long,long,long);
static int checks,failures,baseline;
static void check(const char *label,int fd,int cmd,int expected){
 *__error()=0;int result=fcntl(fd,cmd,4),error=*__error();
 printf("%s command=%d result=%d errno=%d expected=%d\n",label,cmd,result,error,baseline?22:expected);
 checks++;if(result!=-1||error!=(baseline?22:expected))failures++;
}
int main(int argc,char **argv){
 if(argc!=3)return 2;baseline=!strcmp(argv[1],"baseline");
 char path[4096];snprintf(path,sizeof(path),"%s/file",argv[2]);
 if(mkdir(argv[2],0755))return 3;
 int dir=open(argv[2],0),file=open(path,0x602,0600),fds[2];
 if(dir<0||file<0||pipe(fds))return 4;
 for(int cmd=63;cmd<=64;cmd++){
  check("directory",dir,cmd,45);check("regular",file,cmd,45);
  check("closed",-1,cmd,9);check("pipe-read",fds[0],cmd,9);check("pipe-write",fds[1],cmd,9);
 }
 int readfd=open(path,0);if(readfd<0)return 5;
 check("read-only-open-writable-vnode",readfd,64,45);
 /* Exercise vnode authorization independently of descriptor open flags.
  * The raw entry avoids Darling RPC transport while this thread's actual
  * Linux effective UID is temporarily unprivileged. Restore it before print. */
 long (*raw)(int,int,long)=(void *)((uintptr_t)&__linux_syscall+XSIM_RAW_FCNTL_DELTA);
 long previous=__linux_syscall(107,0,0,0,0,0,0);
 long changed=__linux_syscall(117,-1,65534,-1,0,0,0);
 long denied=raw(file,64,4),getter=raw(file,63,0),nonvnode=raw(fds[0],64,4);
 long restored=__linux_syscall(117,-1,previous,-1,0,0,0);
 printf("authorization linux_euid=%ld changed=%ld restored=%ld setter=%ld getter=%ld pipe=%ld\n",previous,changed,restored,denied,getter,nonvnode);
 checks+=3;if(changed||restored||denied!=(baseline?-22:-9)||getter!=(baseline?-22:-45)||nonvnode!=(baseline?-22:-9))failures++;
 close(readfd);close(dir);close(file);close(fds[0]);close(fds[1]);
 if(unlink(path)||rmdir(argv[2]))return 6;
 printf("fcntl_protection checks=%d failures=%d mode=%s\n",checks,failures,argv[1]);return failures?1:0;
}
