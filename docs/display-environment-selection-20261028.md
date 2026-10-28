# Display environment static audit, 2026-10-28

Original analysis receipts and binary/source pins are retained under
`.cache/evidence/display-environment-static-20261028-r1/`. This committed copy
preserves source analysis; the exact original live selection is still unjoined.

High confidence in the static cause: project staging makes the selector a
Bootstrap.Child entry with value 1; original launchd explicitly excludes that
name from a submitted job's environment. The helper supplies zero correctly,
but its API argument creates EnvironmentVariables, which is a lower-priority
input. This is an authored API-contract mismatch against original precedence,
with the conflicting value supplied by project staging. It is not evidence of
an argv/envp ABI mix-up, an invented environment selector, or a kernel rewrite.
The exact run's import/rejection/reply is still missing as a live join.

This is read-only preparation. No probe, original execution, attachment, signal,
owner-state change, tracked edit, test execution, commit or delegation occurred.
The observer's original attach guard remains unchanged. All new outputs are in
this directory and .cache/large/display-environment-static-20261028-r1. Original universal images were read unchanged
with docker exec xsim-display cat into the allowed large analysis directory;
these copies are mode 0444 and never installed or edited. An initial attempt to
read a host /proc path named xpcproxy failed with ENOENT and is preserved in
xpcproxy-disassembly.{json,stderr}; the actual image is xpcproxy_sim. Container
access was necessary because the host /proc runtime path did not expose these
files. Subsequent *-read.json and *-disassembly.json retain exact commands,
exit codes, elapsed seconds, stderr, original-image SHA and file size.

## Exact inputs and ABI

Frozen helper binary SHA256
1a17815650e3025675c7fe83dd96a8856bb4bbca9a8c6fbde6b529585f1a0159;
frozen bootstrap_runtime_launch.c SHA256
0677e3037fb81a225a4bb52f94946acb5156c977f238ecaff0731f3f65e7ee47.
Paths are .cache/large/bootstrap-gate-publication-owner-20261027-r1/helper-frozen/.
Its source lines 16-20 find -- and replace that argv cell with NULL. Lines 22-23
state the eleven-argument API type. Lines 42-43 pass label, executable,
argv+6, argv+split+1, working directory, stdin, stdout, stderr, CPU type,
flags 0, and PID pointer. Thus the third argument is argv, the fourth is envp;
the latter ends at main's original argv[argc] NULL. The two actual application
arguments are the Preferences path and com.apple.Preferences. They cannot bleed
into envp. Its compiled call at image offset 0xc97-0xcc6 loads the first six
arguments in rdi,rsi,rdx,rcx,r8,r9 and pushes stdout,stderr,CPU,flags,PID in
ABI order. Source lines 31-36 select default stdio independently.
The gate header lines 136-141 uses only its two prelookup getenv controls and
returns immediately when absent; it does not alter the target selector.

Frozen numeric wrapper binary SHA256
4f7fdf70edba2a954de1b5b37da50b835c3d2a2cbaf8fee4ca027d2a761ae839,
source bootstrap_numeric_exec.c SHA256
abccc1a719b85afe4b717a6b0a96074f6c7a5c4661cd687437b80b4fec921168.
The frozen source's lines 42-70 select Darwin credentials and execv(argv[1],
argv+1); there is no target-key injection. The helper's own inherited environment
is cleared by env -i and contains its default-stdio control. That inherited
environment is distinct from the explicit API envp after --.

Current controller tools/run_display_ls_client.py:511-514 copies the caller
mapping and sets selector zero; :536-541 loads configuration/environment.json,
adds diagnostics, applies that override and serializes sorted entries after --.
The retained r2 request pins the exact helper above and original liblaunch below.
The raw executed environment decodes to one selector=1, whereas the request has
one selector=0; no other requested key differs, Linux PID1052/birth937578.
See environment-join-summary.json and the SHA-pinned r2 source files in pins.json.
This rechecks retained evidence only and does not sample today's processes.

## Project sources of one

