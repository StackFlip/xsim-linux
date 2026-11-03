/* CSI __URLReplaceObject static shape: one descriptor + 1024 path bytes. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...),snprintf(char *,size_t,const char *,...);
extern int open(const char *,int,...),close(int),unlink(const char *),chmod(const char *,unsigned short);
extern long syscall(long,...);
extern int *__error(void);
struct request {uint32_t offset;int32_t flags,pad[2];char path[1024];};
_Static_assert(sizeof(struct request)==1040,"original caller allocation");
int main(int argc,char **argv)
{
    if(argc!=2)return 2;
    uint32_t gu=0,gg=0,groups[16]={0};
    long u=syscall(24),g=syscall(47),t=syscall(286,&gu,&gg),n=syscall(79,16,groups);
    printf("CREDENTIALS uid=%ld gid=%ld tid=%ld groups=%ld errno=%d\n",u,g,t,n,*__error());
    if(n<0) {
        uint32_t group=(uint32_t)g;
        long setup=syscall(80,1,&group);
        printf("GROUP_SETUP real_gid=%u rc=%ld errno=%d\n",group,setup,*__error());
        if(setup)return 4;
    }
    struct request r={16,0x400,{0,0},{0}};
    snprintf(r.path,sizeof(r.path),"%s/destination.csstore",argv[1]);
    int fd=open(r.path,0x602,0600);if(fd<0)return 3;close(fd);
    int result=99;*__error()=0;
    long rc=syscall(284,&r,sizeof(r),&result,1000);
    printf("ACCESS shape=1040 count=1 offset=16 flags=0x400 path=%s rc=%ld errno=%d result=%d\n",r.path,rc,*__error(),result);
    int pass=rc==0&&result==0;
    r.offset=0;*__error()=0;result=99;
    rc=syscall(284,&r,sizeof(r),&result,1000);
    printf("MALFORMED rc=%ld errno=%d result=%d\n",rc,*__error(),result);
    pass &= rc==-1&&*__error()==22&&result==99;
    r.offset=16;unlink(r.path);result=99;*__error()=0;
    rc=syscall(284,&r,sizeof(r),&result,1000);
    printf("MISSING rc=%ld errno=%d result=%d\n",rc,*__error(),result);
    pass &= rc==0&&result==2;
    printf("SUMMARY component_only=1 pass=%d original_bytes_captured=0\n",pass);
    return pass?0:1;
}
