#!/usr/bin/env python3
"""GenRank.com API v2 client for AI 꼬리물기.

This is the script that calls the GenRank.com API v2 over HTTPS and refreshes
the weekly snapshot (raw/ -> data/ -> docs/) used by the puzzle site.

  Base URL : https://www.genrank.com/api/v2
  Auth     : Authorization: Bearer <GENRANK_API_KEY>
  Key      : read only from the GENRANK_API_KEY environment variable.
             The key is never written to disk, logged, or printed.
             Issue a key at https://www.genrank.com/api-key (server-side use only;
             the browser never calls the API directly).

Commands
  python3 scripts/fetch_genrank.py runs      check the latest weekly measurement run
  python3 scripts/fetch_genrank.py snapshot  call the API and store raw/*.json
  python3 scripts/fetch_genrank.py refresh   snapshot, then build graph + static site

GenRank.com API v2 endpoints called (GET, language=ko)
  https://www.genrank.com/api/v2/runs?language=ko&weeks=2
  https://www.genrank.com/api/v2/categories?language=ko&limit=1000
  https://www.genrank.com/api/v2/categories/{key}/questions?language=ko&limit=200
  https://www.genrank.com/api/v2/categories/{key}/rankings?language=ko&limit=20
  https://www.genrank.com/api/v2/questions/results?language=ko&slugs={slug,slug,...}

Behaviour on errors
  - 429 RATE_LIMITED / 500 / 503: wait Retry-After (or a short pause) and retry up to 3 times.
  - 401 / 403 / 404 / 410 or a timeout (30s): stop with a readable message on stderr.
  - Empty body, non-JSON body or a response without the expected list: stop with an error.
  - Every file is written atomically (tmp file + os.replace) inside a staging folder and
    moved into raw/ only after the whole snapshot succeeded, so a failed run never
    overwrites the previous raw/ snapshot or the committed data/ and docs/ files.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "raw")
CONFIG = os.path.join(HERE, "snapshot_config.json")

# GenRank.com API v2 endpoints (every path is GET).
ENDPOINTS = {
    "runs": "https://www.genrank.com/api/v2/runs?language=ko&weeks=2",
    "categories": "https://www.genrank.com/api/v2/categories?language=ko&limit=1000",
    "category_questions": "https://www.genrank.com/api/v2/categories/{key}/questions?language=ko&limit=200",
    "category_rankings": "https://www.genrank.com/api/v2/categories/{key}/rankings?language=ko&limit=20",
    "question_results": "https://www.genrank.com/api/v2/questions/results?language=ko&slugs={slugs}",
}

RESULTS_BATCH = 50          # /questions/results accepts up to 50 slugs per call
MIN_INTERVAL = 2.2          # seconds between calls: stays under 30 requests / minute
REQUEST_TIMEOUT = 30        # seconds per request
MAX_RETRIES = 3


class GenRankError(RuntimeError):
    """A readable error for the CLI (never contains the API key)."""


def api_key():
    key = (os.environ.get("GENRANK_API_KEY") or "").strip()
    if not key:
        raise GenRankError(
            "환경변수 GENRANK_API_KEY가 비어 있습니다. "
            "https://www.genrank.com/api-key 에서 발급받은 키를 셸 환경변수나 "
            "GitHub Actions Secret(GENRANK_API_KEY)으로 넣어 주세요."
        )
    return key


_last_call = 0.0


def _throttle():
    global _last_call
    wait = MIN_INTERVAL - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()


def _error_fields(body):
    """Pull code/error/retry_after_seconds from a GenRank error body when present."""
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except Exception:
        return "", body[:200].decode("utf-8", "replace")
    if not isinstance(data, dict):
        return "", ""
    code = str(data.get("code") or "")
    msg = str(data.get("error") or data.get("message") or "")
    return code, msg


def genrank_get(url, log_name=None):
    """GET a GenRank.com API v2 URL and return (body_bytes, headers, status).

    The Authorization header is filled from GENRANK_API_KEY at call time.
    """
    key = api_key()
    req = urllib.request.Request(url, method="GET", headers={
        "Authorization": "Bearer " + key,
        "Accept": "application/json",
        "User-Agent": "ai-chain-puzzle/2.0 (+https://github.com/yjspheal/ai-chain-puzzle)",
    })
    attempt = 0
    while True:
        attempt += 1
        _throttle()
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as r:
                body = r.read()
                headers = {k.lower(): v for k, v in r.headers.items()}
                status = r.status
            break
        except urllib.error.HTTPError as e:
            body = e.read()
            headers = {k.lower(): v for k, v in e.headers.items()}
            status = e.code
            code, msg = _error_fields(body)
            if status == 429 and attempt <= MAX_RETRIES:
                wait = 5.0
                try:
                    wait = float(headers.get("retry-after") or 5)
                except ValueError:
                    pass
                print("  HTTP 429 %s: wait %.0fs and retry (%d/%d)" % (code or "RATE", wait, attempt, MAX_RETRIES),
                      file=sys.stderr)
                time.sleep(min(max(wait, 1.0), 65) + 1)
                continue
            if status in (500, 502, 503, 504) and attempt <= MAX_RETRIES:
                print("  HTTP %d %s: retry (%d/%d)" % (status, code or "UNAVAILABLE", attempt, MAX_RETRIES),
                      file=sys.stderr)
                time.sleep(3)
                continue
            hints = {
                401: "API 키가 없거나 정지/만료되었습니다. genrank.com/api-key에서 발급한 키인지 확인해 주세요.",
                403: "이 키로는 이 경로를 부를 수 없습니다.",
                404: "해당 언어에 없는 엔티티, 질문, 분야이거나 그 주에 측정된 것이 없습니다.",
                410: "인덱스에서 삭제된 엔티티입니다.",
                429: "분당/하루/월 사용 한도를 넘었습니다. 잠시 후 다시 실행해 주세요.",
                503: "GenRank 인덱스가 잠시 응답하지 않습니다. 나중에 다시 실행해 주세요.",
            }
            detail = hints.get(status, "GenRank API가 오류를 돌려줬습니다.")
            raise GenRankError(
                "GET %s\n  HTTP %d %s%s" % (url, status, ("[" + code + "] ") if code else "", detail)
                + (("\n  응답: " + msg[:200]) if msg else "")
            )
        except (socket.timeout, TimeoutError):
            if attempt <= 2:
                print("  응답 시간 초과(%ds): 재시도 %d/2" % (REQUEST_TIMEOUT, attempt), file=sys.stderr)
                time.sleep(2)
                continue
            raise GenRankError("GET %s\n  응답이 %d초 안에 오지 않았습니다. 네트워크 상태를 확인하고 다시 실행해 주세요."
                               % (url, REQUEST_TIMEOUT))
        except urllib.error.URLError as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, (socket.timeout, TimeoutError)) and attempt <= 2:
                print("  응답 시간 초과(%ds): 재시도 %d/2" % (REQUEST_TIMEOUT, attempt), file=sys.stderr)
                time.sleep(2)
                continue
            raise GenRankError("GET %s\n  연결하지 못했습니다: %s" % (url, reason))

    if status != 200:
        raise GenRankError("GET %s\n  HTTP %d" % (url, status))
    if not body or not body.strip():
        raise GenRankError("GET %s\n  빈 응답(0 bytes)을 받았습니다. 잠시 후 다시 시도해 주세요." % url)

    log = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "name": log_name or "",
        "url": url,
        "status": status,
        "bytes": len(body),
        "quota_day_remaining": headers.get("x-quota-remaining"),
        "quota_month_remaining": headers.get("x-quota-month-remaining"),
        "ratelimit_remaining": headers.get("x-ratelimit-remaining"),
    }
    try:
        os.makedirs(RAW, exist_ok=True)
        with open(os.path.join(RAW, "_calls.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(log, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return body, headers, status


def _parse_json(body, url):
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception as e:
        raise GenRankError("GET %s\n  JSON이 아닌 응답을 받았습니다: %s" % (url, e))
    if not isinstance(data, dict):
        raise GenRankError("GET %s\n  예상한 JSON 객체가 아닙니다." % url)
    return data


def _atomic_write(path, body):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def fetch_to(staging, name, url, expect_key=None):
    """Call one endpoint, validate it, and write staging/<name>.json atomically."""
    print("GET", url)
    body, headers, _status = genrank_get(url, log_name=name)
    data = _parse_json(body, url)
    if expect_key is not None:
        value = data.get(expect_key)
        if not isinstance(value, list) or len(value) == 0:
            raise GenRankError("GET %s\n  응답의 '%s' 목록이 비어 있습니다. 잠시 후 다시 시도해 주세요." % (url, expect_key))
    _atomic_write(os.path.join(staging, name + ".json"), body)
    return data


def cmd_runs():
    """Check whether the latest weekly measurement run is completed."""
    url = ENDPOINTS["runs"]
    print("GET", url)
    body, _headers, _status = genrank_get(url, log_name="runs")
    data = _parse_json(body, url)
    runs = data.get("runs") or []
    if not runs:
        raise GenRankError("GET %s\n  runs 목록이 비어 있습니다." % url)
    for r in runs[:4]:
        print("  week_start=%s status=%s questions=%s/%s completed_at=%s" % (
            r.get("week_start"), r.get("status"), r.get("questions_completed"),
            r.get("questions_total"), r.get("completed_at")))
    done = [r for r in runs if r.get("status") == "completed"]
    if done:
        print("latest completed week:", done[0].get("week_start"))
    else:
        print("아직 completed 상태인 주간 측정이 없습니다. 일요일 측정이 끝난 뒤 다시 확인해 주세요.", file=sys.stderr)
    return 0


def cmd_snapshot():
    """Call GenRank API v2 and replace raw/*.json as one all-or-nothing snapshot."""
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    keys = cfg["categories"]
    slugs = [q[1] for q in cfg["questions"]]
    os.makedirs(RAW, exist_ok=True)
    staging = os.path.join(RAW, ".staging-%d" % os.getpid())
    if os.path.isdir(staging):
        shutil.rmtree(staging)
    os.makedirs(staging)

    try:
        runs = fetch_to(staging, "runs", ENDPOINTS["runs"], expect_key="runs")
        done = [r for r in runs["runs"] if r.get("status") == "completed"]
        if done:
            print("latest completed week:", done[0].get("week_start"),
                  "questions:", done[0].get("questions_completed"))
        else:
            print("WARNING: 완료된 주간 측정이 아직 없습니다. 이전 측정 주 데이터를 받을 수 있습니다.", file=sys.stderr)

        fetch_to(staging, "categories", ENDPOINTS["categories"], expect_key="categories")

        for key in keys:
            url = ENDPOINTS["category_questions"].format(key=urllib.parse.quote(key, safe=""))
            fetch_to(staging, "questions_" + key, url, expect_key="questions")

        for key in keys:
            url = ENDPOINTS["category_rankings"].format(key=urllib.parse.quote(key, safe=""))
            fetch_to(staging, "rankings_" + key, url, expect_key="rankings")

        got_questions = 0
        for i in range(0, len(slugs), RESULTS_BATCH):
            batch = slugs[i:i + RESULTS_BATCH]
            name = "results_%02d" % (i // RESULTS_BATCH + 1)
            url = ENDPOINTS["question_results"].format(slugs=",".join(urllib.parse.quote(s, safe="") for s in batch))
            data = fetch_to(staging, name, url, expect_key="results")
            got_questions += len(data.get("results") or [])
            missing = data.get("missing") or []
            if missing:
                print("WARNING: %s 에서 빠진 질문 %d개: %s" % (name, len(missing), missing[:5]), file=sys.stderr)
        if got_questions == 0:
            raise GenRankError("질문 결과가 하나도 오지 않았습니다(빈 결과). 이전 스냅샷을 그대로 둡니다.")

        # All calls succeeded: move the staged files into raw/ (atomic per file).
        moved = 0
        for fn in sorted(os.listdir(staging)):
            os.replace(os.path.join(staging, fn), os.path.join(RAW, fn))
            moved += 1
        shutil.rmtree(staging, ignore_errors=True)
        print("snapshot saved: %d files in raw/ (%d questions)" % (moved, got_questions))
        return 0
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def cmd_refresh():
    """snapshot -> build_graph.py -> build_site.py (weekly pipeline)."""
    cmd_snapshot()
    for script in ("build_graph.py", "build_site.py"):
        print("running", script)
        res = subprocess.run([sys.executable, os.path.join(HERE, script)], cwd=ROOT)
        if res.returncode != 0:
            raise GenRankError("%s가 실패(%d)했습니다. 이전 data/와 docs/가 그대로인지 확인해 주세요."
                               % (script, res.returncode))
    print("refresh finished: raw/ -> data/ -> docs/")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0] if argv else "refresh"
    if cmd in ("-h", "--help"):
        print(__doc__)
        return 0
    try:
        if cmd == "runs":
            return cmd_runs()
        if cmd == "snapshot":
            return cmd_snapshot()
        if cmd == "refresh":
            return cmd_refresh()
        raise GenRankError("알 수 없는 명령: %s (runs | snapshot | refresh)" % cmd)
    except GenRankError as e:
        print("GenRank API 오류:", file=sys.stderr)
        print(str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("중단했습니다. 이전 스냅샷은 그대로 남아 있습니다.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
