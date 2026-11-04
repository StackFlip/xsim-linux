# GLM (Z.ai Coding Plan) quota check

`tools/glm_usage.py` reads the same numbers as the z.ai usage page: the
5-hour and weekly credit windows of the GLM Coding Plan used for
`zai-coding-plan/glm-5.3` dispatches.

```sh
python3 tools/glm_usage.py          # summary
python3 tools/glm_usage.py --json   # raw API response
```

Example (2026-11-01, Lite plan):

```text
plan: lite
5-hour credits            0% used  (0/2000)  resets ?
1-week credits           94% used  (9420/10000)  resets 2026-11-02 10:32 EET (11-02 16:32 UTC+8 on z.ai page)
```

## Key

The script looks for the key in this order: `$ZAI_API_KEY`, then
`--key-file PATH`, then `~/.zai-key`. The key is installed at `~/.zai-key`
(mode 600) on the host. Never commit it, paste it into a thread, or copy it
into a container or evidence directory. To replace it, create a new key in the
Z.ai console under API Keys and overwrite the file.

## Endpoint

`GET https://api.z.ai/api/monitor/usage/quota/limit` with the raw key in the
`Authorization` header (no `Bearer`). The endpoint is undocumented: it is the
one the web usage page calls. A bad key returns
`{"code":401,"msg":"token expired or incorrect"}` and the script exits 1.

Response fields in `data.limits[]`:

| Field | Meaning |
| --- | --- |
| `type` | `CREDIT_LIMIT` on the current plan (`TOKENS_LIMIT` and `TIME_LIMIT` exist on other plans) |
| `unit`, `number` | window length: `3`,`5` = 5 hours; `6`,`1` = 1 week |
| `usage` / `currentValue` / `remaining` | credits in the window / used / left |
| `percentage` | percent used, as shown on the page |
| `nextResetTime` | epoch ms; missing while the window has nothing used |

The z.ai page shows reset times in UTC+8. The script prints local time and the
UTC+8 time that appears on the page.

## Use in dispatch

Before sending a brief to GLM-5.3, run the script. A window at or near 100%
is a **capacity** stop (see CLAUDE.md "Delegated work"), not a filter: the
brief stays pending or goes to another eligible provider. A reset alone is
not a GLM dispatch trigger.

**2026-11-04 user correction:** GLM runs from 08:00–12:00 local were outside
off-peak, so the 0.5x usage multiplier did not apply. The supplied quota response
showed five-hour `currentValue` 2006/2000 and weekly 6026/10000. The quota endpoint
fields do not identify an off-peak multiplier; capacity reset does not establish
discounted eligibility.

**2026-11-04 coordinator policy:** Keep GLM idle after reset until off-peak
eligibility is separately verified with the applicable timezone. Continue eligible
Codex work and preserve the saved technical brief's provider/filter constraints.

**2026-11-04 hold superseded:** The user later requested a GLM continue after
the quota reset and explicitly requested a trial of `zai-coding-plan/glm-5.3-flash`
on the preserved R9 supervision correction. The off-peak-only hold above is
superseded by that request; the historical normal-rate correction above stands
unchanged. Availability and discount remain distinct: the reset restored
five-hour 32/2000 and weekly 6059/10000 (measured after coordinator review), and
no 0.5x multiplier is assumed, required or invented for any dispatch. The Flash
trial's observed credit delta (9 for one small review) is recorded in
`.cache/evidence/glm53-flash-usage-trial-20261104-r1/coordinator-assessment.json`;
it is not a matched-work comparison or a proved pricing multiplier. The full
`zai-coding-plan/glm-5.3` run of the same correction was confirmed interrupted
(activeRunId null) and left no tracked edits; its preserved partial is completed
under the Flash trial in
`.cache/evidence/native-semaphore-wait-result-20261103-r9/resume-capture-flash-r1/`.
