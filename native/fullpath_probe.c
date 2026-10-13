#include <stddef.h>
#include <stdint.h>
extern int getattrlist(const char *,void *,void *,size_t,unsigned long);
extern int getattrlistat(int,const char *,void *,void *,size_t,unsigned long);
extern int printf(const char *,...);
extern int *__error(void);
extern int strcmp(const char *,const char *);
struct attrs {uint16_t count,reserved;uint32_t common,volume,directory,file,fork;};
int main(int argc,char **argv)
{
    const char *path=argc>1?argv[1]:"/tmp";
    struct attrs a={5,0,0x08000000,0,0,0,0};
    union {uint32_t words[1030];unsigned char bytes[4120];} b;
    int result=getattrlist(path,&a,b.bytes,sizeof(b),0);
    printf("fullpath result=%d errno=%d input=%s\n",result,*__error(),path);
    if(result)return 1;
    unsigned total=b.words[0],len=b.words[2];
    printf("total=%u offset=%u length=%u path=%s\n",total,b.words[1],len,b.bytes+12);
    if(b.words[1]!=8||!len||total!=12+((len+3)&~3u)||total>sizeof(b))return 2;
    for(size_t n=0;n<17;n++) {
        for(size_t k=0;k<sizeof(b);k++)b.bytes[k]=0xa5;
        result=getattrlist(path,&a,b.bytes,n,0);
        printf("capacity=%zu result=%d errno=%d header=%u\n",n,result,*__error(),b.words[0]);
        if(n<4?result!=-1||*__error()!=34:result||b.words[0]!=total)return 3;
        for(size_t k=n;k<sizeof(b);k++)if(b.bytes[k]!=0xa5)return 4;
    }
    result=getattrlistat(-2,path,&a,b.bytes,sizeof(b),0);
    printf("at result=%d errno=%d\n",result,*__error());
    if(result)return 5;
    result=getattrlist("/xsim-nonexistent-fullpath-control",&a,b.bytes,sizeof(b),0);
    if(result!=-1||*__error()!=2)return 6;
    result=getattrlist(path,&a,(void *)1,sizeof(b),0);
    if(result!=-1||*__error()!=14)return 7;
    return 0;
}
