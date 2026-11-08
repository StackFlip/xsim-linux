#define main daemon_policy_fixture_main
#include "spawn_policy_admission_fixture.c"
#undef main
int main(void) {
    struct xsim_spawnattr_legacy attr={0};
    struct {int allocated,count;} header={1,1};
    struct {int allocated,count;uint32_t type,port;int which;uint32_t extra[3];} ports={1,1,3,123,0,{0}};
    struct {size_t attr_size;void *attr;size_t file_size;void *files;size_t port_size;void *ports;} desc={sizeof(attr),&attr,0,0,sizeof(header)+24,&ports};
    attr.flags=0x400c;attr.apptype=0x100;
    attr.priority=attr.memlimit_active=attr.memlimit_inactive=-1;
    for(int i=0;i<4;i++)attr.subcpuprefs[i]=-1;
    int pid=717;
    assert(xsim_spawn_ports_invoke(backend,&pid,"missing",&desc,0,0)==-1);
    assert(pid==717 && effects==1 && backend_calls==0);
    puts("app_watch_reaches_rpc=1");
    return 0;
}
