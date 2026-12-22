#!/usr/bin/env python3
"""Playwright verification for AI 꼬리물기 (move limit + relation card edition).

Usage:
  python3 scripts/verify_site.py <base_url> <out_dir>

Checks:
  - BFS validation: all 18 puzzles are playable pathfinding puzzles on graph.json + evidence.json
  - first visit (empty localStorage): tutorial modal appears on / and /puzzles/pXX/
  - tutorial: 이케아 with 6 REAL neighbors across 3 categories (아이스크림 및 빙과 / 보험 / 가구),
    3 rules including 최단 거리 + 2칸 move limit, no fake options / no data-correct / no "틀렸",
    clicking an AI-answer neighbor shows the high-readability relation card with
    "AI 답변에 함께 언급" badge + <mark> highlight of both words,
    clicking a same-source neighbor shows "같은 출처 사이트 인용 (도메인)" badge and 2-row question comparison,
    following 이케아 -> 월드콘 -> 메로나 gives "성공! 2칸 만에 도착 (최단 2칸)"
  - "오늘의 퍼즐 시작하기" closes it, localStorage acp.v3.tutorial = 1, reload does not show it again
  - "놀이 방법" reopens it; Escape / backdrop / 건너뛰기 close it
  - main game: 남은 이동 N칸 (현재 M / 최대 K칸, 최단 S칸), 뒤로가기 (한 칸) returns 1 move,
    다시 시작 always available, neighbor search / kind filter / sort / 더 보기 toggle, only real neighbors
  - hop relation card: word chips A → B, concrete relation badge, question + model, quote with two
    <mark> highlights, GenRank e / c / q links + 측정 주
  - move limit: 2칸 이하 warning class (.is-warn, #B45309), 0칸 미도착 -> game over card
    "아쉽지만 이동 횟수를 다 썼어요", locked neighbors, 다시 도전하기 / 최단 경로 보기
  - result: "성공! N칸 만에 도착 (최단 K칸)", step cards = same relation card component with GenRank links,
    최단 경로 보기 when longer, 결과 공유 (텍스트 복사) = "AI 꼬리물기 #1 / 맘스터치→LG전자 4/4칸"
  - no console errors / page errors / failed requests
  - no horizontal overflow at 1280x800 and 390x844
  - no middle dot (·) in our UI copy (GenRank quotes / names are exempt)
  - no industry wording (업종) anywhere in the UI copy or generated HTML/JS/CSS
  - internal link check (href/src) and HTTP status for every page
  - screenshots: desktop_tutorial.png, desktop_play_hop.png, desktop_gameover.png,
    desktop_result.png, mobile_play_hop.png (+ extras)
"""
import json
import os
import re
import sys
import time
import urllib.request
from collections import deque
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
GENRANK = "https://www.genrank.com/ko-kr"
WEEK_TEXT = "2026-52주 (2026-12-20)"
TUT_KEY = "acp.v3.tutorial"


def http_status(url):
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "verify/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status
    except Exception as e:
        code = getattr(e, "code", None)
        return code or 0


def fetch(url):
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "verify/1.0"}), timeout=20).read().decode("utf-8", "replace")
    except Exception:
        return ""


def bfs_validate(puzzles, graph, evidence):
    nodes = graph["nodes"]
    n = len(nodes)
    adj = [[] for _ in range(n)]
    kind = {}
    for a, b, k in graph["edges"]:
        adj[a].append(b)
        adj[b].append(a)
        kind[(min(a, b), max(a, b))] = k

    def bfs(s):
        d = [-1] * n
        d[s] = 0
        q = deque([s])
        while q:
            x = q.popleft()
            for y in adj[x]:
                if d[y] < 0:
                    d[y] = d[x] + 1
                    q.append(y)
        return d

    results = []
    all_ok = True
    for pz in puzzles["puzzles"]:
        s, t = pz["start"], pz["end"]
        path = pz["path"]
        d = bfs(s)[t]
        path_edges = all(path[i + 1] in adj[path[i]] for i in range(len(path) - 1))
        ev_ok = True
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            key = "%d-%d" % (min(a, b), max(a, b))
            ev = evidence["e"].get(key) or [[], []]
            has_ev = bool(ev[0] or ev[1]) and kind.get((min(a, b), max(a, b))) in (1, 2, 3)
            if not has_ev:
                ev_ok = False
        ok = (d == pz["steps"] and path[0] == s and path[-1] == t and path_edges and ev_ok)
        all_ok = all_ok and ok
        results.append({"id": pz["id"], "pair": pz["start_name"] + "→" + pz["end_name"],
                        "steps": pz["steps"], "max_moves": pz["steps"] + 2, "bfs": d, "ok": ok})
    return {"all_ok": all_ok, "count": len(results), "puzzles": results}


