"""Exercise credential restoration around real-helper endpoint failure paths."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RegistrarCredentialTests(unittest.TestCase):
    def test_numeric_launcher_refuses_bad_credentials_before_exec(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".cache/large", prefix="numeric-exec-controls-") as temporary:
            directory = Path(temporary)
            source, binary = directory / "control.c", directory / "control"
            source.write_text(r'''
#include <string.h>
#define main numeric_main
#include "''' + str(ROOT / "native/bootstrap_numeric_exec.c") + r'''"
#undef main
static unsigned uid, gid, group_value;
static int group_set;
static int mode, executed, error;
uint32_t mach_task_self_=123;
int task_info(uint32_t task,int flavor,void *buffer,uint32_t *count) {
    uint32_t token[8]={0,uid,gid,uid,gid,777,0,123};
    if(mode==6) token[1]=0;
    memcpy(buffer,token,sizeof(token)); *count=8; return 0;
}
unsigned getuid(void) { return uid; }
unsigned geteuid(void) { return uid; }
unsigned getgid(void) { return gid; }
unsigned getegid(void) { return gid; }
int getpid(void) { return 777; }
int *__error(void) { return &error; }
int setgroups(int count,const unsigned *groups) {
    if(uid || gid || count!=1 || groups[0]!=1000 || mode==7) { error=1; return -1; }
    group_set=1; group_value=groups[0]; return 0;
}
int getgroups(int count,unsigned *groups) {
    if(mode==8) { error=45; return -1; }
    groups[0]=mode==9 ? 0 : group_value;
    if(mode==10) { groups[1]=2000; return 2; }
    return group_set && mode!=11 ? 1 : 0;
}
int setuid(unsigned value) { if(!group_set || mode==1) { error=1; return -1; } uid=value; return 0; }
int setgid(unsigned value) { if(!group_set || mode==2) { error=1; return -1; } gid=value; return 0; }
int seteuid(unsigned value) { if(mode==4) { uid=value; return 0; } error=1; return -1; }
int proc_pidinfo(int pid,int flavor,uint64_t arg,void *buffer,int size) {
    struct identity value={0}; value.pid=777;
    value.uid=value.ruid=value.suid=uid; value.gid=value.rgid=value.sgid=gid;
    if(mode==3) value.suid=0;
    memcpy(buffer,&value,sizeof(value)); return 64;
}
int fork(void) { return -1; }
int waitpid(int pid,int *status,int flags) { return -1; }
int execv(const char *path,char *const *argv) { executed++; error=2; return -1; }
void _exit(int status) { __builtin_trap(); }
int main(int argc,char **argv) {
    mode=argv[1][0]-'0'; if(argv[1][1]) mode=10+argv[1][1]-'0'; if(mode==5) uid=1000;
    char *args[]={"numeric-exec","synthetic-missing-child",0};
    int result=numeric_main(2,args);
    printf("CONTROL mode=%d result=%d executed=%d\n",mode,result,executed);
    return mode ? (result==77 && !executed ? 0 : 90) : (result==126 && executed==1 ? 0 : 91);
}
''')
            built = subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                                    str(source), "-o", str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            for mode in range(12):
                with self.subTest(mode=mode):
                    result = subprocess.run([str(binary), str(mode)], capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    if mode == 0:
                        self.assertIn("groups_count=1 groups=[1000]", result.stdout)

    def test_endpoint_rollback_and_credential_restore(self):
        self.assertIsNotNone(shutil.which("cc"))
        with tempfile.TemporaryDirectory(dir=ROOT / ".cache/large", prefix="registrar-credentials-") as temporary:
            directory = Path(temporary)
            source, binary = directory / "control.c", directory / "control"
            source.write_text(r'''
#include <string.h>
#define main registrar_main
#include "''' + str(ROOT / "native/bootstrap_host_rendezvous.c") + r'''"
#undef main
static unsigned current_euid;
static int mode, registered_ports[4], cleaned, rollback;
int getpid(void) { return 777; }
int getuid(void) { return 0; }
int geteuid(void) { return current_euid; }
int *__error(void) { static int error; return &error; }
char *getenv(const char *key) { return !strcmp(key,"XSIM_BOOTSTRAP_REGISTRAR_EUID") ? "1000" : 0; }
int seteuid(unsigned uid) {
    if ((mode==2 && uid==1000) || (mode==3 && uid==0)) { *__error()=1; return -1; }
    current_euid=uid; return 0;
}
int proc_pidinfo(int pid,int flavor,uint64_t arg,void *buffer,int size) {
    struct registrar_identity value={0}; value.pid=777; value.uid=current_euid;
    if(pid!=777 || flavor!=13 || arg!=1 || size!=64) return 0;
    memcpy(buffer,&value,64); return 64;
}
uint32_t mach_task_self_=123;
int task_info(uint32_t task,int flavor,void *buffer,uint32_t *count) {
    uint32_t token[8]={0,current_euid,0,0,0,777,0,123};
    memcpy(buffer,token,sizeof(token)); *count=8; return 0;
}
int task_get_special_port(uint32_t task,int which,uint32_t *right) { *right=10; return 0; }
int bootstrap_look_up(uint32_t parent,const char *name,uint32_t *port) {
    if(current_euid) return 99;
    for(int i=0;i<4;i++) if(!strcmp(name,names[i])) { *port=100+i; return 0; }
    return 1102;
}
int mach_port_type(uint32_t task,uint32_t port,uint32_t *type) { *type=0x10000; return 0; }
int mach_port_deallocate(uint32_t task,uint32_t port) { cleaned++; return 0; }
static int context(uint32_t parent,uint32_t uid,uint32_t *port) { if(current_euid) return 99; *port=100; return 0; }
static int index_of(const char *name) { for(int i=0;i<4;i++) if(!strcmp(name,names[i])) return i; return -1; }
static int find_endpoint(const char *label,const char *name,uint32_t *port) {
    int i=index_of(name); if(current_euid!=1000 || i<0) return 99;
    *port=registered_ports[i] ? 100+i : 0; return *port ? 0 : 1103;
}
static int register_endpoint(const char *label,const char *name,uint32_t port) {
    int i=index_of(name); if(current_euid!=1000 || i<0) return 99;
    if(mode==1 && i==1) return 45;
    registered_ports[i]=1; return 0;
}
static int unregister_endpoint(const char *label,const char *name) {
    int i=index_of(name); if(current_euid!=1000 || i<0) return 99;
    registered_ports[i]=0; rollback++; return 0;
}
void *dlopen(const char *path,int flags) { return (void *)1; }
void *dlsym(void *image,const char *name) {
    if(!strcmp(name,"vproc_mig_lookup_per_user_context")) return context;
    if(!strcmp(name,"launch_sim_find_endpoint")) return find_endpoint;
    if(!strcmp(name,"launch_sim_register_endpoint")) return register_endpoint;
    if(!strcmp(name,"launch_sim_unregister_endpoint")) return unregister_endpoint;
    return 0;
}
char *dlerror(void) { return "synthetic control"; }
int dlclose(void *image) { return 0; }
int dladdr(const void *symbol,struct dl_info *info) { info->name="synthetic client"; return 1; }
unsigned alarm(unsigned seconds) { return 0; }
int usleep(unsigned microseconds) { return 0; }
int main(int argc,char **argv) {
    mode=argv[1][0]-'0';
    char *args[]={"registrar","register","synthetic-client","synthetic-child",0};
    int result=registrar_main(4,args);
    printf("CONTROL mode=%d result=%d euid=%u cleaned=%d rollback=%d\n",mode,result,current_euid,cleaned,rollback);
    if(cleaned<5) return 90;
    if(mode==0) return result || current_euid ? 91 : 0;
    if(mode==1) return result!=1 || current_euid || rollback!=1 ? 92 : 0;
    if(mode==2) return result!=1 || current_euid ? 93 : 0;
    return result!=1 || current_euid!=1000 ? 94 : 0;
}
''')
            built = subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                                    str(source), "-o", str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            for mode in range(4):
                with self.subTest(mode=mode):
                    result = subprocess.run([str(binary), str(mode)], capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("CONTROL mode=" + str(mode), result.stdout)
