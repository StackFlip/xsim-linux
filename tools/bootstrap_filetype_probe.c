/* Read-only Darwin file-type comparison on caller-supplied scratch paths. */
#include <stdint.h>
#include <stddef.h>
extern long write(int,const void *,size_t);
extern int fflush(void *);
extern int setgroups(int,const unsigned *),setgid(unsigned),setuid(unsigned);
extern int printf(const char *,...), stat(const char *,void *),lstat(const char *,void *);
extern int getattrlist(const char *,void *,void *,size_t,unsigned long);
extern int getattrlistbulk(int,void *,void *,size_t,uint64_t),open(const char *,int,...),close(int),getuid(void),*__error(void);
extern char *dlerror(void);
extern void *dlopen(const char *,int),*dlsym(void *,const char *),*memset(void *,int,size_t),*memcpy(void *,const void *,size_t);
struct attrs {uint16_t count,reserved;uint32_t common,vol,dir,file,fork;};
#define printf(...) (printf(__VA_ARGS__),fflush(0))
static uint32_t u32(const void *p){uint32_t v;memcpy(&v,p,4);return v;}
static void dump(const char *tag,const char *path,struct attrs a,unsigned options){
 unsigned char b[8192];memset(b,0xa5,sizeof(b));int r=getattrlist(path,&a,b,sizeof(b),options),e=r?*__error():0;
 printf("ATTR tag=%s path=%s rc=%d errno=%d mask=%08x options=%x hex=",tag,path,r,e,a.common,options);
 size_t n=r?0:u32(b);if(n>sizeof(b))n=sizeof(b);for(size_t i=0;i<n;i++)printf("%02x",b[i]);printf("\n");
}
extern long listxattr(const char *,char *,size_t,int),flistxattr(int,char *,size_t,int);
extern long getxattr(const char *,const char *,void *,size_t,unsigned,int);
extern int setxattr(const char *,const char *,const void *,size_t,unsigned,int);
static int xattrs(char **argv){
 char b[512];
 for(int p=1;p<3;p++){
  for(int opt=0;opt<2;opt++){
   memset(b,0,sizeof(b));*__error()=2;
   long n=listxattr(argv[p],b,sizeof(b),opt);int e=*__error();
   printf("XATTR list path=%s size=512 options=%d rc=%ld errno=%d\n",argv[p],opt,n,e);
   if(n>0 && n<=(long)sizeof(b)){
    printf("XATTR names hex=");for(long i=0;i<n;i++)printf("%02x",(unsigned char)b[i]);printf("\n");
   }
   *__error()=2;n=listxattr(argv[p],0,0,opt);e=*__error();
   printf("XATTR list path=%s size=0 options=%d rc=%ld errno=%d\n",argv[p],opt,n,e);
  }
  *__error()=2;int fd=open(argv[p],0);int e=*__error();
  printf("XATTR open path=%s rc=%d errno=%d\n",argv[p],fd,e);
  if(fd>=0){*__error()=2;long n=flistxattr(fd,b,sizeof(b),0);e=*__error();printf("XATTR flist fd=%d rc=%ld errno=%d\n",fd,n,e);close(fd);}
 }
 const char *name="com.xsim.transfer-probe";
 *__error()=2;long n=getxattr(argv[1],name,b,sizeof(b),0,1);int e=*__error();printf("XATTR missing-get rc=%ld errno=%d\n",n,e);
 *__error()=2;int rc=setxattr(argv[1],name,"probe",5,0,1);e=*__error();printf("XATTR set-source rc=%d errno=%d\n",rc,e);
 if(rc==0){
  *__error()=2;n=getxattr(argv[2],name,0,0,0,1);e=*__error();printf("XATTR get-destination rc=%ld errno=%d\n",n,e);
  *__error()=2;n=getxattr(argv[1],name,b,sizeof(b),0,1);e=*__error();printf("XATTR get-source rc=%ld errno=%d\n",n,e);
  if(n>=0){*__error()=2;rc=setxattr(argv[2],name,b,(size_t)n,0,1);e=*__error();printf("XATTR set-destination rc=%d errno=%d\n",rc,e);}
 }
 return 0;
}
int main(int argc,char **argv){
 write(2,"FILETYPE_MAIN\n",14);
 if(argc!=4 && argc!=5)return 2;unsigned groups[]={1000};
 if(setgroups(1,groups)||setgid(1000)||setuid(1000)){printf("credential error=%d\n",*__error());return 9;}
 printf("UID %d\n",getuid());fflush(0);
 if(argc==5)return xattrs(argv);
 for(int p=1;p<4;p++){
  unsigned char s[144];memset(s,0,sizeof(s));int rc=stat(argv[p],s);uint16_t mode;memcpy(&mode,s+4,2);printf("STAT path=%s rc=%d errno=%d mode=%o\n",argv[p],rc,rc?*__error():0,mode);
  memset(s,0,sizeof(s));rc=lstat(argv[p],s);memcpy(&mode,s+4,2);printf("LSTAT path=%s rc=%d errno=%d mode=%o\n",argv[p],rc,rc?*__error():0,mode);
  dump("type",argv[p],(struct attrs){5,0,0x80000008U,0,0,0,0},0);
  dump("csi",argv[p],(struct attrs){5,0,0xd7dfde0dU,0,5,0x3601,0x350},0x25);
 }
 int fd=open(argv[3],0);if(fd<0)return 7;
 for(int tuple=0;tuple<2;tuple++){
 struct attrs a=tuple?(struct attrs){5,0,0xa004000dU,0,4,0,0}:(struct attrs){5,0,0x80000009U,0,0,0,0};unsigned char b[8192];memset(b,0xa5,sizeof(b));int n=getattrlistbulk(fd,&a,b,sizeof(b),tuple?0x20:0);
 printf("BULK tuple=%d rc=%d errno=%d hex=",tuple,n,n<0?*__error():0);size_t offset=0;for(int i=0;i<n;i++){uint32_t z=u32(b+offset);if(z<24||offset+z>sizeof(b))return 8;for(size_t j=0;j<z;j++)printf("%02x",b[offset+j]);offset+=z;}printf("\n");}close(fd);
 write(2,"FILETYPE_CF_LOAD\n",17);
 void *h=dlopen("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",2);if(!h){printf("CF load failed: %s\n",dlerror());return 3;}
 write(2,"FILETYPE_CF_LOADED\n",19);
 #define FN(ret,name,args) ret (*name)args=dlsym(h,#name);if(!name){printf("CF symbol failed: %s: %s\n",#name,dlerror());return 4;}
 FN(void *,CFURLCreateFromFileSystemRepresentation,(void *,const unsigned char *,long,unsigned char));
 FN(unsigned char,CFURLCopyResourcePropertyForKey,(void *,void *,void **,void **));
 FN(unsigned long,CFGetTypeID,(void *));FN(unsigned long,CFBooleanGetTypeID,(void));
 FN(unsigned char,CFBooleanGetValue,(void *));FN(unsigned char,CFStringGetCString,(void *,char *,long,unsigned));
 FN(void,CFShow,(void *));FN(void,CFRelease,(void *));
 write(2,"FILETYPE_CF_SYMBOLS_READY\n",26);
 const char *keys[]={"kCFURLIsRegularFileKey","kCFURLIsDirectoryKey","kCFURLFileResourceTypeKey"};
 for(int p=1;p<4;p++){
  long len=0;while(argv[p][len])len++;
  printf("CF_URL_CREATE path=%s\n",argv[p]);
  void *url=CFURLCreateFromFileSystemRepresentation(0,(unsigned char *)argv[p],len,p==3);
  if(!url)return 5;
  printf("CF_URL_READY path=%s\n",argv[p]);
  for(int k=0;k<3;k++){
   void **key=dlsym(h,keys[k]);if(!key)return 6;void *v=0,*e=0;
   printf("CF_QUERY path=%s key=%s\n",argv[p],keys[k]);
   int ok=CFURLCopyResourcePropertyForKey(url,*key,&v,&e);char value[256]="null";
   if(v){if(CFGetTypeID(v)==CFBooleanGetTypeID()){value[0]=CFBooleanGetValue(v)?'1':'0';value[1]=0;}else if(!CFStringGetCString(v,value,sizeof(value),0x08000100))value[0]='?';}
   printf("CF path=%s key=%s ok=%d value=%s error=%d\n",argv[p],keys[k],ok,value,e!=0);if(e){CFShow(e);CFRelease(e);}if(v)CFRelease(v);
  }CFRelease(url);
 }
 return 0;
}
