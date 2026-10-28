/* Darwin ABI exercised via explicit two-level imports, including INODE64. */
extern int printf(const char*,...),open(const char*,int,...),close(int);
extern int *__error(void); extern void *dlsym(void*,const char*);
typedef unsigned long u64;
static u64 (*count)(int);
static u64 total(void){u64 n=0;if(count)for(int j=0;j<14;j++)n+=count(j);return n;}
static unsigned char b[2168*256];
static void clear(void){for(unsigned j=0;j<sizeof(b);j++)b[j]=0xa5;}
static void dump(const char*name,int fail,int r,int e,u64 before,int size){
 printf("case=%s fail=%d rc=%d errno=%d delta=%lu bytes=",name,fail,r,e,total()-before);
 for(int j=0;j<size;j++)printf("%02x",b[j]);printf("\n");
}
#define RUN(id,name,decl,args,size) {extern int call_##id decl __asm__("_" name);for(int fail=0;fail<2;fail++){clear();*__error()=77;u64 n=total();int r=call_##id args;int e=*__error();dump(name,fail,r,e,n,size);}}
int main(int argc,char**argv){
 if(argc!=2)return 2;
 count=dlsym((void*)-2,"xsim_fs_count");
 int fd=open(argv[1],0);if(fd<0)return 3;
 const char *missing="/xsim-no-such-interpose-path-20261029";
 RUN(0,"getfsstat",(void*,int,int),(fail?0:b,fail?0:sizeof(b),2),fail?0:(r>0?sizeof(b):0));
 RUN(1,"getfsstat64",(void*,int,int),(fail?0:b,fail?0:sizeof(b),2),fail?0:(r>0?sizeof(b):0));
 RUN(2,"getfsstat$INODE64",(void*,int,int),(fail?0:b,fail?0:sizeof(b),2),fail?0:(r>0?sizeof(b):0));
 RUN(3,"statfs",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(4,"statfs64",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(5,"statfs$INODE64",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(6,"fstatfs",(int,void*),(fail?-1:fd,b),4096);
 RUN(7,"fstatfs64",(int,void*),(fail?-1:fd,b),4096);
 RUN(8,"fstatfs$INODE64",(int,void*),(fail?-1:fd,b),4096);
 RUN(9,"stat",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(10,"stat64",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(11,"stat$INODE64",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(12,"fstat",(int,void*),(fail?-1:fd,b),4096);
 RUN(13,"fstat64",(int,void*),(fail?-1:fd,b),4096);
 RUN(14,"fstat$INODE64",(int,void*),(fail?-1:fd,b),4096);
 RUN(15,"lstat",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(16,"lstat64",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(17,"lstat$INODE64",(const char*,void*),(fail?missing:argv[1],b),4096);
 RUN(18,"fstatat",(int,const char*,void*,int),(-2,fail?missing:argv[1],b,0),4096);
 RUN(19,"fstatat64",(int,const char*,void*,int),(-2,fail?missing:argv[1],b,0),4096);
 RUN(20,"fstatat$INODE64",(int,const char*,void*,int),(-2,fail?missing:argv[1],b,0),4096);
 void *(*original)(void)=dlsym((void*)-2,"xsim_fs_original_getfsstat64");
 if(original){int (*private_call)(void*,int,int)=(void*)((char*)original()-0x42ebc+0x620a0);u64 n=total();*__error()=77;int r=private_call(0,0,2);dump("private_getfsstat64",0,r,*__error(),n,0);}
 close(fd);return 0;
}
