/* Observe public status and identity without granting signing authority. */
#include <stdint.h>
#include <stddef.h>
extern int printf(const char *,...), getpid(void), getppid(void), csops(int,unsigned,void*,size_t);
extern int *__error(void);
int main(void) {
 int targets[2]={getpid(),getppid()};
 for(int t=0;t<2;t++) for(unsigned n=0;n<2;n++) {
  unsigned op=n?11:0; unsigned char out[1032];
  for(unsigned i=0;i<sizeof(out);i++)out[i]=0xa5;
  *__error()=0; int r=csops(targets[t],op,out,n?sizeof(out):4);
  printf("self=%d target=%d relation=%s op=%u result=%d errno=%d first=%02x%02x%02x%02x\n",getpid(),targets[t],t?"parent":"self",op,r,*__error(),out[0],out[1],out[2],out[3]);
 }
 return 0;
}
