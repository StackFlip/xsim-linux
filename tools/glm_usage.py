#!/usr/bin/env python3
"""Print Z.ai GLM Coding Plan quota usage (5-hour and weekly windows).

Key: $ZAI_API_KEY, else --key-file PATH, else ~/.zai-key (mode 600). Uses the same endpoint as the
z.ai usage page: GET https://api.z.ai/api/monitor/usage/quota/limit
with the raw API key in the Authorization header.

  python3 tools/glm_usage.py          # human summary (key from ~/.zai-key)
  python3 tools/glm_usage.py --json   # raw response
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request

URL = "https://api.z.ai/api/monitor/usage/quota/limit"
DEFAULT_KEY_FILE = os.path.expanduser("~/.zai-key")


def fetch(key, url=URL, timeout=15):
    req = urllib.request.Request(url, headers={
        "Authorization": key,
        "Accept": "application/json",
        "Accept-Language": "en-US,en",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _when(ms):
    if not ms:
        return "?"
    t = dt.datetime.fromtimestamp(int(ms) / 1000).astimezone()
    page = t.astimezone(dt.timezone(dt.timedelta(hours=8)))
    return f"{t:%Y-%m-%d %H:%M %Z} ({page:%m-%d %H:%M} UTC+8 on z.ai page)"


def _label(item):
    kind = item.get("type", "?")
    unit, num = item.get("unit"), item.get("number")
    # unit codes seen from z.ai: 3 = hours, 6 = weeks/days window; show raw if unknown
    window = {3: f"{num}-hour", 5: f"{num}-month", 6: f"{num}-week"}.get(unit)
    name = {"CREDIT_LIMIT": "credits", "TOKENS_LIMIT": "tokens", "TIME_LIMIT": "MCP/tool calls"}.get(kind, kind)
    return f"{window} {name}" if window else f"{name} (unit={unit}, n={num})"


def format_report(payload):
    if not payload.get("success", payload.get("code") == 200):
        return f"error: code={payload.get('code')} msg={payload.get('msg')}"
    data = payload.get("data") or {}
    lines = []
    if data.get("level"):
        lines.append(f"plan: {data['level']}")
    for item in data.get("limits", []):
        pct = item.get("percentage")
        used, total = item.get("currentValue"), item.get("usage")
        parts = [f"{_label(item):<22}", f"{pct if pct is not None else '?':>3}% used"]
        if used is not None and total:
            parts.append(f"({used}/{total})")
        parts.append(f"resets {_when(item.get('nextResetTime'))}")
        lines.append("  ".join(parts))
    return "\n".join(lines) or json.dumps(payload, indent=2)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="print raw JSON")
    ap.add_argument("--key-file", help="file containing the Z.ai API key")
    args = ap.parse_args(argv)
    key = os.environ.get("ZAI_API_KEY", "").strip()
    path = args.key_file or (None if key else DEFAULT_KEY_FILE)
    if path and os.path.exists(path):
        with open(path) as f:
            key = f.read().strip()
    if not key:
        print("set ZAI_API_KEY, pass --key-file, or create ~/.zai-key",
              file=sys.stderr)
        return 2
    payload = fetch(key)
    print(json.dumps(payload, indent=2) if args.json else format_report(payload))
    return 0 if payload.get("success", True) else 1


if __name__ == "__main__":
    sys.exit(main())
