/* Authored read-only Darwin filesystem probe; no CFBundle or Apple main. */
#include <stdint.h>
#include <stddef.h>
typedef struct { uint16_t count,reserved; uint32_t common,volume,directory,file,fork; } attrs;
extern int printf(const char *, ...), fflush(void *), *__error(void);
extern int stat(const char *,void *), lstat(const char *,void *), fstatat(int,const char *,void *,int), fstat(int,void *);
extern int open(const char *,int,...), close(int), getattrlistbulk(int,const void *,void *,size_t,uint64_t);
static void dump(const char *operation,const char *path,int result,int error,const unsigned char *buffer,size_t bytes) {
    printf("BUNDLE_PROBE op=%s path=%s result=%d errno=%d bytes=",operation,path,result,error);
    for(size_t i=0;i<bytes;i++)printf("%02x",buffer[i]);
    printf("\n");fflush(0);
}
int main(int argc,char **argv) {
    if(argc<2)return 2;
    for(int n=1;n<argc;n++) {
        unsigned char b[65536];
        for(int op=0;op<3;op++) {
            for(size_t i=0;i<144;i++)b[i]=0xa5;
            *__error()=0;
            int rc=op==0?stat(argv[n],b):op==1?lstat(argv[n],b):fstatat(-2,argv[n],b,0);
            int error=*__error();dump(op==0?"stat":op==1?"lstat":"fstatat",argv[n],rc,error,b,144);
        }
        *__error()=0;int fd=open(argv[n],0),error=*__error();dump("open",argv[n],fd,error,b,0);
        if(fd<0)continue;
        *__error()=0;int rc=fstat(fd,b);error=*__error();dump("fstat",argv[n],rc,error,b,144);
        attrs a={5,0,0xa004000dU,0,4,0,0};
        for(size_t i=0;i<sizeof(b);i++)b[i]=0xa5;
        *__error()=0;rc=getattrlistbulk(fd,&a,b,sizeof(b),0x20);error=*__error();
        size_t used=0;
        if(rc>0)for(int j=0;j<rc && used+4<=sizeof(b);j++) {
            uint32_t length;__builtin_memcpy(&length,b+used,4);
            if(length<4 || length>sizeof(b)-used)break;
            used+=length;
        }
        dump("getattrlistbulk",argv[n],rc,error,b,used);close(fd);
    }
    return 0;
}