All 25 frozen manifest entries checked in frozen-verification.json match,
including both helper packages and all 13 staging files. Pins include exact
controller, source, configuration and evidence hashes. Configuration hashes
match retained display-liblaunch-spawn-contract-20261027-r1/staging-hashes.json.

Staging launchd_bootstrap.plist SHA256
a256e403ea35480a0ff519513e59f5e951950ef586e23e58d54a14e26f1fe237
has Bootstrap.Child.XSIM_RUNTIME_HOST_INIT=1 at lines 156-157, together with the
initializer dylib in DYLD_INSERT_LIBRARIES at lines 150-151. Bootstrap.Self
contains no selector. parent-job.plist SHA256
d5d67fade8628f3e2fd31dbb47b67e5a3b2937fa1e082fe3824ae02cb62d209c
lines 23-35 injects the trampoline adapter but no initializer selector.
Configuration/environment.json:39 contains one; all six staged service job
EnvironmentVariables dictionaries also contain one, including lsd lines 83-84.
None of those service-job entries is the client's one-shot job definition.

Authored tools/prepare_simulator_bootstrap.py:265-271 merges the adapter mapping;
:295 copies it into each service job; :306 installs it into Bootstrap.Child;
:338 emits environment.json. These are real project-authored injection sources.
The interposer native/bootstrap_spawn_interpose.c:44-50 forwards the actual envp
unchanged to native/bootstrap_spawn.c:41-57; its special task-port handling does
not assign this key. The selected constructor native/display/runtime_host_init.c:
144-151 only reads the selector: absent/zero returns; one initializes and a
failure prints then exits78. It does not write the environment. Its source
explains the recorded consequence, not a new measurement of its frozen binary.

## Original import and selection instructions

Original liblaunch_sim.dylib SHA256
fc04f1938e7402b3669cdab03e6a98be0a66f9bfe2fd16b4a44aaeca94b80390.
All addresses below are offsets relative to its image base or launchd/xpcproxy
base; the executable listings print VM 0x100000000 plus offset.

liblaunch 0xdc5 saves rdx as argv and rcx as envp at 0xde0-0xde3.
0x1004-0x1039 packs argv, with count at blob+8 and offset at blob+0xc.
0x1048-0x1082 packs envp, with offset at blob+0x14 and count at blob+0x10.
0x106b copies each supplied NUL-terminated string. 0x10dd only tests flags bit0,
storing blob+0x5c; launchd 0x37b3-0x37cd maps that byte to WaitForDebugger.
No environment override flag is supported by this export's inspected code.

Original launchd_sim SHA256
8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3.
0x3696 imports each supplied KEY=VALUE through xpc_dictionary_set_string;
0x36cc installs the result under EnvironmentVariables. Job parsing recognizes
that key at 0x63af-0x63c0; 0x65dd-0x65ea applies callback 0x5be4.
That callback extracts the string, clears ecx and r8d at 0x5c4c-0x5c4e,
and tailcalls 0x2fa3. The latter calls allocator 0x12eac at 0x2fd5.

The allocator is the specific newly identified rejection site:
0x12eca tests r8d, and with zero calls 0x3d5b8 at 0x12ed2.
0x3d5ca-0x3d5ed fetches and type-checks Bootstrap.Child.
0x12ee2 looks up the supplied key in that dictionary; a string branches at
0x12efe to 0x12fc1. If requested, 0x12fc6-0x12fdb compares values and reports a
difference through r9, but 0x12fdf clears r14 regardless and 0x12faf returns NULL.
0x2fda-0x2fdd then skips insertion into job+0x310. The supplied zero is rejected,
rather than converted into a job string containing one, on this static path.

Bootstrap.Child import itself calls 0x3d5b8 at 0x3d1bc and applies callback
0x3d926 at 0x3d207. This callback explicitly passes r8d=1 at 0x3d97b before
calling the same allocator at 0x3d984. That bypasses the Child-name exclusion.
Its ordinary Child list insertion at 0x3d9ba-0x3d9db stores at image global
0x5fe68, precisely the global read at reply packing 0x2135. This establishes
both the source of the surviving one and the distinct import policies.

