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
brief waits for the reset time or goes to the next provider.
