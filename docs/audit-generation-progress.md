# Audit token generation

The actual original Apple libxpc requires task_info(TASK_AUDIT_TOKEN) to return
a token whose PID matches getpid and whose pidversion is nonzero. Display's
real platform-7 probe returned count8/PID26 correctly, with pidversion0. Evidence:
`.cache/evidence/display-original-audit-token/verification.json` and the live
original libxpc fault in `original-calayer-bitmap-gdb/stack.txt`.

`native/patches/darlingserver-audit-generation.patch` allocates a genuine
server-namespace generation at each actual dtape_task_create. It uses an atomic
counter and skips zero and the inherited prior version. Actual fork creates a task; Process::notifyCheckin creates a new task on
exec. Repeated task_info calls therefore return the stored stable generation.
Mach audit trailers already copy the same task token in genuine ipc_kmsg.c.
No generation is derived from Process::_eid: its registry assignment occurs
after the constructor's task creation.

This follows Apple's [process creation](https://raw.githubusercontent.com/apple-oss-distributions/xnu/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/bsd/kern/kern_fork.c)
and [exec generation update](https://raw.githubusercontent.com/apple-oss-distributions/xnu/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/bsd/kern/kern_exec.c).
Exact cached source hashes are `.cache/evidence/audit-token-source/manifest.json`.
The counter is scoped to the real server lifetime and namespace; this change
does not claim existing libproc generation lookup or credential policy support.
The baseline token's real UID/GID fields val3/4 remained zero while public
getuid/getgid returned1000. The patch now mirrors the authoritative existing
dserver uidgid pair into effective/real audit fields and the security token.
The pinned [getuid provider](https://raw.githubusercontent.com/darlinghq/darling-xnu/fa29287aa2f0115271e091f1031f53c9e024005d/darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/unistd/getuid.c)
and geteuid provider share that same actual pair; setuid/seteuid are likewise
collapsed by the existing emulation. This corrects token consistency without
claiming separate credential policy or changing Linux credentials. Token reads
take the task lock for a consistent snapshot. Unavailable Darwin audit IDs and
sessions use pinned bsm/audit.h AU_DEFAUDITID(-1)/AU_DEFAUDITSID0; no Linux
audit-session hook or persona provider is introduced.

The public probe `native/audit_generation_probe.c` is staged at
`.cache/native-audit-generation/audit_generation_probe_sim`. It checks its
platform7 and mapped original Apple libc UUID, stable repeated task_info values,
actual public UID/eUID/GID/eGID consistency and explicit audit unavailable
markers, actual fork with a distinct child identity, actual exec preserving the PID while
changing generation, real pipe record transport and waitpid/cleanup. No kernel
functions are implemented by its build-only canonical libSystem declarations.
Manifest contains source/patch/binary hashes. Runtime fork/exec proof is pending
the new server build; the patch is not yet installed in xsim-native.
