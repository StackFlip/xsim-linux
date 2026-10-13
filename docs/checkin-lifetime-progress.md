## Status
Blocker: The exact unload replay survives, but distnoted remains alive and the retired-parent guard branch was not observed.
Evidence: .cache/evidence/native-queue-checkin-regression-v16/summary.json
Next: Preserve the bounded lifecycle limits in docs/kernel-handoff.md and freeze the completed component checks when the replacement resumes.

## Genuine retired parent

Bootstrap's original core retry reaches the actual RunningBoard and distnoted
mains. During original unload its server receives SIGSEGV in
dtape_semaphore_up(NULL), called by Process::notifyCheckin. The current child
is alive and has its own valid fork-wait semaphore. Its genuine parent is
already dead, with its task and fork-wait semaphore retired to NULL.
Frozen evidence is
`.cache/large/bootstrap-core-v14-unload-capture/snapshot.json`, SHA-256
`64ffdda95cb52c975881f8f6eb002f95ebb471254fac6c534100c5ca04ca9903`.
The exact process fields and command records are under
`.cache/evidence/bootstrap-core-v14-unload-trace/`.

The source patch checks the parent under its lifecycle rwlock before
signaling its genuine semaphore. Parent retirement publishes the NULL
semaphore/task pointers under that same lock, then destroys/releases the
detached objects. A genuinely dead parent receives no fork notification.
The current child can still complete its own actual check-in. A check-in
to a dead current process returns ESRCH through the existing reply.

## Candidate and ordinary child

The frozen source-only snapshot is `native-late-checkin-source-v16`, SHA-256
`1fa2574517dea6e8a5cbda7646236396cf3ad444059b811e9f75aeab9d531265`.
Bootstrap's rebuild tool includes the patch after wait-publication. A fresh
owned source/build produces server SHA-256
`8ee693075c1d97eed3c830a8815a57cddf699a5ffd971928d16f04cdd23eef82`.
Build commands and elapsed time are recorded in
`.cache/evidence/native-late-checkin-build-v16/commands.json`.

Fresh Darling initialization passes. An ordinary genuine child forks,
completes its real check-in and is reaped with status0. The diagnostic exits0
in4.34 seconds. This confirms the live-parent path. It does not reproduce
the retired-parent ordering. No debugger pause changed that result.

The combined provisional snapshot is
`.cache/large/native-late-checkin-provider-v16-provisional/snapshot.json`, SHA-256
`08c9b08aea1be1e29895e1798ec38abb6bde03b2327b2b3d46aeec611eb1f231`.
Its158 read-only files preserve the queue handoff's production bytes except
for the server ELF. The shared release CLI passes in
`.cache/evidence/native-queue-checkin-release-preflight-v16/verification.json`.
The current owned kernel auxiliary prefix is `native-late-checkin-v16-prefix`,
with `ios26-public-queue-v15b-overlay` and server13537. The accepted prefixes
and providers remain preserved. Acceptance awaits the genuine retired-parent
retry and the complete regression.
