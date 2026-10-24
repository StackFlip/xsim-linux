#!/usr/bin/env python3
"""Build an owned managed FIFO rendezvous without installing a provider."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "XSIM_STARTUP_RELEASE\n"

# This is authored diagnostic code, not an Apple image or runtime provider.
WRAPPER_SOURCE = r'''
extern int getpid(void), open(const char *, int, ...), close(int), read(int, void *, unsigned long);
extern int execve(const char *, char *const *, char *const *);
extern void *fdopen(int, const char *);
extern int fprintf(void *, const char *, ...), fflush(void *), fclose(void *);
extern unsigned int mach_task_self_;
extern int task_get_special_port(unsigned int, int, unsigned int *);
extern int mach_port_deallocate(unsigned int, unsigned int);
extern int vproc_mig_swap_integer(unsigned int,unsigned int,unsigned int,long long,long long *);
extern char **environ;
__attribute__((noinline,used)) void xsim_aux_gate_site(void) { __asm__ volatile("nop"); }
static void quoted(void *f, const char *s) {
    fprintf(f,"\"");
    for (const unsigned char *p=(const unsigned char *)s;*p;++p) {
        if (*p=='"' || *p=='\\') fprintf(f,"\\%c",*p);
        else if (*p<32) fprintf(f,"\\u%04x",*p);
        else fprintf(f,"%c",*p);
    }
    fprintf(f,"\"");
}
int main(int argc, char **argv) {
    if (argc<4) return 70;
    unsigned int bootstrap=0;
    int result=task_get_special_port(mach_task_self_,4,&bootstrap);
    if (result || !bootstrap) return 71;
    long long manager=-1;
    int manager_result=vproc_mig_swap_integer(bootstrap,0,4,0,&manager);
    int fd=open(argv[1],0x1|0x200|0x800,0600); /* Darwin WRONLY|CREAT|EXCL */
    if (fd<0) return 72;
    void *f=fdopen(fd,"w");
    if (!f) { close(fd); return 73; }
    fprintf(f,"{\"kind\":\"owned-managed-startup-wrapper\",\"darwin_pid\":%d,\"task4_result\":%d,\"task4_port\":%u,\"manager_query_result\":%d,\"manager_pid\":%lld,\"exec_argv\":[",getpid(),result,bootstrap,manager_result,manager);
    for (int i=3;i<argc;++i) { if(i>3) fprintf(f,","); quoted(f,argv[i]); }
    fprintf(f,"]}\n");
    int flushed=fflush(f),closed=fclose(f);
    if (flushed || closed) return 74;
    xsim_aux_gate_site();
    fd=open(argv[2],0);
    if (fd<0) return 75;
    const char expected[]="XSIM_STARTUP_RELEASE\n";
    char token[sizeof(expected)]; unsigned long count=0;
    while (count<sizeof(expected)-1) {
        int n=read(fd,token+count,sizeof(expected)-1-count);
        if (n<=0) { close(fd); return 76; }
        count+=(unsigned)n;
    }
    if (close(fd)) return 77;
    for (unsigned i=0;i<sizeof(expected)-1;++i) if(token[i]!=expected[i]) return 78;
    if (mach_port_deallocate(mach_task_self_,bootstrap)) return 79;
    execve(argv[3],argv+3,environ);
    return 80;
}
'''

SYNTHETIC_SOURCE = r'''
extern int getpid(void), printf(const char *, ...), fflush(void *);
extern unsigned int mach_task_self_;
extern int task_get_special_port(unsigned int,int,unsigned int *);
extern int mach_port_deallocate(unsigned int,unsigned int);
extern int vproc_mig_swap_integer(unsigned int,unsigned int,unsigned int,long long,long long *);
extern unsigned int sleep(unsigned int);
int main(void) {
    unsigned int port=0;
    int result=task_get_special_port(mach_task_self_,4,&port);
    long long manager=-1;
    int manager_result=result ? result : vproc_mig_swap_integer(port,0,4,0,&manager);
    printf("{\"kind\":\"owned-synthetic-after-exec\",\"darwin_pid\":%d,\"task4_result\":%d,\"task4_port\":%u,\"manager_query_result\":%d,\"manager_pid\":%lld,\"hold_seconds\":30}\n",getpid(),result,port,manager_result,manager);
    fflush(0);
    sleep(30);
    if(result || !port) return 81;
    if(manager_result || manager<=0) return 83;
    return mach_port_deallocate(mach_task_self_,port) ? 82 : 0;
}
'''


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def wrapped_job(original, wrapper, ready, gate):
    """Change only authored job argv; retain its genuine host job and environment."""
    job = plistlib.loads(original)
    if "Program" in job:
        raise ValueError("explicit Program needs a separately reviewed launch contract")
    argv = job.get("ProgramArguments")
    if not argv or not all(isinstance(x, str) and x.startswith("/") for x in argv):
        raise ValueError("expected original absolute trampoline argv")
    job["ProgramArguments"] = [str(wrapper), str(ready), str(gate), *argv]
    return plistlib.dumps(job, sort_keys=False)


def build(output, sysroot):
    output = output.resolve()
    if not output.is_relative_to(Path("/mnt/DATA/xsim-linux-cache")):
        raise ValueError("fixture artifacts must live on DATA")
    output.mkdir(parents=True, exist_ok=False)
    records = []
    for name, source in [("startup-wrapper", WRAPPER_SOURCE), ("synthetic-after-exec", SYNTHETIC_SOURCE)]:
        cfile, obj, binary = (output / (name + ext) for ext in [".c", ".o", ""])
        cfile.write_text(source)
        commands = [
            ["clang-19", "--target=x86_64-apple-macos11.0", "-ffreestanding", "-O2", "-Wall", "-Wextra", "-Werror", "-fno-stack-protector", "-c", str(cfile), "-o", str(obj)],
            ["ld64.lld", "-arch", "x86_64", "-platform_version", "macos", "11", "11", "-no_pie", "-syslibroot", str(sysroot), "-L" + str(sysroot / "usr/lib"), "-lSystem", str(obj), "-o", str(binary)],
        ]
        for argv in commands:
            started = time.monotonic()
            p = subprocess.run(argv, capture_output=True, text=True)
            records.append(dict(command=argv, exit_code=p.returncode, stdout=p.stdout, stderr=p.stderr, elapsed_seconds=time.monotonic() - started))
            (output / "build.json").write_text(json.dumps(records, indent=2) + "\n")
            if p.returncode:
                raise RuntimeError(p.stderr)
    manifest = dict(kind="authored fixture, not a provider", source_tool_sha256=digest(__file__), files={p.name: digest(p) for p in output.iterdir() if p.is_file()}, provider_install=False, original_execution=False)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sysroot", type=Path, default=ROOT / ".cache/darling-root/usr/libexec/darling")
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.sysroot.resolve()), indent=2))


if __name__ == "__main__":
    main()
