# Offline command receipts

Working directory: /home/sal/dev/xsim-linux. All commands below exited 0.
No original Apple process was run. Existing tools only; no new analysis code.

## Decompilation

These exact commands ran the existing tested REA MCP batch driver. Each directory
contains exact JSON request/response pairs (including original path and requested
addresses), captured stderr, start Unix time, elapsed seconds and exit status.
Every session explicitly called close_binary and exited 0.

```
python3 tools/rea_batch_decompile.py /mnt/DATA/xsim-linux-cache/thin-x86_64/IOKit.x86_64 .cache/evidence/display-hid-dispatch-error-20261109-r1/iokit-decompile 0x8a358 0x8a2ca 0x5a64b 0x596a6 0x5a6ea
python3 tools/rea_batch_decompile.py /mnt/DATA/xsim-linux-cache/thin-x86_64/IOKit.x86_64 .cache/evidence/display-hid-dispatch-error-20261109-r1/iokit-queue-decompile 0x8769f 0x87b33 0x8d865 0x9c04 0x9f1a 0x5a6ae
python3 tools/rea_batch_decompile.py /mnt/DATA/xsim-linux-cache/thin-x86_64/BackBoardHIDEventFoundation.x86_64 .cache/evidence/display-hid-dispatch-error-20261109-r1/bk-decompile 0x7cf3 0x12211
python3 tools/rea_batch_decompile.py /mnt/DATA/xsim-linux-cache/thin-x86_64/BaseBoard.x86_64 .cache/evidence/display-hid-dispatch-error-20261109-r1/baseboard-decompile 0xb60fc 0xb642e 0xb5f23 0xb62ef 0x451bf
```

| Batch | Elapsed seconds | Functions succeeded | Evidence ID |
| --- | --- | --- | --- |
| iokit | 61.576101 | 5/5 | ev_c373c621edf00f32008419c2e63304c6470eebc4d64c323649b5773f475d8258 |
| iokit-queue | 91.637714 | 6/6 | ev_6227f1dc8f0e9ef87b8f3563be079386e001817d8415d2bd384e1e5a0e210cfe |
| bk | 65.487282 | 2/2 | ev_636ea0f8e85fd7b2058dda60733d3c5e9dd227019973efc2d46b88a72712ece6 |
| baseboard | 103.788514 | 5/5 | ev_72fa21ed4e60e3d1c5ab7aa2441b8a73c65a286335249a7d6c38b412822097ac |

Pseudocode text was extracted from the raw responses, then trailing whitespace
and trailing blank lines were stripped for repository hygiene. The JSON responses
retain the exact original pseudocode strings:

```
jq -r '.messages[].result.structuredContent.normalized_result.items[]? | .address, .pseudocode' BATCH/decompile.response.json
```

## Disassembly and byte-preserving slices

For each of IOKit, BackBoardHIDEventFoundation and BaseBoard, respectively, the
input was the original path listed verbatim in images.sha256:

```
ipsw macho lipo --arch x86_64 --output /mnt/DATA/xsim-linux-cache/thin-x86_64 ORIGINAL
chmod 444 /mnt/DATA/xsim-linux-cache/thin-x86_64/NAME.x86_64
/usr/lib/llvm-19/bin/llvm-objdump --macho --disassemble /mnt/DATA/xsim-linux-cache/thin-x86_64/NAME.x86_64
```

ipsw stdout for each: `Extracted x86_64 file as /mnt/DATA/xsim-linux-cache/thin-x86_64/NAME.x86_64`.
No reported stderr. Original/slice SHA-256 output is images.sha256; full
LLVM disassembly is large/{iokit,bk,baseboard}.asm. Extraction and disassembly
elapsed times were not separately retained; they are not claimed as measured
execution evidence. The REA receipts above are the measured analysis runs.

## Focused qualification regression

```
python3 -m unittest tests.test_rea_batch_decompile tests.test_display_backboardd_hid_observer > .cache/evidence/display-hid-dispatch-error-20261109-r1/focused-tests.stdout 2> .cache/evidence/display-hid-dispatch-error-20261109-r1/focused-tests.stderr
```

Exit 0; 4 tests; zero skips; unittest elapsed 3.482 seconds. Empty stdout;
full stderr retained. This qualifies the existing observer engine's fixture,
not an unimplemented observer for the newly identified sites.
