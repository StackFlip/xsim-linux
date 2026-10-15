#include "linux_process_identity.h"
int main(void)
{
    int result=xsim_linux_process_identity("control");
    printf("linux_identity control_complete result=%d\n",result); fflush(0);
    return result;
}
