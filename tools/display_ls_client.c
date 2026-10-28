/* Authored caller of unmodified original LaunchServices APIs and real app data. */
extern void *dlopen(const char *,int), *dlsym(void *,const char *);
extern int printf(const char *,...),fflush(void *);
struct DlInfo {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct DlInfo *);
extern int open(const char *,int,...),dup2(int,int),close(int);
extern long write(int,const void *,unsigned long);
extern const char *dlerror(void);
extern unsigned int getuid(void),geteuid(void);
#ifndef WITNESS_PATH
#error WITNESS_PATH required
#endif
int main(int argc,char **argv){
 int log=open(WITNESS_PATH,0x601,0600);
 if(log<0)return 79;
 write(log,"client_main_enter\n",18);
 if(dup2(log,1)<0||dup2(log,2)<0)return 80;close(log);
 printf("darwin_uid=%u euid=%u\n",getuid(),geteuid());fflush(0);
#ifdef WITNESS_CONTROL
 return getuid()==1000&&geteuid()==1000?0:81;
#endif
 if(argc!=3)return 64;
 void *f=dlopen("/System/Library/Frameworks/Foundation.framework/Foundation",2);
 printf("foundation_load_return=%p error=%s\n",f,f?"none":dlerror());fflush(0);
 void *l=dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices",2);
 printf("coreservices_load_return=%p error=%s\n",l,l?"none":dlerror());fflush(0);
 void *o=dlopen("/usr/lib/libobjc.A.dylib",2);
 void *(*cls)(const char *)=dlsym(o,"objc_getClass");
 void *(*sel)(const char *)=dlsym(o,"sel_registerName");
 void *(*msg)(void *,void *,...)=dlsym(o,"objc_msgSend");
 void *(*imp)(void *,void *)=dlsym(o,"class_getMethodImplementation");
 if(!f||!l||!cls||!sel||!msg||!imp){printf("original_framework_load_failed\n");return 78;}
 void *pool=msg(cls("NSAutoreleasePool"),sel("new"));
 void *workspace=msg(cls("LSApplicationWorkspace"),sel("defaultWorkspace"));
 void *path=msg(cls("NSString"),sel("stringWithUTF8String:"),argv[1]);
 void *url=msg(cls("NSURL"),sel("fileURLWithPath:"),path);
 struct DlInfo image={0};void *method=imp(cls("LSApplicationWorkspace"),sel("registerApplication:"));
 if(!workspace||!url||!method||!dladdr(method,&image)){printf("original_API_missing\n");return 78;}
 printf("original_registration_call image=%s offset=%llu actual_app=%s\n",image.path,(unsigned long long)((char *)method-(char *)image.base),argv[1]);fflush(0);
 unsigned char (*boolmsg)(void *,void *,void *)=dlsym(o,"objc_msgSend");
 unsigned char ok=boolmsg(workspace,sel("registerApplication:"),url);
 printf("original_registration_return=%u\n",ok);fflush(0);
 void *identifier=msg(cls("NSString"),sel("stringWithUTF8String:"),argv[2]);
 printf("original_application_lookup_call identifier=%s API=LSApplicationProxy.applicationProxyForIdentifier:\n",argv[2]);fflush(0);
 void *proxy=msg(cls("LSApplicationProxy"),sel("applicationProxyForIdentifier:"),identifier);
 printf("original_application_lookup_return=%p\n",proxy);fflush(0);
 if(proxy){void *desc=msg(proxy,sel("description"));printf("original_application_lookup_description=%s\n",(char *)msg(desc,sel("UTF8String")));}
 msg(pool,sel("drain"));return ok&&proxy?0:1;
}