## Reply and original xpcproxy behavior

Launchd packs controller dictionary job+0x420 first at 0x2194 with callback
0x27fa; callback 0x2836/0x284b/0x2864 appends key, '=', value. Then 0x21b6
packs the global list, 0x21ec the job list, 0x2232 the manager inherited list,
and 0x2268 the default list. The eligibility helper 0x12900 returns true.
0x1dc69 invokes assembler 0x1cc2; 0x1dc72 sees its returned buffer;
0x1dc98-0x1dcc4 wraps it as dispatch data/XPC data under reply key 'blob'.

Original xpcproxy_sim SHA256
196575f63b6e79d56228f93f795c1b2e351d59de29625faefa044ec351fb8d36.
0x2249-0x2250 obtains reply 'blob'. 0x13c9-0x13ea unpacks environment offset
blob+0x14 and count blob+0x10 through 0x9b7 into context+0x28/context+0x20.
The unpacker walks strings forward, preserving order. 0x14d3-0x1556 builds a
seen-name dictionary. 0x1511 checks for an existing key; 0x1519 skips that
later entry. Only unseen names are copied to the compacted envp at 0x152b-0x153d.
0x1564-0x1573 updates count and NULL termination. Thus first occurrence wins.
The final spawn call chooses posix_spawn at 0x2dc3 or posix_spawnp at 0x2dcc,
loads context envp into r9 at 0x2e01 and calls at 0x2e0a. It does not merge this
key using setenv. Its separate setenv call is not the reply-env deduplication.

The XNU read-only reference bsd/kern/kern_exec.c:3687 calls envp the environment
list and :3772 assigns uap->envp to ip_user_envv. This supports the final ABI
boundary only; it adds no upstream selection evidence.

## Client-scoped candidate and exact limit

The concrete original per-client override mechanism is the controller-supplied
'environment' dictionary: handler 0x1ee42 checks the controller identity at
0x1ee6f-0x1eeb9, fetches request['environment'] at 0x1ef50-0x1ef5a, validates
its dictionary type and stores it at job+0x420 at 0x1ef80. Packing that dictionary
first would make {'XSIM_RUNTIME_HOST_INIT':'0'} win without changing Child or
any service environment. This is an existing original request key, not a new flag.

However the current frozen helper exposes only launch_sim_spawn/waitpid. Its
spawn argument is demonstrably the job EnvironmentVariables path; it cannot
populate job+0x420. The finite Python controller orchestrates that helper, not
this original per-job controller protocol. The handler's authenticated transport,
request routing and use for this exact one-shot job have not been established.
Consequently this is a concrete controller-path candidate with a precise current
API limit, not a validated drop-in edit or an instruction to guess a routine ID.
No amount of changing the fourth argument alone supplies this override. Removing
the initializer from caller DYLD_INSERT_LIBRARIES alone faces the same Child-key
exclusion. Neither a global service-environment edit nor an invented flag follows.

The next static task is to identify the actual original caller and endpoint for
this handler and show it can control this helper's exact one-shot job. If that
join exists, the smallest dynamic validation is one passive, bounded original
client spawn with the per-job environment dictionary zero, unchanged global and
service hashes, authenticated original manager/client, raw executed selector
exactly zero, client main witness, and natural original spawn/wait results before
cleanup. No original attachment is needed to compare that behavior. A mechanism
claim about this exact past run still requires an independently qualified capture
of its import/rejection or reply, which this task did not obtain. No acceptance
check, gate, metric or original-runtime advance is counted.

Commit not applicable. No filter/capacity stop occurred; continuation limits above
are technical. Model OpenAI gpt-6.1-sol.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

The [controller-route follow-up](display-controller-route-20261028.md) identifies
the real original API and routine, its attachment contract, and the frozen
helper incompatibility. It also inventories explicit initializer consumers and
the remaining selector-less dynamic-service scope for a staging correction.
