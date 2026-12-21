#!/usr/bin/env python3
"""GenRank API v2 fetch helper for AI 꼬리물기 퍼즐.

The API key is read only from the GENRANK_API_KEY environment variable.
It is never printed, saved, or written to any output file.

Usage:
  python3 scripts/fetch_data.py categories
  python3 scripts/fetch_data.py questions KEY [KEY ...]
  python3 scripts/fetch_data.py rankings KEY [KEY ...]
  python3 scripts/fetch_data.py results SLUG [SLUG ...]   (<=50 per call, auto-batched)
  python3 scripts/fetch_data.py runs

Raw responses are stored under raw/. Calls are logged (path + quota only)
to raw/_calls.jsonl.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.genrank.com/api/v2"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "raw")
os.makedirs(RAW, exist_ok=True)

MIN_INTERVAL = 2.2  # stay under 30 requests / minute
_last_call = 0.0


def _throttle():
    global _last_call
    wait = MIN_INTERVAL - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()


def call(name, path):
    """GET path, save body to raw/<name>.json, log quota headers."""
    key = os.environ.get("GENRANK_API_KEY", "")
    if not key:
        raise SystemExit("GENRANK_API_KEY is not set")
    url = BASE + path
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + key,
        "Accept": "application/json",
        "User-Agent": "ai-chain-puzzle/1.0",
    })
    attempt = 0
    while True:
        attempt += 1
        _throttle()
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                status = r.status
                body = r.read()
                headers = {k.lower(): v for k, v in r.headers.items()}
            break
        except urllib.error.HTTPError as e:
            status = e.code
            body = e.read()
            headers = {k.lower(): v for k, v in e.headers.items()}
            if status == 429 and attempt <= 3:
                wait = float(headers.get("retry-after", "5") or 5)
                time.sleep(min(wait, 65) + 1)
                continue
            if status in (500, 503) and attempt <= 3:
                time.sleep(3)
                continue
            break
    out_json = os.path.join(RAW, name + ".json")
    with open(out_json, "wb") as f:
        f.write(body)
    log = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "name": name,
        "path": path,
        "status": status,
        "bytes": len(body),
        "quota_day_remaining": headers.get("x-quota-remaining"),
        "quota_month_remaining": headers.get("x-quota-month-remaining"),
        "ratelimit_remaining": headers.get("x-ratelimit-remaining"),
    }
    with open(os.path.join(RAW, "_calls.jsonl"), "a") as f:
        f.write(json.dumps(log, ensure_ascii=False) + "\n")
    print(json.dumps(log, ensure_ascii=False))
    if status != 200:
        print("BODY:", body[:300].decode("utf-8", "replace"))
    return status, body, headers


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    cmd, rest = args[0], args[1:]
    if cmd == "categories":
        # full flat list of categories (limit 1000)
        call("categories", "/categories?language=ko&limit=1000")
    elif cmd == "runs":
        call("runs", "/runs?language=ko&weeks=2")
    elif cmd == "questions":
        for key in rest:
            call("questions_" + key,
                 "/categories/%s/questions?language=ko&limit=200" % urllib.parse.quote(key))
    elif cmd == "rankings":
        for key in rest:
            call("rankings_" + key,
                 "/categories/%s/rankings?language=ko&limit=20" % urllib.parse.quote(key))
    elif cmd == "results":
        slugs = rest
        for i in range(0, len(slugs), 50):
            batch = slugs[i:i + 50]
            name = "results_%02d" % (i // 50 + 1)
            qs = urllib.parse.urlencode({"language": "ko", "slugs": ",".join(batch)})
            call(name, "/questions/results?" + qs)
    elif cmd == "all":
        # Full weekly refresh from scripts/snapshot_config.json (45 categories, 123 questions).
        import glob
        cfg = json.load(open(os.path.join(HERE, "snapshot_config.json")))
        for f in glob.glob(os.path.join(RAW, "results_*.json")):
            os.remove(f)
        st, body, _ = call("runs", "/runs?language=ko&weeks=2")
        try:
            runs = json.loads(body).get("runs", [])
            done = [r for r in runs if r.get("status") == "completed"]
            print("latest completed week:", done[0]["week_start"] if done else "none",
                  "questions:", done[0].get("questions_completed") if done else None)
        except Exception as e:
            print("runs parse warning:", e)
        call("categories", "/categories?language=ko&limit=1000")
        keys = cfg["categories"]
        for key in keys:
            call("questions_" + key,
                 "/categories/%s/questions?language=ko&limit=200" % urllib.parse.quote(key))
        for key in keys:
            call("rankings_" + key,
                 "/categories/%s/rankings?language=ko&limit=20" % urllib.parse.quote(key))
        slugs = [q[1] for q in cfg["questions"]]
        for i in range(0, len(slugs), 50):
            batch = slugs[i:i + 50]
            name = "results_%02d" % (i // 50 + 1)
            qs = urllib.parse.urlencode({"language": "ko", "slugs": ",".join(batch)})
            call(name, "/questions/results?" + qs)
    else:
        raise SystemExit("unknown command: " + cmd)


if __name__ == "__main__":
    main()
