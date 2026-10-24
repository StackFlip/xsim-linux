#!/usr/bin/env python3
"""Build two authored Mach-O images for the aux managed receiving control."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

LIBRARY = r'''
#define SITE __attribute__((noinline,used))
SITE void route_kevent_merge(void *u, void *event) { __asm__ volatile("" : : "r"(u), "r"(event) : "memory"); }
SITE void route_source_merge(void *u, unsigned flags, unsigned long data, unsigned long priority) {
 __asm__ volatile("" : : "r"(u), "r"(flags), "r"(data), "r"(priority) : "memory");
}
SITE void route_source_invoke(void *s) { __asm__ volatile("" : : "r"(s) : "memory"); }
'''
MAIN = r'''
extern int getpid(void), printf(const char *, ...), fflush(void *);
extern unsigned int mach_task_self_;
extern int task_get_special_port(unsigned int,int,unsigned int *);
extern int mach_port_deallocate(unsigned int,unsigned int);
extern int vproc_mig_swap_integer(unsigned int,unsigned int,unsigned int,long long,long long *);
extern unsigned int sleep(unsigned int);
extern int fork(void), waitpid(int,int *,int), access(const char *,int), usleep(unsigned int);
extern void _exit(int);
extern void route_kevent_merge(void *,void *), route_source_merge(void *,unsigned,unsigned long,unsigned long), route_source_invoke(void *);
#define SITE __attribute__((noinline,used))
unsigned long route_source_storage[16], route_unote_storage[12], route_queue_storage[4], route_domain_storage[4];
void *route_source=route_source_storage, *route_queue=route_queue_storage, *route_domain=route_domain_storage;
SITE void *route_create_call(void *type, unsigned long signal, unsigned long mask, void *q) {
 __asm__ volatile("" : : "r"(type), "r"(signal), "r"(mask), "r"(q) : "memory"); return route_source;
}
SITE void route_create_return(void) { __asm__ volatile("nop" : : : "memory"); }
SITE void route_context(void *s, void *d) { __asm__ volatile("" : : "r"(s), "r"(d) : "memory"); }
SITE void route_handler(void *s, void *h) { __asm__ volatile("" : : "r"(s), "r"(h) : "memory"); }
SITE void route_activation(void) { __asm__ volatile("nop" : : : "memory"); }
SITE void route_queue_activate(void *q) { __asm__ volatile("" : : "r"(q) : "memory"); }
SITE void route_dispatch_main(void) { __asm__ volatile("nop" : : : "memory"); }
SITE void route_callback(void *d) { __asm__ volatile("" : : "r"(d) : "memory"); }
struct note { unsigned long ident; short filter; unsigned short flags; unsigned qos; unsigned long udata; unsigned fflags,xflags; long data; unsigned long ext[4]; };
int main(int argc, char **argv) {
 if(argc != 2) return 84;
 int child=fork();
 if(child<0) return 85;
 if(!child) { sleep(25); _exit(0); }
 unsigned int port=0;
 int result=task_get_special_port(mach_task_self_,4,&port);
 long long manager=-1;
 int manager_result=result ? result : vproc_mig_swap_integer(port,0,4,0,&manager);
 printf("{\"kind\":\"owned-route-after-exec\",\"darwin_pid\":%d,\"task4_result\":%d,\"task4_port\":%u,\"manager_query_result\":%d,\"manager_pid\":%lld,\"hold_seconds\":30,\"child_darwin_pid\":%d}\n",getpid(),result,port,manager_result,manager,child);
 fflush(0);
 route_source_storage[0x58/8]=(unsigned long)route_unote_storage;
 route_source_storage[0x18/8]=(unsigned long)route_queue;
 route_unote_storage[1]=~(unsigned long)route_source;
 void *source=route_create_call(route_domain,15,0,route_queue);
 __asm__ volatile("call _route_create_return" : "+a"(source) : : "memory");
 route_context(source,route_domain);
 route_handler(source,(void *)route_callback);
 route_activation();
 route_queue_activate(route_queue);
 route_dispatch_main();
 for(int i=0;access(argv[1],0)!=0;++i) { if(i>=1000) return 86; usleep(10000); }
 struct note note={15,-6,0,0,0x12345,0,0,1,{0}};
 unsigned long other_unote[12]={0}; other_unote[1]=~(unsigned long)other_unote;
 route_source_invoke(route_source); /* Startup invocation before an event. */
 route_kevent_merge(other_unote,&note); /* Preserve unrelated note. */
 note.flags=0x4000; route_kevent_merge(route_unote_storage,&note); /* EV_ERROR. */
 note.flags=0; note.filter=0; route_kevent_merge(route_unote_storage,&note); /* Dropped note. */
 note.filter=-6; route_kevent_merge(route_unote_storage,&note); /* Selected, muxed udata. */
 route_source_merge(route_unote_storage,0,1,0);
 route_source_invoke(route_source);
 route_callback(route_domain);
 sleep(30);
 int raw=0, waited=waitpid(child,&raw,0);
 printf("{\"kind\":\"owned-route-child-wait\",\"pid\":%d,\"raw_status\":%d}\n",waited,raw);
 fflush(0);
 if(waited!=child || raw) return 87;
 if(result || !port) return 81;
 if(manager_result || manager<=0) return 83;
 return mach_port_deallocate(mach_task_self_,port) ? 82 : 0;
}
'''


def build(output: Path, sysroot: Path):
    output = output.resolve()
    if not output.is_relative_to(Path('/mnt/DATA/xsim-linux-cache')):
        raise ValueError('fixture output must live on DATA')
    output.mkdir(parents=True, exist_ok=False)
    records = []
    library = output / 'libroute.dylib'
    for name, source in [('route', LIBRARY), ('route-helper', MAIN)]:
        cfile, obj = output / (name + '.c'), output / (name + '.o')
        cfile.write_text(source)
        commands = [['clang-19','--target=x86_64-apple-macos11.0','-ffreestanding','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(cfile),'-o',str(obj)]]
        common = ['ld64.lld','-arch','x86_64','-platform_version','macos','11','11']
        if name == 'route':
            commands.append(common + ['-dylib','-install_name','/Volumes/SystemRoot'+str(library),str(obj),'-o',str(library)])
        else:
            commands.append(common + ['-no_pie','-syslibroot',str(sysroot),'-L'+str(sysroot/'usr/lib'),'-L'+str(output),'-lroute','-lSystem',str(obj),'-o',str(output/name)])
        for argv in commands:
            start = time.monotonic()
            proc = subprocess.run(argv, capture_output=True, text=True)
            records.append(dict(command=argv, exit_code=proc.returncode, stdout=proc.stdout, stderr=proc.stderr, elapsed_seconds=time.monotonic()-start))
            (output/'build.json').write_text(json.dumps(records,indent=2)+'\n')
            if proc.returncode:
                raise RuntimeError(proc.stderr)
    symbols = {}
    for name in ['libroute.dylib','route-helper']:
        argv = ['llvm-nm-19','--numeric-sort',str(output/name)]
        proc = subprocess.run(argv,capture_output=True,text=True,check=True)
        symbols[name] = {line.split()[-1]:int(line.split()[0],16) for line in proc.stdout.splitlines() if len(line.split()) == 3 and line.split()[0] != 'U'}
        records.append(dict(command=argv,exit_code=proc.returncode,stdout=proc.stdout,stderr=proc.stderr))
    (output/'symbols.json').write_text(json.dumps(symbols,indent=2)+'\n')
    (output/'build.json').write_text(json.dumps(records,indent=2)+'\n')
    manifest = dict(kind='authored two-image receiving fixture; not a provider', source_tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in output.iterdir() if p.is_file()},provider_install=False,original_execution=False)
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--sysroot',type=Path,default=Path('/home/sal/dev/xsim-linux/.cache/darling-root/usr/libexec/darling'))
    args=parser.parse_args()
    print(json.dumps(build(args.output,args.sysroot.resolve()),indent=2))
