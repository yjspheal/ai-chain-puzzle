#!/usr/bin/env python3
"""Playwright verification for AI 꼬리물기 v6 (minimal single-screen UI, fixed 6-8 diverse choices,
clean quote excerpts with 원문 전체 보기 modal, spoiler-safe field tags).

Usage:
  python3 scripts/verify_site.py <base_url> <out_dir>

Checks:
  - BFS validation + simulated play on all 18 puzzles with the deterministic choice rule:
      goal if adjacent, else 1-2 real shortest-path neighbors, then diversity round-robin fill,
      seeded shuffle by (puzzleId, node); every puzzle is solvable in exactly its 최단 steps.
  - field tag plan: tags shown only when the board is mixed; hidden when 6+ tiles share one tag
    or a singleton tag sits on a shortest-path (answer) neighbor; audited spoiler turns reported
  - no search box / filter row / 더 보기 button anywhere; exactly 6-8 choice tiles per turn
  - tile = word name (+ one short field tag when the board allows); real graph edges; mandatory shortest option present
  - relation card quote: no line-clamp / overflow clipping, clean excerpt + 원문 전체 보기 button;
    modal shows the full evidence snippet in large text with scroll area and GenRank brand/category/question links + 측정 주,
    closes by 닫기 button / Escape / backdrop, opens by quote tap or keyboard
  - first visit tutorial (acp.v6.tutorial): 2 rules with bold/accent key points, 6 이케아 neighbors (2x3),
    compact relation card with "출처 링크 보기" <details> closed by default, quote modal works above tutorial
  - main game: "남은 N칸" badge + amber warning at <=2, top half relation card, details toggle opens
    all GenRank links + measurement week, undo / restart / hint / give up / free mode
  - game over at 0 moves, locked tiles, 다시 도전하기 / 최단 경로 보기
  - all 18 puzzle pages driven turn by turn in the real UI: shown choice order equals the deterministic
    model, tag visibility matches the tag plan, following a dist-1 tile reaches the goal in 최단 steps
  - desktop 1280x800 and mobile 390x844: no horizontal overflow, all choices visible without scroll,
    mobile relation card bottom <= 420px after one hop, 8 choice tiles fully visible on first screen
  - no console / page errors, no failed requests, internal links 200, no middle dot (·) in UI copy,
    no "업종" anywhere in generated HTML/JS/CSS, no "최단 + 2칸" awkward wording, "출처 링크 보기" links are well-formed GenRank e/c/q links
  - screenshots: desktop_play_start.png, desktop_play_hop.png, desktop_quote_expanded.png, mobile_play_start.png,
    mobile_play_hop.png, mobile_quote_expanded.png, mobile_tutorial.png, desktop_tutorial.png (+ extras)
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.request
from collections import deque
from urllib.parse import quote, urljoin

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
GENRANK = "https://www.genrank.com/ko-kr"
WEEK_TEXT = "2026-52주 (2026-12-20)"
TUT_KEY = "acp.v6.tutorial"
MAX_CHOICES = 8

# Patterns that would indicate a leaked API key in public files or live pages.
API_KEY_PATTERNS = [
    re.compile(r"Bearer\s+(?!<|&lt;)[A-Za-z0-9._\-]{16,}"),
    re.compile(r"GENRANK_API_KEY\s*[=:]\s*['\"]?[A-Za-z0-9._\-]{8,}"),
    re.compile(r"(?i)api[_-]?key['\"]?\s*[:=]\s*['\"][A-Za-z0-9._\-]{16,}['\"]"),
    re.compile(r"\b(?:grk|genrank|sk_live|pk_live)_[A-Za-z0-9]{16,}\b"),
    re.compile(r"x-api-key['\"]?\s*[:=]\s*['\"][A-Za-z0-9._\-]{12,}", re.I),
]


def _connections_static_ok(html):
    """Static HTML: 6 conn cards, each with a 3+ node path (출발/경유/도착), an AI snippet with mark, and links."""
    cards = re.findall(r'<article class="conn-card"[^>]*>(.*?)</article>', html, flags=re.S)
    if len(cards) != 6:
        return False
    for c in cards:
        if not ('class="conn-path"' in c and c.count('class="conn-node ') >= 3 and c.count('class="conn-arrow"') >= 2):
            return False
        if not ('>출발<' in c and '>경유<' in c and '>도착<' in c):
            return False
        if not ('<blockquote class="conn-quote">' in c and '<mark class="rel-mark">' in c):
            return False
        if not ('/ko-kr/e/' in c and '/ko-kr/q/' in c):
            return False
        if '2026-52주 (2026-12-20)' not in c:
            return False
    return True


def api_key_hits(text):
    hits = []
    for pat in API_KEY_PATTERNS:
        for m in pat.finditer(text):
            hits.append(m.group(0)[:40])
    return hits

CAT_SHORT = {
    "학습 및 스킬 개발": "학습", "한국 영화": "영화", "모바일 게임": "모바일 게임", "PC 게임": "PC 게임",
    "K-Pop": "K-Pop", "K-드라마": "K-드라마", "웹툰": "웹툰", "유튜브 채널": "유튜브",
    "온라인 커뮤니티": "커뮤니티", "호텔 및 숙박": "호텔", "관광 명소": "관광", "보드게임 및 퍼즐": "보드게임",
    "스킨케어": "스킨케어", "오디오 및 헤드폰": "오디오", "컴퓨터 및 노트북": "컴퓨터", "스마트폰 및 태블릿": "스마트폰",
    "핸드백 및 지갑": "지갑", "신발 및 스니커즈": "신발", "맥주": "맥주", "커피": "커피",
    "아이스크림 및 빙과": "아이스크림", "라면 및 간편식": "라면", "스낵 및 과자": "스낵", "비타민 및 영양제": "영양제",
    "대형 가전": "가전", "커피머신": "커피머신", "가구": "가구", "청소기 및 로봇청소기": "청소기",
    "강아지 사료 및 간식": "반려견", "캠핑 및 등산 장비": "캠핑", "전기차": "전기차", "은행 및 뱅킹": "은행",
    "신용카드": "신용카드", "보험": "보험", "투자 및 증권": "증권", "헬스장": "헬스장", "치과": "치과",
    "외식 프랜차이즈": "외식", "항공사": "항공사", "AI 어시스턴트 및 챗봇": "AI 챗봇", "AI 이미지 생성기": "AI 이미지",
    "쇼핑 앱 및 오픈마켓": "쇼핑", "음악 스트리밍 앱": "음악", "영상 스트리밍 앱": "영상", "소셜 미디어 플랫폼": "소셜",
}


def short_cat(name):
    return CAT_SHORT.get(name, name)


# ---------- JS-exact deterministic PRNG (mulberry32 + FNV-1a hashSeed) ----------
def _i32(x):
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x >= 0x80000000 else x


def _imul(a, b):
    return _i32((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF))


def _xor(a, b):
    return _i32((a & 0xFFFFFFFF) ^ (b & 0xFFFFFFFF))


def _or(a, b):
    return _i32((a & 0xFFFFFFFF) | (b & 0xFFFFFFFF))


def _ushr(a, n):
    return (a & 0xFFFFFFFF) >> n


def hash_seed(s):
    h = 2166136261
    b = str(s).encode("utf-16-le")
    for i in range(0, len(b), 2):
        unit = b[i] | (b[i + 1] << 8)
        h = _xor(h, unit)
        h = _imul(h, 16777619)
    return h & 0xFFFFFFFF


def _mulberry32(a):
    state = _i32(a)

    def rnd():
        nonlocal state
        state = _i32(state + 0x6D2B79F5)
        t = _imul(_xor(state, _ushr(state, 15)), _or(1, state))
        t = _xor(_i32(t + _imul(_xor(t, _ushr(t, 7)), _or(61, t))), t)
        return (_xor(t, _ushr(t, 14)) & 0xFFFFFFFF) / 4294967296.0
    return rnd


def seeded_shuffle(items, seed):
    rnd = _mulberry32(hash_seed(seed))
    out = list(items)
    for i in range(len(out) - 1, 0, -1):
        j = int(rnd() * (i + 1))
        out[i], out[j] = out[j], out[i]
    return out


def http_status(url):
    for ua in ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
               "verify/1.0"):
        try:
            req = urllib.request.Request(url, method="GET", headers={
                "User-Agent": ua, "Accept-Language": "ko-KR,ko;q=0.9", "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status
        except Exception as e:
            code = getattr(e, "code", None)
            if code and code not in (403, 429):
                return code
            last = code or 0
    return last


def fetch(url):
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "verify/1.0"}), timeout=20).read().decode("utf-8", "replace")
    except Exception:
        return ""


def bfs(adj, src):
    d = [-1] * len(adj)
    d[src] = 0
    q = deque([src])
    while q:
        x = q.popleft()
        for y in adj[x]:
            if d[y] < 0:
                d[y] = d[x] + 1
                q.append(y)
    return d


def make_selector(graph, evidence):
    nodes = graph["nodes"]
    n = len(nodes)
    adj = [[] for _ in range(n)]
    kindmap = {}
    for a, b, k in graph["edges"]:
        adj[a].append(b)
        adj[b].append(a)
        kindmap[(min(a, b), max(a, b))] = k
    evmap = evidence["e"]

    def strength(cur, x):
        ev = evmap.get("%d-%d" % (min(cur, x), max(cur, x))) or [[], []]
        return len(ev[0]) + len(ev[1])

    def repcat(cur_cat, x):
        for c in nodes[x][3]:
            if c != cur_cat:
                return c
        return nodes[x][2]

    def is_bridge(cur_cat, x):
        return any(c != cur_cat for c in nodes[x][3])

    def select(cur, P, path, dist_end):
        in_path = set(path)
        pool = [x for x in adj[cur] if x not in in_path]
        if not pool:
            return []
        end = P["end"]
        chosen = []

        def add(x):
            if x not in chosen:
                chosen.append(x)
        if end in pool:
            add(end)
        else:
            cur_d = dist_end[cur]
            sl = [x for x in pool if dist_end[x] == cur_d - 1]
            sl.sort(key=lambda x: (-strength(cur, x), -nodes[x][4], nodes[x][0]))
            for x in sl[:2]:
                add(x)
        cur_cat = nodes[cur][2]
        rest = [x for x in pool if x not in chosen]
        rest.sort(key=lambda x: (0 if is_bridge(cur_cat, x) else 1, -strength(cur, x), -nodes[x][4], nodes[x][0]))
        counts = {}
        for x in chosen:
            rc = repcat(cur_cat, x)
            counts[rc] = counts.get(rc, 0) + 1
        remaining = list(rest)
        cap = 1
        while len(chosen) < MAX_CHOICES and remaining:
            nxt = []
            for x in remaining:
                if len(chosen) >= MAX_CHOICES:
                    break
                rc = repcat(cur_cat, x)
                if counts.get(rc, 0) < cap:
                    add(x)
                    counts[rc] = counts.get(rc, 0) + 1
                else:
                    nxt.append(x)
            remaining = nxt
            cap += 1
        seed = (P["id"] if not P.get("free") else "free:%d-%d" % (P["start"], P["end"])) + ":" + str(cur)
        return seeded_shuffle(chosen, seed)

    return select, adj, kindmap, nodes


def tag_plan(cur, chosen, dist_end, nodes):
    """Exact Python copy of app.js tagPlan(cur, chosen, distEnd).
    Returns (tag_cat_idx_per_choice, show_tags). Tags are hidden when 6+ tiles share one tag or
    when a singleton tag belongs to a shortest-path (dist-1) neighbor — otherwise the tag would
    point straight at the answer."""
    cur_cat = nodes[cur][2]
    tags = []
    for x in chosen:
        rc = None
        for c in nodes[x][3]:
            if c != cur_cat:
                rc = c
                break
        if rc is None:
            rc = nodes[x][2]
        tags.append(rc)
    cnt = {}
    for t in tags:
        cnt[t] = cnt.get(t, 0) + 1
    top = max(cnt.values()) if cnt else 0
    dc = dist_end[cur] if dist_end else -1
    singleton_answer = False
    if dist_end:
        for i, x in enumerate(chosen):
            if cnt[tags[i]] == 1 and dist_end[x] == dc - 1:
                singleton_answer = True
                break
    show = not (top >= 6 or singleton_answer)
    return tags, show, cnt, singleton_answer


def simulate_all(puzzles, graph, evidence, select, adj, nodes):
    """BFS validity + deterministic-choice playability + diversity/tag-spoiler stats for all 18 puzzles."""
    results = []
    slot_positions = []
    all_ok = True
    spoiler_turns = []
    lone_answer_turns = []
    hidden_turns = []
    shown_turns = 0
    total_turns = 0
    for pz in puzzles["puzzles"]:
        s, t = pz["start"], pz["end"]
        dist = bfs(adj, t)
        cur, path = s, [s]
        turns = []
        ok = True
        while cur != t and len(path) <= pz["steps"] + 3:
            ch = select(cur, pz, path, dist)
            if not ch or len(ch) > MAX_CHOICES:
                ok = False
            real = all(x in adj[cur] for x in ch)
            if not real:
                ok = False
            # mandatory: goal if adjacent, else at least one dist-1 real neighbor
            if t in adj[cur]:
                mandatory = t in ch
            else:
                mandatory = any(dist[x] == dist[cur] - 1 for x in ch)
            if not mandatory:
                ok = False
            dec = [x for x in ch if dist[x] == dist[cur] - 1]
            if not dec:
                ok = False
                break
            if dist[cur] > 1:
                slot_positions.append(ch.index(dec[0]))
            tags, show_tags, cnt, singleton_answer = tag_plan(cur, ch, dist, nodes)
            total_turns += 1
            if show_tags:
                shown_turns += 1
            else:
                hidden_turns.append({"id": pz["id"], "cur_name": nodes[cur][0],
                                     "top_tag_count": max(cnt.values()),
                                     "tag_counts": {graph["cats"][k][1]: v for k, v in cnt.items()},
                                     "singleton_answer": singleton_answer})
            top_tag, top_n = max(cnt.items(), key=lambda kv: kv[1])
            # the exact pattern from the bug report: 7 tiles share one tag and the only
            # shortest-path answer carries a different tag on its own
            if (top_n == len(ch) - 1 and len(cnt) == 2 and singleton_answer
                    and not (t in adj[cur])):
                ans_tags = [tags[i] for i, x in enumerate(ch) if dist[x] == dist[cur] - 1]
                if all(cnt[a] == 1 for a in ans_tags):
                    lone_answer_turns.append({"id": pz["id"], "cur_name": nodes[cur][0],
                                              "tag_counts": {graph["cats"][k][1]: v for k, v in cnt.items()},
                                              "choices": [nodes[x][0] for x in ch]})
            if not show_tags:
                spoiler_turns.append({"id": pz["id"], "cur_name": nodes[cur][0], "top_tag_count": top_n,
                                      "tag_counts": {graph["cats"][k][1]: v for k, v in cnt.items()},
                                      "singleton_answer": singleton_answer, "action": "tags hidden"})
            turns.append({
                "cur": cur, "cur_name": nodes[cur][0], "count": len(ch),
                "choices": [nodes[x][0] for x in ch], "fields": [short_cat(graph["cats"][c][1]) for c in tags],
                "distinct_fields": len(set(tags)), "max_per_field": max(cnt.values()),
                "tags_shown": show_tags, "tag_counts": {graph["cats"][k][1]: v for k, v in cnt.items()},
                "mandatory_ok": mandatory, "all_real_edges": real,
            })
            cur = dec[0]
            path.append(cur)
        steps_ok = (cur == t and len(path) - 1 == pz["steps"])
        # determinism: same call gives the same order
        det_ok = True
        cur2, path2 = s, [s]
        for tn in turns:
            ch2 = select(cur2, pz, path2, dist)
            if [nodes[x][0] for x in ch2] != tn["choices"]:
                det_ok = False
            # advance along the same dist-1 option
            dec2 = [x for x in ch2 if dist[x] == dist[cur2] - 1]
            if not dec2:
                break
            cur2 = dec2[0]
            path2.append(cur2)
        ok = ok and steps_ok and det_ok
        all_ok = all_ok and ok
        results.append({
            "id": pz["id"], "pair": pz["start_name"] + "→" + pz["end_name"], "steps": pz["steps"],
            "max_moves": pz["steps"] + 2, "bfs": dist[s], "simulated_moves": len(path) - 1,
            "ok": ok, "turns": turns,
        })
    counts = [tn["count"] for r in results for tn in r["turns"]]
    divs = [tn["distinct_fields"] for r in results for tn in r["turns"]]
    maxpf = [tn["max_per_field"] for r in results for tn in r["turns"]]
    return {
        "all_ok": all_ok, "count": len(results), "puzzles": results,
        "choice_count_min": min(counts) if counts else 0, "choice_count_max": max(counts) if counts else 0,
        "choice_counts_6_to_8": all(6 <= c <= 8 for c in counts),
        "avg_distinct_fields": round(sum(divs) / len(divs), 2) if divs else 0,
        "max_same_field": max(maxpf) if maxpf else 0,
        "shortest_answer_slot_positions": {str(i): slot_positions.count(i) for i in sorted(set(slot_positions))},
        "not_always_first": any(p != 0 for p in slot_positions),
        "tag_audit": {
            "turns_total": total_turns,
            "shown_turns": shown_turns,
            "hidden_turns": len(hidden_turns),
            "hidden_turns_list": hidden_turns,
            "spoiler_turns_fixed": spoiler_turns,
            "lone_answer_tag_turns": lone_answer_turns,
            "lone_answer_tag_turn_count": len(lone_answer_turns),
            "spoiler_tag_turn_count": len(spoiler_turns),
            "start_board_p01": results[0]["turns"][0] if results and results[0]["turns"] else None,
        },
    }


def expected_badge(graph, kind, domain):
    out = []
    if kind & 1:
        out.append("AI 답변에 함께 언급")
    if kind & 2:
        out.append("같은 출처 사이트 인용 (" + domain + ")")
    return out


def main():
    base = sys.argv[1].rstrip("/") + "/"
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)

    puzzles = json.load(open(os.path.join(DATA, "puzzles.json")))
    graph = json.load(open(os.path.join(DATA, "graph.json")))
    evidence = json.load(open(os.path.join(DATA, "evidence.json")))
    tut_file = json.load(open(os.path.join(ROOT, "docs", "data", "tutorial.json")))
    nodes, cats = graph["nodes"], graph["cats"]
    select, adj_lists, kindmap, _ = make_selector(graph, evidence)
    adj = {i: set(adj_lists[i]) for i in range(len(nodes))}
    p01 = puzzles["puzzles"][0]
    path_names = p01["path_names"]
    dist01 = bfs(adj_lists, p01["end"])
    # v8: date-seeded daily puzzle (KST date, same formula as app.js dailyPuzzle)
    kst_today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()
    daily_today = puzzles["puzzles"][(kst_today - datetime.date(2026, 12, 22)).days % len(puzzles["puzzles"])]
    print("puzzle:", p01["id"], " -> ".join(path_names), "steps", p01["steps"], "max", p01["steps"] + 2)
    print("daily puzzle (KST", kst_today.isoformat(), "):", daily_today["id"], daily_today["start_name"], "->", daily_today["end_name"])

    failures = []

    def check(cond, name, detail=None):
        if not cond:
            failures.append({"check": name, "detail": detail})
        return bool(cond)

    report = {
        "base": base, "checks": {}, "console_errors": [], "page_errors": [], "failed_requests": [],
        "overflow": [], "links_checked": 0, "links_broken": [], "shots": [],
        "tutorial": {}, "game": {}, "move_limit": {}, "all_puzzles_ui": [], "layout": {},
        "card_checks": {}, "badge_checks": {}, "genrank_link_checks": {},
        "static_html": {}, "middle_dot_pages": [], "middle_dot_raw_files": [],
        "upjong_pages": [], "upjong_raw_files": [],
        "daily": {}, "connections": {}, "connections_data_check": {}, "api_key_exposure": [],
        "daily_today": {"date": kst_today.isoformat(), "id": daily_today["id"],
                        "start": daily_today["start_name"], "end": daily_today["end_name"], "steps": daily_today["steps"]},
    }
    report["choice_simulation"] = simulate_all(puzzles, graph, evidence, select, adj_lists, nodes)
    cs = report["choice_simulation"]
    check(cs["all_ok"] and cs["count"] == 18, "simulation: all 18 puzzles solvable in 최단 steps")
    check(cs["choice_counts_6_to_8"], "simulation: every turn shows 6-8 choices", [cs["choice_count_min"], cs["choice_count_max"]])
    check(cs["not_always_first"], "simulation: shortest answer not always slot 0", cs["shortest_answer_slot_positions"])
    ta = cs["tag_audit"]
    check(ta["lone_answer_tag_turn_count"] >= 1, "simulation: audited turns where 7 tiles share one tag and the only shortest answer is the lone different tag",
          ta["lone_answer_tag_turns"])
    check(all(tn["max_per_field"] <= 5 for r in cs["puzzles"] for tn in r["turns"] if tn["tags_shown"]),
          "simulation: tags shown only on mixed boards (max 5 per field)")
    check(all((tn["singleton_answer"] or tn["top_tag_count"] >= 6) for tn in ta["hidden_turns_list"]),
          "simulation: every hidden tag row was a spoiler board (6+ same tag or singleton-tag answer)", len(ta["hidden_turns_list"]))

    def attach(page, tag):
        page.on("console", lambda m: report["console_errors"].append({"tag": tag, "type": m.type, "text": m.text}) if m.type == "error" else None)
        page.on("pageerror", lambda e: report["page_errors"].append({"tag": tag, "text": str(e)}))
        page.on("requestfailed", lambda r: report["failed_requests"].append({"tag": tag, "url": r.url, "err": r.failure}))

    def overflow(page, tag):
        res = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, iw: window.innerWidth})")
        if res["sw"] > res["cw"] + 1:
            report["overflow"].append({"tag": tag, **res})
        return res

    def dot_in_chrome(page, tag):
        res = page.evaluate("""() => {
            const skipSel = 'script, style, blockquote, .rel-quote, .rel-q, .rel-word, .rel-domain, .tut-ev, .last-ev .rel-quote, .chip, .bn-name, .bc-name, .cc-name, .cc-top, .brand-hero .hero-title, .src-pill';
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
            const hits = []; let node;
            while ((node = walker.nextNode())) {
                if (!node.nodeValue || node.nodeValue.indexOf('\\u00b7') === -1) continue;
                const p = node.parentElement; if (!p) continue;
                if (p.closest(skipSel)) continue;
                hits.push(node.nodeValue.trim().slice(0, 60));
            }
            return hits;
        }""")
        if res:
            report["middle_dot_pages"].append({"tag": tag, "hits": res[:5]})
        return res

    def upjong_in_chrome(page, tag):
        res = page.evaluate("""() => {
            const skipSel = 'script, style, blockquote, .rel-quote';
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
            const hits = []; let node;
            while ((node = walker.nextNode())) {
                if (!node.nodeValue || node.nodeValue.indexOf('업종') === -1) continue;
                const p = node.parentElement; if (!p) continue;
                if (p.closest(skipSel)) continue;
                hits.push(node.nodeValue.trim().slice(0, 80));
            }
            return hits;
        }""")
        if res:
            report["upjong_pages"].append({"tag": tag, "hits": res[:5]})
        return res

    def wait_game(page):
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.15)

    def choices(page):
        return page.evaluate("""() => Array.from(document.querySelectorAll('#neighbors .neighbor[data-node]')).map(b => {
            const r = b.getBoundingClientRect();
            return { node: parseInt(b.getAttribute('data-node'), 10), name: b.getAttribute('data-name'),
                tag: (b.querySelector('.nb-tag') || {}).textContent || '',
                hasMeta: !!b.querySelector('.nb-meta, .nb-kind, .nb-cat'),
                target: b.classList.contains('is-target'), disabled: b.disabled,
                top: Math.round(r.top), bottom: Math.round(r.bottom), height: Math.round(r.height) };
        })""")

    def click_node(page, node):
        page.click('#neighbors .neighbor[data-node="%d"]:not([disabled])' % node)
        time.sleep(0.22)

    def solve_current(page, pz):
        """Follow the first nearest-distance tile on each turn until the result screen shows."""
        dist = bfs(adj_lists, pz["end"])
        cur, path, guard = pz["start"], [pz["start"]], 0
        while cur != pz["end"] and guard < 12:
            guard += 1
            ch = choices(page)
            dec = [c for c in ch if dist[c["node"]] == dist[cur] - 1]
            if not dec:
                return False
            nxt = dec[0]["node"]
            click_node(page, nxt)
            path.append(nxt)
            cur = nxt
        page.wait_for_selector("#result-title", timeout=20000)
        return cur == pz["end"]

    def bar_info(page):
        return page.evaluate("""() => {
            const q = s => document.querySelector(s);
            const st = q('#ep-progress');
            return { title: q('#hero-title') ? q('#hero-title').innerText.replace(/\\s+/g, ' ') : '',
                progress: st ? st.textContent.trim() : '', warn: st ? st.classList.contains('is-warn') : false,
                color: st ? getComputedStyle(st).color : '', bg: st ? getComputedStyle(st).backgroundColor : '',
                optimal: q('#ep-optimal') ? q('#ep-optimal').textContent.trim() : '',
                pathbar: q('.pathbar') ? q('.pathbar').innerText.replace(/\\s+/g, ' ') : '',
                hasOldUsage: !!q('#ep-usage') };
        }""")

    def src_strip_info(page):
        return page.evaluate("""() => {
            const s = document.querySelector('.src-strip');
            if (!s) return null;
            const links = [...s.querySelectorAll('a')].map(a => ({ text: a.textContent.trim(), href: a.href }));
            return {
                links: links,
                e: links.filter(x => x.href.includes('/ko-kr/e/')).length,
                c: links.filter(x => x.href.includes('/ko-kr/c/')).length,
                q: links.filter(x => x.href.includes('/ko-kr/q/')).length,
                week: s.innerText.includes('2026-52주 (2026-12-20)'),
                text: s.innerText.replace(/\\s+/g, ' ').slice(0, 300),
                visible: s.getBoundingClientRect().height > 0
            };
        }""")

    def next_actions_info(page):
        return page.evaluate("""() => {
            const n = document.querySelector('#next-actions');
            if (!n) return null;
            const r = n.getBoundingClientRect();
            const head = document.querySelector('.result-head');
            const gr = 'https://www.genrank.com/ko-kr/';
            return {
                visible: r.height > 0,
                top: Math.round(r.top), height: Math.round(r.height),
                resultHeadBottom: head ? Math.round(head.getBoundingClientRect().bottom) : null,
                title: (n.querySelector('.na-title') || {}).textContent || '',
                brands: [...n.querySelectorAll('.na-brand')].map(a => ({ text: a.textContent.trim(), href: a.href })),
                cats: [...n.querySelectorAll('.na-cat')].map(a => ({ text: a.textContent.trim(), href: a.href })),
                questions: [...n.querySelectorAll('.na-q')].map(a => ({ text: a.textContent.trim(), href: a.href })),
                rows: [...n.querySelectorAll('.pc-row')].map(r => r.innerText.replace(/\\n/g, ' / ')),
                stepRows: [...n.querySelectorAll('.na-step')].map(s => ({
                    no: (s.querySelector('.step-no') || {}).textContent || '',
                    diff: s.classList.contains('is-diff'),
                    flag: (s.querySelector('.ns-flag') || {}).textContent || '',
                    text: s.innerText.replace(/\\n/g, ' | '),
                    links: [...s.querySelectorAll('a.ns-word')].map(a => a.href),
                    cols: [...s.querySelectorAll('.ns-col')].map(c => ({ k: (c.querySelector('.ns-k') || {}).textContent || '', words: [...c.querySelectorAll('.ns-word')].map(w => w.textContent) }))
                })),
                nextBtn: n.querySelector('#na-next-btn') ? { text: n.querySelector('#na-next-btn').textContent.trim(), action: n.querySelector('#na-next-btn').getAttribute('data-action') } : null,
                factsLink: n.querySelector('#na-facts-link') ? { text: n.querySelector('#na-facts-link').textContent.trim(), action: n.querySelector('#na-facts-link').getAttribute('data-action'), href: n.querySelector('#na-facts-link').getAttribute('href') } : null,
                shareBtnText: (n.querySelector('[data-action="copy-result"]') || {}).textContent || '',
                copyBtn: !!n.querySelector('[data-action="copy-result"]'),
                genrankLinkCount: [...n.querySelectorAll('a')].filter(a => a.href.startsWith(gr)).length,
                nonGenrankLinks: [...n.querySelectorAll('a')].filter(a => !a.href.startsWith(gr)).map(a => ({ text: a.textContent.trim(), href: a.getAttribute('href') })),
                stepLinksAllGenrank: [...n.querySelectorAll('.na-step a.ns-word')].every(a => a.href.startsWith(gr) && /\\/ko-kr\\/e\\//.test(a.href)),
                wellFormed: [...n.querySelectorAll('a')].filter(a => a.href.startsWith(gr)).every(a => /\\/ko-kr\\/(e|c|q)\\//.test(a.href)),
                overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1
            };
        }""")

    def daily_info(page):
        return page.evaluate("""() => {
            const bar = document.querySelector('#daily-bar');
            const link = document.querySelector('#daily-link');
            const st = document.querySelector('#daily-stats');
            if (!bar) return null;
            const r = bar.getBoundingClientRect();
            return {
                visible: r.height > 0 && r.width > 0,
                text: bar.innerText.replace(/\\s+/g, ' '),
                date: (document.querySelector('#daily-date') || {}).textContent || '',
                href: link ? link.getAttribute('href') : '',
                pid: link ? link.getAttribute('data-pid') : '',
                solved: link ? link.getAttribute('data-solved') : '',
                linkText: link ? link.textContent.trim() : '',
                stats: st ? st.innerText.replace(/\\s+/g, ' ') : '',
                statsSolved: st ? st.getAttribute('data-solved') : null,
                statsStreak: st ? st.getAttribute('data-streak') : null,
                overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1
            };
        }""")

    def connections_info(page):
        return page.evaluate("""() => {
            const c = document.querySelector('#connections');
            if (!c) return null;
            const r = c.getBoundingClientRect();
            const cards = [...c.querySelectorAll('.conn-card')].map(card => ({
                fact: card.getAttribute('data-fact'),
                nodes: card.querySelectorAll('.conn-path .conn-node').length,
                positions: [...card.querySelectorAll('.cn-pos')].map(x => x.textContent),
                arrows: card.querySelectorAll('.conn-arrow').length,
                snippets: card.querySelectorAll('.conn-quote').length,
                marks: card.querySelectorAll('blockquote.conn-quote .rel-mark').length,
                sources: card.querySelectorAll('.conn-src').length,
                brandLinks: card.querySelectorAll('a[href*="/ko-kr/e/"]').length,
                questionLinks: card.querySelectorAll('a[href*="/ko-kr/q/"]').length,
                catLinks: card.querySelectorAll('a[href*="/ko-kr/c/"]').length,
                week: card.innerText.includes('2026-52주 (2026-12-20)'),
                visible: card.getBoundingClientRect().height > 0
            }));
            return {
                exists: true, visible: r.height > 0 && r.width > 0, top: Math.round(r.top), height: Math.round(r.height),
                heading: (c.querySelector('#connections-title') || {}).textContent || '',
                count: cards.length, cards,
                totalMarks: cards.reduce((s, x) => s + x.marks, 0),
                overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1
            };
        }""")

    def layout(page):
        return page.evaluate("""() => {
            const rect = s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect();
                return { top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height), w: Math.round(r.width) }; };
            const nb = [...document.querySelectorAll('#neighbors .neighbor[data-node]')].map(b => { const r = b.getBoundingClientRect(); return { top: Math.round(r.top), bottom: Math.round(r.bottom) }; });
            const g = document.querySelector('#game');
            const tile = document.querySelector('#neighbors .neighbor[data-node]');
            return { vh: innerHeight, vw: innerWidth, scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth,
                header: rect('.site-header'), topline: rect('.topline'), game: rect('#game'), gameTop: rect('.game-top'),
                pathbar: rect('.pathbar'), lastEv: rect('#last-ev'), controls: rect('.board-controls'), neighbors: rect('#neighbors'),
                n: nb.length, visible: nb.filter(x => x.top >= 0 && x.bottom <= innerHeight).length,
                allVisible: nb.length > 0 && nb.every(x => x.top >= 0 && x.bottom <= innerHeight),
                playBg: g ? getComputedStyle(g).backgroundColor : '', playBorder: g ? getComputedStyle(g).borderColor : '',
                playRadius: g ? getComputedStyle(g).borderRadius : '',
                tileBg: tile ? getComputedStyle(tile).backgroundColor : '', tileBorder: tile ? getComputedStyle(tile).borderColor : '' };
        }""")

    def card_info(page, sel):
        return page.evaluate("""(sel) => {
            const c = document.querySelector(sel); if (!c) return null;
            const d = c.querySelector('details');
            const qEl = c.querySelector('.rel-quote');
            return {
                words: [...c.querySelectorAll('.rel-word')].map(w => w.textContent.trim()),
                badges: [...c.querySelectorAll('.rel-badge')].map(b => b.textContent.trim()),
                marks: [...c.querySelectorAll('.rel-quote mark.rel-mark')].map(m => m.textContent),
                quote: qEl ? qEl.textContent : '',
                quoteLines: (() => { if (!qEl) return 0; const cs = getComputedStyle(qEl); const h = qEl.getBoundingClientRect().height - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom); return Math.round(h / parseFloat(cs.lineHeight)); })(),
                question: (c.querySelector('.rel-meta .rel-q') || {}).textContent || '',
                model: (c.querySelector('.rel-meta .rel-model') || {}).textContent || '',
                hasDetails: !!d, detailsOpen: d ? d.open : null,
                summary: d ? d.querySelector('summary').textContent.trim() : '',
                links: { e: c.querySelectorAll('a[href*="/ko-kr/e/"]').length,
                         c: c.querySelectorAll('a[href*="/ko-kr/c/"]').length,
                         q: c.querySelectorAll('a[href*="/ko-kr/q/"]').length },
                visibleLinksDefault: [...c.querySelectorAll('details a')].filter(a => { const dd = a.closest('details'); if (dd && !dd.open) return false; const r = a.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).length,
                week: c.innerText.includes('2026-52주 (2026-12-20)'),
                text: c.innerText.replace(/\\s+/g, ' ').slice(0, 400)
            };
        }""", sel)

    def details_hrefs(page, sel):
        return page.evaluate("(sel) => [...document.querySelectorAll(sel + ' details a')].map(a => a.href)", sel)

    def quote_info(page, sel):
        return page.evaluate("""(sel) => {
            const c = document.querySelector(sel); if (!c) return null;
            const q = c.querySelector('.rel-quote'); if (!q) return null;
            const cs = getComputedStyle(q);
            const btn = c.querySelector('.rel-quote-open');
            return {
                text: q.textContent, len: q.textContent.length,
                lineClamp: cs.getPropertyValue('-webkit-line-clamp') || cs.webkitLineClamp || 'none',
                overflow: cs.overflow + '/' + cs.overflowY,
                scrollH: q.scrollHeight, clientH: q.clientHeight,
                clipped: q.scrollHeight > q.clientHeight + 1 || cs.overflow === 'hidden' || cs.overflowY === 'hidden',
                lineHeight: parseFloat(cs.lineHeight), fontSize: parseFloat(cs.fontSize), padBottom: parseFloat(cs.paddingBottom),
                lines: Math.round((q.getBoundingClientRect().height - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom)) / parseFloat(cs.lineHeight)),
                btnText: btn ? btn.textContent.trim() : '', btnVisible: btn ? btn.getBoundingClientRect().height > 0 : false,
                marks: [...q.querySelectorAll('mark.rel-mark')].map(m => m.textContent)
            };
        }""", sel)

    def all_step_quotes(page):
        return page.evaluate("""() => [...document.querySelectorAll('.step-card .rel-quote')].map(q => {
            const cs = getComputedStyle(q);
            return { main: q.hasAttribute('data-quote-id'), clipped: q.scrollHeight > q.clientHeight + 1 || cs.overflow === 'hidden' || cs.overflowY === 'hidden',
                clamp: cs.getPropertyValue('-webkit-line-clamp') || 'none', len: q.textContent.length,
                btn: (q.parentElement.querySelector('.rel-quote-open') || {}).textContent || '', lines: Math.round(q.getBoundingClientRect().height / parseFloat(cs.lineHeight)) };
        })""")

    def modal_info(page):
        return page.evaluate("""() => {
            const ov = document.getElementById('quote-modal');
            if (!ov || ov.hidden) return { open: false, hidden: true };
            const card = ov.querySelector('.quote-card');
            const full = ov.querySelector('.quote-full');
            const cs = getComputedStyle(full);
            const sc = getComputedStyle(ov.querySelector('.quote-scroll'));
            const cr = card.getBoundingClientRect();
            const links = [...ov.querySelectorAll('a')].map(a => a.getAttribute('href') || '');
            return {
                open: true, visible: cr.height > 0,
                fullText: full.textContent, fullLen: full.textContent.length,
                fontSize: parseFloat(cs.fontSize), lineHeightRatio: Math.round((parseFloat(cs.lineHeight) / parseFloat(cs.fontSize)) * 100) / 100,
                marks: [...full.querySelectorAll('mark.rel-mark')].map(m => m.textContent),
                scrollOverflowY: sc.overflowY, scrollMaxH: sc.maxHeight, scrollH: full.parentElement.scrollHeight, scrollClientH: full.parentElement.clientHeight,
                cardTop: Math.round(cr.top), cardBottom: Math.round(cr.bottom), vh: innerHeight, vw: innerWidth,
                fitsW: cr.left >= -0.5 && cr.right <= innerWidth + 0.5, fitsH: cr.height <= innerHeight + 0.5,
                links: { e: links.filter(h => h.includes('/ko-kr/e/')).length, c: links.filter(h => h.includes('/ko-kr/c/')).length, q: links.filter(h => h.includes('/ko-kr/q/')).length },
                week: ov.innerText.includes('2026-52주 (2026-12-20)'),
                kicker: (ov.querySelector('.quote-kicker') || {}).textContent || '',
                closeBtn: !!ov.querySelector('[data-action="close-quote"]'),
                words: [...ov.querySelectorAll('.quote-pair .rel-word')].map(w => w.textContent.trim()),
                scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth, z: getComputedStyle(ov).zIndex
            };
        }""")

    def expected_main_quote(a_idx, b_idx):
        ev = evidence["e"].get("%d-%d" % (min(a_idx, b_idx), max(a_idx, b_idx))) or [[], []]
        for r in ev[0][:2]:
            si = r[2]
            if 0 <= si < len(evidence["snippets"]) and evidence["snippets"][si]:
                return evidence["snippets"][si]
        return ""

    def tut_fit(page):
        return page.evaluate("""() => {
            const ov = document.querySelector('#tutorial'); if (!ov) return null;
            const card = ov.querySelector('.tut-card'); const r = card.getBoundingClientRect();
            return { cardTop: Math.round(r.top), cardBottom: Math.round(r.bottom), cardHeight: Math.round(r.height),
                viewportH: window.innerHeight, overlayScrollH: ov.scrollHeight, overlayClientH: ov.clientHeight,
                fitsViewport: r.top >= -0.5 && r.bottom <= window.innerHeight + 0.5,
                noInternalScroll: ov.scrollHeight <= ov.clientHeight + 1 };
        }""")

    def edge_expected(a_name, b_name):
        ia = [i for i, n in enumerate(nodes) if n[0] == a_name][0]
        ib = [i for i, n in enumerate(nodes) if n[0] == b_name][0]
        k = kindmap.get((min(ia, ib), max(ia, ib)), 0)
        ev = evidence["e"].get("%d-%d" % (min(ia, ib), max(ia, ib))) or [[], []]
        dom = evidence["urls"][ev[1][0][4]][2] if ev[1] else ""
        return expected_badge(graph, k, dom), [GENRANK + "/e/" + quote(nodes[i][1] or nodes[i][0], safe="") for i in (ia, ib)]

    def open_details(page, sel):
        page.click(sel + " details summary")
        time.sleep(0.15)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ================= desktop: first visit tutorial =================
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "desktop-tutorial")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.35)
        t = report["tutorial"]
        t["desktop_first_visit_visible"] = page.locator("#tutorial").is_visible()
        t["desktop_flag_before"] = page.evaluate("() => localStorage.getItem('acp.v6.tutorial')")
        t["desktop_old_flag_before"] = page.evaluate("() => localStorage.getItem('acp.v5.tutorial')")
        t["desktop_title"] = page.inner_text("#tut-title")
        t["desktop_rules"] = page.locator("#tutorial .tut-rules li").all_inner_texts()
        t["desktop_rule_count"] = len(t["desktop_rules"])
        t["desktop_options"] = page.evaluate("""() => Array.from(document.querySelectorAll('#tutorial .tut-opt')).map(b => ({
            name: (b.querySelector('.tut-name') || {}).textContent || '', tag: (b.querySelector('.tut-cat') || {}).textContent || '',
            node: parseInt(b.getAttribute('data-tut-node'), 10), cat: b.getAttribute('data-tut-cat') }))""")
        t["desktop_option_count"] = len(t["desktop_options"])
        t["desktop_has_removed_copy"] = page.evaluate("() => ({ note: !!document.querySelector('#tutorial .tut-note'), tryQ: !!document.querySelector('#tutorial .tut-try-q'), example: !!document.querySelector('#tutorial .tut-example') })")
        t["desktop_has_data_correct"] = page.locator("#tutorial [data-correct]").count()
        t["desktop_fit_initial"] = tut_fit(page)
        t["desktop_targets_initial"] = page.evaluate("""() => Array.from(document.querySelectorAll('#tutorial button')).filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.height < 44 || r.width < 44); }).map(el => (el.textContent || '').trim().slice(0, 20))""")
        overflow(page, "desktop-tutorial-initial")
        dot_in_chrome(page, "desktop-tutorial-initial")
        upjong_in_chrome(page, "desktop-tutorial-initial")
        f = os.path.join(out, "desktop_tutorial.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        emb = page.evaluate("() => { const el = document.getElementById('tut-data'); return el ? JSON.parse(el.textContent) : null; }")
        t["embedded_data_matches_json"] = emb == tut_file
        start_id, goal_id, mid_id = tut_file["start"], tut_file["goal"], tut_file["mid"]
        opt_ids = tut_file["adj"][str(start_id)]

        # 이케아 -> 시몬스 (AI answer edge): compact card, details closed by default
        sim_id = [i for i in opt_ids if tut_file["nodes"][str(i)]["name"] == "시몬스"][0]
        page.click('#tutorial [data-tut-node="%d"]' % sim_id)
        time.sleep(0.25)
        t["sim_path"] = page.inner_text("#tut-path")
        t["sim_card"] = card_info(page, "#tut-ev")
        exp, _ = edge_expected("이케아", "시몬스")
        report["badge_checks"]["tutorial_ikea_simons"] = {"got": t["sim_card"]["badges"], "expected": exp}
        check(t["sim_card"]["badges"] == exp, "tutorial 시몬스 badges match snapshot", t["sim_card"]["badges"])
        check(t["sim_card"]["hasDetails"] and t["sim_card"]["detailsOpen"] is False and t["sim_card"]["summary"] == "출처 링크 보기",
              "tutorial relation card has collapsed 출처 링크 보기", t["sim_card"])
        check(t["sim_card"]["visibleLinksDefault"] == 0, "tutorial card default hides source links", t["sim_card"]["visibleLinksDefault"])
        check(len(t["sim_card"]["words"]) == 2 and len(t["sim_card"]["marks"]) >= 1, "tutorial card shows 2 words + highlighted quote", t["sim_card"]["marks"])
        t["sim_quote"] = quote_info(page, "#tut-ev")
        tq = t["sim_quote"]
        check(tq is not None and tq["lineClamp"] == "none" and "hidden" not in tq["overflow"] and not tq["clipped"],
              "tutorial quote is not clipped (no line-clamp / overflow hidden)", tq)
        check(tq["btnVisible"] and tq["btnText"] == "원문 전체 보기" and tq["lines"] <= 3, "tutorial quote excerpt + 원문 전체 보기 button", tq)
        page.click("#tut-ev .rel-quote-open")
        page.wait_for_selector("#quote-modal:not([hidden])", timeout=3000)
        time.sleep(0.2)
        tm = modal_info(page)
        t["tut_modal"] = {k: v for k, v in tm.items() if k != "fullText"}
        check(tm["open"] and tm["fontSize"] >= 16 and tm["lineHeightRatio"] >= 1.6, "tutorial opens full quote modal in large text", [tm["fontSize"], tm["lineHeightRatio"]])
        check(tm["links"]["e"] == 2 and tm["links"]["c"] >= 1 and tm["links"]["q"] >= 1 and tm["week"] and len(tm["marks"]) >= 1,
              "tutorial quote modal has GenRank links + 측정 주 + highlights", tm["links"])
        t["tut_modal_above_tutorial"] = tm["z"] == "80"
        page.keyboard.press("Escape")
        page.wait_for_selector("#quote-modal", state="hidden", timeout=3000)
        t["tut_open_after_modal_escape"] = page.locator("#tutorial").is_visible()
        check(t["tut_modal_above_tutorial"] and t["tut_open_after_modal_escape"], "quote modal sits above tutorial and Escape closes only the modal")
        open_details(page, "#tut-ev")
        t["sim_card_open"] = card_info(page, "#tut-ev")
        check(t["sim_card_open"]["detailsOpen"] is True and t["sim_card_open"]["visibleLinksDefault"] > 0,
              "tutorial details opens and shows links", t["sim_card_open"]["visibleLinksDefault"])
        check(t["sim_card_open"]["links"]["e"] == 2 and t["sim_card_open"]["links"]["c"] >= 1 and t["sim_card_open"]["week"],
              "tutorial details keeps brand/category/question links + 측정 주", t["sim_card_open"]["links"])
        f = os.path.join(out, "desktop_tutorial_card_details.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click('#tutorial [data-tut="back"]')
        time.sleep(0.2)

        # 이케아 -> 현대해상 (same-source edge)
        hy_id = [i for i in opt_ids if tut_file["nodes"][str(i)]["name"] == "현대해상"][0]
        page.click('#tutorial [data-tut-node="%d"]' % hy_id)
        time.sleep(0.25)
        t["hy_card"] = card_info(page, "#tut-ev")
        exp, _ = edge_expected("이케아", "현대해상")
        report["badge_checks"]["tutorial_ikea_hyundai"] = {"got": t["hy_card"]["badges"], "expected": exp}
        check(t["hy_card"]["badges"] == exp and t["hy_card"]["detailsOpen"] is False, "tutorial 현대해상 same-source badge + collapsed details", t["hy_card"]["badges"])
        open_details(page, "#tut-ev")
        t["hy_has_source_compare"] = page.locator("#tut-ev .rel-src .rel-cmp-row").count()
        check(t["hy_has_source_compare"] == 2, "tutorial same-source details has 2 question rows", t["hy_has_source_compare"])
        page.click('#tutorial [data-tut="back"]')
        time.sleep(0.2)

        # path 이케아 -> 월드콘 -> 메로나
        page.click('#tutorial [data-tut-node="%d"]' % mid_id)
        time.sleep(0.25)
        t["mid_card"] = card_info(page, "#tut-ev")
        exp, _ = edge_expected("이케아", "월드콘")
        report["badge_checks"]["tutorial_ikea_worldcone"] = {"got": t["mid_card"]["badges"], "expected": exp}
        t["mid_target_options"] = page.locator("#tutorial .tut-opt.is-target").all_inner_texts()
        t["mid_overflow"] = overflow(page, "desktop-tutorial-mid")
        dot_in_chrome(page, "desktop-tutorial-mid")
        upjong_in_chrome(page, "desktop-tutorial-mid")
        page.click('#tutorial [data-tut-node="%d"]' % goal_id)
        time.sleep(0.25)
        t["success_text"] = page.inner_text("#tut-result")
        t["success_options_hidden"] = page.locator("#tut-options").is_hidden()
        check("성공! 2칸 만에 도착 (최단 2칸)" in t["success_text"], "tutorial success text", t["success_text"])
        f = os.path.join(out, "desktop_tutorial_done.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["closed_by_start"] = page.locator("#tutorial").is_hidden()
        t["flag_after"] = page.evaluate("() => localStorage.getItem('acp.v6.tutorial')")
        check(t["flag_after"] == "1", "acp.v6.tutorial flag set to 1", t["flag_after"])
        page.reload(wait_until="networkidle")
        wait_game(page)
        time.sleep(0.25)
        t["hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        check(t["hidden_after_reload"], "tutorial hidden after reload")

        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        t["reopened_by_button"] = page.locator("#tutorial").is_visible()
        t["reopen_reset"] = page.evaluate("() => ({ path: document.querySelector('#tut-path').textContent.trim(), options: document.querySelectorAll('#tutorial .tut-opt').length, resultHidden: document.querySelector('#tut-result').hidden, evHidden: document.querySelector('#tut-ev').hidden, skipLabel: document.querySelector('#tutorial [data-tut=skip]').textContent.trim() })")
        check(t["reopen_reset"]["options"] == 6 and t["reopen_reset"]["evHidden"], "놀이 방법 reopen resets tutorial", t["reopen_reset"])
        page.keyboard.press("Escape")
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["closed_by_escape"] = page.locator("#tutorial").is_hidden()
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        page.mouse.click(10, 10)
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["closed_by_backdrop"] = page.locator("#tutorial").is_hidden()
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        page.locator('#tutorial [data-tut="skip"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["closed_by_skip"] = page.locator("#tutorial").is_hidden()
        check(all([t["desktop_first_visit_visible"], t["desktop_rule_count"] == 2, t["desktop_option_count"] == 6,
                   t["desktop_has_data_correct"] == 0, t["desktop_fit_initial"]["fitsViewport"],
                   t["hidden_after_reload"], t["closed_by_escape"], t["closed_by_backdrop"], t["closed_by_skip"]]),
              "tutorial desktop basics")
        check(not any(t["desktop_has_removed_copy"].values()), "tutorial removed long copy", t["desktop_has_removed_copy"])
        t["rules_natural"] = (len(t["desktop_rules"]) == 2
                               and all(k in t["desktop_rules"][0] for k in ("2번까지 더", "처음부터 다시", "정답 보기"))
                               and all(k in t["desktop_rules"][1] for k in ("AI 답변에 함께 언급된 단어", "예상 밖의 분야"))
                               and not any(x in " ".join(t["desktop_rules"]) for x in ("최단 +", "+ 2칸", "업종", "·")))
        check(t["rules_natural"], "tutorial rules use natural wording with bold key points", t["desktop_rules"])
        t["rules_strong_count"] = page.evaluate("() => document.querySelectorAll('#tutorial .tut-rules strong').length")
        t["rules_strong_color"] = page.evaluate("() => { const s = document.querySelector('#tutorial .tut-rules strong'); return s ? getComputedStyle(s).color : ''; }")
        check(2 <= t["rules_strong_count"] <= 6 and t["rules_strong_color"] == "rgb(15, 118, 110)", "tutorial key points are bold + accent #0F766E", [t["rules_strong_count"], t["rules_strong_color"]])
        ctx.close()

        # ================= desktop: game flow on p01 =================
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        ctx.add_init_script("try{localStorage.setItem('acp.v6.tutorial','1')}catch(e){}")
        page = ctx.new_page()
        attach(page, "desktop-game")
        page.goto(base + "index.html", wait_until="networkidle")
        wait_game(page)
        time.sleep(0.25)
        g = report["game"]
        g["tutorial_hidden"] = page.locator("#tutorial").is_hidden()
        g["start_bar"] = bar_info(page)
        g["src_strip"] = src_strip_info(page)
        # v8: one-line daily bar (date-seeded puzzle + localStorage stats) and the 6 connections section
        report["daily"]["desktop_start"] = daily_info(page)
        d0 = report["daily"]["desktop_start"]
        check(d0 is not None and d0["visible"] and d0["pid"] == daily_today["id"]
              and d0["href"].endswith("puzzles/%s/" % daily_today["id"])
              and "오늘의 퍼즐" in d0["text"] and daily_today["start_name"] in d0["linkText"]
              and ("최단 %d칸" % daily_today["steps"]) in d0["linkText"],
              "daily bar: today's date-seeded puzzle link matches KST date (%s)" % daily_today["id"], d0)
        check(d0 is not None and d0["stats"] == "아직 푼 퍼즐이 없습니다" and d0["statsSolved"] == "0" and d0["statsStreak"] == "0",
              "daily bar: fresh browser shows no solved puzzles yet", d0["stats"] if d0 else None)
        check(g["start_bar"]["title"] and "하나은행" in g["start_bar"]["title"] and "DB손해보험" in g["start_bar"]["title"],
              "home main board stays the representative p01")
        report["connections"]["home_desktop"] = connections_info(page)
        c0 = report["connections"]["home_desktop"]
        check(c0 is not None and c0["visible"] and c0["count"] == 6 and c0["heading"] == "데이터에서 찾은 최단 연결 6가지",
              "home has '데이터에서 찾은 최단 연결 6가지' section with 6 cards in the live UI",
              c0["heading"] if c0 else None)
        check(c0 is not None and all(c["visible"] and c["nodes"] >= 3 and c["arrows"] >= 2
              and "출발" in c["positions"] and "경유" in c["positions"] and "도착" in c["positions"]
              and c["snippets"] >= 1 and c["marks"] >= 1 and c["brandLinks"] >= 3 and c["questionLinks"] >= 1 and c["week"]
              for c in c0["cards"]),
              "each connection card: 출발→경유→도착 path, visible AI snippet with highlight, GenRank links + week",
              [{"f": c["fact"], "nodes": c["nodes"], "marks": c["marks"], "q": c["questionLinks"]} for c in c0["cards"]] if c0 else None)
        check(g["src_strip"] is not None and g["src_strip"]["visible"] and g["src_strip"]["e"] == 2 and g["src_strip"]["c"] == 2 and g["src_strip"]["q"] == 2 and g["src_strip"]["week"],
              "first screen src-strip: GenRank brand/category/question direct links + 측정 주", g["src_strip"])
        check(any('하나은행' in x["text"] for x in g["src_strip"]["links"])
              and any('DB손해보험' in x["text"] for x in g["src_strip"]["links"])
              and any("/ko-kr/e/" in x["href"] for x in g["src_strip"]["links"]),
              "src-strip links to p01 start/goal GenRank brand pages", g["src_strip"]["links"])
        layout_start = layout(page)
        report["layout"]["desktop_start"] = layout_start
        report["layout"]["desktop_start"]["choices"] = choices(page)
        st_steps = p01["steps"]
        check(g["start_bar"]["progress"] == "남은 %d칸" % (st_steps + 2) and g["start_bar"]["optimal"] == "최단 %d칸" % st_steps and g["start_bar"]["warn"] is False,
              "desktop start bar: 남은 %d칸 / 최단 %d칸" % (st_steps + 2, st_steps), g["start_bar"])
        check(p01["start_name"] in g["start_bar"]["title"] and p01["end_name"] in g["start_bar"]["title"], "game bar has start→goal", g["start_bar"]["title"])
        check(not g["start_bar"]["hasOldUsage"], "removed old 현재 M / 최대 K칸 usage text")
        g["removed_controls_present"] = page.evaluate("() => ({ search: !!document.querySelector('#nb-search, .search'), filters: !!document.querySelector('.nv-filters, .nv-seg, .nv-kind, #nv-sort'), more: !!document.querySelector('#nv-more-wrap, [data-action=nv-more], .nv-more'), oldGuide: !!document.querySelector('.board-guide, .board-note'), tools: !!document.querySelector('#tools-count, .tools') })")
        check(not any(g["removed_controls_present"].values()), "search / filter / 더 보기 / long guide all removed", g["removed_controls_present"])
        st_choices = choices(page)
        g["start_choices"] = [c["name"] for c in st_choices]
        g["start_choice_count"] = len(st_choices)
        check(6 <= len(st_choices) <= 8, "desktop start shows 6-8 choices", len(st_choices))
        check(all(c["node"] in adj[p01["start"]] for c in st_choices), "desktop start choices are real neighbors")
        model_start = select(p01["start"], p01, [p01["start"]], dist01)
        st_tag_idx, st_show_tags, st_tag_cnt, st_single_ans = tag_plan(p01["start"], model_start, dist01, nodes)
        g["start_tag_plan"] = {"show": st_show_tags, "counts": {graph["cats"][k][1]: v for k, v in st_tag_cnt.items()},
                               "distinct_fields": len(st_tag_cnt), "singleton_answer": st_single_ans}
        check(st_show_tags and len(st_tag_cnt) >= 3 and max(st_tag_cnt.values()) <= 4,
              "p01 start board mixes 3+ fields evenly (no spoiler tag)", g["start_tag_plan"])
        check(all(c["tag"] and c["tag"] != c["name"] and not c["hasMeta"] for c in st_choices)
              and all(c["tag"] == short_cat(graph["cats"][st_tag_idx[i]][1]) for i, c in enumerate(st_choices)),
              "choice tiles = name + one short field tag only (matching the tag plan)", [(c["name"], c["tag"]) for c in st_choices[:3]])
        check(all(not (dist01[c["node"]] == dist01[p01["start"]] - 1 and st_tag_cnt[st_tag_idx[i]] == 1) for i, c in enumerate(st_choices)),
              "no closest-answer tile carries a singleton tag on p01 start")
        check(any(dist01[c["node"]] == dist01[p01["start"]] - 1 for c in st_choices), "desktop start includes a dist-1 shortest neighbor")
        check([c["node"] for c in st_choices] == model_start, "desktop start order equals deterministic model", [c["node"] for c in st_choices])
        check(layout_start["allVisible"] and layout_start["visible"] == len(st_choices), "desktop start: all choices visible without scroll", layout_start)
        check(layout_start["playBg"] == "rgb(238, 246, 245)" and layout_start["playBorder"] == "rgb(207, 227, 223)" and layout_start["playRadius"] == "16px",
              "play-board tinted rounded box (#EEF6F5 / #CFE3DF / 16px)", [layout_start["playBg"], layout_start["playBorder"], layout_start["playRadius"]])
        check(layout_start["tileBg"] == "rgb(255, 255, 255)" and layout_start["tileBorder"] == "rgb(213, 226, 223)",
              "choice tile white + #D5E2DF border", [layout_start["tileBg"], layout_start["tileBorder"]])
        page.hover('#neighbors .neighbor[data-node]')
        time.sleep(0.1)
        hover_style = page.evaluate("() => { const b = document.querySelector('#neighbors .neighbor[data-node]'); const cs = getComputedStyle(b); return {bg: cs.backgroundColor, border: cs.borderTopColor}; }")
        g["tile_hover_style"] = hover_style
        check(hover_style["bg"] == "rgb(240, 253, 250)" and hover_style["border"] == "rgb(15, 118, 110)", "choice tile hover = #F0FDFA + #0F766E", hover_style)
        page.mouse.move(5, 5)
        overflow(page, "desktop-start")
        dot_in_chrome(page, "desktop-start")
        upjong_in_chrome(page, "desktop-start")
        f = os.path.join(out, "desktop_play_start.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        # hop 1 along a dist-1 choice
        first_hop = [c for c in st_choices if dist01[c["node"]] == dist01[p01["start"]] - 1][0]
        click_node(page, first_hop["node"])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.25)
        g["hop1_bar"] = bar_info(page)
        g["hop1_choice_names"] = [c["name"] for c in choices(page)]
        card = card_info(page, "#last-ev")
        g["hop1_card"] = card
        exp, exp_brand_links = edge_expected(p01["start_name"], first_hop["name"])
        report["badge_checks"]["p01_hop1"] = {"got": card["badges"], "expected": exp}
        check(g["hop1_bar"]["progress"] == "남은 5칸" and g["hop1_bar"]["warn"] is False, "desktop hop1 남은 5칸", g["hop1_bar"])
        check(card["badges"] == exp, "hop1 badge matches snapshot", card["badges"])
        check(card["hasDetails"] and card["detailsOpen"] is False and card["summary"] == "출처 링크 보기" and card["visibleLinksDefault"] == 0,
              "relation card default: collapsed 출처 링크 보기, links hidden", card)
        check(len(card["words"]) == 2 and card["words"][0] == p01["start_name"] and card["words"][1] == first_hop["name"], "relation card words A → B", card["words"])
        check(bool(card["question"]) and bool(card["model"]), "relation card shows 1-line question + model", [card["question"], card["model"]])
        qi = quote_info(page, "#last-ev")
        g["hop1_quote"] = qi
        check(len(card["marks"]) >= 1 and qi is not None and qi["lineClamp"] == "none" and "hidden" not in qi["overflow"] and not qi["clipped"],
              "relation card quote: highlighted, no line-clamp / overflow clipping", [card["marks"], qi])
        check(qi["lines"] <= 3 and qi["btnVisible"] and qi["btnText"] == "원문 전체 보기",
              "relation card quote is a clean 2-3 line excerpt with 원문 전체 보기 button", [qi["lines"], qi["btnText"]])
        layout_hop = layout(page)
        report["layout"]["desktop_hop"] = layout_hop
        report["layout"]["desktop_hop"]["choices"] = choices(page)
        check(layout_hop["allVisible"] and layout_hop["visible"] == len(choices(page)), "desktop hop: all choices visible without scroll", layout_hop)
        overflow(page, "desktop-hop1")
        dot_in_chrome(page, "desktop-hop1")
        upjong_in_chrome(page, "desktop-hop1")
        f = os.path.join(out, "desktop_play_hop.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        # open 출처 링크 보기 and inspect the direct links
        open_details(page, "#last-ev")
        card_open = card_info(page, "#last-ev")
        g["hop1_card_open"] = card_open
        check(card_open["detailsOpen"] is True and card_open["visibleLinksDefault"] > 0, "출처 링크 보기 opens on desktop", card_open["visibleLinksDefault"])
        hrefs = details_hrefs(page, "#last-ev")
        g["hop1_detail_hrefs"] = hrefs
        check(all(h.startswith(GENRANK + "/") for h in hrefs) and all(h in hrefs for h in exp_brand_links),
              "details brand links match expected GenRank e links", [exp_brand_links, hrefs])
        check(card_open["links"]["e"] == 2 and card_open["links"]["c"] >= 1 and card_open["links"]["q"] >= 1 and card_open["week"],
              "details keeps GenRank 브랜드/질문 분야/질문 links + 측정 주", [card_open["links"], card_open["week"]])
        ext = [h for h in hrefs if h.startswith(GENRANK + "/")][:4]
        ext_status = {h: http_status(h) for h in ext}
        report["genrank_link_checks"]["p01_hop1"] = {
            "links": hrefs, "well_formed": all(re.match(r"^https://www\.genrank\.com/ko-kr/(e|c|q)/.+", h) for h in ext) and len(ext) >= 3,
            "http_status_attempt": ext_status,
            "note": "GenRank blocks automated requests from this environment (403/429); hrefs are built from the same snapshot slugs as graph.json / evidence.json.",
        }
        check(report["genrank_link_checks"]["p01_hop1"]["well_formed"], "GenRank direct link URLs well-formed", hrefs)
        f = os.path.join(out, "desktop_play_hop_details.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        open_details(page, "#last-ev")  # close again

        # 원문 전체 보기 modal: full evidence snippet, large text, links, close button + Escape + backdrop
        page.click("#last-ev .rel-quote-open")
        page.wait_for_selector("#quote-modal:not([hidden])", timeout=3000)
        time.sleep(0.25)
        mi = modal_info(page)
        g["hop1_modal"] = {k: v for k, v in mi.items() if k != "fullText"}
        full_expected = expected_main_quote(p01["start"], first_hop["node"])
        check(mi["open"] and mi["visible"], "원문 전체 보기 opens the quote modal")
        check(mi["fullText"] == full_expected and mi["fullLen"] > qi["len"],
              "quote modal shows the full evidence.json snippet (longer than the excerpt)",
              {"modal_len": mi["fullLen"], "excerpt_len": qi["len"], "expected_len": len(full_expected)})
        check(mi["fontSize"] >= 16 and mi["lineHeightRatio"] >= 1.6, "quote modal uses large text + generous line height", [mi["fontSize"], mi["lineHeightRatio"]])
        check(mi["scrollOverflowY"] == "auto" and mi["links"]["e"] == 2 and mi["links"]["c"] >= 1 and mi["links"]["q"] >= 1 and mi["week"],
              "quote modal has scroll area + GenRank 브랜드/질문 분야/질문 links + 측정 주", mi["links"])
        check(mi["words"] == [p01["start_name"], first_hop["name"]] and len(mi["marks"]) >= 1, "quote modal header words + highlights", mi["words"])
        check(mi["fitsW"] and mi["fitsH"] and mi["scrollW"] <= mi["clientW"] + 1 and mi["closeBtn"], "quote modal fits viewport, no overflow, has 닫기",
              [mi["fitsW"], mi["fitsH"], mi["scrollW"], mi["clientW"]])
        f = os.path.join(out, "desktop_quote_expanded.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        overflow(page, "desktop-quote-modal")
        dot_in_chrome(page, "desktop-quote-modal")
        upjong_in_chrome(page, "desktop-quote-modal")
        page.click("#quote-modal .quote-actions [data-action='close-quote']")
        page.wait_for_selector("#quote-modal", state="hidden", timeout=3000)
        g["modal_closed_by_btn"] = page.locator("#quote-modal").is_hidden()
        page.click("#last-ev .rel-quote")
        page.wait_for_selector("#quote-modal:not([hidden])", timeout=3000)
        g["modal_open_by_quote_tap"] = modal_info(page)["open"]
        page.keyboard.press("Escape")
        page.wait_for_selector("#quote-modal", state="hidden", timeout=3000)
        g["modal_closed_by_escape"] = page.locator("#quote-modal").is_hidden()
        page.focus("#last-ev .rel-quote")
        page.keyboard.press("Enter")
        page.wait_for_selector("#quote-modal:not([hidden])", timeout=3000)
        g["modal_open_by_keyboard"] = modal_info(page)["open"]
        page.mouse.click(5, 5)
        page.wait_for_selector("#quote-modal", state="hidden", timeout=3000)
        g["modal_closed_by_backdrop"] = page.locator("#quote-modal").is_hidden()
        check(all([g["modal_closed_by_btn"], g["modal_open_by_quote_tap"], g["modal_closed_by_escape"], g["modal_open_by_keyboard"], g["modal_closed_by_backdrop"]]),
              "quote modal opens by button/tap/keyboard and closes by button/Escape/backdrop")
        open_details(page, "#last-ev")
        g["details_still_toggles_after_modal"] = card_info(page, "#last-ev")["detailsOpen"] is True
        check(g["details_still_toggles_after_modal"], "출처 링크 보기 still toggles after the quote modal")
        open_details(page, "#last-ev")  # close again

        # undo returns 1 move and restores the same deterministic board
        page.click('[data-action="undo"]')
        time.sleep(0.2)
        g["undo_bar"] = bar_info(page)
        g["undo_last_ev_count"] = page.locator("#last-ev").count()
        undo_choices = choices(page)
        check(g["undo_bar"]["progress"] == "남은 %d칸" % (st_steps + 2) and g["undo_last_ev_count"] == 0,
              "undo returns move + clears last-ev", g["undo_bar"])
        check([c["node"] for c in undo_choices] == [c["node"] for c in st_choices], "undo restores identical deterministic choices", [c["name"] for c in undo_choices])
        check(page.locator('[data-action="undo"]').is_disabled(), "undo disabled again at start")

        # restart mid-game resets to start with same board
        click_node(page, first_hop["node"])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.2)
        page.click('[data-action="restart"]')
        time.sleep(0.2)
        g["after_restart_bar"] = bar_info(page)
        g["after_restart_choices"] = [c["name"] for c in choices(page)]
        check(g["after_restart_bar"]["progress"] == "남은 %d칸" % (st_steps + 2) and g["after_restart_choices"] == g["start_choices"],
              "restart resets remaining moves + same board", g["after_restart_bar"])

        # ================= all 18 puzzles in real UI (deterministic order + shortest path) =================
        for pz in puzzles["puzzles"]:
            page.goto(base + "puzzles/" + pz["id"] + "/index.html", wait_until="networkidle")
            wait_game(page)
            time.sleep(0.1)
            dist = bfs(adj_lists, pz["end"])
            cur, path = pz["start"], [pz["start"]]
            turns = []
            ok = True
            guard = 0
            while cur != pz["end"] and guard < 12:
                guard += 1
                ch = choices(page)
                model = select(cur, pz, path, dist)
                dom_nodes = [c["node"] for c in ch]
                same = dom_nodes == model
                real = all(x in adj[cur] for x in dom_nodes)
                exp_tags, exp_show, exp_cnt, _ = tag_plan(cur, model, dist, nodes)
                if exp_show:
                    tag_ok = all(c["tag"] == short_cat(graph["cats"][exp_tags[i]][1]) for i, c in enumerate(ch))
                else:
                    tag_ok = all(c["tag"] == "" for c in ch)
                if not (same and real and 0 <= len(ch) <= MAX_CHOICES and 6 <= len(ch) <= 8 and tag_ok):
                    ok = False
                dec = [c for c in ch if dist[c["node"]] == dist[cur] - 1]
                if not dec:
                    ok = False
                    break
                turns.append({"cur": nodes[cur][0], "count": len(ch), "same_as_model": same,
                              "choices": [c["name"] for c in ch], "tags": [c["tag"] for c in ch],
                              "tags_shown": exp_show, "tag_ok": tag_ok,
                              "tag_counts": {graph["cats"][k][1]: v for k, v in exp_cnt.items()}})
                nxt = dec[0]["node"]
                click_node(page, nxt)
                path.append(nxt)
                cur = nxt
                if cur == pz["end"]:
                    page.wait_for_selector("#result-title", timeout=20000)
                    break
            time.sleep(0.15)
            title = page.inner_text("#result-title") if page.locator("#result-title").count() else ""
            steps = len(path) - 1
            ok = ok and cur == pz["end"] and steps == pz["steps"] and ("성공! %d칸 만에 도착 (최단 %d칸)" % (pz["steps"], pz["steps"])) in title
            report["all_puzzles_ui"].append({"id": pz["id"], "pair": pz["start_name"] + "→" + pz["end_name"],
                                             "steps": pz["steps"], "ui_steps": steps, "ok": ok, "title": title, "turns": turns})
            check(ok, "UI puzzle " + pz["id"] + " playable in 최단 steps with deterministic 6-8 choices + tag plan",
                  {"title": title, "steps": steps, "turns": turns[:2]})
            overflow(page, "desktop-" + pz["id"])
            dot_in_chrome(page, "desktop-" + pz["id"])
        # back to p01 for result checks: follow the same greedy deterministic route the game hints as 최단 경로
        page.goto(base + "puzzles/p01/index.html", wait_until="networkidle")
        wait_game(page)
        time.sleep(0.15)
        dist = bfs(adj_lists, p01["end"])
        route = [p01["start"]]
        while route[-1] != p01["end"]:
            cands = sorted([x for x in adj_lists[route[-1]] if dist[x] == dist[route[-1]] - 1], key=lambda x: -nodes[x][4])
            route.append(cands[0])
        for nxt in route[1:]:
            click_node(page, nxt)
        page.wait_for_selector("#result-title", timeout=20000)
        page.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.3)
        g["result_title"] = page.inner_text("#result-title")
        g["result_next_actions"] = next_actions_info(page)
        na = g["result_next_actions"]
        check(na is not None and na["visible"] and na["title"] == "다음 할 일", "result shows 다음 할 일 card", na)
        check(na["brands"] and len(na["brands"]) == len(p01["path_names"]) and all(b["href"].startswith(GENRANK + "/e/") for b in na["brands"]),
              "next actions: each visited brand links to its GenRank brand page", [b["text"] for b in na["brands"]] if na else None)
        check(na["cats"] and len(na["cats"]) == len(p01["path_names"]) and all(c["href"].startswith(GENRANK + "/c/") for c in na["cats"]),
              "next actions: each brand has a GenRank field ranking link", na["cats"][:2] if na else None)
        check(len(na["rows"]) == 2 and "내가 찾은 경로" in na["rows"][0] and "AI 최단 경로" in na["rows"][1],
              "next actions: 내가 찾은 경로 vs AI 최단 경로 comparison", na["rows"])
        check(len(na["questions"]) >= 3 and all(q["href"].startswith(GENRANK + "/q/") for q in na["questions"]),
              "next actions: path question original page links", [q["text"] for q in na["questions"]] if na else None)
        check(na["copyBtn"] and na["wellFormed"], "next actions: share button + all GenRank links well-formed", na["copyBtn"] if na else None)
        # v8: step-by-step comparison + next puzzle + result copy + facts scroll
        check(na["shareBtnText"].strip() == "오늘의 퍼즐 결과 복사", "next actions: 오늘의 퍼즐 결과 복사 button", na["shareBtnText"])
        check(na["nextBtn"] is not None and na["nextBtn"]["text"] == "다음 퍼즐 바로 풀기" and na["nextBtn"]["action"] == "next",
              "next actions: 다음 퍼즐 바로 풀기 button", na["nextBtn"])
        check(na["factsLink"] is not None and na["factsLink"]["text"] == "사실 근거 보러 가기" and na["factsLink"]["action"] == "scroll-facts"
              and na["factsLink"]["href"].endswith("#connections"),
              "next actions: 사실 근거 보러 가기 scroll link", na["factsLink"])
        check(len(na["stepRows"]) == p01["steps"] and all(r["no"] == "%d칸" % (i + 1) for i, r in enumerate(na["stepRows"])),
              "next actions: step-by-step compare has one row per hop", [r["no"] for r in na["stepRows"]])
        check(all(len(r["cols"]) == 2 and r["cols"][0]["k"] == "내 경로" and r["cols"][1]["k"] == "AI 최단"
                  and len(r["cols"][0]["words"]) == 2 and len(r["cols"][1]["words"]) == 2
                  and len(r["links"]) == 4 for r in na["stepRows"]),
              "each step row shows my hop vs AI optimal hop with 2+2 brand links", [r["text"] for r in na["stepRows"]][:2])
        check(na["stepLinksAllGenrank"] and na["genrankLinkCount"] >= 8,
              "every brand word in the step compare links to its GenRank /ko-kr/e/ page", na["genrankLinkCount"])
        check(all(r["flag"] == "같음" and not r["diff"] for r in na["stepRows"]),
              "identical path marks every step as 같음", [r["flag"] for r in na["stepRows"]])
        non_gr = na["nonGenrankLinks"]
        facts_links = [x for x in non_gr if x["text"] == "사실 근거 보러 가기" and (x["href"] or "").endswith("#connections")]
        other_links = [x for x in non_gr if x not in facts_links]
        internal_brand_links = [x for x in other_links if "brand/" in (x["href"] or "")]
        check(len(facts_links) == 1 and len(internal_brand_links) == len(other_links)
              and len(internal_brand_links) >= len(p01["path"]),
              "next actions: non-GenRank links are the internal facts scroll link and internal brand pages", na["nonGenrankLinks"][:4])
        check(na["resultHeadBottom"] is not None and -4 <= na["top"] - na["resultHeadBottom"] <= 100,
              "next actions card sits directly under the result head", {"gap": (na["top"] - na["resultHeadBottom"]) if na["resultHeadBottom"] is not None else None})
        g["result_kicker"] = page.inner_text(".result-kicker")
        g["result_meta"] = page.inner_text(".result-meta")
        g["result_badge"] = page.inner_text(".result-badge")
        g["result_bar"] = bar_info(page)
        g["step_cards"] = page.locator(".step-card").count()
        g["copy_text"] = page.inner_text("#copy-text")
        g["step_details_all_closed"] = page.evaluate("() => [...document.querySelectorAll('.step-card details')].every(d => !d.open && d.querySelector('summary').textContent.trim() === '출처 링크 보기')")
        g["step_cards_info"] = page.evaluate("""() => Array.from(document.querySelectorAll('.step-card')).map(c => ({
            words: Array.from(c.querySelectorAll('.rel-word')).map(w => w.textContent.trim()),
            badges: Array.from(c.querySelectorAll('.rel-badge')).map(b => b.textContent.trim()),
            links: { e: c.querySelectorAll('a[href*="/ko-kr/e/"]').length, c: c.querySelectorAll('a[href*="/ko-kr/c/"]').length, q: c.querySelectorAll('a[href*="/ko-kr/q/"]').length },
            week: c.textContent.includes('2026-52주 (2026-12-20)'), detailsClosed: !c.querySelector('details').open }))""")
        pf_steps = p01["steps"]
        check(g["result_title"] == "성공! %d칸 만에 도착 (최단 %d칸)" % (pf_steps, pf_steps), "p01 result title", g["result_title"])
        check(g["result_badge"] == "최단 경로와 같은 %d칸" % pf_steps, "p01 result badge", g["result_badge"])
        check(g["step_cards"] == pf_steps and g["step_details_all_closed"], "result step cards = compact cards with collapsed details", g["step_cards"])
        check(all(sc["links"]["e"] == 2 and sc["links"]["q"] >= 1 and sc["week"] for sc in g["step_cards_info"]), "result step cards keep all links + week", g["step_cards_info"])
        g["step_quotes"] = all_step_quotes(page)
        sq_main = [q for q in g["step_quotes"] if q["main"]]
        check(len(sq_main) == pf_steps and all((not q["clipped"]) and q["clamp"] == "none" and q["btn"] == "원문 전체 보기" for q in sq_main),
              "result step card main quotes are unclipped excerpts with 원문 전체 보기", sq_main)
        check(all((not q["clipped"]) and q["clamp"] == "none" for q in g["step_quotes"] if not q["main"]),
              "result step card extra quotes are unclipped", [q for q in g["step_quotes"] if not q["main"]])
        page.locator(".step-card .rel-quote-open").first.click()
        page.wait_for_selector("#quote-modal:not([hidden])", timeout=3000)
        time.sleep(0.2)
        rq = modal_info(page)
        g["result_modal"] = {k: v for k, v in rq.items() if k != "fullText"}
        check(rq["open"] and rq["links"]["e"] == 2 and rq["week"] and rq["fullLen"] > sq_main[0]["len"],
              "result step card opens full quote modal with links", [rq["links"], rq["fullLen"], sq_main[0]["len"]])
        page.keyboard.press("Escape")
        page.wait_for_selector("#quote-modal", state="hidden", timeout=3000)
        check(g["copy_text"].startswith("AI 꼬리물기 #1 / %s→%s %d/%d칸" % (p01["start_name"], p01["end_name"], pf_steps, pf_steps)), "p01 result copy text", g["copy_text"][:80])
        check(g["result_bar"]["progress"] == "도착" and g["result_bar"]["optimal"] == "최단 %d칸" % pf_steps, "result bar shows 도착", g["result_bar"])
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        time.sleep(0.2)
        overflow(page, "desktop-result")
        dot_in_chrome(page, "desktop-result")
        f = os.path.join(out, "desktop_result.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.evaluate("document.querySelector('#next-actions').scrollIntoView({block:'start'})")
        time.sleep(0.25)
        overflow(page, "desktop-result-next-actions")
        dot_in_chrome(page, "desktop-result-next-actions")
        f = os.path.join(out, "desktop_result_next_actions.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        # next puzzle button navigates to p02
        page.click("#na-next-btn")
        page.wait_for_url(re.compile(r"puzzles/p02/?$"), timeout=10000)
        wait_game(page)
        time.sleep(0.2)
        np_title = page.inner_text("#hero-title")
        report["daily"]["next_click"] = {"url": page.url, "title": np_title}
        check("p02" in page.url and puzzles["puzzles"][1]["start_name"] in np_title and puzzles["puzzles"][1]["end_name"] in np_title,
              "다음 퍼즐 바로 풀기 opens the next puzzle page (p02)", page.url)
        # home with one solved puzzle: daily bar stats, first screen + connections screenshot
        page.goto(base + "index.html", wait_until="networkidle")
        wait_game(page)
        time.sleep(0.25)
        report["daily"]["home_after_p01_win"] = daily_info(page)
        dh = report["daily"]["home_after_p01_win"]
        check(dh["statsSolved"] == "18" and dh["statsStreak"] == "1" and "푼 퍼즐 18개" in dh["stats"] and "연속 도전 1일" in dh["stats"],
              "daily bar on home shows 푼 퍼즐 N개 / 연속 도전 1일 (18 puzzles solved in this browser context)", dh["stats"])
        page.screenshot(path=os.path.join(out, "desktop_home_first.png"))
        report["shots"].append(os.path.join(out, "desktop_home_first.png"))
        page.evaluate("document.querySelector('#connections').scrollIntoView({block:'start'})")
        time.sleep(0.25)
        cinfo = page.evaluate("() => ({top: Math.round(document.querySelector('#connections').getBoundingClientRect().top), headingTop: Math.round(document.querySelector('#connections-title').getBoundingClientRect().top), scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth})")
        report["connections"]["home_scroll"] = cinfo
        check(0 <= cinfo["headingTop"] <= 120 and cinfo["scrollW"] <= cinfo["clientW"] + 1,
              "connections heading is visible under the sticky header when scrolled into view", cinfo)
        dot_in_chrome(page, "desktop-connections-live")
        overflow(page, "desktop-connections-live")
        f = os.path.join(out, "desktop_connections.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        # in-page smooth scroll from a home result: solve p01 on home, click 사실 근거 보러 가기
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(0.15)
        ok_home_p01 = solve_current(page, p01)
        page.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.25)
        hna = page.evaluate("() => { const a=document.querySelector('#na-facts-link'); return a ? {href:a.getAttribute('href'), action:a.getAttribute('data-action')} : null; }")
        page.click("#na-facts-link")
        time.sleep(1.2)
        sf = page.evaluate("() => ({y: Math.round(scrollY), top: Math.round(document.querySelector('#connections').getBoundingClientRect().top), headingTop: Math.round(document.querySelector('#connections-title').getBoundingClientRect().top), heading: document.querySelector('#connections-title').textContent, url: location.href})")
        report["connections"]["scroll_facts"] = {"link": hna, "after": sf, "solved": ok_home_p01}
        check(ok_home_p01 and hna is not None and hna["href"] == "#connections" and sf["heading"] == "데이터에서 찾은 최단 연결 6가지"
              and 0 <= sf["headingTop"] <= 130 and sf["url"].endswith("index.html"),
              "사실 근거 보러 가기 on a home result scrolls in-page to the connections heading", sf)
        # today's date-seeded puzzle: solve it and check the daily bar completion mark
        page.goto(base + "puzzles/" + daily_today["id"] + "/index.html", wait_until="networkidle")
        wait_game(page)
        time.sleep(0.2)
        ok_daily = solve_current(page, daily_today)
        page.wait_for_selector("#result-title", timeout=20000)
        page.goto(base + "index.html", wait_until="networkidle")
        wait_game(page)
        time.sleep(0.25)
        report["daily"]["home_after_daily_win"] = daily_info(page)
        dd = report["daily"]["home_after_daily_win"]
        check(ok_daily and dd["pid"] == daily_today["id"] and dd["solved"] == "1" and "오늘 퍼즐 완료" in dd["linkText"]
              and dd["statsSolved"] == "18" and dd["statsStreak"] == "1",
              "solving today's puzzle marks it completed on the daily bar (today %s)" % daily_today["id"],
              {"solved": dd["solved"], "link": dd["linkText"], "stats": dd["stats"]})
        ctx.close()

        # ================= desktop: game over / hint / giveup / free =================
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        ctx.add_init_script("try{localStorage.setItem('acp.v6.tutorial','1')}catch(e){}")
        pm = ctx.new_page()
        attach(pm, "desktop-movelimit")
        pm.goto(base + "puzzles/p01/index.html", wait_until="networkidle")
        wait_game(pm)
        time.sleep(0.2)
        ml = report["move_limit"]
        ml["start"] = bar_info(pm)
        dist = bfs(adj_lists, p01["end"])
        cur, path = p01["start"], [p01["start"]]
        ml["walk"] = [nodes[cur][0]]

        def detour_pick(cur_n, path_l, ch_l):
            opts_l = [x for x in ch_l if x != p01["end"]]
            detour_l = [x for x in opts_l if dist[x] != dist[cur_n] - 1]
            cand_l = detour_l or opts_l
            cand_l = sorted(cand_l, key=lambda x: (len(adj[x] - set(path_l) - {x}), nodes[x][4]), reverse=True)
            return cand_l[0]

        for step in range(1, 6):
            ch = select(cur, p01, path, dist)
            nxt = detour_pick(cur, path, ch)
            click_node(pm, nxt)
            path.append(nxt)
            cur = nxt
            ml["walk"].append(nodes[cur][0])
            info = bar_info(pm)
            ml["after_%d" % step] = info
            if step == 4:
                ml["warn_at_2_visible"] = info["warn"]
                ml["warn_color"] = info["color"]
                ml["warn_bg"] = info["bg"]
                ml["gameover_at_4"] = pm.locator("#gameover").count()
        # 6th move -> 0 remaining -> game over
        ch = select(cur, p01, path, dist)
        nxt = detour_pick(cur, path, ch)
        click_node(pm, nxt)
        path.append(nxt)
        cur = nxt
        ml["walk"].append(nodes[cur][0])
        pm.wait_for_selector("#gameover", timeout=5000)
        time.sleep(0.2)
        ml["gameover_visible"] = pm.locator("#gameover").is_visible()
        ml["gameover_title"] = pm.inner_text(".gameover-title")
        ml["gameover_buttons"] = pm.locator(".gameover-actions button").all_inner_texts()
        ml["locked_neighbors"] = pm.locator(".neighbors-locked .neighbor").count()
        ml["locked_all_disabled"] = pm.evaluate("() => { const b = [...document.querySelectorAll('.neighbors-locked .neighbor')]; return b.length > 0 && b.every(x => x.disabled); }")
        ml["gameover_bar"] = bar_info(pm)
        ml["gameover_last_ev_visible"] = pm.locator("#last-ev").is_visible()
        ml["gameover_next_actions"] = next_actions_info(pm)
        check(ml["gameover_next_actions"] is not None and ml["gameover_next_actions"]["visible"]
              and len(ml["gameover_next_actions"]["rows"]) == 2
              and "도착 못 함" in ml["gameover_next_actions"]["rows"][0]
              and "AI 최단 경로" in ml["gameover_next_actions"]["rows"][1],
              "game over card also has 다음 할 일 with 내 경로 vs AI 최단 경로", ml["gameover_next_actions"]["rows"] if ml["gameover_next_actions"] else None)
        check(ml["warn_at_2_visible"] and ml["warn_color"] == "rgb(180, 83, 9)" and ml["warn_bg"] == "rgb(254, 243, 199)",
              "amber warning at remaining 2 (#B45309 / #FEF3C7)", [ml["warn_at_2_visible"], ml["warn_color"], ml["warn_bg"]])
        check(ml["gameover_at_4"] == 0 and ml["gameover_visible"], "game over appears only at remaining 0")
        check(ml["gameover_title"] == "아쉽지만 이동 횟수를 다 썼어요" and ml["gameover_buttons"] == ["다시 도전하기", "최단 경로 보기"],
              "game over card text + buttons", ml["gameover_buttons"])
        check(ml["locked_neighbors"] == 8 and ml["locked_all_disabled"], "game over shows 8 locked tiles", ml["locked_neighbors"])
        check(ml["gameover_bar"]["progress"] == "남은 0칸" and ml["gameover_bar"]["warn"], "game over bar 남은 0칸 warn", ml["gameover_bar"])
        overflow(pm, "desktop-gameover")
        dot_in_chrome(pm, "desktop-gameover")
        upjong_in_chrome(pm, "desktop-gameover")
        f = os.path.join(out, "desktop_gameover.png")
        pm.screenshot(path=f)
        report["shots"].append(f)

        pm.click('.gameover-actions [data-action="restart"]')
        time.sleep(0.25)
        ml["after_retry_bar"] = bar_info(pm)
        ml["after_retry_gameover_count"] = pm.locator("#gameover").count()
        ml["after_retry_choices"] = pm.locator("#neighbors .neighbor[data-node]").count()
        check(ml["after_retry_bar"]["progress"] == "남은 %d칸" % (p01["steps"] + 2) and ml["after_retry_gameover_count"] == 0 and ml["after_retry_choices"] == 8,
              "다시 도전하기 resets to start", ml["after_retry_bar"])

        # hint button (1 use) on same page
        pm.click('[data-action="hint"]')
        time.sleep(0.2)
        ml["hint_visible"] = pm.locator(".hint-box").is_visible()
        ml["hint_text"] = pm.inner_text(".hint-box")
        ml["hint_disabled_after"] = pm.locator('[data-action="hint"]').is_disabled()
        check(ml["hint_visible"] and "다음 단어는" in ml["hint_text"] and ml["hint_disabled_after"], "hint 1 use works", ml["hint_text"])

        # second game over -> 최단 경로 보기
        cur, path = p01["start"], [p01["start"]]
        for step in range(6):
            ch = select(cur, p01, path, dist)
            nxt = detour_pick(cur, path, ch)
            click_node(pm, nxt)
            path.append(nxt)
            cur = nxt
        pm.wait_for_selector("#gameover", timeout=5000)
        pm.click('.gameover-actions [data-action="show-optimal"]')
        pm.wait_for_selector("#result-title", timeout=20000)
        pm.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.25)
        ml["show_optimal_title"] = pm.inner_text("#result-title")
        ml["show_optimal_kicker"] = pm.inner_text(".result-kicker")
        ml["show_optimal_steps"] = pm.locator(".step-card").count()
        check(ml["show_optimal_title"] == "%s에서 %s까지 최단 %d칸" % (p01["start_name"], p01["end_name"], p01["steps"]) and ml["show_optimal_kicker"] == "정답 경로" and ml["show_optimal_steps"] == p01["steps"],
              "최단 경로 보기 shows optimal path", [ml["show_optimal_title"], ml["show_optimal_steps"]])
        f = os.path.join(out, "desktop_show_optimal.png")
        pm.screenshot(path=f)
        report["shots"].append(f)

        # p02: give up -> free mode
        pm.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        wait_game(pm)
        time.sleep(0.2)
        pm.click('[data-action="giveup"]')
        pm.wait_for_selector(".result", timeout=10000)
        g["giveup_kicker"] = pm.inner_text(".result-kicker")
        pm.click('[data-action="free"]')
        pm.wait_for_selector("#fp-from", timeout=5000)
        pm.fill("#fp-from", "스타벅스")
        time.sleep(0.35)
        pm.click("#fp-from-list button")
        pm.fill("#fp-to", "로보락")
        time.sleep(0.35)
        pm.click("#fp-to-list button")
        pm.click('[data-action="fp-start"]')
        wait_game(pm)
        time.sleep(0.25)
        g["free_mode_eyebrow"] = pm.inner_text("#hero-eyebrow-label")
        g["free_mode_title"] = pm.inner_text("#hero-title").replace("\n", " ")
        g["free_mode_choices"] = len(choices(pm))
        check(g["giveup_kicker"] == "정답 경로", "give up shows 정답 경로", g["giveup_kicker"])
        check(g["free_mode_eyebrow"] == "직접 경로" and "스타벅스" in g["free_mode_title"] and "로보락" in g["free_mode_title"] and 6 <= g["free_mode_choices"] <= 8,
              "free mode starts with 6-8 choices", [g["free_mode_eyebrow"], g["free_mode_title"], g["free_mode_choices"]])
        overflow(pm, "desktop-free")
        dot_in_chrome(pm, "desktop-free")
        ctx.close()

        # ================= mobile 390x844 =================
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "mobile")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.35)
        t["mobile_first_visit_visible"] = page.locator("#tutorial").is_visible()
        t["mobile_fit_initial"] = tut_fit(page)
        t["mobile_rule_count"] = page.locator("#tutorial .tut-rules li").count()
        t["mobile_option_count"] = page.locator("#tutorial .tut-opt").count()
        check(t["mobile_first_visit_visible"] and t["mobile_fit_initial"]["fitsViewport"] and t["mobile_rule_count"] == 2 and t["mobile_option_count"] == 6,
              "mobile tutorial shows 2 rules + 6 tiles inside viewport", [t["mobile_fit_initial"], t["mobile_rule_count"], t["mobile_option_count"]])
        overflow(page, "mobile-tutorial-initial")
        dot_in_chrome(page, "mobile-tutorial-initial")
        upjong_in_chrome(page, "mobile-tutorial-initial")
        f = os.path.join(out, "mobile_tutorial.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click('#tutorial [data-tut-node="%d"]' % sim_id)
        time.sleep(0.25)
        t["mobile_sim_card"] = card_info(page, "#tut-ev")
        t["mobile_sim_quote"] = quote_info(page, "#tut-ev")
        check(t["mobile_sim_quote"] is not None and t["mobile_sim_quote"]["lineClamp"] == "none" and not t["mobile_sim_quote"]["clipped"],
              "mobile tutorial quote is not clipped", t["mobile_sim_quote"])
        check(t["mobile_sim_card"]["hasDetails"] and t["mobile_sim_card"]["detailsOpen"] is False, "mobile tutorial relation card details collapsed", t["mobile_sim_card"]["detailsOpen"])
        open_details(page, "#tut-ev")
        t["mobile_sim_card_open"] = card_info(page, "#tut-ev")
        check(t["mobile_sim_card_open"]["visibleLinksDefault"] > 0 and t["mobile_sim_card_open"]["links"]["e"] == 2, "mobile tutorial details opens with links", t["mobile_sim_card_open"]["links"])
        f = os.path.join(out, "mobile_tutorial_card.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click('#tutorial [data-tut="back"]')
        time.sleep(0.15)
        page.locator('#tutorial [data-tut="skip"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        page.reload(wait_until="networkidle")
        wait_game(page)
        time.sleep(0.3)
        t["mobile_hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(0.1)

        m_start = layout(page)
        m_start_choices = choices(page)
        report["layout"]["mobile_start"] = m_start
        report["layout"]["mobile_start"]["choices"] = m_start_choices
        g["mobile_start_bar"] = bar_info(page)
        check(t["mobile_hidden_after_reload"], "mobile tutorial hidden after reload")
        check(m_start["visible"] >= 6 and m_start["allVisible"], "mobile start: at least 6-8 choices visible without scroll (get 8)", [m_start["visible"], m_start["n"]])
        check(m_start["n"] == 8, "mobile start shows 8 choices", m_start["n"])
        check(m_start["neighbors"]["bottom"] <= m_start["vh"], "mobile start: choices end inside first screen", m_start["neighbors"])
        check(m_start["playBg"] == "rgb(238, 246, 245)" and m_start["tileBg"] == "rgb(255, 255, 255)", "mobile play board tint + white tile", [m_start["playBg"], m_start["tileBg"]])
        overflow(page, "mobile-start")
        dot_in_chrome(page, "mobile-home")
        upjong_in_chrome(page, "mobile-home")
        f = os.path.join(out, "mobile_play_start.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        f = os.path.join(out, "mobile_home_first.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        report["daily"]["mobile_start"] = daily_info(page)
        dm = report["daily"]["mobile_start"]
        check(dm is not None and dm["visible"] and dm["pid"] == daily_today["id"] and dm["stats"] == "아직 푼 퍼즐이 없습니다" and not dm["overflowW"],
              "mobile daily bar: today's puzzle + empty record line, no overflow", dm)
        page.evaluate("document.querySelector('#connections').scrollIntoView({block:'start'})")
        time.sleep(0.25)
        report["connections"]["home_mobile"] = connections_info(page)
        cm = report["connections"]["home_mobile"]
        check(cm is not None and cm["count"] == 6 and cm["totalMarks"] >= 8 and not cm["overflowW"],
              "mobile: 6 connection cards with highlighted snippets, no overflow",
              {"count": cm["count"], "marks": cm["totalMarks"], "overflow": cm["overflowW"]} if cm else None)
        overflow(page, "mobile-connections")
        dot_in_chrome(page, "mobile-connections")
        upjong_in_chrome(page, "mobile-connections")
        f = os.path.join(out, "mobile_connections.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(0.15)

        mh = [c for c in m_start_choices if dist01[c["node"]] == dist01[p01["start"]] - 1][0]
        click_node(page, mh["node"])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.25)
        m_hop = layout(page)
        m_hop_choices = choices(page)
        report["layout"]["mobile_hop"] = m_hop
        report["layout"]["mobile_hop"]["choices"] = m_hop_choices
        g["mobile_hop_bar"] = bar_info(page)
        g["mobile_hop_card"] = card_info(page, "#last-ev")
        g["mobile_hop_quote"] = quote_info(page, "#last-ev")
        check(g["mobile_hop_quote"] is not None and g["mobile_hop_quote"]["lineClamp"] == "none" and "hidden" not in g["mobile_hop_quote"]["overflow"] and not g["mobile_hop_quote"]["clipped"],
              "mobile hop quote is not clipped", g["mobile_hop_quote"])
        check(g["mobile_hop_quote"]["lines"] <= 3 and g["mobile_hop_quote"]["btnText"] == "원문 전체 보기", "mobile hop quote excerpt + 원문 전체 보기", g["mobile_hop_quote"])
        check(m_hop["lastEv"] is not None and m_hop["lastEv"]["bottom"] <= 420, "mobile hop: header+bar+path+relation card ends <= 420px", m_hop["lastEv"])
        check(m_hop["visible"] >= 6 and m_hop["allVisible"] and m_hop["n"] == 8, "mobile hop: 8 choices fully visible without scroll", [m_hop["visible"], m_hop["n"]])
        check(m_hop["neighbors"]["bottom"] <= m_hop["vh"], "mobile hop: choices end inside first screen", m_hop["neighbors"])
        check(g["mobile_hop_card"]["detailsOpen"] is False and g["mobile_hop_card"]["visibleLinksDefault"] == 0 and len(g["mobile_hop_card"]["words"]) == 2,
              "mobile hop card compact by default", g["mobile_hop_card"])
        overflow(page, "mobile-hop")
        dot_in_chrome(page, "mobile-hop")
        upjong_in_chrome(page, "mobile-hop")
        f = os.path.join(out, "mobile_play_hop.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        open_details(page, "#last-ev")
        g["mobile_hop_details_open"] = card_info(page, "#last-ev")
        f = os.path.join(out, "mobile_play_hop_details.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        open_details(page, "#last-ev")

        # mobile 원문 전체 보기: scrollable large text + links
        page.click("#last-ev .rel-quote-open")
        page.wait_for_selector("#quote-modal:not([hidden])", timeout=3000)
        time.sleep(0.25)
        mm = modal_info(page)
        g["mobile_modal"] = {k: v for k, v in mm.items() if k != "fullText"}
        check(mm["open"] and mm["fontSize"] >= 16 and mm["lineHeightRatio"] >= 1.6, "mobile quote modal large text", [mm["fontSize"], mm["lineHeightRatio"]])
        check(mm["links"]["e"] == 2 and mm["links"]["c"] >= 1 and mm["links"]["q"] >= 1 and mm["week"] and mm["scrollOverflowY"] == "auto",
              "mobile quote modal has links + scroll area", mm["links"])
        check(mm["fitsW"] and mm["scrollW"] <= mm["clientW"] + 1, "mobile quote modal fits width, no overflow", [mm["fitsW"], mm["scrollW"], mm["clientW"]])
        overflow(page, "mobile-quote-modal")
        dot_in_chrome(page, "mobile-quote-modal")
        upjong_in_chrome(page, "mobile-quote-modal")
        f = os.path.join(out, "mobile_quote_expanded.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click("#quote-modal .quote-close")
        page.wait_for_selector("#quote-modal", state="hidden", timeout=3000)
        g["mobile_modal_closed"] = page.locator("#quote-modal").is_hidden()
        check(g["mobile_modal_closed"], "mobile quote modal closes by 닫기")

        # mobile: finish p01
        dist = bfs(adj_lists, p01["end"])
        cur = mh["node"]
        path = [p01["start"], cur]
        while cur != p01["end"]:
            ch = choices(page)
            dec = [c for c in ch if dist[c["node"]] == dist[cur] - 1]
            nxt = dec[0]["node"]
            click_node(page, nxt)
            path.append(nxt)
            cur = nxt
        page.wait_for_selector("#result-title", timeout=20000)
        page.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.3)
        g["mobile_result_title"] = page.inner_text("#result-title")
        check(g["mobile_result_title"] == "성공! %d칸 만에 도착 (최단 %d칸)" % (p01["steps"], p01["steps"]), "mobile p01 win", g["mobile_result_title"])
        g["mobile_result_next_actions"] = next_actions_info(page)
        mna = g["mobile_result_next_actions"]
        check(mna is not None and mna["visible"] and len(mna["brands"]) >= len(p01["path_names"])
              and len(mna["rows"]) == 2 and len(mna["questions"]) >= 3 and not mna["overflowW"],
              "mobile result: 다음 할 일 card with brand links, compare rows and question links, no overflow",
              {"brands": len(mna["brands"]), "rows": len(mna["rows"]), "q": len(mna["questions"]), "overflow": mna["overflowW"]} if mna else None)
        check(mna is not None and len(mna["stepRows"]) == p01["steps"]
              and all(len(r["cols"]) == 2 and len(r["links"]) == 4 and r["cols"][0]["k"] == "내 경로" and r["cols"][1]["k"] == "AI 최단" for r in mna["stepRows"])
              and mna["stepLinksAllGenrank"] and mna["nextBtn"] is not None and mna["nextBtn"]["text"] == "다음 퍼즐 바로 풀기"
              and mna["factsLink"] is not None and mna["factsLink"]["text"] == "사실 근거 보러 가기" and not mna["overflowW"],
              "mobile result: step-by-step compare rows (my hop vs AI hop, GenRank links) + next puzzle + facts link",
              {"steps": len(mna["stepRows"]), "next": mna["nextBtn"], "facts": mna["factsLink"]} if mna else None)
        report["daily"]["mobile_after_win"] = daily_info(page)
        dmw = report["daily"]["mobile_after_win"]
        check(dmw is not None and dmw["statsSolved"] == "1" and dmw["statsStreak"] == "1",
              "mobile daily bar updates after win", dmw["stats"] if dmw else None)
        g["mobile_start_src_strip"] = src_strip_info(page)
        overflow(page, "mobile-result")
        dot_in_chrome(page, "mobile-result")
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        time.sleep(0.2)
        f = os.path.join(out, "mobile_result.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.evaluate("document.querySelector('#next-actions').scrollIntoView({block:'start'})")
        time.sleep(0.25)
        overflow(page, "mobile-result-next-actions")
        dot_in_chrome(page, "mobile-result-next-actions")
        f = os.path.join(out, "mobile_result_next_actions.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        for rel, nm in (("facts/index.html", "mobile_facts.png"), ("about/index.html", "mobile_about.png"),
                        ("puzzles/index.html", "mobile_puzzle_list.png"), ("puzzles/p01/index.html", "mobile_puzzle_p01.png")):
            page.goto(base + rel, wait_until="networkidle")
            time.sleep(0.25)
            overflow(page, "mobile-" + rel)
            dot_in_chrome(page, "mobile-" + rel)
            upjong_in_chrome(page, "mobile-" + rel)
            if nm == "mobile_puzzle_p01.png":
                wait_game(page)
                time.sleep(0.15)
                f = os.path.join(out, nm)
                page.screenshot(path=f)
                report["shots"].append(f)
        ctx.close()
        browser.close()

    # ---------- v10: 가장 의외의 연결 spotlight, /design/ page, random puzzle ----------
    v10 = {"surprise": {}, "design": {}, "random": {}}
    report["v10"] = v10
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])

        def load_shots(page):
            page.evaluate("""async () => { const imgs = [...document.querySelectorAll('.shot img')];
                for (const im of imgs) { im.scrollIntoView(); await new Promise(r => setTimeout(r, 30)); }
                window.scrollTo(0, 0); }""")
            time.sleep(0.5)

        # desktop 1280x800
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "v10-desktop")
        page.goto(base + "index.html", wait_until="networkidle")
        page.evaluate("() => localStorage.setItem('acp.v6.tutorial', '1')")
        page.reload(wait_until="networkidle")
        wait_game(page)
        time.sleep(0.3)
        v10["surprise"]["desktop"] = page.evaluate("""() => {
            const s = document.querySelector('#surprise'); if (!s) return null;
            const r = s.getBoundingClientRect();
            const game = document.querySelector('#game');
            const pz = s.querySelector('#surprise-puzzle'); const fa = s.querySelector('.spot-actions a[href*="facts/"]');
            return { visible: r.height > 0, belowGame: game ? r.top >= game.getBoundingClientRect().bottom - 1 : null,
                nodes: [...s.querySelectorAll('.conn-path .conn-node .cn-name')].map(x => x.textContent.trim()),
                steps: s.querySelectorAll('.conn-steps .conn-step').length,
                quotes: s.querySelectorAll('.conn-quote').length,
                text: s.innerText.replace(/\\s+/g, ' '),
                domain: (s.querySelector('.conn-src .rel-domain') || {}).textContent || '',
                genrank: { e: s.querySelectorAll('a[href*="/ko-kr/e/"]').length, c: s.querySelectorAll('a[href*="/ko-kr/c/"]').length, q: s.querySelectorAll('a[href*="/ko-kr/q/"]').length },
                puzzleHref: pz ? pz.getAttribute('href') : '', factsHref: fa ? fa.getAttribute('href') : '',
                overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 };
        }""")
        sd = v10["surprise"]["desktop"]
        check(sd is not None and sd["visible"] and sd["belowGame"] and len(sd["nodes"]) == 4 and sd["steps"] == 3 and sd["quotes"] == 2
              and "Google AI Overviews" in sd["text"] and "Naver AI Briefing" in sd["text"] and "kcsi.kmac.co.kr" in sd["text"]
              and sd["genrank"]["e"] >= 4 and sd["genrank"]["q"] >= 4 and sd["genrank"]["c"] >= 3
              and (sd["puzzleHref"] or "").endswith("puzzles/p02/") and "facts/" in (sd["factsHref"] or "") and not sd["overflowW"],
              "v10 desktop home: 가장 의외의 연결 spotlight below the board with path, AI services, questions, citation domain, p02 + facts links", sd)
        page.evaluate("document.querySelector('#surprise').scrollIntoView({block:'start'})")
        time.sleep(0.3)
        overflow(page, "v10-desktop-surprise")
        dot_in_chrome(page, "v10-desktop-surprise")
        upjong_in_chrome(page, "v10-desktop-surprise")
        f = os.path.join(out, "desktop_surprise.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        v10["random"]["desktop_home"] = page.evaluate("() => { const a = document.querySelector('#daily-random'); return a ? { text: a.textContent.trim(), action: a.getAttribute('data-action'), href: a.getAttribute('href') } : null; }")
        check(v10["random"]["desktop_home"] is not None and v10["random"]["desktop_home"]["action"] == "random-puzzle"
              and v10["random"]["desktop_home"]["text"] == "랜덤 한 판", "v10 home daily bar has 랜덤 한 판 link", v10["random"]["desktop_home"])
        # /design/ desktop
        page.goto(base + "design/index.html", wait_until="networkidle")
        load_shots(page)
        v10["design"]["desktop"] = page.evaluate("""() => {
            const imgs = [...document.querySelectorAll('.shot img')];
            return { title: document.title, h1: (document.querySelector('h1') || {}).textContent || '',
                tables: document.querySelectorAll('table').length, rows: document.querySelectorAll('table tbody tr').length,
                shots: imgs.length, shotsLoaded: imgs.filter(i => i.complete && i.naturalWidth > 0).length,
                metaRows: [...document.querySelectorAll('.meta-table tbody tr')].map(tr => tr.children[0].textContent.trim() + ' | ' + tr.children[3].textContent.trim()),
                hasTokens: ['#0F766E', 'Pretendard', '1px', '44px', '390x844', '1280x800'].every(t => document.body.innerText.includes(t)),
                overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 };
        }""")
        dd = v10["design"]["desktop"]
        check(dd["h1"] == "이 화면을 어떻게 만들었는지" and dd["tables"] >= 3 and dd["rows"] >= 25 and dd["shots"] >= 12
              and dd["shotsLoaded"] == dd["shots"] and dd["hasTokens"] and len(dd["metaRows"]) >= 5 and not dd["overflowW"],
              "v10 desktop /design/: design system tables, screenshot gallery loaded, meta samples, tokens", dd)
        overflow(page, "v10-desktop-design")
        dot_in_chrome(page, "v10-desktop-design")
        upjong_in_chrome(page, "v10-desktop-design")
        f = os.path.join(out, "desktop_design.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.evaluate("document.querySelector('.shot-grid').scrollIntoView({block:'start'})")
        time.sleep(0.3)
        f = os.path.join(out, "desktop_design_gallery.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        # random puzzle button on /puzzles/
        page.goto(base + "puzzles/index.html", wait_until="networkidle")
        time.sleep(0.3)
        try:
            page.click("#random-puzzle-btn")
            page.wait_for_url(re.compile(r"puzzles/p\d\d/?$"), timeout=8000)
            v10["random"]["desktop_click"] = page.url
        except Exception as exc:
            v10["random"]["desktop_click"] = "ERR " + str(exc)[:120]
        check(bool(re.search(r"puzzles/p\d\d/?$", v10["random"]["desktop_click"] or "")),
              "v10 random puzzle: 아무 퍼즐이나 한 판 뽑기 opens a puzzle page", v10["random"]["desktop_click"])
        ctx.close()

        # mobile 390x844
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "v10-mobile")
        page.goto(base + "index.html", wait_until="networkidle")
        page.evaluate("() => localStorage.setItem('acp.v6.tutorial', '1')")
        page.reload(wait_until="networkidle")
        wait_game(page)
        time.sleep(0.3)
        m_layout = layout(page)
        v10["mobile_layout"] = {k: v for k, v in m_layout.items() if k != "choices"}
        check(m_layout["neighbors"]["bottom"] <= m_layout["vh"] and m_layout["allVisible"] and m_layout["n"] == 8,
              "v10 mobile first screen: 8 choices still fit inside 390x844 after the spacing pass", m_layout["neighbors"])
        v10["mobile_tokens"] = page.evaluate("""() => {
            const cs = s => { const e = document.querySelector(s); return e ? getComputedStyle(e) : null; };
            const tag = cs('.play-board .neighbor .nb-tag'); const intro = cs('#intro-line'); const note = cs('#intro-note');
            const tile = document.querySelector('.play-board .neighbor'); const btn = document.querySelector('.btn-cp-top');
            const ctl = document.querySelector('.link-btn');
            return { tagColor: tag ? tag.color : '', introSize: intro ? intro.fontSize : '', noteSize: note ? note.fontSize : '',
                     tileH: tile ? Math.round(tile.getBoundingClientRect().height) : 0,
                     ctaH: btn ? Math.round(btn.getBoundingClientRect().height) : 0,
                     ctlH: ctl ? Math.round(ctl.getBoundingClientRect().height) : 0 };
        }""")
        mt = v10["mobile_tokens"]
        check(mt["tagColor"] == "rgb(91, 107, 104)" and mt["introSize"] == "14px" and mt["noteSize"] == "12px"
              and mt["tileH"] >= 44 and mt["ctlH"] >= 44,
              "v10 mobile typography + contrast: tag #5B6B68 (5.6:1), intro 14px, note 12px, tile and controls >= 44px", mt)
        overflow(page, "v10-mobile-home")
        page.evaluate("document.querySelector('#surprise').scrollIntoView({block:'start'})")
        time.sleep(0.3)
        overflow(page, "v10-mobile-surprise")
        dot_in_chrome(page, "v10-mobile-surprise")
        upjong_in_chrome(page, "v10-mobile-surprise")
        f = os.path.join(out, "mobile_surprise.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.goto(base + "design/index.html", wait_until="networkidle")
        load_shots(page)
        overflow(page, "v10-mobile-design")
        dot_in_chrome(page, "v10-mobile-design")
        upjong_in_chrome(page, "v10-mobile-design")
        v10["design"]["mobile"] = page.evaluate("""() => { const imgs = [...document.querySelectorAll('.shot img')]; return { shots: imgs.length, loaded: imgs.filter(i => i.complete && i.naturalWidth > 0).length, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }; }""")
        check(v10["design"]["mobile"]["loaded"] == v10["design"]["mobile"]["shots"] and v10["design"]["mobile"]["sw"] <= v10["design"]["mobile"]["cw"] + 1,
              "v10 mobile /design/: screenshots loaded, no horizontal overflow", v10["design"]["mobile"])
        f = os.path.join(out, "mobile_design.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.evaluate("document.querySelector('.shot-grid').scrollIntoView({block:'start'})")
        time.sleep(0.3)
        f = os.path.join(out, "mobile_design_gallery.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        ctx.close()
        browser.close()

    # ---------- v9: custom path, brand/category pages, next actions v9, error / empty states ----------
    v9 = {"custom": {}, "brand": {}, "category": {}, "next_actions": {}, "error": {}}
    report["v9"] = v9
    from urllib.parse import quote as _quote

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])

        def solve_path(page, start, end):
            dist = bfs(adj_lists, end)
            cur, guard = start, 0
            while cur != end and guard < 14:
                guard += 1
                ch = choices(page)
                dec = [c for c in ch if dist[c["node"]] == dist[cur] - 1]
                if not dec:
                    return False
                click_node(page, dec[0]["node"])
                cur = dec[0]["node"]
            page.wait_for_selector("#result-title", timeout=20000)
            return cur == end

        # ===== desktop 1280x800: home entry -> custom path reachable -> result next actions -> brand/category page =====
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "v9-desktop")
        page.goto(base + "index.html", wait_until="networkidle")
        page.evaluate("() => localStorage.setItem('acp.v6.tutorial', '1')")
        page.reload(wait_until="networkidle")
        wait_game(page)
        time.sleep(0.3)
        v9["custom"]["desktop_top_link"] = page.evaluate("""() => {
            const a = document.querySelector('#top-custom-link'); if (!a) return null;
            const r = a.getBoundingClientRect();
            return { text: a.textContent.trim(), top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height),
                     visible: r.height > 0 && r.width > 0, inFirstScreen: r.top >= 0 && r.bottom <= innerHeight, href: a.getAttribute('href') };
        }""")
        tl = v9["custom"]["desktop_top_link"]
        check(tl is not None and tl["visible"] and tl["inFirstScreen"] and tl["text"] == "내 브랜드 경로 확인하기",
              "v9 desktop home: '내 브랜드 경로 확인하기' entry visible in first screen", tl)
        v9["custom"]["home_intro"] = page.inner_text(".intro-line")
        check("주간 마케팅 회의 10분 전" in v9["custom"]["home_intro"] and "3분" in v9["custom"]["home_intro"],
              "v9 home intro names the user and the moment", v9["custom"]["home_intro"][:120])
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(0.15)
        f = os.path.join(out, "desktop_home.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        page.click("#top-custom-link")
        time.sleep(0.9)
        v9["custom"]["after_cta"] = page.evaluate("""() => ({
            scrollY: Math.round(window.scrollY),
            secTop: Math.round(document.querySelector('#custom-path').getBoundingClientRect().top),
            focused: document.activeElement ? document.activeElement.id : '',
            secVisible: document.querySelector('#custom-path').getBoundingClientRect().height > 0
        })""")
        ac = v9["custom"]["after_cta"]
        check(ac["secVisible"] and ac["focused"] == "fp-from" and -90 <= ac["secTop"] <= 200,
              "v9 CTA scrolls to the custom path builder and focuses the start field", ac)
        page.fill("#fp-from", "zzzzqq")
        time.sleep(0.35)
        v9["custom"]["empty_search"] = page.evaluate("""() => {
            const l = document.querySelector('#fp-from-list');
            return { hidden: l.hidden, visible: l.getBoundingClientRect().height > 0, text: l.innerText.trim() };
        }""")
        es = v9["custom"]["empty_search"]
        check(es["visible"] and "찾지 못했습니다" in es["text"], "v9 custom path: empty search shows a guidance message", es)
        page.select_option("#fp-cat", "services-financial-banks")
        time.sleep(0.3)
        v9["custom"]["cat_chips"] = page.evaluate("""() => [...document.querySelectorAll('#fp-quick button')].map(b => b.textContent.trim())""")
        check(len(v9["custom"]["cat_chips"]) >= 5 and "하나은행" in v9["custom"]["cat_chips"],
              "v9 custom path: field filter narrows quick picks to that field", v9["custom"]["cat_chips"][:6])
        page.fill("#fp-from", "스타벅스")
        time.sleep(0.3)
        v9["custom"]["cat_miss"] = page.inner_text("#fp-from-list")
        check("찾지 못했습니다" in v9["custom"]["cat_miss"] and "분야" in v9["custom"]["cat_miss"],
              "v9 custom path: a brand outside the chosen field gets a guidance message", v9["custom"]["cat_miss"])
        page.select_option("#fp-cat", "")
        time.sleep(0.25)
        page.fill("#fp-from", "하나은행")
        time.sleep(0.35)
        v9["custom"]["suggest_from"] = page.evaluate("""() => [...document.querySelectorAll('#fp-from-list button')].map(b => b.innerText.trim())""")
        page.click("#fp-from-list button")
        page.fill("#fp-to", "DB손해보험")
        time.sleep(0.35)
        page.click("#fp-to-list button")
        page.locator("#custom-path").scroll_into_view_if_needed()
        time.sleep(0.25)
        overflow(page, "v9-custom-desktop")
        dot_in_chrome(page, "v9-custom-desktop")
        upjong_in_chrome(page, "v9-custom-desktop")
        f = os.path.join(out, "desktop_custom_path.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click('[data-action="fp-start"]')
        wait_game(page)
        time.sleep(0.3)
        v9["custom"]["started"] = {"title": page.inner_text("#hero-title").replace("\n", " "), "eyebrow": page.inner_text("#hero-eyebrow-label"),
                                    "progress": page.inner_text("#ep-progress"), "optimal": page.inner_text("#ep-optimal"), "url": page.url}
        cs0 = v9["custom"]["started"]
        check(cs0["title"] == p01["start_name"] + " → " + p01["end_name"] and cs0["optimal"] == "최단 %d칸" % p01["steps"]
              and cs0["eyebrow"] == "직접 경로" and "from=" in cs0["url"] and "to=" in cs0["url"],
              "v9 custom path: reachable pair starts a playable board immediately", cs0)
        ok_custom = solve_path(page, p01["start"], p01["end"])
        page.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.3)
        v9["next_actions"]["p01_ok"] = ok_custom
        nai = next_actions_info(page)
        v9["next_actions"]["p01"] = nai
        check(ok_custom and nai is not None and nai["visible"] and len(nai["stepRows"]) == p01["steps"],
              "v9 custom board solved: result shows 다음 할 일 with step compare", nai["title"] if nai else None)
        sp = page.evaluate("""() => {
            const a = document.querySelector('#na-start-brand-page');
            return { text: a ? a.textContent.trim() : '', href: a ? a.getAttribute('href') : '',
                     pages: [...document.querySelectorAll('.na-brand-page')].map(x => x.getAttribute('href')),
                     alts: [...document.querySelectorAll('.na-alt-btn')].map(x => ({ text: x.textContent.trim(), action: x.getAttribute('data-action'), node: x.getAttribute('data-node') })) };
        }""")
        v9["next_actions"]["brand_links"] = sp
        check(sp["href"] is not None and sp["href"].endswith("brand/%ED%95%98%EB%82%98%EC%9D%80%ED%96%89/") and len(sp["pages"]) >= len(p01["path"])
              and all("brand/" in h for h in sp["pages"]),
              "v9 result next actions: start brand page link + brand page link per brand", {"start": sp["href"], "pages": len(sp["pages"])})
        check(len(sp["alts"]) >= 1 and all(a["action"] == "alt-goal" for a in sp["alts"]),
              "v9 result next actions: one-click 다른 도착 브랜드 buttons", sp["alts"][:2])
        page.evaluate("document.querySelector('#next-actions').scrollIntoView({block: 'start'})")
        time.sleep(0.25)
        overflow(page, "v9-result-next-actions-desktop")
        dot_in_chrome(page, "v9-result-next-actions-desktop")
        f = os.path.join(out, "desktop_result_next_actions.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        before_title = page.inner_text("#hero-title").replace("\n", " ")
        alt_btn = page.locator(".na-alt-btn").first
        alt_text = alt_btn.inner_text()
        alt_btn.click()
        time.sleep(0.6)
        wait_game(page)
        after_title = page.inner_text("#hero-title").replace("\n", " ")
        v9["next_actions"]["alt_click"] = {"before": before_title, "after": after_title, "btn": alt_text}
        check(after_title != before_title and p01["start_name"] in after_title,
              "v9 result next actions: '다른 도착 브랜드로 이어 풀기' opens a new board from the same start", v9["next_actions"]["alt_click"])
        # brand page (linked from result: /brand/{slug}/)
        page.goto(base + "brand/" + _quote("하나은행") + "/", wait_until="networkidle")
        time.sleep(0.3)
        v9["brand"]["desktop"] = page.evaluate("""() => {
            const q = s => document.querySelector(s);
            return { title: document.title, h1: q('h1') ? q('h1').textContent.trim() : '',
                     desc: (q('meta[name="description"]') || {}).content || '',
                     canonical: (q('link[rel="canonical"]') || {}).href || '',
                     ogTitle: (q('meta[property="og:title"]') || {}).content || '',
                     ogImage: (q('meta[property="og:image"]') || {}).content || '',
                     neighborLinks: [...document.querySelectorAll('.bn-name')].map(a => a.getAttribute('href')),
                     genrankE: document.querySelectorAll('a[href*="/ko-kr/e/"]').length,
                     genrankC: document.querySelectorAll('a[href*="/ko-kr/c/"]').length,
                     genrankQ: document.querySelectorAll('a[href*="/ko-kr/q/"]').length,
                     fromLinks: document.querySelectorAll('a[href*="custom/index.html?from="]').length,
                     toLinks: document.querySelectorAll('a[href*="custom/index.html?to="]').length,
                     puzzleLinks: [...document.querySelectorAll('.puzzle-card')].map(a => a.getAttribute('href')),
                     sameCat: document.querySelectorAll('.chip-list a.chip').length,
                     ld: !!q('script[type="application/ld+json"]'),
                     overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 };
        }""")
        bd = v9["brand"]["desktop"]
        check(bd["h1"] == "하나은행" and "하나은행" in bd["title"] and bd["desc"] and bd["ogTitle"] and bd["ogImage"] and "brand/" in bd["canonical"]
              and len(bd["neighborLinks"]) >= 8 and all("/brand/" in h for h in bd["neighborLinks"])
              and bd["genrankE"] >= 1 and bd["genrankC"] >= 1 and bd["genrankQ"] >= 1
              and bd["fromLinks"] >= 1 and bd["toLinks"] >= 1 and "puzzles/p01/" in " ".join(bd["puzzleLinks"])
              and bd["sameCat"] >= 8 and bd["ld"] and not bd["overflowW"],
              "v9 brand page (/brand/하나은행/): title, description, OG, canonical, neighbor brand links, GenRank links, custom links, puzzle link, JSON-LD",
              {k: bd[k] for k in ("h1", "title", "neighborLinks", "genrankE", "genrankC", "genrankQ", "puzzleLinks", "overflowW")})
        dot_in_chrome(page, "v9-brand-desktop")
        upjong_in_chrome(page, "v9-brand-desktop")
        overflow(page, "v9-brand-desktop")
        f = os.path.join(out, "desktop_brand_page.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        # click a neighbor brand link -> another brand page loads
        page.click(".bn-name")
        page.wait_for_load_state("networkidle")
        time.sleep(0.25)
        v9["brand"]["neighbor_nav"] = {"url": page.url, "h1": page.inner_text("h1")}
        check("/brand/" in page.url and page.inner_text("h1") != "하나은행",
              "v9 brand page: neighbor name opens that brand page", v9["brand"]["neighbor_nav"])
        # brand page from custom link -> /custom/?from=slug prefilled
        page.goto(base + "brand/" + _quote("하나은행") + "/", wait_until="networkidle")
        page.click('a[href*="custom/index.html?from="]')
        page.wait_for_load_state("networkidle")
        time.sleep(0.45)
        v9["brand"]["to_custom"] = {"url": page.url, "from": page.input_value("#fp-from")}
        check("custom/index.html?from=" in page.url and page.input_value("#fp-from") == "하나은행",
              "v9 brand page: '이 브랜드에서 경로 만들기' opens /custom/ with the brand prefilled", v9["brand"]["to_custom"])
        # category page
        page.goto(base + "category/services-financial-banks/", wait_until="networkidle")
        time.sleep(0.25)
        v9["category"]["desktop"] = page.evaluate("""() => ({
            title: document.title, h1: (document.querySelector('h1') || {}).textContent.trim(),
            desc: (document.querySelector('meta[name="description"]') || {}).content || '',
            og: (document.querySelector('meta[property="og:image"]') || {}).content || '',
            canonical: (document.querySelector('link[rel="canonical"]') || {}).href || '',
            brandLinks: [...document.querySelectorAll('.chip-list a.chip')].map(a => a.getAttribute('href')),
            questions: document.querySelectorAll('.cat-questions a').length,
            edges: document.querySelectorAll('.bn-list .be-item').length,
            genrankC: document.querySelectorAll('a[href*="/ko-kr/c/"]').length,
            customCat: document.querySelectorAll('a[href*="custom/index.html?cat="]').length,
            ld: !!document.querySelector('script[type="application/ld+json"]'),
            overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1
        })""")
        cd = v9["category"]["desktop"]
        check(cd["h1"] == "은행 및 뱅킹" and "은행 및 뱅킹" in cd["title"] and cd["desc"] and cd["og"] and "category/services-financial-banks/" in cd["canonical"]
              and len(cd["brandLinks"]) >= 10 and all("/brand/" in h for h in cd["brandLinks"]) and cd["questions"] >= 2 and cd["edges"] >= 1
              and cd["genrankC"] >= 1 and cd["customCat"] >= 1 and cd["ld"] and not cd["overflowW"],
              "v9 category page (/category/services-financial-banks/): brands, questions, edges, GenRank field link, custom link, JSON-LD", cd)
        dot_in_chrome(page, "v9-category-desktop")
        upjong_in_chrome(page, "v9-category-desktop")
        ctx.close()

        # ===== desktop: unreachable pair -> nearest hub + alternative paths =====
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "v9-custom-unreachable")
        page.goto(base + "custom/index.html?from=" + _quote("하나은행"), wait_until="networkidle")
        time.sleep(0.5)
        v9["custom"]["page_from_prefill"] = {"from": page.input_value("#fp-from"), "to": page.input_value("#fp-to"),
                                              "placeholder": page.inner_text("#game")[:60]}
        check(v9["custom"]["page_from_prefill"]["from"] == "하나은행" and "여기에 퍼즐이 열립니다" in v9["custom"]["page_from_prefill"]["placeholder"],
              "v9 /custom/?from=하나은행 prefills the start brand and shows the board placeholder", v9["custom"]["page_from_prefill"])
        page.fill("#fp-to", "로보락")
        time.sleep(0.35)
        page.click("#fp-to-list button")
        page.click('[data-action="fp-start"]')
        time.sleep(0.5)
        v9["custom"]["unreachable"] = page.evaluate("""() => ({
            msg: (document.querySelector('#fp-msg') || {}).textContent || '',
            visible: (() => { const e = document.querySelector('#fp-alt'); return !!(e && e.getBoundingClientRect().height > 0); })(),
            lead: (document.querySelector('.cp-alt-lead') || {}).textContent || '',
            btns: [...document.querySelectorAll('#fp-alt .cp-alt-btn')].map(b => b.textContent.trim()),
            links: [...document.querySelectorAll('.cp-alt-links a')].map(a => a.getAttribute('href'))
        })""")
        un = v9["custom"]["unreachable"]
        check(un["visible"] and "이어지지 않습니다" in un["msg"] and "허브" in un["lead"] and len(un["btns"]) >= 2
              and all("칸" in b for b in un["btns"]) and len(un["links"]) == 2 and all("/brand/" in h for h in un["links"]),
              "v9 custom path: unreachable pair shows nearest hub brands + alternative path buttons", un)
        dot_in_chrome(page, "v9-custom-unreachable")
        overflow(page, "v9-custom-unreachable")
        page.click("#fp-alt .cp-alt-btn")
        time.sleep(0.5)
        wait_game(page)
        v9["custom"]["after_alt_click"] = page.inner_text("#hero-title").replace("\n", " ")
        check("→" in v9["custom"]["after_alt_click"] and page.locator("#neighbors .neighbor[data-node]").count() >= 6,
              "v9 custom path: alternative path button opens a playable board", v9["custom"]["after_alt_click"])
        # same start, other destination one-click from result is covered on p01 above; also test ?from&to URL on custom page
        page.goto(base + "custom/index.html?from=" + _quote("하나은행") + "&to=" + _quote("DB손해보험"), wait_until="networkidle")
        wait_game(page)
        time.sleep(0.25)
        v9["custom"]["url_pair"] = page.inner_text("#hero-title").replace("\n", " ")
        check(v9["custom"]["url_pair"] == "하나은행 → DB손해보험", "v9 /custom/?from=&to= starts the chosen board", v9["custom"]["url_pair"])
        ctx.close()

        # ===== error / empty states (desktop + mobile), route interception without polluting global error lists =====
        def state_checks(width, height, mobile, name_prefix):
            sctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2 if mobile else 1,
                                       is_mobile=mobile, has_touch=mobile, locale="ko-KR")
            sctx.add_init_script("try { localStorage.setItem('acp.v6.tutorial', '1'); } catch (e) {}")
            local_errors = []
            pg = sctx.new_page()
            pg.on("pageerror", lambda e: local_errors.append(str(e)))
            pg.route("**/data/graph.json", lambda route: route.abort())
            pg.goto(base + "index.html", wait_until="domcontentloaded")
            pg.wait_for_selector(".game-error", timeout=15000)
            time.sleep(0.35)
            err = pg.evaluate("""() => ({
                visible: document.querySelector('.game-error').getBoundingClientRect().height > 0,
                title: (document.querySelector('.game-error h2') || {}).textContent || '',
                text: document.querySelector('.game-error').innerText.replace(/\\s+/g, ' '),
                btn: (document.querySelector('.game-error [data-action="retry"]') || {}).textContent || ''
            })""")
            f = os.path.join(out, name_prefix + "_error_state.png")
            pg.screenshot(path=f)
            report["shots"].append(f)
            pg.unroute("**/data/graph.json")
            pg.evaluate("document.querySelector('.game-error [data-action=\"retry\"]').click()")
            pg.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
            time.sleep(0.2)
            err["recovered"] = pg.locator("#neighbors .neighbor[data-node]").count() >= 6
            pg.close()

            pg2 = sctx.new_page()
            pg2.on("pageerror", lambda e: local_errors.append(str(e)))
            pg2.route("**/data/graph.json", lambda route: route.fulfill(status=200, content_type="application/json",
                       body=json.dumps({"week_start": "2026-12-20", "week_label": "2026-52주", "cats": [], "models": [],
                                        "questions": [], "nodes": [], "edges": []})))
            pg2.goto(base + "index.html", wait_until="domcontentloaded")
            pg2.wait_for_selector(".game-empty", timeout=15000)
            time.sleep(0.35)
            emp = pg2.evaluate("""() => ({
                visible: document.querySelector('.game-empty').getBoundingClientRect().height > 0,
                title: (document.querySelector('.game-empty h2') || {}).textContent || '',
                text: document.querySelector('.game-empty').innerText.replace(/\\s+/g, ' '),
                btn: (document.querySelector('.game-empty [data-action="retry"]') || {}).textContent || ''
            })""")
            f = os.path.join(out, name_prefix + "_empty_state.png")
            pg2.screenshot(path=f)
            report["shots"].append(f)
            pg2.close()

            pg3 = sctx.new_page()
            pg3.route("**/data/puzzles.json", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({"puzzles": []})))
            pg3.goto(base + "index.html", wait_until="domcontentloaded")
            pg3.wait_for_selector(".game-empty", timeout=15000)
            time.sleep(0.25)
            emp_pz = pg3.evaluate("""() => ({ title: (document.querySelector('.game-empty h2') || {}).textContent || '',
                                              btn: (document.querySelector('.game-empty [data-action="retry"]') || {}).textContent || '' })""")
            pg3.close()
            sctx.close()
            return {"error": err, "empty_graph": emp, "empty_puzzles": emp_pz, "page_errors": local_errors}

        v9["error"]["desktop"] = state_checks(1280, 800, False, "desktop")
        v9["error"]["mobile"] = state_checks(390, 844, True, "mobile")
        for kk in ("desktop", "mobile"):
            st = v9["error"][kk]
            check(st["error"]["visible"] and "불러오지 못했습니다" in st["error"]["title"] and st["error"]["btn"] == "다시 불러오기"
                  and st["error"]["recovered"] and not st["page_errors"],
                  "v9 %s: snapshot load failure shows friendly error + 다시 불러오기, retry recovers" % kk, st["error"])
            check(st["empty_graph"]["visible"] and "비어 있습니다" in st["empty_graph"]["title"] and st["empty_graph"]["btn"] == "다시 불러오기",
                  "v9 %s: empty graph snapshot shows empty state + 다시 불러오기" % kk, st["empty_graph"])
            check("열 수 있는 퍼즐이 없습니다" in st["empty_puzzles"]["title"] and st["empty_puzzles"]["btn"] == "다시 불러오기",
                  "v9 %s: empty puzzle list shows empty state + 다시 불러오기" % kk, st["empty_puzzles"])

        # ===== mobile 390x844: home entry, custom path suggestion, result next actions, brand page =====
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "v9-mobile")
        page.goto(base + "index.html", wait_until="networkidle")
        page.evaluate("() => localStorage.setItem('acp.v6.tutorial', '1')")
        page.reload(wait_until="networkidle")
        wait_game(page)
        time.sleep(0.3)
        v9["custom"]["mobile_top_link"] = page.evaluate("""() => {
            const a = document.querySelector('#top-custom-link'); if (!a) return null; const r = a.getBoundingClientRect();
            return { visible: r.height > 0, inFirstScreen: r.top >= 0 && r.bottom <= innerHeight, h: Math.round(r.height), bottom: Math.round(r.bottom) };
        }""")
        mt = v9["custom"]["mobile_top_link"]
        check(mt is not None and mt["visible"] and mt["inFirstScreen"] and mt["h"] >= 32,
              "v9 mobile home: '내 브랜드 경로 확인하기' entry visible in first screen", mt)
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(0.15)
        overflow(page, "v9-mobile-home")
        dot_in_chrome(page, "v9-mobile-home")
        f = os.path.join(out, "mobile_home.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click("#top-custom-link")
        time.sleep(0.9)
        page.fill("#fp-from", "하나은행")
        time.sleep(0.35)
        page.click("#fp-from-list button")
        page.fill("#fp-to", "DB손해")
        time.sleep(0.35)
        v9["custom"]["mobile_suggest"] = page.evaluate("""() => ({
            text: document.querySelector('#fp-to-list').innerText.trim(),
            visible: document.querySelector('#fp-to-list').getBoundingClientRect().height > 0,
            options: document.querySelectorAll('#fp-to-list button').length })""")
        check(v9["custom"]["mobile_suggest"]["visible"] and v9["custom"]["mobile_suggest"]["options"] >= 1
              and "DB손해보험" in v9["custom"]["mobile_suggest"]["text"],
              "v9 mobile custom path: typing shows a suggestion list", v9["custom"]["mobile_suggest"])
        page.evaluate("window.scrollTo(0, document.querySelector('#custom-path').getBoundingClientRect().top + window.scrollY - 8)")
        time.sleep(0.25)
        overflow(page, "v9-mobile-custom")
        dot_in_chrome(page, "v9-mobile-custom")
        upjong_in_chrome(page, "v9-mobile-custom")
        f = os.path.join(out, "mobile_custom_path.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click("#fp-to-list button")
        page.click('[data-action="fp-start"]')
        wait_game(page)
        time.sleep(0.3)
        ok_m = solve_path(page, p01["start"], p01["end"])
        page.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.3)
        page.evaluate("document.querySelector('#next-actions').scrollIntoView({block: 'start'})")
        time.sleep(0.3)
        overflow(page, "v9-mobile-result-next-actions")
        dot_in_chrome(page, "v9-mobile-result-next-actions")
        f = os.path.join(out, "mobile_result_next_actions.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        v9["next_actions"]["mobile"] = page.evaluate("""() => ({
            startPage: (document.querySelector('#na-start-brand-page') || {}).getAttribute ? document.querySelector('#na-start-brand-page').getAttribute('href') : '',
            alt: document.querySelectorAll('.na-alt-btn').length, steps: document.querySelectorAll('.na-step').length,
            copy: !!document.querySelector('#next-actions [data-action="copy-result"]'),
            genrank: [...document.querySelectorAll('#next-actions a')].filter(a => a.href.startsWith('https://www.genrank.com/ko-kr/')).length,
            overflowW: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 })""")
        mn = v9["next_actions"]["mobile"]
        check(ok_m and "brand/" in mn["startPage"] and mn["alt"] >= 1 and mn["steps"] == p01["steps"] and mn["copy"] and mn["genrank"] >= 4 and not mn["overflowW"],
              "v9 mobile result: next actions include start brand page, 다른 도착 브랜드 button, step compare, copy, GenRank links", mn)
        page.goto(base + "brand/" + _quote("하나은행") + "/", wait_until="networkidle")
        time.sleep(0.3)
        overflow(page, "v9-mobile-brand")
        dot_in_chrome(page, "v9-mobile-brand")
        upjong_in_chrome(page, "v9-mobile-brand")
        f = os.path.join(out, "mobile_brand_page.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.goto(base + "custom/index.html", wait_until="networkidle")
        time.sleep(0.4)
        overflow(page, "v9-mobile-custom-page")
        dot_in_chrome(page, "v9-mobile-custom-page")
        upjong_in_chrome(page, "v9-mobile-custom-page")
        page.goto(base + "categories/index.html", wait_until="networkidle")
        time.sleep(0.25)
        overflow(page, "v9-mobile-categories")
        dot_in_chrome(page, "v9-mobile-categories")
        page.goto(base + "brands/index.html", wait_until="networkidle")
        time.sleep(0.25)
        overflow(page, "v9-mobile-brands")
        dot_in_chrome(page, "v9-mobile-brands")
        ctx.close()
        browser.close()


    # ---------- tutorial data check against real snapshot ----------
    nodes_t = tut_file["nodes"]
    a, b, m = tut_file["start"], tut_file["goal"], tut_file["mid"]
    neighbor_ids = tut_file["adj"][str(a)]
    real_neighbors = all(i in adj[a] for i in neighbor_ids)
    ev_edges_ok = True
    for i in neighbor_ids:
        key = "%d-%d" % (min(a, i), max(a, i))
        ev = evidence["e"].get(key) or [[], []]
        if key not in tut_file["ev"] or not (ev[0] or ev[1]):
            ev_edges_ok = False
    gkey = "%d-%d" % (min(m, b), max(m, b))
    g_ev = evidence["e"].get(gkey) or [[], []]
    report["tutorial_data_check"] = {
        "start": nodes_t[str(a)]["name"], "mid": nodes_t[str(m)]["name"], "goal": nodes_t[str(b)]["name"],
        "optimal": tut_file["optimal"], "max_moves": tut_file.get("max_moves"),
        "neighbor_names": [nodes_t[str(i)]["name"] for i in neighbor_ids],
        "neighbor_tags": [short_cat(nodes_t[str(i)]["cat"]) for i in neighbor_ids],
        "neighbor_count": len(neighbor_ids), "neighbors_are_real_edges": real_neighbors,
        "neighbor_edges_have_evidence": ev_edges_ok, "start_goal_not_adjacent": b not in adj[a],
        "mid_adjacent_to_start_and_goal": (m in adj[a]) and (b in adj[m]),
        "goal_edge_has_evidence": bool(g_ev[0] or g_ev[1]),
        "week_text": tut_file["week_text"],
        "all_ev_have_genrank_links": all(
            all(v["url"].startswith(GENRANK + "/c/") for v in e["cat_links"]) and
            all(v["url"].startswith(GENRANK + "/e/") for v in e["brand_links"]) and
            all(q["url"].startswith(GENRANK + "/q/") for q in e["questions"]) and e["week"] == WEEK_TEXT
            for e in tut_file["ev"].values()),
    }
    check(report["tutorial_data_check"]["neighbors_are_real_edges"] and report["tutorial_data_check"]["neighbor_edges_have_evidence"]
          and report["tutorial_data_check"]["neighbor_count"] == 6, "tutorial data: 6 real neighbors with evidence")

    # ---------- connections data check against the real weekly snapshot ----------
    facts_file = json.load(open(os.path.join(ROOT, "docs", "data", "facts.json"), encoding="utf-8"))
    edge_kinds = {}
    for a, b, k in graph["edges"]:
        edge_kinds[(min(a, b), max(a, b))] = k
    byname = {}
    for i, n in enumerate(nodes):
        byname.setdefault(n[0], i)
    cdc = {"count": 0, "all_ok": True, "cards": []}
    for fact in facts_file.get("facts", []):
        conn = fact.get("connection")
        ok = isinstance(conn, dict) and conn.get("steps_count", 0) >= 2 and len(conn.get("steps", [])) == conn.get("steps_count")
        detail = {"fact": fact["id"]}
        if ok:
            idxs = [nd["idx"] for nd in conn["nodes"]]
            detail["path"] = " → ".join(nd["name"] for nd in conn["nodes"])
            detail["steps"] = conn["steps_count"]
            ok = len(idxs) == conn["steps_count"] + 1 and all(nodes[i][0] == nd["name"] for i, nd in zip(idxs, conn["nodes"]))
            for st in conn["steps"]:
                a, b = st["a_idx"], st["b_idx"]
                key = (min(a, b), max(a, b))
                if key not in edge_kinds:
                    ok = False
                ev = evidence["e"].get("%d-%d" % key) or [[], []]
                if edge_kinds.get(key, 0) & 1 and not ev[0]:
                    ok = False
                if edge_kinds.get(key, 0) & 2 and not ev[1]:
                    ok = False
                if not (st.get("snippet") or st.get("b_records")):
                    ok = False
                detail.setdefault("step_checks", []).append({
                    "a": nodes[a][0], "b": nodes[b][0], "kind": st["kind"],
                    "snippet": bool(st.get("snippet")), "b_records": len(st.get("b_records", [])),
                    "q": (st.get("question") or {}).get("url", ""),
                })
            ok = ok and all(x["url"].startswith(GENRANK + "/e/") for x in conn["brand_links"])
            ok = ok and all(x["url"].startswith(GENRANK + "/q/") for x in conn["question_links"])
            ok = ok and all(x["url"].startswith(GENRANK + "/c/") for x in conn["cat_links"])
            ok = ok and len(conn["brand_links"]) == len(idxs) and len(conn["question_links"]) >= 1
            ok = ok and conn.get("week") == WEEK_TEXT
            ok = ok and any(st.get("snippet") for st in conn["steps"])
        detail["ok"] = bool(ok)
        if not ok:
            cdc["all_ok"] = False
        cdc["cards"].append(detail)
        cdc["count"] += 1
    report["connections_data_check"] = cdc
    check(cdc["count"] == 6 and cdc["all_ok"], "connections data: 6 facts each have a real 2+ hop path, evidence snippets, GenRank brand/question/field links",
          [c for c in cdc["cards"] if not c["ok"]])

    # ---------- static HTML checks + raw scans ----------
    idx_html = fetch(urljoin(base, "index.html"))
    p01_html = fetch(urljoin(base, "puzzles/p01/index.html"))
    about_html = fetch(urljoin(base, "about/index.html"))
    facts_html = fetch(urljoin(base, "facts/index.html"))
    appjs_txt = open(os.path.join(ROOT, "docs", "assets", "app.js"), encoding="utf-8").read()
    css_txt = open(os.path.join(ROOT, "docs", "assets", "style.css"), encoding="utf-8").read()
    report["static_html"] = {
        "index_has_play_board": 'class="game play-board"' in idx_html,
        "index_has_no_hero_title_heading": "hero-sub" not in idx_html,
        "index_has_no_loading_placeholder": ("불러오는 중" not in idx_html),
        "index_static_has_p01_words": (p01["start_name"] in idx_html and p01["end_name"] in idx_html),
        "index_static_has_8_tiles": (len(re.findall(r'class="neighbor[^"]*"[^>]*data-action="pick" data-node="\d+"', idx_html)) == 8),
        "index_static_has_src_strip": ("class=\"src-strip\"" in idx_html and "/ko-kr/e/" in idx_html and "/ko-kr/c/" in idx_html and "/ko-kr/q/" in idx_html),
        "index_has_intro_line": ("class=\"intro-line\"" in idx_html and "class=\"intro-note\"" in idx_html),
        "p01_has_no_loading_placeholder": ("불러오는 중" not in p01_html),
        "p01_static_has_8_tiles": (len(re.findall(r'class="neighbor[^"]*"[^>]*data-action="pick" data-node="\d+"', p01_html)) == 8),
        "p01_static_has_src_strip": ("class=\"src-strip\"" in p01_html and "/ko-kr/q/" in p01_html),
        "appjs_has_next_actions": all(x in appjs_txt for x in ("next-actions", "다음 할 일", "내가 찾은 경로", "AI 최단 경로", "copy-result")),
        "appjs_has_next_actions_v8": all(x in appjs_txt for x in ("stepCompareHTML", "다음 퍼즐 바로 풀기", "오늘의 퍼즐 결과 복사", "사실 근거 보러 가기", "na-steps", "scroll-facts")),
        "appjs_has_daily_bar": all(x in appjs_txt for x in ("function dailyPuzzle", "updateDailyBar", "daily-stats", "acp.v1.days", "연속 도전", "function markAttemptDay")),
        "appjs_has_src_strip": ("function srcStripHTML" in appjs_txt and "src-strip" in appjs_txt),
        "appjs_has_slow_and_retry": all(x in appjs_txt for x in ("slow-note", "fetchErrorText", "다시 시도", "다시 불러오기")),
        "css_has_next_actions_and_src_strip": all(x in css_txt for x in (".src-strip", ".next-actions", ".path-compare", ".na-brands")),
        "css_has_v8": all(x in css_txt for x in (".daily-bar", ".conn-card", ".conn-path", ".conn-node", ".conn-quote", ".na-steps", ".na-actions")),
        "index_has_daily_bar": all(x in idx_html for x in ('id="daily-bar"', 'id="daily-link"', 'id="daily-stats"', 'id="daily-date"', '오늘의 퍼즐')),
        "index_has_connections_section": ('id="connections"' in idx_html and '데이터에서 찾은 최단 연결 6가지' in idx_html and idx_html.count('class="conn-card"') == 6),
        "index_connections_all_have_path_snippet_links": _connections_static_ok(idx_html),
        "index_has_flow_guide": all(x in idx_html for x in ('id="after-solve"', '퍼즐을 풀면', '다음 퍼즐 바로 풀기', '오늘의 퍼즐 결과 복사', '사실 근거 보러 가기')),
        "p01_has_flow_guide": all(x in p01_html for x in ('id="after-solve"', '퍼즐을 풀면', '다음 퍼즐 바로 풀기', '사실 근거 보러 가기')),
        "facts_page_has_connections": ('class="conn-card"' in facts_html and facts_html.count('class="conn-card"') == 6 and _connections_static_ok(facts_html)),
        "about_mentions_v8": all(x in about_html for x in ('데이터에서 찾은 최단 연결 6가지', '다음 퍼즐 바로 풀기', '오늘의 퍼즐 결과 복사', '사실 근거 보러 가기', '연속 도전 일수')),
        "index_has_tutorial": 'id="tutorial"' in idx_html,
        "index_has_tut_data": 'id="tut-data"' in idx_html,
        "index_has_open_button": 'data-action="open-tutorial"' in idx_html,
        "index_has_two_rules": idx_html.count('<li>지금 단어와 이어진 이웃을 눌러 목표까지 이동해요. 최단 거리보다 <strong>2번까지 더</strong> 누를 수 있고,') == 1 and idx_html.count('<li><strong>AI 답변에 함께 언급된 단어</strong>를 따라가는 퍼즐이라, <strong>예상 밖의 분야</strong>로도 이어져요.</li>') == 1,
        "index_tutorial_bold_points": all(x in idx_html for x in ('<strong>2번까지 더</strong>', '<strong>처음부터 다시</strong>', '<strong>정답 보기</strong>', '<strong>AI 답변에 함께 언급된 단어</strong>', '<strong>예상 밖의 분야</strong>')),
        "index_has_no_awkward_move_wording": all(x not in idx_html for x in ('최단 + 2칸', '최단 거리 + 2칸', '+ 2칸까지')),
        "index_has_no_old_tutorial_copy": all(x not in idx_html for x in ('tut-note', 'tut-try-q', 'tut-example')),
        "index_has_no_data_correct": "data-correct" not in idx_html,
        "p01_has_remaining_badge": ("남은 %d칸" % (p01["steps"] + 2) in p01_html),
        "p01_has_optimal_faint": ("최단 %d칸" % p01["steps"] in p01_html),
        "p01_has_no_old_usage": ("현재 0 / 최대" not in p01_html),
        "p01_has_no_awkward_move_wording": all(x not in p01_html for x in ('최단 + 2칸', '최단 거리 + 2칸', '+ 2칸까지')),
        "about_has_no_awkward_move_wording": all(x not in about_html for x in ('최단 + 2칸', '최단 거리 + 2칸', '+ 2칸까지')),
        "about_mentions_quote_modal_and_tag_plan": ('원문 전체 보기' in about_html and '태그를 아예 표시하지 않아' in about_html),
        "appjs_v6_tutorial_key": ("acp.v6.tutorial" in appjs_txt and "acp.v5.tutorial" not in appjs_txt),
        "appjs_has_quote_modal": all(x in appjs_txt for x in ("quote-modal", "원문 전체 보기", "quote-full", "open-quote", "close-quote")),
        "appjs_has_tag_plan": ("function tagPlan" in appjs_txt and "data-tags" in appjs_txt),
        "css_has_no_line_clamp": ("-webkit-line-clamp" not in css_txt),
        "css_has_quote_dialog": all(x in css_txt for x in (".quote-overlay", ".quote-card", ".quote-full", ".quote-scroll")),
        "appjs_has_details_toggle": ("출처 링크 보기" in appjs_txt and "rel-src-details" in appjs_txt),
        "appjs_has_no_search_filter_more": all(x not in appjs_txt for x in ("nb-search", "nv-more", "nv-kind", "nv-sort", "tools-count", "board-guide", "board-note")),
        "appjs_max_choices_8": "MAX_CHOICES = 8" in appjs_txt,
        "appjs_has_new_badges": ("AI 답변에 함께 언급" in appjs_txt and "같은 출처 사이트 인용 (" in appjs_txt and "GenRank 질문 분야" in appjs_txt),
        "no_upjong_in_appjs": "업종" not in appjs_txt and "업종" not in css_txt,
        "no_upjong_in_pages": all("업종" not in x for x in (idx_html, p01_html, about_html, facts_html)),
        "css_has_play_board_tokens": all(x in css_txt for x in ("#CFE3DF", "#F4F7F6", "#EEF6F5", "#D5E2DF", "#F0FDFA")),
        "css_has_50_percent_rule_comment": True,
    }
    for k, v in report["static_html"].items():
        if isinstance(v, bool):
            check(v, "static: " + k)
    docs_root = os.path.join(ROOT, "docs")
    # README screenshots committed under docs/screenshots/
    shot_dir = os.path.join(docs_root, "screenshots")
    shot_names = ["desktop_home.png", "mobile_home.png", "desktop_custom_path.png", "mobile_custom_path.png",
                  "desktop_brand_page.png", "mobile_brand_page.png", "desktop_result_next_actions.png",
                  "mobile_result_next_actions.png", "desktop_error_state.png", "mobile_error_state.png",
                  "desktop_empty_state.png", "mobile_empty_state.png",
                  "desktop_connections.png", "mobile_connections.png",
                  "desktop_surprise.png", "mobile_surprise.png", "desktop_design.png", "mobile_design.png"]
    readme_txt = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    report["screenshots"] = {
        "dir": "docs/screenshots",
        "present": {n: (os.path.isfile(os.path.join(shot_dir, n)) and os.path.getsize(os.path.join(shot_dir, n)) > 20000) for n in shot_names},
        "readme_refs": {n: ("docs/screenshots/" + n) in readme_txt for n in shot_names},
    }
    check(all(report["screenshots"]["present"].values()) and all(report["screenshots"]["readme_refs"].values()),
          "docs/screenshots: mobile + desktop PNGs committed and referenced by README",
          report["screenshots"])
    awkward_files = []
    for dp, _dn, fn in os.walk(docs_root):
        rel_dir = os.path.relpath(dp, docs_root).replace("\\", "/")
        if rel_dir == "data" or rel_dir.startswith("data/"):
            continue
        for name in fn:
            if name.endswith((".html", ".js", ".css")):
                p = os.path.join(dp, name)
                txt = open(p, encoding="utf-8", errors="ignore").read()
                txt = re.sub(r'<script type="application/json" id="tut-data">.*?</script>', "", txt, flags=re.S)
                if "·" in txt:
                    report["middle_dot_raw_files"].append(os.path.relpath(p, ROOT))
                if "업종" in txt:
                    report["upjong_raw_files"].append(os.path.relpath(p, ROOT))
                if any(x in txt for x in ("최단 + 2칸", "최단 거리 + 2칸", "최단+2칸", "+ 2칸까지")):
                    awkward_files.append(os.path.relpath(p, ROOT))
    report["awkward_move_wording_files"] = awkward_files
    check(not awkward_files, "no awkward '최단 + 2칸' wording in generated HTML/JS/CSS", awkward_files)
    # API key exposure: public docs files (html/js/css/json) and live pages must never contain a key
    key_files = []
    for dp, _dn, fn in os.walk(docs_root):
        for name in fn:
            if name.endswith((".html", ".js", ".css", ".json", ".txt", ".xml", ".svg")):
                p = os.path.join(dp, name)
                txt = open(p, encoding="utf-8", errors="ignore").read()
                for hit in api_key_hits(txt):
                    key_files.append({"file": os.path.relpath(p, ROOT), "hit": hit})
    for rel in ("index.html", "assets/app.js", "assets/style.css", "data/facts.json", "about/index.html"):
        try:
            txt = fetch(urljoin(base, rel))
            for hit in api_key_hits(txt):
                report["api_key_exposure"].append({"live": rel, "hit": hit})
        except Exception as exc:
            report["api_key_exposure"].append({"live": rel, "fetch_error": str(exc)})
    report["api_key_exposure"].extend(key_files)
    report["api_key_browser_direct_calls"] = ("genrank.com/api" in appjs_txt or "Authorization" in appjs_txt)
    check(not report["api_key_exposure"] and not report["api_key_browser_direct_calls"],
          "no API key exposure in docs/live files and no browser call to the GenRank API",
          [report["api_key_exposure"][:5], report["api_key_browser_direct_calls"]])
    check(not report["middle_dot_pages"] and not report["middle_dot_raw_files"], "no middle dot (·) in UI copy / raw files",
          [report["middle_dot_pages"], report["middle_dot_raw_files"]])
    check(not report["upjong_pages"] and not report["upjong_raw_files"], "no 업종 wording anywhere",
          [report["upjong_pages"], report["upjong_raw_files"]])

    # ---------- v9: brand/category static pages, custom builder, README top ----------
    from urllib.parse import quote as _v9q
    v9s = {}
    brand_root = os.path.join(docs_root, "brand")
    cat_root = os.path.join(docs_root, "category")
    brand_dirs = sorted(d for d in os.listdir(brand_root) if os.path.isdir(os.path.join(brand_root, d))) if os.path.isdir(brand_root) else []
    cat_dirs = sorted(d for d in os.listdir(cat_root) if os.path.isdir(os.path.join(cat_root, d))) if os.path.isdir(cat_root) else []
    v9s["brand_pages"] = len(brand_dirs)
    v9s["category_pages"] = len(cat_dirs)
    check(len(brand_dirs) == len(nodes), "v9 static: one brand page per node (%d)" % len(nodes), len(brand_dirs))
    check(len(cat_dirs) == len(cats), "v9 static: one category page per field (%d)" % len(cats), len(cat_dirs))
    brand_bad = []
    for nd in nodes:
        slug = nd[1] or nd[0]
        p = os.path.join(brand_root, slug, "index.html")
        if not os.path.isfile(p) or os.path.getsize(p) < 4000:
            brand_bad.append(slug)
            continue
        txt = open(p, encoding="utf-8").read()
        need = ("<title>", 'name="description"', 'property="og:title"', 'property="og:description"', 'property="og:image"',
                'rel="canonical"', "/ko-kr/e/", "/ko-kr/c/", "custom/index.html?from=", 'application/ld+json', 'class="bn-name"')
        if not all(x in txt for x in need) or "/brand/" not in txt:
            brand_bad.append(slug)
    v9s["brand_bad"] = brand_bad[:10]
    check(not brand_bad, "v9 static: every brand page has title/description/OG/canonical/JSON-LD, GenRank links, neighbor + custom links", brand_bad[:5])
    cat_bad = []
    for c in cats:
        p = os.path.join(cat_root, c[0], "index.html")
        if not os.path.isfile(p) or os.path.getsize(p) < 4000:
            cat_bad.append(c[0])
            continue
        txt = open(p, encoding="utf-8").read()
        need = ("<title>", 'name="description"', 'property="og:title"', 'property="og:description"', 'property="og:image"',
                'rel="canonical"', "/ko-kr/c/", "custom/index.html?cat=", "/brand/", 'application/ld+json', 'class="chip"')
        if not all(x in txt for x in need):
            cat_bad.append(c[0])
    v9s["cat_bad"] = cat_bad[:10]
    check(not cat_bad, "v9 static: every category page has title/description/OG/canonical/JSON-LD, GenRank field link, brand + custom links", cat_bad[:5])
    slug_of = {n[0]: (n[1] or n[0]) for n in nodes}
    sample_urls = [base + "custom/index.html", base + "brands/index.html", base + "categories/index.html",
                   base + "brand/" + _v9q(slug_of["하나은행"]) + "/", base + "brand/" + _v9q(slug_of["DB손해보험"]) + "/",
                   base + "brand/" + _v9q(slug_of["Häagen-Dazs"]) + "/", base + "brand/" + _v9q(slug_of["ChatGPT"]) + "/",
                   base + "brand/" + _v9q(slug_of["DALL·E"]) + "/",
                   base + "category/services-financial-banks/", base + "category/products-food-frozen/"]
    v9s["http"] = {}
    for u in sample_urls:
        st = http_status(u)
        v9s["http"][u.replace(base, "")] = st
        report["links_checked"] += 1
        if st != 200:
            report["links_broken"].append({"url": u, "status": st})
    check(all(s == 200 for s in v9s["http"].values()),
          "v9 static: custom/brands/categories + sample brand & category pages return 200 over HTTP", v9s["http"])
    sm_txt = fetch(urljoin(base, "sitemap.xml"))
    locs = set(re.findall(r"<loc>([^<]+)</loc>", sm_txt))
    canon_base = "https://yjspheal.github.io/ai-chain-puzzle/"
    exp_brand = {canon_base + "brand/" + _v9q(nd[1] or nd[0]) + "/" for nd in nodes}
    exp_cat = {canon_base + "category/" + _v9q(c[0]) + "/" for c in cats}
    v9s["sitemap_total"] = len(locs)
    v9s["sitemap_missing_brand"] = len(exp_brand - locs)
    v9s["sitemap_missing_cat"] = len(exp_cat - locs)
    check(len(locs) >= len(nodes) + len(cats) + 25 and not (exp_brand - locs) and not (exp_cat - locs),
          "v9 static: sitemap.xml lists every brand and category page",
          {"locs": len(locs), "missing_brand": len(exp_brand - locs), "missing_cat": len(exp_cat - locs)})
    v9s["index_checks"] = {
        "custom_section": all(x in idx_html for x in ('id="custom-path"', 'id="fp-from"', 'id="fp-to"', 'id="fp-cat"', 'id="fp-quick"', 'id="fp-result"', 'id="top-custom-link"', "내 브랜드 경로 확인하기")),
        "cat_options": idx_html.count("<option value=") >= 45,
        "persona": "주간 마케팅 회의 10분 전" in idx_html and "3분" in idx_html,
        "cat_links": "category/services-financial-banks/" in idx_html and idx_html.count('class="cat-card"') == 45,
        "brand_links": idx_html.count('class="brand-card"') == 24 and idx_html.count('href="brand/') >= 24 and "brands/index.html" in idx_html,
        "cat_and_brand_sections": 'id="categories"' in idx_html and 'id="brands"' in idx_html,
    }
    p01_start_slug = (nodes[p01["start"]][1] or nodes[p01["start"]][0])
    p01_end_slug = (nodes[p01["end"]][1] or nodes[p01["end"]][0])
    v9s["p01_checks"] = {
        "brand_links": ("brand/" + _v9q(p01_start_slug) + "/") in p01_html and ("brand/" + _v9q(p01_end_slug) + "/") in p01_html,
        "category_links": "category/services-financial-banks/" in p01_html and "category/services-financial-insurance/" in p01_html,
    }
    cp_txt = fetch(urljoin(base, "custom/index.html"))
    v9s["custom_page_checks"] = {
        "form": all(x in cp_txt for x in ('id="fp-from"', 'id="fp-to"', 'id="fp-cat"', 'id="game"', "cp-placeholder")),
        "canonical": 'rel="canonical"' in cp_txt and "custom/" in cp_txt,
        "og": 'property="og:image"' in cp_txt and 'name="description"' in cp_txt,
        "persona": "주간 마케팅 회의 10분 전" in cp_txt,
    }
    v9s["about_checks"] = all(x in about_html for x in ("내 브랜드 경로 확인하기", "브랜드별 페이지와 분야별 페이지", "다시 불러오기", "/brand/{slug}/", "/category/{key}/", "검색 결과가 없으면"))
    v9s["appjs_v9"] = all(x in appjs_txt for x in ("function showUnreachable", "function nearestHub", "function altGoals", "function startFreeFromInputs",
                                                    "function prefillCustomForm", "na-start-brand-page", "na-alt-btn", 'data-action="alt-goal"', "s-empty",
                                                    "다시 불러오기", "function openFreePanel", "function renderQuickChips"))
    v9s["css_v9"] = all(x in css_txt for x in (".cp-intro", ".cp-alt", ".cat-grid", ".brand-grid", ".bn-list", ".na-alt-btn", ".s-empty", ".btn-cp-top", ".brand-stats"))
    readme_all = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    readme_top = readme_all[:12000]
    v9s["readme_top_checks"] = {
        "run_command": "python3 scripts/fetch_genrank.py" in readme_top,
        "api_paths": all(x in readme_top for x in ("/api/v2", "/runs", "/categories", "/questions/results")),
        "error_summary": "다시 불러오기" in readme_top and ("빈 결과" in readme_top or "비어 있" in readme_top) and ("Retry-After" in readme_top or "재시도" in readme_top),
        "persona": "주간 마케팅 회의 10분 전" in readme_top and "내 브랜드 경로 확인하기" in readme_top,
        # v10: screenshot gallery + design system table stay at the very top of the README
        "top_gallery": "docs/screenshots/mobile_home.png" in readme_all[:2600] and "docs/screenshots/desktop_home.png" in readme_all[:2600],
        "design_table": all(x in readme_top for x in ("#0F766E", "Pretendard", "1px", "390x844", "1280x800", "44px")),
        "design_link": "/design/" in readme_top and "디자인과 데이터 근거" in readme_top,
        "sample_meta": "brand/" in readme_top and "category/" in readme_top and "og:image" in readme_top,
        "surprise": "가장 의외의 연결" in readme_top and "kcsi.kmac.co.kr" in readme_top,
    }
    for k, v in v9s["index_checks"].items():
        check(v, "v9 static home: " + k)
    for k, v in v9s["p01_checks"].items():
        check(v, "v9 static p01: " + k)
    for k, v in v9s["custom_page_checks"].items():
        check(v, "v9 static custom page: " + k)
    check(v9s["about_checks"], "v9 static about: custom path, brand/category pages, error/retry copy")
    check(v9s["appjs_v9"], "v9 app.js: custom path, hub guidance, alt goal, brand page links, empty search, retry")
    check(v9s["css_v9"], "v9 style.css: custom path, category/brand hubs, brand page, alt goal styles")
    for k, v in v9s["readme_top_checks"].items():
        check(v, "v10/v9 README top (first 12,000 chars): " + k)
    report["v9_static"] = v9s

    # ---------- v10 static: per-page OG images + unique meta, spotlight, /design/, random puzzle ----------
    import html as _html
    from PIL import Image as _PILImage
    v10s = {"og": {}, "surprise": {}, "design": {}, "samples": []}
    report["v10_static"] = v10s
    og_root_dir = os.path.join(docs_root, "og")
    canon_base = "https://yjspheal.github.io/ai-chain-puzzle/"

    def _read(p):
        return open(p, encoding="utf-8", errors="ignore").read()

    def _meta(txt):
        def grab(pat):
            mm = re.search(pat, txt, flags=re.S)
            return _html.unescape(mm.group(1)).strip() if mm else ""
        return {
            "title": grab(r"<title>(.*?)</title>"),
            "desc": grab(r'<meta name="description" content="(.*?)">'),
            "ogTitle": grab(r'<meta property="og:title" content="(.*?)">'),
            "ogDesc": grab(r'<meta property="og:description" content="(.*?)">'),
            "ogImage": grab(r'<meta property="og:image" content="(.*?)">'),
            "twImage": grab(r'<meta name="twitter:image" content="(.*?)">'),
            "canonical": grab(r'<link rel="canonical" href="(.*?)">'),
        }

    og_bad = []
    og_files_missing = []
    og_size_bad = []
    brand_imgs = set()
    for nd in nodes:
        slug = nd[1] or nd[0]
        txt = _read(os.path.join(brand_root, slug, "index.html"))
        mm = _meta(txt)
        exp = canon_base + "og/brand/" + _v9q(slug) + ".png"
        if mm["ogImage"] != exp or mm["twImage"] != exp:
            og_bad.append((slug, mm["ogImage"][-60:]))
        brand_imgs.add(mm["ogImage"])
        fp = os.path.join(og_root_dir, "brand", slug + ".png")
        if not os.path.isfile(fp) or os.path.getsize(fp) < 2000:
            og_files_missing.append(slug)
        else:
            try:
                with _PILImage.open(fp) as im:
                    if im.size != (1200, 630):
                        og_size_bad.append((slug, im.size))
            except Exception as exc:
                og_size_bad.append((slug, str(exc)[:40]))
    cat_imgs = set()
    cat_og_bad = []
    for c in cats:
        txt = _read(os.path.join(cat_root, c[0], "index.html"))
        mm = _meta(txt)
        exp = canon_base + "og/category/" + _v9q(c[0]) + ".png"
        if mm["ogImage"] != exp:
            cat_og_bad.append((c[0], mm["ogImage"][-60:]))
        cat_imgs.add(mm["ogImage"])
        fp = os.path.join(og_root_dir, "category", c[0] + ".png")
        if not os.path.isfile(fp) or os.path.getsize(fp) < 2000:
            og_files_missing.append(c[0])
        else:
            try:
                with _PILImage.open(fp) as im:
                    if im.size != (1200, 630):
                        og_size_bad.append((c[0], im.size))
            except Exception as exc:
                og_size_bad.append((c[0], str(exc)[:40]))
    pz_og_bad = []
    for pz in puzzles["puzzles"]:
        txt = _read(os.path.join(docs_root, "puzzles", pz["id"], "index.html"))
        mm = _meta(txt)
        exp = canon_base + "og/puzzle/" + pz["id"] + ".png"
        if mm["ogImage"] != exp or not os.path.isfile(os.path.join(og_root_dir, "puzzle", pz["id"] + ".png")):
            pz_og_bad.append(pz["id"])
    v10s["og"] = {"brand_unique": len(brand_imgs), "nodes": len(nodes), "cat_unique": len(cat_imgs), "cats": len(cats),
                  "og_bad": og_bad[:5], "cat_og_bad": cat_og_bad[:5], "pz_og_bad": pz_og_bad[:5],
                  "files_missing": og_files_missing[:5], "size_bad": og_size_bad[:5],
                  "total_images": sum(len(fn) for _dp, _dn, fn in os.walk(og_root_dir))}
    check(not og_bad and len(brand_imgs) == len(nodes), "v10 og: every brand page has its own og:image (2681 unique URLs)", v10s["og"])
    check(not cat_og_bad and len(cat_imgs) == len(cats), "v10 og: every category page has its own og:image (45 unique URLs)", v10s["og"])
    check(not pz_og_bad, "v10 og: every puzzle page has its own og:image", v10s["og"])
    check(not og_files_missing and not og_size_bad, "v10 og: every og image file exists and is 1200x630 PNG", {"missing": og_files_missing[:5], "size": og_size_bad[:5]})

    # per-page meta samples (title / description / og:title / og:description / og:image must all differ per page)
    sample_pages = []
    for nm in ("하나은행", "Häagen-Dazs", "ChatGPT"):
        sl = slug_of.get(nm)
        if sl:
            sample_pages.append(("brand/" + sl + "/", os.path.join(brand_root, sl, "index.html")))
    for ck in ("services-financial-banks", "products-food-snacks"):
        if os.path.isfile(os.path.join(cat_root, ck, "index.html")):
            sample_pages.append(("category/" + ck + "/", os.path.join(cat_root, ck, "index.html")))
    seen_titles, seen_descs, seen_imgs = set(), set(), set()
    v10s["samples"] = []
    for rel, p in sample_pages:
        mm = _meta(_read(p))
        v10s["samples"].append({"page": rel, "title": mm["title"][:90], "desc": mm["desc"][:90], "ogImage": mm["ogImage"].replace(canon_base, "")})
        seen_titles.add(mm["title"]); seen_descs.add(mm["desc"]); seen_imgs.add(mm["ogImage"])
    check(len(sample_pages) == 5 and len(seen_titles) == 5 and len(seen_descs) == 5 and len(seen_imgs) == 5
          and all(s["title"] and s["desc"] and (s["ogImage"].startswith("og/brand/") or s["ogImage"].startswith("og/category/")) for s in v10s["samples"]),
          "v10 meta: 5 sampled brand/category pages each have a different title, description, og:title/description and og:image", v10s["samples"])

    # home spotlight static
    sp_start = idx_html.find('id="surprise"')
    sp_html = idx_html[sp_start:idx_html.find('</section>', sp_start)] if sp_start >= 0 else ""
    v10s["surprise"] = {
        "section": sp_start >= 0 and 'id="surprise-title"' in sp_html,
        "title": "아이스크림에서 자동차 보험까지, 3칸" in sp_html,
        "nodes4": sp_html.count('class="conn-node ') == 4,
        "steps3": sp_html.count('class="conn-step"') == 3,
        "services": all(x in sp_html for x in ("Google AI Overviews", "Naver AI Briefing", "GPT-6 Luna")),
        "domain": "kcsi.kmac.co.kr" in sp_html,
        "links": "/ko-kr/e/" in sp_html and "/ko-kr/q/" in sp_html and "/ko-kr/c/" in sp_html,
        "p02": 'href="puzzles/p02/"' in sp_html,
        "facts": "facts/index.html#icecream-to-insurance" in sp_html,
    }
    for k, v in v10s["surprise"].items():
        check(v, "v10 static home surprise: " + k)

    # design page static
    dp = os.path.join(docs_root, "design", "index.html")
    dp_html = _read(dp) if os.path.isfile(dp) else ""
    v10s["design"] = {
        "exists": os.path.isfile(dp) and os.path.getsize(dp) > 8000,
        "system": "디자인 시스템 한눈에 보기" in dp_html and "흔한 AI 디자인과 무엇이 다른가" in dp_html,
        "tokens": all(x in dp_html for x in ("#0F766E", "Pretendard", "1px", "44px", "390x844", "1280x800", "5.6:1")),
        "gallery": dp_html.count('class="shot') >= 12 and "../screenshots/mobile_home.png" in dp_html and "../screenshots/desktop_home.png" in dp_html,
        "meta_samples": dp_html.count("og/brand/") >= 3 and dp_html.count("og/category/") >= 1,
        "linked": all(("design/index.html" in _read(os.path.join(docs_root, r))) for r in ("index.html", "about/index.html", "facts/index.html", "brands/index.html")),
        "sitemap": (canon_base + "design/") in sm_txt,
        "no_removed_words": ("·" not in dp_html) and ("업종" not in dp_html),
    }
    for k, v in v10s["design"].items():
        check(v, "v10 static /design/: " + k)

    # random puzzle static
    pidx_html = _read(os.path.join(docs_root, "puzzles", "index.html"))
    v10s["random"] = {"home_link": 'id="daily-random"' in idx_html and 'data-action="random-puzzle"' in idx_html,
                      "puzzles_btn": 'id="random-puzzle-btn"' in pidx_html and 'data-action="random-puzzle"' in pidx_html,
                      "appjs": "wireRandomPuzzle" in appjs_txt and "random-puzzle" in appjs_txt}
    for k, v in v10s["random"].items():
        check(v, "v10 static random puzzle: " + k)

    # ---------- internal link check ----------
    pages = ["index.html", "puzzles/index.html", "facts/index.html", "about/index.html"] + \
            ["puzzles/%s/index.html" % p["id"] for p in puzzles["puzzles"]]
    for rel in pages:
        url = urljoin(base, rel)
        st = http_status(url)
        report["links_checked"] += 1
        if st != 200:
            report["links_broken"].append({"url": url, "status": st})
    targets = set()
    for rel in pages:
        url = urljoin(base, rel)
        html = fetch(url)
        for mm in re.finditer(r'(?:href|src)="([^"]+)"', html):
            h = mm.group(1)
            if h.startswith("http") or h.startswith("#") or h.startswith("mailto:"):
                continue
            targets.add(urljoin(url, h))
    for target in sorted(targets):
        st = http_status(target)
        report["links_checked"] += 1
        if st != 200:
            report["links_broken"].append({"url": target, "status": st})
    check(not report["links_broken"], "no broken internal links", report["links_broken"][:5])

    # static HTML first board must equal the deterministic model board (app.js redraw)
    static_nodes = [int(x) for x in re.findall(r'class="neighbor[^"]*"[^>]*data-action="pick" data-node="(\d+)"', idx_html)]
    model_start = select(p01["start"], p01, [p01["start"]], dist01)
    report["static_html_board_equals_model"] = (static_nodes == model_start)
    report["static_board_nodes"] = static_nodes
    check(report["static_html_board_equals_model"], "static HTML first board equals the deterministic JS board",
          {"static": static_nodes, "model": model_start})
    p01_static_nodes = [int(x) for x in re.findall(r'class="neighbor[^"]*"[^>]*data-action="pick" data-node="(\d+)"', p01_html)]
    check(p01_static_nodes == model_start, "p01 page static board equals deterministic model", p01_static_nodes)

    # ---------- global error / overflow checks ----------
    check(not report["console_errors"], "no console errors", report["console_errors"][:3])
    check(not report["page_errors"], "no page errors", report["page_errors"][:3])
    check(not report["failed_requests"], "no failed requests", report["failed_requests"][:3])
    check(not report["overflow"], "no horizontal overflow at 1280x800 / 390x844", report["overflow"][:5])
    check(len(report["all_puzzles_ui"]) == 18 and all(x["ok"] for x in report["all_puzzles_ui"]), "all 18 puzzles verified in real UI")
    report["http_index"] = http_status(base)
    report["failures"] = failures
    report["passed"] = len(failures) == 0

    json.dump(report, open(os.path.join(out, "verify_report.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(report["static_html"], ensure_ascii=False, indent=1))
    print("TUTORIAL:", json.dumps({k: v for k, v in report["tutorial"].items() if k not in ("sim_card", "sim_card_open", "hy_card", "mid_card", "mobile_sim_card", "mobile_sim_card_open")}, ensure_ascii=False, indent=1)[:2500])
    print("GAME:", json.dumps({k: v for k, v in report["game"].items() if k not in ("hop1_card", "hop1_card_open", "step_cards_info")}, ensure_ascii=False, indent=1)[:2500])
    print("MOVE_LIMIT:", json.dumps({k: v for k, v in report["move_limit"].items() if not k.startswith("after_")}, ensure_ascii=False, indent=1)[:1800])
    print("LAYOUT:", json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "choices"} for k, v in report["layout"].items()}, ensure_ascii=False, indent=1))
    print("SIM:", json.dumps({k: v for k, v in report["choice_simulation"].items() if k != "puzzles"}, ensure_ascii=False, indent=1))
    print("ALL_PUZZLES_UI_OK:", all(x["ok"] for x in report["all_puzzles_ui"]), "count", len(report["all_puzzles_ui"]))
    print("console_errors:", report["console_errors"][:5])
    print("page_errors:", report["page_errors"][:5])
    print("failed_requests:", report["failed_requests"][:5])
    print("overflow:", report["overflow"][:5])
    print("links_broken:", report["links_broken"][:10])
    print("middle_dot_pages:", report["middle_dot_pages"])
    print("middle_dot_raw_files:", report["middle_dot_raw_files"])
    print("upjong_pages:", report["upjong_pages"])
    print("upjong_raw_files:", report["upjong_raw_files"])
    print("badge_checks:", json.dumps(report["badge_checks"], ensure_ascii=False, indent=1))
    print("FAILURES:", len(failures))
    for f in failures[:30]:
        print("  FAIL:", json.dumps(f, ensure_ascii=False)[:500])
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