def expected_badge(graph, a, b, kind, domain):
    """Same rule as relBadgesHTML in app.js, from the real snapshot."""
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
    p01 = puzzles["puzzles"][0]
    path_names = p01["path_names"]
    nodes = graph["nodes"]
    cats = graph["cats"]
    adj = {i: set() for i in range(len(nodes))}
    kindmap = {}
    for a, b, k in graph["edges"]:
        adj[a].add(b)
        adj[b].add(a)
        kindmap[(min(a, b), max(a, b))] = k
    print("puzzle:", p01["id"], " -> ".join(path_names), "steps", p01["steps"], "max", p01["steps"] + 2)

    report = {
        "base": base, "bfs_validation": bfs_validate(puzzles, graph, evidence),
        "console_errors": [], "page_errors": [], "failed_requests": [],
        "overflow": [], "links_checked": 0, "links_broken": [], "shots": [],
        "tutorial": {}, "tutorial_data_check": {}, "move_limit": {}, "game": {},
        "static_html": {}, "middle_dot_pages": [], "middle_dot_raw_files": [],
        "upjong_pages": [], "upjong_raw_files": [], "badge_checks": {},
    }

    def attach(page, tag):
        page.on("console", lambda m: report["console_errors"].append({"tag": tag, "type": m.type, "text": m.text}) if m.type == "error" else None)
        page.on("pageerror", lambda e: report["page_errors"].append({"tag": tag, "text": str(e)}))
        page.on("requestfailed", lambda r: report["failed_requests"].append({"tag": tag, "url": r.url, "err": r.failure}))

    def overflow(page, tag):
        res = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, iw: window.innerWidth})")
        if res["sw"] > res["cw"] + 1:
            report["overflow"].append({"tag": tag, **res})
        return res

    # middle dot in our own UI copy only: skip GenRank quotes and external question/entity text
    def dot_in_chrome(page, tag):
        res = page.evaluate("""() => {
            const skipSel = 'script, style, blockquote, .rel-quote, .rel-q, .rel-word, .rel-domain, .tut-ev, .last-ev .rel-quote';
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
            const hits = [];
            let node;
            while ((node = walker.nextNode())) {
                if (!node.nodeValue || node.nodeValue.indexOf('\\u00b7') === -1) continue;
                const p = node.parentElement;
                if (!p) continue;
                if (p.closest(skipSel)) continue;
                hits.push(node.nodeValue.trim().slice(0, 60));
            }
            return hits;
        }""")
        if res:
            report["middle_dot_pages"].append({"tag": tag, "hits": res[:5]})
        return res

    # industry wording (업종) in our own UI copy only: skip GenRank quotes
    def upjong_in_chrome(page, tag):
        res = page.evaluate("""() => {
            const skipSel = 'script, style, blockquote, .rel-quote';
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
            const hits = [];
            let node;
            while ((node = walker.nextNode())) {
                if (!node.nodeValue || node.nodeValue.indexOf('업종') === -1) continue;
                const p = node.parentElement;
                if (!p) continue;
                if (p.closest(skipSel)) continue;
                hits.push(node.nodeValue.trim().slice(0, 80));
            }
            return hits;
        }""")
        if res:
            report["upjong_pages"].append({"tag": tag, "hits": res[:5]})
        return res

    def badges_expected(a_name, b_name, domain_override=None):
        ia = [i for i, n in enumerate(nodes) if n[0] == a_name][0]
        ib = [i for i, n in enumerate(nodes) if n[0] == b_name][0]
        k = kindmap.get((min(ia, ib), max(ia, ib)), 0)
        ev = evidence["e"].get("%d-%d" % (min(ia, ib), max(ia, ib))) or [[], []]
        dom = domain_override or (evidence["urls"][ev[1][0][4]][2] if ev[1] else "")
        return expected_badge(graph, ia, ib, k, dom)

    def tut_fit(page):
        return page.evaluate("""() => {
            const ov = document.querySelector('#tutorial');
            if (!ov) return null;
            const card = ov.querySelector('.tut-card');
            const r = card.getBoundingClientRect();
            return {
                cardTop: Math.round(r.top), cardBottom: Math.round(r.bottom), cardHeight: Math.round(r.height),
                viewportH: window.innerHeight,
                overlayScrollH: ov.scrollHeight, overlayClientH: ov.clientHeight,
                fitsViewport: r.top >= -0.5 && r.bottom <= window.innerHeight + 0.5,
                noInternalScroll: ov.scrollHeight <= ov.clientHeight + 1
            };
        }""")

    def tut_targets(page):
        return page.evaluate("""() => {
            const bad = [];
            document.querySelectorAll('#tutorial button, .tut-open').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) return;
                if (r.height < 44 || r.width < 44) bad.push({t: (el.textContent||'').trim().slice(0,20), w: Math.round(r.width), h: Math.round(r.height)});
            });
            return bad;
        }""")

    def touch_targets(page):
        return page.evaluate("""() => {
            const bad = [];
            document.querySelectorAll('button, a.btn, .nav a, .neighbor, .nv-seg button').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) return;
                if (r.height < 44 || r.width < 44) bad.push({t: (el.textContent||'').trim().slice(0,20), w: Math.round(r.width), h: Math.round(r.height)});
            });
            return bad;
        }""")

    def neighbor_names(page):
        return page.evaluate("""() => Array.from(document.querySelectorAll('#neighbors .neighbor[data-node]')).map(b => ({
            name: b.getAttribute('data-name'), node: parseInt(b.getAttribute('data-node'), 10),
            kind: parseInt(b.getAttribute('data-kind'), 10), strength: parseInt(b.getAttribute('data-strength') || '0', 10),
            target: b.classList.contains('is-target')
        }))""")

    def scroll_to_game(page):
        page.evaluate("""() => {
            const g = document.querySelector('#game');
            const hdr = document.querySelector('.site-header');
            const off = (hdr && getComputedStyle(hdr).position === 'sticky') ? 68 : 8;
            window.scrollTo(0, window.scrollY + g.getBoundingClientRect().top - off);
        }""")
        time.sleep(0.15)

    def click_neighbor(page, name, use_search=True):
        if use_search:
            page.fill("#nb-search", name)
            time.sleep(0.12)
        sel = '#neighbors .neighbor[data-name="%s"]' % name.replace('"', '\\"')
        page.wait_for_selector(sel, timeout=10000)
        page.click(sel)
        time.sleep(0.22)

    def card_info(page, sel):
        return page.evaluate("""(sel) => {
            const c = document.querySelector(sel);
            if (!c) return null;
            const marks = Array.from(c.querySelectorAll('mark.rel-mark')).map(m => m.textContent);
            const words = Array.from(c.querySelectorAll('.rel-word')).map(w => w.textContent.trim());
            const badges = Array.from(c.querySelectorAll('.rel-badge')).map(b => b.textContent.trim());
            return {
                words: words, badges: badges,
                marks: marks,
                markCount: marks.length,
                quote: (c.querySelector('.rel-quote') || {}).textContent || '',
                question: (c.querySelector('.rel-meta .rel-q') || {}).textContent || '',
                model: (c.querySelector('.rel-meta .rel-model') || {}).textContent || '',
                domain: (c.querySelector('.rel-domain') || {}).textContent || '',
                cmpRows: Array.from(c.querySelectorAll('.rel-cmp-row')).map(r => r.textContent.replace(/\\s+/g, ' ').trim()),
                links: {
                    e: c.querySelectorAll('a[href*="/ko-kr/e/"]').length,
                    c: c.querySelectorAll('a[href*="/ko-kr/c/"]').length,
                    q: c.querySelectorAll('a[href*="/ko-kr/q/"]').length
                },
                week: c.innerText.includes('2026-52주 (2026-12-20)'),
                text: c.innerText.replace(/\\s+/g, ' ').slice(0, 500)
            };
        }""", sel)

    def ep_info(page):
        return page.evaluate("""() => {
            const q = s => document.querySelector(s);
            const cs = el => el ? getComputedStyle(el) : null;
            const steps = q('#ep-progress'), usage = q('#ep-usage');
            return {
                progress: steps ? steps.textContent.trim() : '',
                usage: usage ? usage.textContent.trim() : '',
                optimal: q('#ep-optimal') ? q('#ep-optimal').textContent.trim() : '',
                stepsWarn: steps ? steps.classList.contains('is-warn') : false,
                usageWarn: usage ? usage.classList.contains('is-warn') : false,
                stepsColor: steps ? cs(steps).color : '',
                stepsBg: steps ? cs(steps).backgroundColor : ''
            };
        }""")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ================= desktop (fresh localStorage) =================
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "desktop")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)

        t = report["tutorial"]
        t["desktop_first_visit_visible"] = page.locator("#tutorial").is_visible()
        t["desktop_flag_before"] = page.evaluate("() => localStorage.getItem('acp.v3.tutorial')")
        t["desktop_old_flag_before"] = page.evaluate("() => localStorage.getItem('acp.v2.tutorial')")
        t["desktop_title"] = page.inner_text("#tut-title")
        t["desktop_rules"] = page.locator("#tutorial .tut-rules li").all_inner_texts()
        t["desktop_endpoints_text"] = page.inner_text("#tutorial .tut-endpoints")
        t["desktop_try_title"] = page.inner_text("#tutorial .tut-try-title")
        t["desktop_try_q"] = page.inner_text("#tutorial .tut-try-q")
        t["desktop_initial_options"] = page.locator("#tutorial .tut-opt").all_inner_texts()
        t["desktop_initial_option_nodes"] = page.evaluate("""() => Array.from(document.querySelectorAll('#tutorial .tut-opt')).map(b => parseInt(b.getAttribute('data-tut-node'), 10))""")
        t["desktop_initial_option_cats"] = page.evaluate("""() => Array.from(document.querySelectorAll('#tutorial .tut-opt')).map(b => b.getAttribute('data-tut-cat'))""")
        t["desktop_has_data_correct"] = page.locator("#tutorial [data-correct]").count()
        t["desktop_has_tut_result_before"] = page.locator("#tut-result").is_visible()
        t["desktop_fit_initial"] = tut_fit(page)
        t["desktop_targets_initial"] = tut_targets(page)
        t["desktop_overflow_tutorial_initial"] = overflow(page, "desktop-tutorial-initial")
        dot_in_chrome(page, "desktop-tutorial-initial")
        f = os.path.join(out, "desktop_tutorial.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        emb = page.evaluate("""() => { const el = document.getElementById('tut-data'); return el ? JSON.parse(el.textContent) : null; }""")
        t["embedded_data_matches_json"] = emb == tut_file
        start_id = tut_file["start"]
        goal_id = tut_file["goal"]
        opt_ids = tut_file["adj"][str(start_id)]
        mid_id = tut_file["mid"]
        t["start_name"] = tut_file["nodes"][str(start_id)]["name"]
        t["goal_name"] = tut_file["nodes"][str(goal_id)]["name"]
        t["mid_name"] = tut_file["nodes"][str(mid_id)]["name"]

        # --- click a same-category AI-answer neighbor (시몬스): high-readability card with highlight ---
        sim_id = [i for i in opt_ids if tut_file["nodes"][str(i)]["name"] == "시몬스"][0]
        page.click('#tutorial [data-tut-node="%d"]' % sim_id)
        time.sleep(0.25)
        t["sim_path"] = page.inner_text("#tut-path")
        t["sim_ev_visible"] = page.locator("#tut-ev").is_visible()
        t["sim_card"] = card_info(page, "#tut-ev")
        report["badge_checks"]["tutorial_ikea_simons"] = {"got": t["sim_card"]["badges"], "expected": badges_expected("이케아", "시몬스")}
        upjong_in_chrome(page, "desktop-tutorial-sim")
        t["sim_msg"] = page.inner_text("#tut-msg")
        t["sim_back_visible"] = page.locator('#tutorial [data-tut="back"]').is_visible()
        t["sim_overflow"] = overflow(page, "desktop-tutorial-sim")
        t["sim_has_wrong_word"] = ("틀렸" in page.inner_text("#tutorial")) or ("오답" in page.inner_text("#tutorial"))
        dot_in_chrome(page, "desktop-tutorial-sim")
        f = os.path.join(out, "desktop_tutorial_cat.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click('#tutorial [data-tut="back"]')
        time.sleep(0.2)
        t["after_sim_back_path"] = page.inner_text("#tut-path")
        t["after_sim_back_options"] = page.locator("#tutorial .tut-opt").count()
        t["after_sim_back_ev_hidden"] = page.locator("#tut-ev").is_hidden()

        # --- click a different-category same-source neighbor (현대해상): 2-row question comparison ---
        hy_id = [i for i in opt_ids if tut_file["nodes"][str(i)]["name"] == "현대해상"][0]
        page.click('#tutorial [data-tut-node="%d"]' % hy_id)
        time.sleep(0.25)
        t["hy_path"] = page.inner_text("#tut-path")
        t["hy_card"] = card_info(page, "#tut-ev")
        report["badge_checks"]["tutorial_ikea_hyundai"] = {"got": t["hy_card"]["badges"], "expected": badges_expected("이케아", "현대해상")}
        upjong_in_chrome(page, "desktop-tutorial-hy")
        t["hy_overflow"] = overflow(page, "desktop-tutorial-hy")
        dot_in_chrome(page, "desktop-tutorial-hy")
        f = os.path.join(out, "desktop_tutorial_src.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click('#tutorial [data-tut="back"]')
        time.sleep(0.2)

        # --- follow the real path: 이케아 -> 월드콘 -> 메로나 ---
        page.click('#tutorial [data-tut-node="%d"]' % mid_id)
        time.sleep(0.25)
        t["mid_path"] = page.inner_text("#tut-path")
        t["mid_ev_visible"] = page.locator("#tut-ev").is_visible()
        t["mid_card"] = card_info(page, "#tut-ev")
        report["badge_checks"]["tutorial_ikea_worldcone"] = {"got": t["mid_card"]["badges"], "expected": badges_expected("이케아", "월드콘")}
        upjong_in_chrome(page, "desktop-tutorial-mid")
        t["mid_target_options"] = page.locator("#tutorial .tut-opt.is-target").all_inner_texts()
        t["mid_msg"] = page.inner_text("#tut-msg")
        t["mid_overflow"] = overflow(page, "desktop-tutorial-mid")
        t["mid_fit"] = tut_fit(page)
        dot_in_chrome(page, "desktop-tutorial-mid")
        f = os.path.join(out, "desktop_tutorial_hop.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        # named evidence shot: new badge + caution note in one desktop frame
        page.evaluate("""() => {
            const ov = document.querySelector('#tutorial');
            const note = document.querySelector('#tutorial .tut-note');
            ov.scrollTop += (note.getBoundingClientRect().top - ov.getBoundingClientRect().top) - 10;
        }""")
        time.sleep(0.2)
        t["ikea_card_frame"] = page.evaluate("""() => {
            const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {top: Math.round(b.top), bottom: Math.round(b.bottom)}; };
            return {vh: window.innerHeight, note: r('#tutorial .tut-note'), badge: r('#tut-ev .rel-badge'), card: r('#tut-ev'), scrollTop: document.querySelector('#tutorial').scrollTop};
        }""")
        f = os.path.join(out, "desktop_tutorial_ikea_card.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.evaluate("() => { const ov = document.querySelector('#tutorial'); ov.scrollTop = 0; }")
        time.sleep(0.15)
        page.click('#tutorial [data-tut-node="%d"]' % goal_id)
        time.sleep(0.25)
        t["success_text"] = page.inner_text("#tut-result")
        t["success_options_hidden"] = page.locator("#tut-options").is_hidden()
        t["success_ev_visible"] = page.locator("#tut-ev").is_visible()
        t["success_overflow"] = overflow(page, "desktop-tutorial-done")
        f = os.path.join(out, "desktop_tutorial_done.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        # CTA closes and saves flag
        t["cta_label"] = page.inner_text('#tutorial [data-tut="start"]')
        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["closed_by_start"] = page.locator("#tutorial").is_hidden()
        t["flag_after"] = page.evaluate("() => localStorage.getItem('acp.v3.tutorial')")

        page.reload(wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        t["flag_after_reload"] = page.evaluate("() => localStorage.getItem('acp.v3.tutorial')")

        # reopen with 놀이 방법 button -> resets
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        t["reopened_by_button"] = page.locator("#tutorial").is_visible()
        t["reopen_reset"] = page.evaluate("""() => ({
            path: document.querySelector('#tut-path').textContent.trim(),
            options: document.querySelectorAll('#tutorial .tut-opt').length,
            resultHidden: document.querySelector('#tut-result').hidden,
            evHidden: document.querySelector('#tut-ev').hidden,
            skipLabel: document.querySelector('#tutorial [data-tut=skip]').textContent.trim()
        })""")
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

        dot_in_chrome(page, "desktop-home")
        overflow(page, "desktop-home")

        # ================= desktop game flow (p01) =================
        g = report["game"]
        page.goto(base + "puzzles/p01/index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.3)
        g["tutorial_hidden_on_puzzle_page"] = page.locator("#tutorial").is_hidden()
        g["start_ep"] = ep_info(page)
        g["buttons"] = page.locator(".board-actions button").all_inner_texts()
        g["undo_disabled_initial"] = page.locator('[data-action="undo"]').is_disabled()
        g["restart_enabled_initial"] = not page.locator('[data-action="restart"]').is_disabled()
        g["guide_text"] = page.inner_text(".board-guide")
        g["tools_count_initial"] = page.inner_text("#tools-count")
        init_nb = neighbor_names(page)
        g["initial_shown_count"] = len(init_nb)
        g["initial_all_real_neighbors"] = all(x["node"] in adj[p01["start"]] for x in init_nb)
        g["initial_has_more_button"] = page.inner_text("#nv-more-wrap") if page.locator("#nv-more-wrap .nv-more").count() else ""

        if page.locator("#nv-more-wrap .nv-more").count():
            page.click("#nv-more-wrap .nv-more")
            time.sleep(0.15)
            g["more_shown_count"] = len(neighbor_names(page))
            g["more_all_real_neighbors"] = all(x["node"] in adj[p01["start"]] for x in neighbor_names(page))
            page.click("#nv-more-wrap .nv-more")
            time.sleep(0.15)

        page.click('.nv-kind[data-kind="b"]')
        time.sleep(0.12)
        nb_b = neighbor_names(page)
        g["filter_b_count"] = len(nb_b)
        g["filter_b_all_source_edges"] = len(nb_b) > 0 and all(x["kind"] & 2 for x in nb_b)
        page.click('.nv-kind[data-kind="a"]')
        time.sleep(0.12)
        nb_a = neighbor_names(page)
        g["filter_a_all_answer_edges"] = len(nb_a) > 0 and all(x["kind"] & 1 for x in nb_a)
        page.click('.nv-kind[data-kind="all"]')
        time.sleep(0.12)

        page.click("#nv-sort")
        time.sleep(0.12)
        g["sort_label_name"] = page.inner_text("#nv-sort")
        page.click("#nv-sort")
        time.sleep(0.12)
        g["sort_label_strength"] = page.inner_text("#nv-sort")

        page.fill("#nb-search", "메가")
        time.sleep(0.15)
        g["search_result_names"] = [x["name"] for x in neighbor_names(page)]
        page.fill("#nb-search", "")
        time.sleep(0.15)

        # hop 1: 맘스터치 -> 메가커피
        click_neighbor(page, path_names[1])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.2)
        g["hop1_ep"] = ep_info(page)
        g["hop1_pathbar"] = page.inner_text(".pathbar")
        g["hop1_card"] = card_info(page, "#last-ev")
        report["badge_checks"]["p01_hop1"] = {"got": g["hop1_card"]["badges"], "expected": badges_expected(path_names[0], path_names[1])}
        g["hop1_undo_enabled"] = not page.locator('[data-action="undo"]').is_disabled()
        scroll_to_game(page)
        overflow(page, "desktop-hop1")
        dot_in_chrome(page, "desktop-hop1")
        f = os.path.join(out, "desktop_play_hop.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        # undo returns the move
        page.click('[data-action="undo"]')
        time.sleep(0.2)
        g["undo_ep"] = ep_info(page)
        g["undo_last_ev_count"] = page.locator("#last-ev").count()
        g["undo_disabled_again"] = page.locator('[data-action="undo"]').is_disabled()
        click_neighbor(page, path_names[1])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.2)

        # hop 2: 메가커피 -> illy (both AI answer + same source: 2 badges, 2-row question compare)
        click_neighbor(page, path_names[2])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.2)
        g["hop2_ep"] = ep_info(page)
        g["hop2_card"] = card_info(page, "#last-ev")
        report["badge_checks"]["p01_hop2"] = {"got": g["hop2_card"]["badges"], "expected": badges_expected(path_names[1], path_names[2])}
        overflow(page, "desktop-hop2")
        f = os.path.join(out, "desktop_play_hop2.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        # hop 3: illy -> 필립스
        click_neighbor(page, path_names[3])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.2)
        g["hop3_ep"] = ep_info(page)
        g["hop3_card"] = card_info(page, "#last-ev")

        # hop 4: 필립스 -> LG전자 (win)
        click_neighbor(page, path_names[4])
        page.wait_for_selector("#result-title", timeout=20000)
        page.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.4)
        g["result_title"] = page.inner_text("#result-title")
        g["result_kicker"] = page.inner_text(".result-kicker")
        g["result_meta"] = page.inner_text(".result-meta")
        g["result_badge"] = page.inner_text(".result-badge")
        g["result_ep"] = ep_info(page)
        g["step_cards"] = page.locator(".step-card").count()
        g["share_button_label"] = page.inner_text('[data-action="copy-result"]')
        g["copy_text"] = page.inner_text("#copy-text")
        g["alt_path_count_when_optimal"] = page.locator("#alt-path").count()
        g["step_cards_info"] = page.evaluate("""() => Array.from(document.querySelectorAll('.step-card')).map(c => ({
            no: (c.querySelector('.step-no') || {}).textContent || '',
            words: Array.from(c.querySelectorAll('.rel-word')).map(w => w.textContent.trim()),
            badges: Array.from(c.querySelectorAll('.rel-badge')).map(b => b.textContent.trim()),
            records: c.querySelectorAll('.rel-meta').length,
            quotes: c.querySelectorAll('.rel-quote').length,
            marks: c.querySelectorAll('mark.rel-mark').length,
            cmpRows: c.querySelectorAll('.rel-cmp-row').length,
            e: c.querySelectorAll('a[href*="/ko-kr/e/"]').length,
            cat: c.querySelectorAll('a[href*="/ko-kr/c/"]').length,
            q: c.querySelectorAll('a[href*="/ko-kr/q/"]').length,
            week: c.innerText.includes('2026-52주 (2026-12-20)')
        }))""")
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        page.evaluate("window.scrollBy(0, -70)")
        time.sleep(0.25)
        overflow(page, "desktop-result")
        dot_in_chrome(page, "desktop-result")
        f = os.path.join(out, "desktop_result.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        f = os.path.join(out, "desktop_result_full.png")
        page.screenshot(path=f, full_page=True)
        report["shots"].append(f)

        # ================= desktop longer path (p15) -> 최단 경로 보기 =================
        p15 = next(x for x in puzzles["puzzles"] if x["id"] == "p15")
        s15, m15, t15 = p15["path"][0], p15["path"][1], p15["path"][2]
        detours = [x for x in adj[s15] if x != m15 and x != t15 and m15 in adj[x]]
        if detours:
            x15 = detours[0]
            page.goto(base + "puzzles/p15/index.html", wait_until="networkidle")
            page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
            click_neighbor(page, nodes[x15][0])
            click_neighbor(page, nodes[m15][0])
            click_neighbor(page, nodes[t15][0])
            page.wait_for_selector("#result-title", timeout=20000)
            page.wait_for_selector(".result .step-card", timeout=20000)
            time.sleep(0.3)
            g["longer_path_title"] = page.inner_text("#result-title")
            g["longer_path_badge"] = page.inner_text(".result-badge")
            g["longer_path_copy"] = page.inner_text("#copy-text")
            g["longer_path_alt_exists"] = page.locator("#alt-path").count()
            if page.locator("#alt-path").count():
                page.click("#alt-path summary")
                time.sleep(0.2)
                g["longer_path_alt_steps"] = page.locator("#alt-path .step-card").count()
                f = os.path.join(out, "desktop_p15_longer.png")
                page.screenshot(path=f)
                report["shots"].append(f)

        # ================= p02: giveup + free mode =================
        page.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        g["p02_ep"] = ep_info(page)
        g["p02_restart_enabled"] = not page.locator('[data-action="restart"]').is_disabled()
        page.click('[data-action="giveup"]')
        page.wait_for_selector(".result", timeout=10000)
        g["giveup_title"] = page.inner_text("#result-title")
        page.click('[data-action="free"]')
        page.wait_for_selector("#fp-from", timeout=5000)
        page.fill("#fp-from", "스타벅스")
        time.sleep(0.4)
        page.click("#fp-from-list button")
        page.fill("#fp-to", "로보락")
        time.sleep(0.4)
        page.click("#fp-to-list button")
        page.click('[data-action="fp-start"]')
        page.wait_for_selector(".game .board", timeout=10000)
        time.sleep(0.3)
        g["free_mode_title"] = page.inner_text("#hero-title")
        g["free_mode_ep"] = ep_info(page)
        ctx.close()

        # ================= desktop fresh context: /puzzles/p02/ first visit =================
        ctx_f = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        pf = ctx_f.new_page()
        attach(pf, "desktop-fresh-puzzle")
        pf.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        pf.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        pf.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        t["puzzle_page_first_visit_visible"] = pf.locator("#tutorial").is_visible()
        t["puzzle_page_flag_before"] = pf.evaluate("() => localStorage.getItem('acp.v3.tutorial')")
        t["puzzle_page_cta_first_visit"] = pf.inner_text('#tutorial [data-tut="start"]')
        pf.locator('#tutorial [data-tut="skip"]').click()
        pf.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        pf.reload(wait_until="networkidle")
        pf.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["puzzle_page_hidden_after_reload"] = pf.locator("#tutorial").is_hidden()
        dot_in_chrome(pf, "desktop-fresh-puzzle")
        ctx_f.close()

        # ================= desktop move limit / game over (p01) =================
        ctx_m = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        pm = ctx_m.new_page()
        attach(pm, "desktop-movelimit")
        pm.goto(base + "puzzles/p01/index.html", wait_until="networkidle")
        pm.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        pm.evaluate("() => localStorage.setItem('acp.v3.tutorial', '1')")
        pm.reload(wait_until="networkidle")
        pm.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.3)
        ml = report["move_limit"]
        ml["tutorial_hidden"] = pm.locator("#tutorial").is_hidden()
        ml["start"] = ep_info(pm)
        # 6-move walk that never reaches LG전자: 맘스터치 → 메가커피 → 컴포즈커피 → 스타벅스 → 블루보틀 → 폴바셋 → 투썸
        walk = ["메가커피", "컴포즈커피", "스타벅스", "블루보틀", "폴바셋", "투썸"]
        ml["walk"] = ["맘스터치"] + walk
        for i, nm in enumerate(walk, start=1):
            click_neighbor(pm, nm)
            time.sleep(0.15)
            info = ep_info(pm)
            ml["after_%d" % i] = info
            if i == 4:
                # 남은 이동 2칸: warning colour appears
                ml["warn_at_2_visible"] = pm.locator("#ep-progress.is-warn").count() == 1
                ml["warn_at_2_usage"] = pm.locator("#ep-usage.is-warn").count() == 1
                ml["gameover_at_4"] = pm.locator("#gameover").count()
            if i == 5:
                ml["gameover_at_5"] = pm.locator("#gameover").count()
        ml["gameover_visible"] = pm.locator("#gameover").is_visible()
        ml["gameover_title"] = pm.inner_text(".gameover-title")
        ml["gameover_kicker"] = pm.inner_text(".gameover-kicker")
        ml["gameover_text"] = pm.inner_text("#gameover").replace("\n", " | ")
        ml["gameover_buttons"] = pm.locator(".gameover-actions button").all_inner_texts()
        ml["locked_neighbors"] = pm.locator(".neighbors-locked .neighbor").count()
        ml["locked_all_disabled"] = pm.evaluate("""() => {
            const b = Array.from(document.querySelectorAll('.neighbors-locked .neighbor'));
            return b.length > 0 && b.every(x => x.disabled);
        }""")
        ml["gameover_last_ev_visible"] = pm.locator("#last-ev").is_visible()
        ml["gameover_ep"] = ep_info(pm)
        ml["gameover_pathbar"] = pm.inner_text(".pathbar")
        scroll_to_game(pm)
        overflow(pm, "desktop-gameover")
        dot_in_chrome(pm, "desktop-gameover")
        f = os.path.join(out, "desktop_gameover.png")
        pm.screenshot(path=f)
        report["shots"].append(f)
        f = os.path.join(out, "desktop_gameover_full.png")
        pm.screenshot(path=f, full_page=True)
        report["shots"].append(f)

        # 다시 도전하기 -> reset to start
        pm.click('.gameover-actions [data-action="restart"]')
        time.sleep(0.3)
        ml["after_retry_ep"] = ep_info(pm)
        ml["after_retry_gameover_count"] = pm.locator("#gameover").count()
        ml["after_retry_pathbar"] = pm.inner_text(".pathbar")
        ml["after_retry_neighbors_enabled"] = pm.locator("#neighbors .neighbor[data-node]").count()
        ml["after_retry_undo_disabled"] = pm.locator('[data-action="undo"]').is_disabled()

        # 다시 시작 button mid-game always available: one hop, then 다시 시작
        click_neighbor(pm, "메가커피")
        time.sleep(0.2)
        ml["mid_game_after_hop"] = ep_info(pm)
        pm.click('.board-actions [data-action="restart"]')
        time.sleep(0.25)
        ml["after_restart_button_ep"] = ep_info(pm)
        ml["after_restart_pathbar"] = pm.inner_text(".pathbar")

        # walk to game over again, then 최단 경로 보기
        for nm in walk:
            click_neighbor(pm, nm)
            time.sleep(0.12)
        pm.wait_for_selector("#gameover", timeout=5000)
        pm.click('.gameover-actions [data-action="show-optimal"]')
        pm.wait_for_selector("#result-title", timeout=20000)
        pm.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.35)
        ml["show_optimal_title"] = pm.inner_text("#result-title")
        ml["show_optimal_kicker"] = pm.inner_text(".result-kicker")
        ml["show_optimal_steps"] = pm.locator(".step-card").count()
        overflow(pm, "desktop-show-optimal")
        dot_in_chrome(pm, "desktop-show-optimal")
        f = os.path.join(out, "desktop_show_optimal.png")
        pm.screenshot(path=f)
        report["shots"].append(f)
        ctx_m.close()

        # ================= mobile (fresh localStorage) =================
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "mobile")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["mobile_first_visit_visible"] = page.locator("#tutorial").is_visible()
        t["mobile_options"] = page.locator("#tutorial .tut-opt").all_inner_texts()
        t["mobile_fit_initial"] = tut_fit(page)
        t["mobile_targets_initial"] = tut_targets(page)
        t["mobile_overflow_tutorial_initial"] = overflow(page, "mobile-tutorial-initial")
        dot_in_chrome(page, "mobile-tutorial-initial")
        f = os.path.join(out, "mobile_tutorial.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        page.click('#tutorial [data-tut-node="%d"]' % sim_id)
        time.sleep(0.25)
        t["mobile_sim_card"] = card_info(page, "#tut-ev")
        t["mobile_sim_overflow"] = overflow(page, "mobile-tutorial-sim")
        t["mobile_sim_targets"] = tut_targets(page)
        dot_in_chrome(page, "mobile-tutorial-sim")
        f = os.path.join(out, "mobile_tutorial_cat.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.click('#tutorial [data-tut="back"]')
        time.sleep(0.2)

        page.click('#tutorial [data-tut-node="%d"]' % mid_id)
        time.sleep(0.25)
        t["mobile_mid_card"] = card_info(page, "#tut-ev")
        report["badge_checks"]["mobile_tutorial_ikea_worldcone"] = {"got": t["mobile_mid_card"]["badges"], "expected": badges_expected("이케아", "월드콘")}
        t["mobile_mid_overflow"] = overflow(page, "mobile-tutorial-mid")
        upjong_in_chrome(page, "mobile-tutorial-mid")
        # same composition as the mobile screen the user sent: relation card + bottom actions
        page.evaluate("() => { const ov = document.querySelector('#tutorial'); ov.scrollTop = ov.scrollHeight; }")
        time.sleep(0.2)
        f = os.path.join(out, "mobile_tutorial_ikea_card.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        page.evaluate("() => { const ov = document.querySelector('#tutorial'); ov.scrollTop = 0; }")
        time.sleep(0.15)
        page.click('#tutorial [data-tut-node="%d"]' % goal_id)
        time.sleep(0.25)
        t["mobile_success_text"] = page.inner_text("#tut-result")
        t["mobile_success_overflow"] = overflow(page, "mobile-tutorial-done")
        f = os.path.join(out, "mobile_tutorial_done.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["mobile_closed_by_start"] = page.locator("#tutorial").is_hidden()
        t["mobile_flag_after"] = page.evaluate("() => localStorage.getItem('acp.v3.tutorial')")

        page.reload(wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["mobile_hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        page.evaluate("window.scrollTo(0, 0)")
        overflow(page, "mobile-start")
        dot_in_chrome(page, "mobile-home")
        f = os.path.join(out, "mobile_01_start.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        # mobile game: hop 1
        g["mobile_start_ep"] = ep_info(page)
        click_neighbor(page, path_names[1])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.25)
        g["mobile_hop1_ep"] = ep_info(page)
        g["mobile_hop1_last_ev_visible"] = page.locator("#last-ev").is_visible()
        g["mobile_hop1_card"] = card_info(page, "#last-ev")
        scroll_to_game(page)
        overflow(page, "mobile-play-hop")
        dot_in_chrome(page, "mobile-play-hop")
        f = os.path.join(out, "mobile_play_hop.png")
        page.screenshot(path=f)
        report["shots"].append(f)
        small = touch_targets(page)
        report["small_touch_targets_hop"] = small[:15]
        report["small_touch_count_hop"] = len(small)

        for nm in path_names[2:]:
            click_neighbor(page, nm)
            if nm != p01["end_name"]:
                page.wait_for_selector(".last-ev", timeout=5000)
        page.wait_for_selector("#result-title", timeout=20000)
        page.wait_for_selector(".result .step-card", timeout=20000)
        time.sleep(0.4)
        g["mobile_result_title"] = page.inner_text("#result-title")
        overflow(page, "mobile-result")
        dot_in_chrome(page, "mobile-result")
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        time.sleep(0.2)
        f = os.path.join(out, "mobile_result.png")
        page.screenshot(path=f)
        report["shots"].append(f)

        for rel, nm in (("facts/index.html", "mobile_04_facts.png"), ("about/index.html", "mobile_05_about.png"),
                        ("puzzles/index.html", "mobile_06_puzzle_list.png"), ("puzzles/p01/index.html", "mobile_07_puzzle_p01.png")):
            page.goto(base + rel, wait_until="networkidle")
            time.sleep(0.3)
            overflow(page, "mobile-" + rel)
            dot_in_chrome(page, "mobile-" + rel)
            f = os.path.join(out, nm)
            page.screenshot(path=f)
            report["shots"].append(f)

        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.3)
        small = touch_targets(page)
        report["small_touch_targets"] = small[:15]
        report["small_touch_count"] = len(small)
        ctx.close()
        browser.close()

    # ---------- tutorial data check against the real snapshot ----------
    nodes_t = tut_file["nodes"]
    a = tut_file["start"]
    b = tut_file["goal"]
    m = tut_file["mid"]
    neighbor_ids = tut_file["adj"][str(a)]
    real_neighbors = all(i in adj[a] for i in neighbor_ids)
    ev_edges_ok = True
    for i in neighbor_ids:
        key = "%d-%d" % (min(a, i), max(a, i))
        ev = evidence["e"].get(key) or [[], []]
        if key not in tut_file["ev"] or not (ev[0] or ev[1]):
            ev_edges_ok = False
    hist_cats = []
    for i in neighbor_ids:
        c = nodes_t[str(i)]["cat"]
        if c not in hist_cats:
            hist_cats.append(c)
    gkey = "%d-%d" % (min(m, b), max(m, b))
    g_ev = evidence["e"].get(gkey) or [[], []]
    # every tutorial edge payload matches the real evidence (badges, quote, source)
    payload_ok = True
    payload_notes = []
    for key, pl in tut_file["ev"].items():
        x, y = map(int, key.split("-"))
        kind = kindmap.get((min(x, y), max(x, y)), 0)
        ev = evidence["e"].get(key) or [[], []]
        dom = evidence["urls"][ev[1][0][4]][2] if ev[1] else ""
        exp = expected_badge(graph, x, y, kind, dom)
        pair = {nodes[x][0], nodes[y][0]}
        if pl["kind"] != kind or {pl["a"]["name"], pl["b"]["name"]} != pair:
            payload_ok = False
            payload_notes.append("mismatch " + key)
        for r in pl["a_records"]:
            if r["quote"] and r["quote"] not in evidence["snippets"]:
                payload_ok = False
                payload_notes.append("quote not in snippets " + key)
        for r in pl["b_records"]:
            if r["domain"] != dom:
                payload_ok = False
                payload_notes.append("domain mismatch " + key)
    report["tutorial_data_check"] = {
        "start": nodes_t[str(a)]["name"], "mid": nodes_t[str(m)]["name"], "goal": nodes_t[str(b)]["name"],
        "optimal": tut_file["optimal"], "max_moves": tut_file.get("max_moves"),
        "neighbor_names": [nodes_t[str(i)]["name"] for i in neighbor_ids],
        "neighbor_cats": hist_cats,
        "neighbor_count": len(neighbor_ids),
        "neighbors_are_real_edges": real_neighbors,
        "neighbor_edges_have_evidence": ev_edges_ok,
        "start_goal_not_adjacent": b not in adj[a],
        "mid_adjacent_to_start_and_goal": (m in adj[a]) and (b in adj[m]),
        "goal_edge_has_evidence": bool(g_ev[0] or g_ev[1]),
        "node_names_match_graph": all(nodes_t[str(i)]["name"] == nodes[i][0] for i in map(int, nodes_t.keys())),
        "ev_payload_matches_snapshot": payload_ok,
        "ev_payload_notes": payload_notes[:5],
        "no_fake_distractors": not any(nm in ("컴포즈커피", "스타벅스", "투썸") for nm in [nodes_t[str(i)]["name"] for i in neighbor_ids]),
        "week_text": tut_file["week_text"],
        "all_ev_have_genrank_links": all(
            all(v["url"].startswith(GENRANK + "/c/") for v in e["cat_links"]) and
            all(v["url"].startswith(GENRANK + "/e/") for v in e["brand_links"]) and
            all(q["url"].startswith(GENRANK + "/q/") for q in e["questions"]) and
            e["week"] == WEEK_TEXT
            for e in tut_file["ev"].values()),
    }
    dist = {a: 0}
    dq = deque([a])
    while dq:
        x = dq.popleft()
        for y in adj[x]:
            if y not in dist:
                dist[y] = dist[x] + 1
                dq.append(y)
    report["tutorial_data_check"]["start_goal_bfs_distance"] = dist.get(b)

    # ---------- static HTML checks + raw middle-dot scan ----------
    idx_html = fetch(urljoin(base, "index.html"))
    p02_html = fetch(urljoin(base, "puzzles/p02/index.html"))
    p01_html = fetch(urljoin(base, "puzzles/p01/index.html"))
    about_html = fetch(urljoin(base, "about/index.html"))
    facts_html = fetch(urljoin(base, "facts/index.html"))
    appjs_txt = open(os.path.join(ROOT, "docs", "assets", "app.js"), encoding="utf-8").read()
    report["static_html"] = {
        "index_has_tutorial": 'id="tutorial"' in idx_html,
        "index_has_tut_data": 'id="tut-data"' in idx_html,
        "index_has_open_button": 'data-action="open-tutorial"' in idx_html,
        "index_has_tut_start": "이케아" in idx_html,
        "index_has_no_data_correct": "data-correct" not in idx_html,
        "index_has_new_hero": "AI가 한 답변에서 함께 언급한 단어로 목표까지 건너가세요" in idx_html,
        "index_has_caution": "참고: AI가 실제로 한 답변에 함께 언급한 단어를 연결해서, 예상 밖의 분야로 이어질 수 있어요." in idx_html,
        "index_has_ikea_example": "700원 소프트 콘 덕분에 가구 브랜드 이케아가" in idx_html,
        "p02_has_tutorial": 'id="tutorial"' in p02_html,
        "p01_has_move_limit": ("남은 이동 6칸" in p01_html and "현재 0 / 최대 6칸" in p01_html and "최단 4칸" in p01_html),
        "p01_has_gameover_text": ("아쉽지만 이동 횟수를 다 썼어요" in appjs_txt),
        "appjs_has_new_badges": ("AI 답변에 함께 언급" in appjs_txt and "같은 출처 사이트 인용 (" in appjs_txt and "GenRank 질문 분야" in appjs_txt),
        "no_upjong_in_appjs": "업종" not in appjs_txt,
        "no_upjong_in_pages": all("업종" not in x for x in (idx_html, p02_html, p01_html, about_html, facts_html)),
    }
    docs_root = os.path.join(ROOT, "docs")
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

    report["http_index"] = http_status(base)
    json.dump(report, open(os.path.join(out, "verify_report.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items() if k not in ("shots", "tutorial", "game", "move_limit", "tutorial_data_check")}, ensure_ascii=False, indent=1))
    print("TUTORIAL:", json.dumps(report["tutorial"], ensure_ascii=False, indent=1))
    print("GAME:", json.dumps(report["game"], ensure_ascii=False, indent=1))
    print("MOVE_LIMIT:", json.dumps(report["move_limit"], ensure_ascii=False, indent=1))
    print("TUT_DATA:", json.dumps(report["tutorial_data_check"], ensure_ascii=False, indent=1))
    print("console_errors:", report["console_errors"][:5])
    print("page_errors:", report["page_errors"][:5])
    print("failed_requests:", report["failed_requests"][:5])
    print("overflow:", report["overflow"][:5])
    print("links_broken:", report["links_broken"][:10])
    print("small_touch_targets:", report.get("small_touch_targets", [])[:10], "hop:", report.get("small_touch_targets_hop", [])[:10])
    print("middle_dot_pages:", report["middle_dot_pages"])
    print("middle_dot_raw_files:", report["middle_dot_raw_files"])
    print("upjong_pages:", report["upjong_pages"])
    print("upjong_raw_files:", report["upjong_raw_files"])
    print("badge_checks:", json.dumps(report["badge_checks"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
