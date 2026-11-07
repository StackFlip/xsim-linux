/* Synthetic copies only. Darwin layout and XNU attr order, no CF dependency. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...),fflush(void *), *__error(void);
extern int setgroups(int,const unsigned *),setgid(unsigned),setuid(unsigned),getuid(void);
extern int setattrlist(const char *,void *,void *,size_t,unsigned long);
extern int fsetattrlist(int,void *,void *,size_t,unsigned long),open(const char *,int,...),close(int);
struct attrs {uint16_t count,reserved;uint32_t common,vol,dir,file,fork;};
struct timespec64 {int64_t sec,nsec;};
static void run(const char *path,uint32_t mask,void *buf,size_t size){
 struct attrs a={5,0,mask,0,0,0,0};
 for(int fdform=0;fdform<2;fdform++){
  int fd=fdform?open(path,2):-1;if(fdform && fd<0){printf("OPEN errno=%d\n",*__error());return;}
  *__error()=0;
  int r=fdform?fsetattrlist(fd,&a,buf,size,1):setattrlist(path,&a,buf,size,1);
  printf("SET fdform=%d mask=%08x size=%lu options=1 rc=%d errno=%d\n",fdform,mask,(unsigned long)size,r,*__error());fflush(0);
  if(fdform)close(fd);
 }
}
int main(int argc,char **argv){
 if(argc!=2)return 2;unsigned groups[]={1000};
 if(setgroups(1,groups)||setgid(1000)||setuid(1000))return 3;
 printf("UID %d\n",getuid());
 struct {struct timespec64 birth;uint32_t uid,gid,mode;int32_t offset;uint32_t length;unsigned char uuid[16],groupuuid[16];uint32_t magic;unsigned char owner[16],group[16];uint32_t count,flags;} __attribute__((packed)) b={{123456789,0},1000,1000,0600,40,44,{0},{0},0x012cc16d,{0},{0},0xffffffff,0};
 run(argv[1],0x200,&b.birth,16);
 run(argv[1],0x200,&b.birth,0);
 run(argv[1],0x1c38200,&b,sizeof(b));
 /* Only owner/group/mode: valid but unavailable in this generic backend. */
 run(argv[1],0x38000,&b.uid,12);
 run(argv[1],0x20000,&b.mode,4);
 run(argv[1],1,&b,4);
 return 0;
}
