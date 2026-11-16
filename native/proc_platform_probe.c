#include <stdint.h>
extern int getpid(void),getppid(void),printf(const char *,...),atoi(const char *);
extern int proc_pidinfo(int,int,uint64_t,void *,int), *__error(void);
int main(int argc,char **argv) {
 int targets[2]={getpid(),argc>1?atoi(argv[1]):getppid()};
 int failure=0;
 for(int i=0;i<2;i++) {
  uint32_t value=0; *__error()=0;
  int n=proc_pidinfo(targets[i],30,0,&value,4);
  printf("pid=%d self=%d result=%d platform=%u errno=%d\n",targets[i],getpid(),n,value,*__error());
  if(n!=4) failure=1;
 }
 uint32_t value=0;
 *__error()=0; int n=proc_pidinfo(getpid(),30,0,&value,3);
 printf("short_result=%d errno=%d\n",n,*__error()); if(n||*__error()!=12) failure=1;
 *__error()=0; n=proc_pidinfo(getpid(),30,0,(void*)8,4);
 printf("bad_pointer_result=%d errno=%d\n",n,*__error()); if(n||*__error()!=14) failure=1;
 return failure;
}
