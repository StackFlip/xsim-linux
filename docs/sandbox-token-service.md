# File-access token compatibility service

The round-one candidate implements Sandbox policy calls 5 (issue), 6 (consume)
and 7 (release) with server-owned records. It does not enforce a filesystem
sandbox. Existing no-profile queries continue to report their existing state;
no entitlements or Apple authorization results are invented.

An issuer needs a current verified executable record in the signature catalog.
Only measured `com.apple.sandbox.system-group` is initially supported. The
issuer must have read/traverse access using its own Linux filesystem IDs and
groups. The initial conservative path walker refuses symlinks, ACLs and other
unmodeled metadata. Unknown classes, flags and authority return EACCES (13),
unmodeled path checks EOPNOTSUPP (45), and capacity exhaustion ENOMEM (12).
This issuing rule is temporary: authenticated entitlement serving must supply
class-specific authority before replacing it with an entitlement-based rule.

Tokens have a random service epoch and 256-bit random secret, expire after ten
minutes, and fit the original client's 2048-byte copy limit. Targeted requests
bind the registered process's birth, exec generation, task and audit identity.
Untargeted requests bind on first successful consume. Repeated consumes by that
same generation allocate independent, never-reused positive handles. Release
removes exactly one owned reference. Exec and exit retire references and tokens
targeting that process. Fork children inherit none. Issuer exit alone does not
retire an already issued token for another recipient. Restart invalidates all
records. Bounds are 128 records/handles per process and 4096 of each globally.
Output spanning a page is conservatively refused; failed output publishes no
record/reference. A consumed reference can still be released after token expiry.
These are compatibility semantics, not measured parity with Apple's internals.

## Open decisions

The product's sandbox contract is not decided: unconfined compatibility versus
enforcement remains an owner decision. This service makes no product promise.

Round evidence: `.cache/evidence/robustness/20261117-sandbox-token-service-r1/`.
