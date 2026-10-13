#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...);
extern int snprintf(char *,size_t,const char *,...);
extern int strcmp(const char *,const char *);
extern char *mkdtemp(char *);
extern int open(const char *,int,...);
extern int close(int);
extern int symlink(const char *,const char *);
extern int unlink(const char *);
extern int rename(const char *,const char *);
extern int rmdir(const char *);
extern int getattrlist(const char *,void *,void *,size_t,unsigned long);
extern int getattrlistat(int,const char *,void *,void *,size_t,unsigned long);
extern int *__error(void);
struct attrs {uint16_t count,reserved;uint32_t common,volume,directory,file,fork;};
static struct attrs attrs={5,0,0x08000000,0,0,0,0};
static int check(int fd,const char *path,unsigned options,const char *expected,int error)
{
    union {uint32_t words[1030];char bytes[4120];} b;
    int r=getattrlistat(fd,path,&attrs,b.bytes,sizeof(b),options);
    printf("lookup fd=%d path=%s options=%u result=%d errno=%d value=%s\n",fd,path,options,r,*__error(),r?"<error>":b.bytes+12);
    if(error)return r!=-1||*__error()!=error;
    return r||b.words[1]!=8||strcmp(b.bytes+12,expected);
}
int main(void)
{
    char dir[]="/tmp/xsim-fullpath.XXXXXX",canonical[4120],file[512],link[512],dangling[512],moved[512],expected[512];
    if(!mkdtemp(dir)||getattrlist(dir,&attrs,canonical,sizeof(canonical),0))return 1;
    char *base=canonical+12;
    snprintf(file,sizeof(file),"%s/file",dir);
    snprintf(link,sizeof(link),"%s/link",dir);
    snprintf(dangling,sizeof(dangling),"%s/dangling",dir);
    int f=open(file,0x602,0000),d=open(dir,0);
    if(f<0||d<0||close(f)||symlink("file",link)||symlink("absent",dangling))return 2;
    snprintf(expected,sizeof(expected),"%s/file",base);
    if(check(-2,link,0,expected,0)||check(d,"./file",4,expected,0)||check(-1,file,0,expected,0))return 3;
    snprintf(expected,sizeof(expected),"%s/link",base);
    if(check(-2,link,1,expected,0))return 4;
    snprintf(expected,sizeof(expected),"%s/dangling",base);
    if(check(-2,dangling,1,expected,0)||check(-2,dangling,0,"",2))return 5;
    if(check(-1,"file",0,"",9)||check(d,"file/child",0,"",20)||check(d,"file",0x800,"",45))return 6;
    struct attrs old={5,0,0x10,0,0,0,0};uint32_t b[8]={0};
    if(getattrlist(file,&old,b,sizeof(b),0)||b[1]!=16)return 7;
    printf("unchanged_legacy_objtag=%u\n",b[1]);
    snprintf(moved,sizeof(moved),"%s.moved",dir);
    if(rename(dir,moved))return 8;
    snprintf(expected,sizeof(expected),"%s.moved/file",base);
    if(check(d,"file",0,expected,0))return 9;
    snprintf(file,sizeof(file),"%s/file",moved);snprintf(link,sizeof(link),"%s/link",moved);snprintf(dangling,sizeof(dangling),"%s/dangling",moved);
    if(unlink(file)||unlink(link)||unlink(dangling)||close(d)||rmdir(moved))return 10;
    return 0;
}
