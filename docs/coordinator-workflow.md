# Coordinator workflow

Give ready, permitted runtime receiving or measurement the next appropriate
owner slot ahead of optional model evaluations. Check the
[current index](metrics/current-blockers.md), the owner's Status and the frozen
receiving instructions. Record any concrete missing prerequisite before taking
another task. Provider order, filter stops and ownership remain in CLAUDE.md.

## Qualification before controller setup

Run `tools/launch_qualified_observer.py` around the whole existing controller,
including staging and setup. Declare exact sources with repeated `--observer`
and select `--contract`. Controller argv follows `--`. Validation completes
before the first controller subprocess. The launcher reuses existing observers
and staging; it supplies no runtime setup. Qualification receipts are local
evidence, not signed authorization. Preserve their provenance and streams.

`r41-v1` consumes the existing r41 files directly. `--receipt` names the inner
`qualification-frozen/receipt.json`, with `command`, integer `exit_code: 0`,
positive `elapsed_seconds`, `observer_sha256` and integer `fixture_exit: -11`.
The command must contain exactly one `-x` selecting the declared observer.
`--completion` names `observer-qualification-frozen.exit`, whose `command` runs
`-m unittest`, with integer `exit_code: 0`, finite `started_unix_time`,
`finished_unix_time`, positive `elapsed_seconds`, and `stdout`, `stderr`,
`stdout_sha256`, `stderr_sha256`. Completion must be in the past with consistent
duration. Both stream hashes must match; stderr must end with a positive
unittest count and plain `OK`. This contract qualifies one source and accepts
no dependency or test manifest, because the historical schema has none.
See `.cache/evidence/bootstrap-ls-context-lock-20261025-r41/report.md:107-124`.

For new qualification use `--contract suite-v1 --qualify --receipt NEW.json`,
plus repeated `--observer`, `--dependency` for adapters, and `--test` for exact
unittest files. It compiles the captured, hashed source bytes of those test files
and runs unittest synchronously. During the run a scoped import loader compiles
declared Python observers and dependencies from their captured source bytes too,
bypassing bytecode caches and previously loaded copies. It preserves import names
and package metadata, then restores prior module and package bindings. This
binding covers imports in the qualification process; subprocess interpreters and
undeclared imports retain their own loading behavior.
Only positive test count, zero failures/errors/skips/unexpected successes and
unchanged hashes publish a receipt. Each declared input must be read, executed
or passed to a subprocess during qualification; hashing alone does not count.
This binds the proof to the declared files and the test modules actually loaded.
Declare transitive adapters explicitly. It does not establish test adequacy or
hardware coverage on an original process.

The emitted schema has `contract: "suite-v1"`, booleans `completed: true` and
`successful: true`, integer `tests_run`, `failures`, `errors`, `skips` and
`unexpected_successes`; `inputs` contains absolute-path-to-SHA256 maps under
`observers`, `dependencies`, `tests`, and `used_inputs` lists their sorted union.
It records `execution_mode: "synchronous-unittest"`, the equivalent unittest
`command`, and the same completion times/status/stream fields described above.
The `.stdout` and `.stderr` siblings precede the success receipt. A failed run
may leave streams but never publishes success. Later validation requires the
same declarations, matching current hashes and complete successful output.
Missing fields, boolean integer results and partial finalizer records refuse.

## Passive readiness after detach

The signal-note adapter deletes `unload-armed` when its run finishes. A controller
using a detached observer can run `tools/observer_readiness.py --capture DIR
--observer EXACT_ADAPTER.py --output NEW_RELEASE.json` and poll that separate
release path. The helper requires one historical `unload-ready` event with the
same child authentication, completed driver exit 0/source hash, bounded detach,
no observer errors, fresh live parent/child identities and zero task tracers.
It refuses an armed marker or an existing release. The release explicitly says
`hardware_coverage: false`; it proves passive handoff once. The r47 evidence
remains unchanged, including its separate diagnostic and r46's unresolved
SIGKILL cause. See `.cache/evidence/bootstrap-shutdown-tail-20261025-r47/report.md`.

## Staged observer check

After independent coordinator review, activate the tracked hook with
`python3 tools/check_observers.py --install`. This writes checkout-local
`core.hooksPath=.githooks`. Other configured hooks or executable default hooks
cause refusal and are preserved. Activation at `/home/sal/dev/xsim-linux` on
2026-10-25 followed independent review of `09a0fdc`. The checkout-local configuration
and exact activation command are recorded in
`.cache/evidence/pacing-improvements-20261025-activation/receipt.json`.

The hook reads the checker from the index. It parses NUL-delimited staged paths,
including both rename paths, and follows local imports and literal observer
adapter/template paths to select tests. Selection unions results from the
independent HEAD and staged dependency graphs, then runs
only tests present in the staged tree. Launcher, readiness, checker and hook
changes also select the existing parent terminal-wait/lost-main and shutdown
pause-volume regressions. Documentation-only commits exit before source parsing,
export or test launch. Tests run against a temporary export of the staged tree
under `.cache/large/pacing-improvements-20261025-r1/`, with child-only import and
fixture settings. Container observer argv uses the export instead of `/workspace`
and pins GDB helper imports to its staged tools. Explicit qualified fixture paths
are retained, and only xsim-bootstrap synthetic exec is allowed. Unstaged work is preserved.
No stash or global environment/config change is used. An index change during
qualification refuses the commit. Dynamic dependencies without a local import
or literal filename need an explicit checker selection regression when added.

Use the retained qualified private-tmpfs suite wrapper and bootstrap-only fixture
guard for broad verification. Its short private `/tmp` bind avoids AF_UNIX path
length failures while archives stay on DATA. Keep sources stable and run the
literal full suite sequentially after focused checks. Workflow maintenance
changes no runtime counter, blocker clear or GUI acceptance check.
