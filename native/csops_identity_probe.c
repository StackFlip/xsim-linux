/* Public original-library identity queries; this fixture changes no task policy. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...), fflush(void *), getpid(void), strcmp(const char *,const char *);
extern long strtol(const char *,char **,int);
extern int csops(int,unsigned,void *,size_t), csops_audittoken(int,unsigned,void *,size_t,const void *);
extern int *__error(void);
extern uint32_t mach_task_self_;
extern int task_info(uint32_t,int,void *,uint32_t *),task_for_pid(uint32_t,int,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
/* Pinned scoped answers for the verified original lsd image (frozen v2
 * proof): CodeDirectory identifier and teamOffset 0, cdhash = first 20 bytes
 * of SHA-256 over the CodeDirectory's declared extent (XNU ubc_subr.c:4062-4070). */
static const unsigned char scoped_cdhash[20]={0xba,0x38,0xa5,0x2b,0xfa,0xdf,0x13,0x63,0xae,0x19,0x88,0x11,0x0c,0xa9,0x71,0xad,0xae,0x34,0x53,0xf3};
static int memcmp_(const void *a,const void *b,unsigned long n){const unsigned char*x=a,*y=b;for(unsigned long i=0;i<n;i++)if(x[i]!=y[i])return 1;return 0;}
static unsigned failures;
static void query(const char *label,int pid,uint32_t *token,int audited,size_t size,int expected) {
 unsigned char bytes[1032];for(unsigned i=0;i<sizeof(bytes);i++)bytes[i]=0xa5;
 *__error()=0;int r=audited?csops_audittoken(pid,11,bytes,size,token):csops(pid,11,bytes,size);int e=*__error();
 unsigned length=((unsigned)bytes[4]<<24)|((unsigned)bytes[5]<<16)|((unsigned)bytes[6]<<8)|bytes[7];
 int pass=expected?r==-1&&e==expected:r==0&&length>8&&length<=sizeof(bytes)&&!bytes[0]&&!bytes[1]&&!bytes[2]&&!bytes[3]&&!bytes[length-1];
 if(expected==34&&size>=8)pass=pass&&length>size;
 if(!pass)failures++;
 printf("identity_case=%s target=%d audited=%d size=%lu result=%d errno=%d declared=%u pass=%d raw=",label,pid,audited,(unsigned long)size,r,e,length,pass);
 for(unsigned i=0;i<sizeof(bytes);i++)printf("%02x",bytes[i]);
 if(!expected&&pass)printf(" identifier=%s",bytes+8);
 printf("\n");fflush(0);
}
int main(int argc,char **argv) {
 if(argc<2||argc>3)return 2;
 int baseline=!strcmp(argv[1],"baseline"),unsigned_image=!strcmp(argv[1],"unsigned"),scoped=!strcmp(argv[1],"scoped");
 uint32_t token[8]={0},count=8,task=0;int target=argc==3?(int)strtol(argv[2],0,10):getpid();
 if(scoped){
  /* Plain-csops controls: no task_for_pid and no audit token needed. The
   * positive cases expect the pinned scoped answers; the negatives keep the
   * truthful unscoped refusals (EINVAL identity, unsupported cdhash). */
  unsigned char bytes[1032]__attribute__((aligned(8))),hash[20];
  struct case_t{const char*label;int pid,op;unsigned char*buf;size_t size;int expected;};
  struct case_t cases[]={
   {"identity",target,11,bytes,1032,0},
   {"teamid",target,14,bytes,1032,2},
   {"cdhash",target,5,hash,20,0},
   {"cdhash_short",target,5,bytes,8,22},
   {"self_identity",getpid(),11,bytes,1032,22},
   {"self_cdhash",getpid(),5,hash,20,45},
  };
  for(unsigned c=0;c<sizeof(cases)/sizeof(cases[0]);c++){
   struct case_t*k=&cases[c];
   for(unsigned i=0;i<k->size;i++)k->buf[i]=0xa5;
   *__error()=0;int r=csops(k->pid,k->op,k->buf,k->size),e=*__error();
   int pass;
   if(k->expected)pass=r==-1&&e==k->expected;
   else if(k->op==5)pass=r==0&&!memcmp_(k->buf,scoped_cdhash,20);
   else{unsigned length=((unsigned)k->buf[4]<<24)|((unsigned)k->buf[5]<<16)|((unsigned)k->buf[6]<<8)|k->buf[7];pass=r==0&&length==22&&!memcmp_(k->buf+8,"com.apple.lsd",14);}
   if(!pass)failures++;
   printf("scoped_case=%s pid=%d op=%d size=%lu result=%d errno=%d expected=%d pass=%d raw=",k->label,k->pid,k->op,(unsigned long)k->size,r,e,k->expected,pass);
   for(unsigned i=0;i<k->size;i++)printf("%02x",k->buf[i]);
   printf("\n");fflush(0);
  }
  printf("identity_probe_pass=%d failures=%u\n",!failures,failures);fflush(0);return failures?1:0;
 }
 int kr=argc==3?task_for_pid(mach_task_self_,target,&task):0;
 if(!kr)kr=task_info(argc==3?task:mach_task_self_,15,token,&count);
 if(kr||count!=8)return 3;
 struct image_info p={0},a={0};dladdr((void*)csops,&p);dladdr((void*)csops_audittoken,&a);
 printf("identity_probe_pid=%d target=%d token_pid=%u token_version=%u public_plain_image=%s public_audit_image=%s\n",getpid(),target,token[5],token[7],p.path,a.path);fflush(0);
 int wanted=baseline?45:unsigned_image?22:0;
 query("audit_identity",argc==3?target:0,token,1,1032,wanted);
 query("plain_identity",target,token,0,1032,wanted);
 if(!baseline&&!unsigned_image){
  query("header_only",target,token,1,8,34);
  query("too_short",target,token,1,7,34);
  token[7]++;query("stale_token",target,token,1,1032,3);token[7]--;
  query("missing_target",0x7fffffff,token,1,1032,3);
 }
 if(task&&mach_port_deallocate(mach_task_self_,task))failures++;
 printf("identity_probe_pass=%d failures=%u\n",!failures,failures);fflush(0);return failures?1:0;
}
