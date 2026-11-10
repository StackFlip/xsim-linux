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
Manifest contains source/patch/binary hashes. The installed public platform-7
proof now passes in `xsim-native` with server
`f0d127b40496fa9368d827dc32cb0beb1845887a121a2d6afa605753407ba3ff`.
Parent PID16 has stable generation28. Actual fork creates child PID23 with
generation29; actual exec preserves PID23 and changes generation to30. Real
public UID/eUID/GID/eGID and token fields all report1000. The child exits normally,
waitpid returns23/status0, and the parent's identity remains stable. Evidence:
`.cache/evidence/native-audit-final-installed/audit_fork_exec.json`.

The first combined server exposed a real cleanup race before the probe's main:
task-wide semaphore cancellation preceded queued per-thread wrapper cleanup.
The corrected server retains the wrapper's actual owning task and handles only
the source-backed inactive-owner cancellation result. Live-owner failures still
panic. Reproduction's separate same-server unclean-exit/retained-donor tests
finish with212 created/212 released/live0 in
`.cache/evidence/bank-voucher-final-lifetime/verification.json`.
