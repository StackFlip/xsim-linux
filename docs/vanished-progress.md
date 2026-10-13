## Status
Blocker: Original startup and HID adoption remain incomplete despite the accepted named close/delete correction.
Evidence: .cache/evidence/native-vanished-v18/verification.json
Next: Follow bootstrap’s next measured original startup boundary and display’s host-reaping evidence without changing the accepted provider speculatively.


## Measured contract

Bootstrap's frozen original capture `bootstrap-logd-close-v17-capture-v1`
(SHA `3c52fe39`) records a READ registration with flags `0x385`, an actual
close of that descriptor, and a DELETE|ENABLE request with flags `0x186`.
Registration succeeds; deletion returns one EV_ERROR receipt with data 2.
The original libdispatch diagnostic then blocks writing to its log socket.

The linked kqueue engine strips the requested EV_VANISHED flag and deletes
READ/WRITE registrations on close. Pinned XNU instead detaches the actual
file but retains a requested vanished note for terminal delivery/deletion.
The source hashes and line references are recorded in the evidence contract.

## Scoped correction

The named adapter serializes actual backend close with named registration and
collection. Requested vanished notes retain their udata identity after file
detachment. They deliver terminal `0x390` events, become disabled/deferred,
and accept explicit deletion. Disabled deletion without effective ENABLE
returns EINPROGRESS (36); re-enabling delivers terminal DELETE (`0x192`).
DISABLE takes precedence over ENABLE. Nonexistent identities still return
ENOENT. A recycled descriptor can have a new registration without deletion
of its old detached identity touching the new backend note.

The accepted v17c baseline fails the close/delete probe and the reuse probe:
deleting the old udata removes the newly registered descriptor. All six
candidate modes pass: ordinary deletion, close before deletion, terminal
callback, real fd reuse, disabled deferred deletion, and deletion after a
terminal callback with the DISABLE-over-ENABLE corner case.

Tested provisional provider: `native-vanished-provider-v18-provisional/snapshot.json`,
SHA `1a38b91639afa293e3ed33878af397dcf13176bc9aa3afa5ba87054e90eefbea`.
Only host adapter `4eba7f44` and simulator adapter `c51c1656` change.
Source review by display found no remaining scoped blocker. Original Mach-send and PROC EXEC/EXIT/cleanup controls, manager lifetime,
concurrent setup and 83 repository tests pass. All 18 regression gates pass; BANK created/released 111 values with none live.
Server PID 16211/starttime 4106963 survives. Bootstrap’s original launchd
capture independently records successful ADD, actual close and successful
DELETE with no error receipt. The next startup boundary remains unresolved.
Display independently passes original SFB fence/CFcleanup and 256 pixels
matching Qt. Its initial observer orphaned the host; the corrected owned
supervisor subsequently proved real TERM/waitpid cleanup in
`.cache/evidence/display-v18-host-reaping-v6`, with the old zombie preserved.
No wait backend patch was needed.

Accepted provider: `native-vanished-provider-v18/snapshot.json`, SHA
`58015e6f23fd7c221a35a0946f463235513e69045f9cb41139ea436cb27e209a`. Its 301 read-only payloads
pass the shared verifier. All nine production files are identical to the tested
provisional set; acceptance changes metadata and evidence only.

## Limits

Distinct simultaneous live udata registrations for the same ident/filter
return unsupported (45), because the linked engine cannot represent them.
Existing absent-note ADD|DELETE soft deletion and default-queue vanished
notification are outside this correction. HID scheduling/adoption remains
unresolved. These are component checks; no Simulator screen is claimed.
