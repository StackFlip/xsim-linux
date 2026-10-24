#define _GNU_SOURCE
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
long xsim_fcntl_protection(int,int,long);
#define CHECK(x) do { if(!(x)){fprintf(stderr,"line %d: %s errno=%d\n",__LINE__,#x,errno);return 1;} }while(0)
int main(void){
 const char *temporary=getenv("TMPDIR");
 if(!temporary) temporary="/tmp";
 if(!*temporary){fprintf(stderr,"TMPDIR must name a directory\n");return 1;}
 char *dir=NULL,*path=NULL,*fifo=NULL;
 CHECK(asprintf(&dir,"%s/fcntl-protection.XXXXXX",temporary)>=0);
 CHECK(mkdtemp(dir));
 CHECK(asprintf(&path,"%s/file",dir)>=0);CHECK(asprintf(&fifo,"%s/fifo",dir)>=0);
 int file=open(path,O_CREAT|O_RDWR,0600),directory=open(dir,O_RDONLY|O_DIRECTORY),p[2],s=socket(AF_UNIX,SOCK_STREAM,0);
 CHECK(file>=0&&directory>=0&&pipe(p)==0&&s>=0);
 for(int cmd=63;cmd<=64;cmd++){
  CHECK(xsim_fcntl_protection(-1,cmd,4)==-9);
  CHECK(xsim_fcntl_protection(p[0],cmd,4)==-9);CHECK(xsim_fcntl_protection(p[1],cmd,4)==-9);
  CHECK(xsim_fcntl_protection(s,cmd,4)==-9);
  CHECK(xsim_fcntl_protection(file,cmd,4)==-45);CHECK(xsim_fcntl_protection(directory,cmd,4)==-45);
 }
 int rd=open(path,O_RDONLY);CHECK(rd>=0);CHECK(xsim_fcntl_protection(rd,64,4)==-45);
 CHECK(mkfifo(fifo,0600)==0);int named=open(fifo,O_RDONLY|O_NONBLOCK);CHECK(named>=0);CHECK(xsim_fcntl_protection(named,63,0)==-45);
 CHECK(xsim_fcntl_protection(file,1,7)==1234567+file+1+7);
 if(geteuid()==0){
  CHECK(syscall(SYS_setresuid,-1,65534,-1)==0);
  long set=xsim_fcntl_protection(file,64,4),get=xsim_fcntl_protection(file,63,0),pipe_set=xsim_fcntl_protection(p[0],64,4);
  CHECK(syscall(SYS_setresuid,-1,0,-1)==0);CHECK(set==-9&&get==-45&&pipe_set==-9);
 }
 close(named);close(rd);close(file);close(directory);close(p[0]);close(p[1]);close(s);CHECK(unlink(fifo)==0&&unlink(path)==0&&rmdir(dir)==0);
 free(fifo);free(path);free(dir);
 puts("fcntl protection descriptor, authorization, named FIFO and forwarding controls pass");return 0;
}
