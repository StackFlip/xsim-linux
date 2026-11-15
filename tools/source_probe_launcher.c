/* Private probe launcher: allow its sibling Darling server to read its memory. */
#include <sys/prctl.h>
#include <unistd.h>
#include <stdlib.h>
#include <stdio.h>
int main(int argc,char **argv) {
 if(argc<2)return 2;
 if(setgid(1000)||setuid(1000)) {perror("setuid");return 3;}
 if(prctl(PR_SET_DUMPABLE,1)||prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY)) {perror("prctl");return 4;}
 execvp(argv[1],argv+1);perror("execvp");return 5;
}
