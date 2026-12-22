#!/usr/bin/env python3
"""Playwright verification for AI 꼬리물기 (wikipedia-race pathfinding edition).

Usage:
  python3 scripts/verify_site.py <base_url> <out_dir>

Checks:
  - BFS validation: all 18 puzzles are playable pathfinding puzzles on graph.json + evidence.json
  - first visit (empty localStorage): tutorial modal appears on / and /puzzles/pXX/
  - tutorial: 3 rules, only REAL neighbors of 맘스터치, NO fake options / no data-correct / no "틀렸",
    real evidence card after a hop, back button, 2-hop arrival "성공! 2칸 만에 도착 (최단 2칸)"
  - "오늘의 퍼즐 시작하기" closes it, localStorage acp.v2.tutorial = 1, reload does not show it again
  - "놀이 방법" reopens it; Escape / backdrop / 건너뛰기 close it
  - tutorial fits the viewport without scrolling, touch targets >= 44px
  - main game: 출발 → 목표, 현재 이동 N칸 / 최단 K칸, 뒤로가기 (한 칸),
    neighbor search / kind filter / sort / 더 보기 toggle, only real neighbors shown
  - hop evidence card: 같은 AI 답변 / model / question / quote / GenRank c,e,q links + 측정 주
  - result: "성공! N칸 만에 도착 (최단 K칸)", step cards with GenRank links, 최단 경로 보기 when longer,
    결과 공유 (텍스트 복사) = "AI 꼬리물기 #1 / 맘스터치→LG전자 4/4칸"
  - no console errors / page errors / failed requests
  - no horizontal overflow at 390x844
  - no middle dot (·) in UI copy (GenRank quotes are exempt)
  - internal link check (href/src) and HTTP status for every page
  - screenshots: desktop_tutorial.png, desktop_play_hop.png, desktop_result.png, mobile_play_hop.png (+ extras)
"""
import json
import os
import re
import sys
import time
import urllib.request
from collections import deque
from urllib.parse import urljoin, quote

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
GENRANK = "https://www.genrank.com/ko-kr"
WEEK_TEXT = "2026-52주 (2026-12-20)"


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
        ev_detail = []
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            key = "%d-%d" % (min(a, b), max(a, b))
            ev = evidence["e"].get(key) or [[], []]
            has_ev = bool(ev[0] or ev[1]) and kind.get((min(a, b), max(a, b))) in (1, 2, 3)
            if not has_ev:
                ev_ok = False
            ev_detail.append({"key": key, "kind": kind.get((min(a, b), max(a, b))), "a": len(ev[0]), "b": len(ev[1])})
        ok = (d == pz["steps"] and path[0] == s and path[-1] == t and path_edges and ev_ok)
        all_ok = all_ok and ok
        results.append({
            "id": pz["id"], "pair": pz["start_name"] + "→" + pz["end_name"],
            "steps": pz["steps"], "bfs": d, "path_edges_ok": path_edges,
            "evidence_ok": ev_ok, "ok": ok
        })
    return {"all_ok": all_ok, "count": len(results), "puzzles": results}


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
    id_of = {}
    for i, n in enumerate(nodes):
        id_of.setdefault(n[0], i)
    adj = {i: set() for i in range(len(nodes))}
    edge_kind = {}
    for a, b, k in graph["edges"]:
        adj[a].add(b)
        adj[b].add(a)
        edge_kind[(min(a, b), max(a, b))] = k
    print("puzzle:", p01["id"], " -> ".join(path_names), "steps", p01["steps"])

    report = {
        "base": base, "bfs_validation": bfs_validate(puzzles, graph, evidence),
        "console_errors": [], "page_errors": [], "failed_requests": [],
        "overflow": [], "links_checked": 0, "links_broken": [], "shots": [],
        "tutorial": {}, "tutorial_data_check": {}, "game": {}, "static_html": {},
        "middle_dot_pages": [], "middle_dot_raw_files": [],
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

    # middle dot in our own UI copy only (GenRank quotes / titles are external text)
    def dot_in_chrome(page, tag):
        res = page.evaluate("""() => {
            const skipSel = 'script, style, blockquote, .ev, .tut-ev, .last-ev, .ev-q, .ev-url';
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
            time.sleep(0.15)
        sel = '#neighbors .neighbor[data-name="%s"]' % name.replace('"', '\\"')
        page.wait_for_selector(sel, timeout=10000)
        page.click(sel)
        time.sleep(0.25)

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
        t["desktop_flag_before"] = page.evaluate("() => localStorage.getItem('acp.v2.tutorial')")
        t["desktop_old_flag_before"] = page.evaluate("() => localStorage.getItem('acp.v1.tutorial')")
        t["desktop_rules"] = page.locator("#tutorial .tut-rules li").all_inner_texts()
        t["desktop_endpoints_text"] = page.inner_text("#tutorial .tut-endpoints")
        t["desktop_initial_options"] = page.locator("#tutorial .tut-opt").all_inner_texts()
        t["desktop_initial_option_nodes"] = page.evaluate("""() => Array.from(document.querySelectorAll('#tutorial .tut-opt')).map(b => parseInt(b.getAttribute('data-tut-node'), 10))""")
        t["desktop_has_data_correct"] = page.locator("#tutorial [data-correct]").count()
        t["desktop_has_tut_result_before"] = page.locator("#tut-result").is_visible()
        t["desktop_fit_initial"] = tut_fit(page)
        t["desktop_targets"] = tut_targets(page)
        t["desktop_overflow_tutorial"] = overflow(page, "desktop-tutorial-initial")
        dot_in_chrome(page, "desktop-tutorial-initial")
        f = os.path.join(out, "desktop_tut_01_initial.png")
        page.screenshot(path=f); report["shots"].append(f)
        f = os.path.join(out, "desktop_tutorial.png")
        page.screenshot(path=f); report["shots"].append(f)

        # real tutorial data embedded in the page matches docs/data/tutorial.json
        emb = page.evaluate("""() => { const el = document.getElementById('tut-data'); return el ? JSON.parse(el.textContent) : null; }""")
        t["embedded_data_matches_json"] = emb == tut_file
        start_id = tut_file["start"]
        goal_id = tut_file["goal"]
        mid_id = tut_file["adj"][str(start_id)][0]

        # click a non-path real neighbor (bhc) -> moves, evidence shows, no "wrong" wording
        other_id = [i for i in tut_file["adj"][str(start_id)] if i != mid_id][0]
        other_name = tut_file["nodes"][str(other_id)]["name"]
        t["desktop_other_neighbor"] = other_name
        page.click('#tutorial [data-tut-node="%d"]' % other_id)
        time.sleep(0.2)
        t["desktop_other_path"] = page.inner_text("#tut-path")
        t["desktop_other_ev_visible"] = page.locator("#tut-ev").is_visible()
        t["desktop_other_ev_text"] = page.inner_text("#tut-ev")[:300]
        t["desktop_other_msg"] = page.inner_text("#tut-msg")
        t["desktop_other_back_visible"] = page.locator('#tutorial [data-tut="back"]').is_visible()
        t["desktop_tut_has_wrong_word"] = ("틀렸" in page.inner_text("#tutorial")) or ("오답" in page.inner_text("#tutorial"))
        t["desktop_other_overflow"] = overflow(page, "desktop-tutorial-other")
        t["desktop_other_fit"] = tut_fit(page)
        # back to start
        page.click('#tutorial [data-tut="back"]')
        time.sleep(0.2)
        t["desktop_back_path"] = page.inner_text("#tut-path")
        t["desktop_back_options"] = page.locator("#tutorial .tut-opt").count()

        # follow the real path: 맘스터치 -> 메가커피 -> illy
        page.click('#tutorial [data-tut-node="%d"]' % mid_id)
        time.sleep(0.2)
        t["desktop_mid_path"] = page.inner_text("#tut-path")
        t["desktop_mid_ev_visible"] = page.locator("#tut-ev").is_visible()
        t["desktop_mid_ev_text"] = page.inner_text("#tut-ev")
        t["desktop_mid_ev_links"] = page.evaluate("""() => {
            const ev = document.querySelector('#tut-ev');
            return {
                e: ev.querySelectorAll('a[href*="/ko-kr/e/"]').length,
                c: ev.querySelectorAll('a[href*="/ko-kr/c/"]').length,
                q: ev.querySelectorAll('a[href*="/ko-kr/q/"]').length,
                genrank: ev.querySelectorAll('a[href^="https://www.genrank.com/ko-kr/"]').length,
                week: ev.innerText.includes('2026-52주 (2026-12-20)')
            };
        }""")
        t["desktop_mid_target_options"] = page.locator("#tutorial .tut-opt.is-target").all_inner_texts()
        t["desktop_mid_msg"] = page.inner_text("#tut-msg")
        t["desktop_mid_overflow"] = overflow(page, "desktop-tutorial-mid")
        t["desktop_mid_fit"] = tut_fit(page)
        dot_in_chrome(page, "desktop-tutorial-mid")
        f = os.path.join(out, "desktop_tutorial_hop.png")
        page.screenshot(path=f); report["shots"].append(f)

        # goal -> success
        page.click('#tutorial [data-tut-node="%d"]' % goal_id)
        time.sleep(0.2)
        t["desktop_success_text"] = page.inner_text("#tut-result")
        t["desktop_success_options_hidden"] = page.locator("#tut-options").is_hidden()
        t["desktop_success_ev_visible"] = page.locator("#tut-ev").is_visible()
        t["desktop_success_fit"] = tut_fit(page)
        t["desktop_success_overflow"] = overflow(page, "desktop-tutorial-done")
        f = os.path.join(out, "desktop_tut_02_done.png")
        page.screenshot(path=f); report["shots"].append(f)

        # CTA closes and saves flag
        t["desktop_cta_label"] = page.inner_text('#tutorial [data-tut="start"]')
        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_start"] = page.locator("#tutorial").is_hidden()
        t["desktop_flag_after"] = page.evaluate("() => localStorage.getItem('acp.v2.tutorial')")

        # reload -> not shown again
        page.reload(wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["desktop_hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        t["desktop_flag_after_reload"] = page.evaluate("() => localStorage.getItem('acp.v2.tutorial')")

        # reopen with 놀이 방법 button -> resets to start
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        t["desktop_reopened_by_button"] = page.locator("#tutorial").is_visible()
        t["desktop_reopen_reset"] = page.evaluate("""() => ({
            path: document.querySelector('#tut-path').textContent.trim(),
            options: document.querySelectorAll('#tutorial .tut-opt').length,
            resultHidden: document.querySelector('#tut-result').hidden,
            evHidden: document.querySelector('#tut-ev').hidden,
            skipLabel: document.querySelector('#tutorial [data-tut=skip]').textContent.trim()
        })""")
        page.keyboard.press("Escape")
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_escape"] = page.locator("#tutorial").is_hidden()

        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        page.mouse.click(10, 10)
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_backdrop"] = page.locator("#tutorial").is_hidden()

        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        page.locator('#tutorial [data-tut="skip"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_skip"] = page.locator("#tutorial").is_hidden()

        # ================= desktop game flow (p01) =================
        g = report["game"]
        time.sleep(0.3)
        page.evaluate("window.scrollTo(0, 0)")
        overflow(page, "desktop-start")
        dot_in_chrome(page, "desktop-home")
        g["endpoint_labels"] = page.evaluate("""() => ({
            start: document.querySelector('.endpoint.start .ep-label').textContent.trim(),
            end: document.querySelector('.endpoint.end .ep-label').textContent.trim(),
            startName: document.querySelector('.endpoint.start .ep-name').textContent.trim(),
            endName: document.querySelector('.endpoint.end .ep-name').textContent.trim(),
            progress: document.querySelector('#ep-progress').textContent.trim(),
            optimal: document.querySelector('#ep-optimal').textContent.trim()
        })""")
        g["undo_label"] = page.inner_text('[data-action="undo"]')
        g["undo_disabled_initial"] = page.locator('[data-action="undo"]').is_disabled()
        g["guide_text"] = page.inner_text(".board-guide")
        g["tools_count_initial"] = page.inner_text("#tools-count")
        init_nb = neighbor_names(page)
        g["initial_shown_count"] = len(init_nb)
        g["initial_all_real_neighbors"] = all(x["node"] in adj[p01["start"]] for x in init_nb)
        g["initial_has_more_button"] = page.inner_text("#nv-more-wrap") if page.locator("#nv-more-wrap .nv-more").count() else ""
        f = os.path.join(out, "desktop_01_start.png")
        page.screenshot(path=f); report["shots"].append(f)

        # 더 보기 toggle
        if page.locator("#nv-more-wrap .nv-more").count():
            page.click("#nv-more-wrap .nv-more")
            time.sleep(0.15)
            g["more_shown_count"] = len(neighbor_names(page))
            g["more_all_real_neighbors"] = all(x["node"] in adj[p01["start"]] for x in neighbor_names(page))
            g["more_button_after"] = page.inner_text("#nv-more-wrap .nv-more")
            page.click("#nv-more-wrap .nv-more")
            time.sleep(0.15)
            g["more_collapsed_count"] = len(neighbor_names(page))

        # kind filter 같은 출처
        page.click('.nv-kind[data-kind="b"]')
        time.sleep(0.15)
        nb_b = neighbor_names(page)
        g["filter_b_count"] = len(nb_b)
        g["filter_b_all_source_edges"] = len(nb_b) > 0 and all(x["kind"] & 2 for x in nb_b)
        page.click('.nv-kind[data-kind="a"]')
        time.sleep(0.15)
        nb_a = neighbor_names(page)
        g["filter_a_all_answer_edges"] = len(nb_a) > 0 and all(x["kind"] & 1 for x in nb_a)
        page.click('.nv-kind[data-kind="all"]')
        time.sleep(0.15)

        # sort 가나다순
        page.click("#nv-sort")
        time.sleep(0.15)
        g["sort_label_name"] = page.inner_text("#nv-sort")
        names_sorted = [x["name"] for x in neighbor_names(page)]
        g["sort_name_sorted"] = names_sorted == sorted(names_sorted, key=lambda s: s.lower()) or len(names_sorted) <= 1
        page.click("#nv-sort")
        time.sleep(0.15)
        g["sort_label_strength"] = page.inner_text("#nv-sort")

        # search filter
        page.fill("#nb-search", "메가")
        time.sleep(0.2)
        nb_q = neighbor_names(page)
        g["search_count"] = len(nb_q)
        g["search_result_names"] = [x["name"] for x in nb_q]
        g["search_tools_count"] = page.inner_text("#tools-count")
        page.fill("#nb-search", "")
        time.sleep(0.2)
        g["search_cleared_count"] = len(neighbor_names(page))

        # hop 1: 맘스터치 -> 메가커피 (evidence card appears immediately)
        click_neighbor(page, path_names[1])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.2)
        g["hop1_endpoint_progress"] = page.inner_text("#ep-progress")
        g["hop1_endpoint_optimal"] = page.inner_text("#ep-optimal")
        g["hop1_pathbar"] = page.inner_text(".pathbar")
        g["hop1_last_ev_text"] = page.inner_text("#last-ev")
        g["hop1_last_ev_links"] = page.evaluate("""() => {
            const ev = document.querySelector('#last-ev');
            return {
                e: ev.querySelectorAll('a[href*="/ko-kr/e/"]').length,
                c: ev.querySelectorAll('a[href*="/ko-kr/c/"]').length,
                q: ev.querySelectorAll('a[href*="/ko-kr/q/"]').length,
                week: ev.innerText.includes('2026-52주 (2026-12-20)')
            };
        }""")
        g["hop1_undo_enabled"] = not page.locator('[data-action="undo"]').is_disabled()
        g["hop1_neighbors_count"] = page.inner_text("#tools-count")
        scroll_to_game(page)
        overflow(page, "desktop-hop1")
        dot_in_chrome(page, "desktop-hop1")
        f = os.path.join(out, "desktop_play_hop.png")
        page.screenshot(path=f); report["shots"].append(f)

        # undo -> back to start, last-ev gone; then hop again
        page.click('[data-action="undo"]')
        time.sleep(0.2)
        g["undo_progress"] = page.inner_text("#ep-progress")
        g["undo_last_ev_count"] = page.locator("#last-ev").count()
        click_neighbor(page, path_names[1])
        page.wait_for_selector(".last-ev", timeout=5000)

        # remaining hops along the verified path
        for i, nm in enumerate(path_names[2:], start=1):
            click_neighbor(page, nm)
            if nm != p01["end_name"]:
                page.wait_for_selector(".last-ev", timeout=5000)
                if nm == path_names[-2]:
                    g["pre_goal_target_neighbors"] = page.locator("#neighbors .neighbor.is-target").all_inner_texts()
                    g["pre_goal_progress"] = page.inner_text("#ep-progress")
        page.wait_for_selector("#result-title", timeout=20000)
        page.wait_for_selector(".result .step-card", timeout=20000)
        page.wait_for_selector(".result .ev-a, .result .ev-b", timeout=20000)
        time.sleep(0.4)
        g["result_title"] = page.inner_text("#result-title")
        g["result_meta"] = page.inner_text(".result-meta")
        g["result_badge"] = page.inner_text(".result-badge")
        g["result_endpoints"] = page.evaluate("""() => ({
            progress: document.querySelector('#ep-progress').textContent.trim(),
            optimal: document.querySelector('#ep-optimal').textContent.trim()
        })""")
        g["step_cards"] = page.locator(".step-card").count()
        g["evidence_blocks"] = page.locator(".result .ev").count()
        g["share_button_label"] = page.inner_text('[data-action="copy-result"]')
        g["copy_text"] = page.inner_text("#copy-text")
        g["alt_path_count_when_optimal"] = page.locator("#alt-path").count()
        g["step_links"] = page.evaluate("""() => Array.from(document.querySelectorAll('.step-card')).map(c => {
            const l = c.querySelector('.step-links');
            return {
                e: l.querySelectorAll('a[href*="/ko-kr/e/"]').length,
                c: l.querySelectorAll('a[href*="/ko-kr/c/"]').length,
                q: l.querySelectorAll('a[href*="/ko-kr/q/"]').length,
                week: l.innerText.includes('2026-52주 (2026-12-20)')
            };
        })""")
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        page.evaluate("window.scrollBy(0, -70)")
        time.sleep(0.25)
        overflow(page, "desktop-result")
        dot_in_chrome(page, "desktop-result")
        f = os.path.join(out, "desktop_result.png")
        page.screenshot(path=f); report["shots"].append(f)
        f = os.path.join(out, "desktop_result_full.png")
        page.screenshot(path=f, full_page=True); report["shots"].append(f)

        # ================= desktop longer path (p15 링크드인 → 뽐뿌) -> 최단 경로 보기 =================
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
                g["longer_path_alt_summary"] = page.inner_text("#alt-path summary")
                page.click("#alt-path summary")
                time.sleep(0.2)
                g["longer_path_alt_open"] = page.evaluate("() => document.querySelector('#alt-path').open")
                g["longer_path_alt_steps"] = page.locator("#alt-path .step-card").count()
                page.evaluate("document.querySelector('#alt-path').scrollIntoView({block:'start'})")
                time.sleep(0.2)
                f = os.path.join(out, "desktop_p15_longer.png")
                page.screenshot(path=f); report["shots"].append(f)

        # ================= puzzle page p02, free mode =================
        page.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        t["puzzle_page_no_auto_after_seen"] = page.locator("#tutorial").is_hidden()
        overflow(page, "desktop-p02")
        f = os.path.join(out, "desktop_04_puzzle_page.png")
        page.screenshot(path=f); report["shots"].append(f)
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        t["puzzle_page_reopened_by_button"] = page.locator("#tutorial").is_visible()
        t["puzzle_page_cta_label"] = page.inner_text('#tutorial [data-tut="start"]')
        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)

        page.click('[data-action="giveup"]')
        page.wait_for_selector(".result", timeout=10000)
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
        f = os.path.join(out, "desktop_05_free_mode.png")
        page.screenshot(path=f); report["shots"].append(f)
        ctx.close()

        # ================= desktop fresh context: /puzzles/p02/ first visit =================
        ctx_f = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        pf = ctx_f.new_page()
        attach(pf, "desktop-fresh-puzzle")
        pf.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        pf.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        pf.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        t["puzzle_page_first_visit_visible"] = pf.locator("#tutorial").is_visible()
        t["puzzle_page_flag_before"] = pf.evaluate("() => localStorage.getItem('acp.v2.tutorial')")
        t["puzzle_page_cta_first_visit"] = pf.inner_text('#tutorial [data-tut="start"]')
        pf.locator('#tutorial [data-tut="skip"]').click()
        pf.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        pf.reload(wait_until="networkidle")
        pf.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["puzzle_page_hidden_after_reload"] = pf.locator("#tutorial").is_hidden()
        dot_in_chrome(pf, "desktop-fresh-puzzle")
        ctx_f.close()

        # ================= mobile (fresh localStorage) =================
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "mobile")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["mobile_first_visit_visible"] = page.locator("#tutorial").is_visible()
        t["mobile_overflow_tutorial_initial"] = overflow(page, "mobile-tutorial-initial")
        t["mobile_fit_initial"] = tut_fit(page)
        t["mobile_targets_initial"] = tut_targets(page)
        dot_in_chrome(page, "mobile-tutorial-initial")
        f = os.path.join(out, "mobile_tut_01_initial.png")
        page.screenshot(path=f); report["shots"].append(f)

        page.click('#tutorial [data-tut-node="%d"]' % mid_id)
        time.sleep(0.2)
        t["mobile_mid_path"] = page.inner_text("#tut-path")
        t["mobile_mid_ev_visible"] = page.locator("#tut-ev").is_visible()
        t["mobile_mid_overflow"] = overflow(page, "mobile-tutorial-mid")
        t["mobile_mid_fit"] = tut_fit(page)
        t["mobile_mid_targets"] = tut_targets(page)
        dot_in_chrome(page, "mobile-tutorial-mid")
        page.click('#tutorial [data-tut-node="%d"]' % goal_id)
        time.sleep(0.2)
        t["mobile_success_text"] = page.inner_text("#tut-result")
        t["mobile_success_overflow"] = overflow(page, "mobile-tutorial-done")
        t["mobile_success_fit"] = tut_fit(page)
        f = os.path.join(out, "mobile_tut_02_done.png")
        page.screenshot(path=f); report["shots"].append(f)

        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["mobile_closed_by_start"] = page.locator("#tutorial").is_hidden()
        t["mobile_flag_after"] = page.evaluate("() => localStorage.getItem('acp.v2.tutorial')")

        page.reload(wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        time.sleep(0.4)
        t["mobile_hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        page.evaluate("window.scrollTo(0, 0)")
        overflow(page, "mobile-start")
        dot_in_chrome(page, "mobile-home")
        f = os.path.join(out, "mobile_01_start.png")
        page.screenshot(path=f); report["shots"].append(f)

        # mobile play hop
        click_neighbor(page, path_names[1])
        page.wait_for_selector(".last-ev", timeout=5000)
        time.sleep(0.2)
        g["mobile_hop1_progress"] = page.inner_text("#ep-progress")
        g["mobile_hop1_last_ev_visible"] = page.locator("#last-ev").is_visible()
        scroll_to_game(page)
        overflow(page, "mobile-play-hop")
        dot_in_chrome(page, "mobile-play-hop")
        f = os.path.join(out, "mobile_play_hop.png")
        page.screenshot(path=f); report["shots"].append(f)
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
        page.screenshot(path=f); report["shots"].append(f)
        f = os.path.join(out, "mobile_result_full.png")
        page.screenshot(path=f, full_page=True); report["shots"].append(f)

        for rel, nm in (("facts/index.html", "mobile_04_facts.png"), ("about/index.html", "mobile_05_about.png"),
                        ("puzzles/index.html", "mobile_06_puzzle_list.png"), ("puzzles/p01/index.html", "mobile_07_puzzle_p01.png")):
            page.goto(base + rel, wait_until="networkidle")
            time.sleep(0.3)
            overflow(page, "mobile-" + rel)
            dot_in_chrome(page, "mobile-" + rel)
            f = os.path.join(out, nm)
            page.screenshot(path=f); report["shots"].append(f)

        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor[data-node]", timeout=20000)
        small = touch_targets(page)
        report["small_touch_targets"] = small[:15]
        report["small_touch_count"] = len(small)
        ctx.close()
        browser.close()

    # ---------- tutorial data check against the real snapshot ----------
    nodes_t = tut_file["nodes"]
    a = tut_file["start"]
    b = tut_file["goal"]
    tkeys = list(tut_file["adj"].keys())
    neighbor_ids = tut_file["adj"][str(a)]
    real_neighbors = all(i in adj[a] for i in neighbor_ids)
    ev_edges_ok = True
    for i in neighbor_ids:
        key = "%d-%d" % (min(a, i), max(a, i))
        ev = evidence["e"].get(key) or [[], []]
        if key not in tut_file["ev"] or not (ev[0] or ev[1]):
            ev_edges_ok = False
    mid_id = tut_file["adj"][str(a)][0]
    gkey = "%d-%d" % (min(mid_id, b), max(mid_id, b))
    g_ev = evidence["e"].get(gkey) or [[], []]
    snippets_norm = [re.sub(r"\[\d+\]", "", s).strip() for s in evidence["snippets"]]
    reported_quotes_ok = all(
        (not e.get("quote")) or e["quote"].rstrip("…") in " ".join(snippets_norm) or any(e["quote"].rstrip("…") in s for s in snippets_norm)
        for e in tut_file["ev"].values())
    report["tutorial_data_check"] = {
        "start": nodes_t[str(a)]["name"], "goal": nodes_t[str(b)]["name"], "optimal": tut_file["optimal"],
        "neighbor_names": [nodes_t[str(i)]["name"] for i in neighbor_ids],
        "neighbor_count": len(neighbor_ids),
        "neighbors_are_real_edges": real_neighbors,
        "neighbor_edges_have_evidence": ev_edges_ok,
        "start_goal_not_adjacent": b not in adj[a],
        "goal_adjacent_to_mid": b in adj[tut_file["adj"][str(a)][0]],
        "goal_edge_has_evidence": bool(g_ev[0] or g_ev[1]),
        "node_names_match_graph": all(nodes_t[str(i)]["name"] == nodes[i][0] for i in map(int, nodes_t.keys())),
        "quotes_match_snippets": reported_quotes_ok,
        "no_fake_distractors": not any(nm in ("컴포즈커피", "스타벅스", "투썸") for nm in [nodes_t[str(i)]["name"] for i in neighbor_ids]),
        "week_text": tut_file["week_text"],
        "all_ev_have_genrank_links": all(all(v["url"].startswith(GENRANK + "/c/") for v in e["cat_links"]) and
                                          all(v["url"].startswith(GENRANK + "/e/") for v in e["brand_links"]) and
                                          e["question_url"].startswith(GENRANK + "/q/") and e["week"] == WEEK_TEXT
                                          for e in tut_file["ev"].values()),
    }
    # BFS distance for tutorial pair
    dstart = deque([a])
    dist = {a: 0}
    while dstart:
        x = dstart.popleft()
        for y in adj[x]:
            if y not in dist:
                dist[y] = dist[x] + 1
                dstart.append(y)
    report["tutorial_data_check"]["start_goal_bfs_distance"] = dist.get(b)

    # ---------- static HTML checks + raw middle-dot scan ----------
    idx_html = fetch(urljoin(base, "index.html"))
    p02_html = fetch(urljoin(base, "puzzles/p02/index.html"))
    p01_html = fetch(urljoin(base, "puzzles/p01/index.html"))
    report["static_html"] = {
        "index_has_tutorial": 'id="tutorial"' in idx_html,
        "index_has_tut_data": 'id="tut-data"' in idx_html,
        "index_has_open_button": "data-action=\"open-tutorial\"" in idx_html,
        "index_has_guide": "지금 단어에 실제로 연결된 이웃만 보여 줍니다" in idx_html,
        "index_has_no_data_correct": "data-correct" not in idx_html,
        "index_tutorial_has_no_fake_options": not any(nm in idx_html.split('id="tutorial"')[1][:6000] for nm in ("컴포즈커피", "스타벅스", "투썸")) if 'id="tutorial"' in idx_html else False,
        "p02_has_tutorial": 'id="tutorial"' in p02_html,
        "p02_has_open_button": "data-action=\"open-tutorial\"" in p02_html,
        "p02_has_guide": "지금 단어에 실제로 연결된 이웃만 보여 줍니다" in p02_html,
        "p01_has_endpoints": ("출발" in p01_html and "목표" in p01_html and "현재 이동 0칸" in p01_html and "최단 4칸" in p01_html),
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
                if "·" in txt:
                    report["middle_dot_raw_files"].append(os.path.relpath(p, ROOT))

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
        for m in re.finditer(r'(?:href|src)="([^"]+)"', html):
            h = m.group(1)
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
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items() if k not in ("shots", "tutorial", "game")}, ensure_ascii=False, indent=1))
    print("TUTORIAL:", json.dumps(report["tutorial"], ensure_ascii=False, indent=1))
    print("GAME:", json.dumps(report["game"], ensure_ascii=False, indent=1))
    print("console_errors:", report["console_errors"][:5])
    print("page_errors:", report["page_errors"][:5])
    print("failed_requests:", report["failed_requests"][:5])
    print("overflow:", report["overflow"][:5])
    print("links_broken:", report["links_broken"][:10])
    print("small_touch_targets:", report.get("small_touch_targets", [])[:10], "hop:", report.get("small_touch_targets_hop", [])[:10])
    print("middle_dot_pages:", report["middle_dot_pages"])
    print("middle_dot_raw_files:", report["middle_dot_raw_files"])


if __name__ == "__main__":
    main()
