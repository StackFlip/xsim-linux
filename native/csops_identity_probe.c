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
 int baseline=!strcmp(argv[1],"baseline"),unsigned_image=!strcmp(argv[1],"unsigned");
 uint32_t token[8]={0},count=8,task=0;int target=argc==3?(int)strtol(argv[2],0,10):getpid();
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
