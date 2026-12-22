#!/usr/bin/env python3
"""Playwright verification for AI 꼬리물기.

Usage:
  python3 scripts/verify_site.py <base_url> <out_dir>

Checks at 1280x800 and 390x844:
  - first visit (empty localStorage): tutorial modal appears on / and /puzzles/pXX/
  - tutorial: wrong option feedback, correct option -> "이런 식으로 1단계씩 이어집니다!" + real evidence
  - "오늘의 퍼즐 시작하기" closes it, reload does not show it again, localStorage flag saved
  - "놀이 방법" button reopens it; Escape / backdrop / 건너뛰기 close it
  - tutorial fits the viewport without scrolling, buttons are >= 44px tall
  - first screen loads, no console errors / page errors / failed requests
  - no horizontal overflow (375/390 mobile)
  - one-line guide above the neighbor list is rendered in game and present in static HTML
  - no middle dot (·) in rendered pages or in generated HTML / JS / CSS
  - tutorial pair is a real edge in data/graph.json with evidence in data/evidence.json
  - plays the first puzzle along its verified path, reaches the result with evidence
  - screenshots: tutorial desktop/mobile, desktop start / playing / result, mobile start / playing / result
  - internal link check (href/src) and HTTP status for every page
"""
import json
import os
import re
import sys
import time
import urllib.request
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def http_status(url):
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "verify/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status
    except Exception as e:
        code = getattr(e, "code", None)
        return code or 0


def main():
    base = sys.argv[1].rstrip("/") + "/"
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)

    puzzles = json.load(open(os.path.join(DATA, "puzzles.json")))
    p01 = puzzles["puzzles"][0]
    path_names = p01["path_names"]
    print("puzzle:", p01["id"], " -> ".join(path_names), "steps", p01["steps"])

    report = {"base": base, "console_errors": [], "page_errors": [], "failed_requests": [],
              "overflow": [], "links_checked": 0, "links_broken": [], "shots": [],
              "tutorial": {}, "tutorial_data_check": {}, "static_html": {},
              "guide_text": {}, "middle_dot_pages": [], "middle_dot_raw_files": []}

    def attach(page, tag):
        page.on("console", lambda m: report["console_errors"].append({"tag": tag, "type": m.type, "text": m.text}) if m.type == "error" else None)
        page.on("pageerror", lambda e: report["page_errors"].append({"tag": tag, "text": str(e)}))
        page.on("requestfailed", lambda r: report["failed_requests"].append({"tag": tag, "url": r.url, "err": r.failure}))

    def overflow(page, tag):
        res = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, iw: window.innerWidth})")
        if res["sw"] > res["cw"] + 1:
            report["overflow"].append({"tag": tag, **res})
        return res

    def check_dot(page, tag):
        try:
            has = page.evaluate("() => document.body.innerText.indexOf('\\u00b7') !== -1")
        except Exception:
            has = False
        if has:
            report["middle_dot_pages"].append(tag)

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

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ---------- desktop (fresh localStorage) ----------
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "desktop")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        time.sleep(0.4)

        t = report["tutorial"]
        t["desktop_first_visit_visible"] = page.locator("#tutorial").is_visible()
        t["desktop_flag_before"] = page.evaluate("() => localStorage.getItem('acp.v1.tutorial')")
        t["desktop_initial_text"] = page.inner_text("#tutorial")
        t["desktop_options"] = page.locator("#tutorial .tut-opt").all_inner_texts()
        t["desktop_result_hidden_before"] = page.locator("#tut-result").is_hidden()
        t["desktop_fit_initial"] = tut_fit(page)
        t["desktop_targets"] = tut_targets(page)
        check_dot(page, "desktop-tutorial-initial")
        f = os.path.join(out, "desktop_tut_01_initial.png")
        page.screenshot(path=f); report["shots"].append(f)

        # wrong option -> inline feedback, disabled
        wrong = page.locator("#tutorial .tut-opt[data-correct='0']").first
        t["desktop_wrong_option"] = wrong.inner_text()
        wrong.click()
        page.wait_for_selector("#tut-wrong:not([hidden])", timeout=3000)
        t["desktop_wrong_text"] = page.inner_text("#tut-wrong")
        t["desktop_wrong_disabled"] = wrong.is_disabled()

        # correct option -> success line + real evidence
        correct = page.locator("#tutorial .tut-opt[data-correct='1']")
        t["desktop_correct_option"] = correct.inner_text()
        correct.click()
        page.wait_for_selector("#tut-result:not([hidden])", timeout=3000)
        time.sleep(0.2)
        t["desktop_success_text"] = page.inner_text("#tut-result .tut-success")
        t["desktop_evidence_text"] = page.inner_text("#tutorial .tut-ev")
        t["desktop_fit_done"] = tut_fit(page)
        t["desktop_overflow_done"] = overflow(page, "desktop-tutorial-done")
        check_dot(page, "desktop-tutorial-done")
        f = os.path.join(out, "desktop_tut_02_done.png")
        page.screenshot(path=f); report["shots"].append(f)

        # CTA closes the modal and saves the flag
        t["desktop_cta_label"] = page.inner_text('#tutorial [data-tut="start"]')
        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_start"] = page.locator("#tutorial").is_hidden()
        t["desktop_flag_after"] = page.evaluate("() => localStorage.getItem('acp.v1.tutorial')")

        # reload -> not shown again
        page.reload(wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        time.sleep(0.5)
        t["desktop_hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        t["desktop_flag_after_reload"] = page.evaluate("() => localStorage.getItem('acp.v1.tutorial')")
        report["guide_text"]["desktop"] = page.inner_text(".board-guide")
        t["desktop_open_btn_box"] = page.locator("[data-action='open-tutorial']").bounding_box()

        # reopen with 놀이 방법 button
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        t["desktop_reopened_by_button"] = page.locator("#tutorial").is_visible()
        t["desktop_reopen_reset"] = page.evaluate("""() => ({
            resultHidden: document.querySelector('#tut-result').hidden,
            enabled: Array.from(document.querySelectorAll('#tutorial .tut-opt')).filter(b => !b.disabled).length,
            skipLabel: document.querySelector('#tutorial [data-tut=skip]').textContent.trim()
        })""")
        f = os.path.join(out, "desktop_tut_03_reopen.png")
        page.screenshot(path=f); report["shots"].append(f)

        # Escape closes
        page.keyboard.press("Escape")
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_escape"] = page.locator("#tutorial").is_hidden()

        # backdrop click closes
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        page.mouse.click(10, 10)
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_backdrop"] = page.locator("#tutorial").is_hidden()

        # 건너뛰기/닫기 closes
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        page.locator('#tutorial [data-tut="skip"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["desktop_closed_by_skip"] = page.locator("#tutorial").is_hidden()

        # ---------- desktop play (existing flow) ----------
        time.sleep(0.3)
        print("desktop overflow:", overflow(page, "desktop-start"))
        check_dot(page, "desktop-home")
        f = os.path.join(out, "desktop_01_start.png")
        page.screenshot(path=f); report["shots"].append(f)

        for i, nm in enumerate(path_names[1:], start=1):
            sel = '#neighbors .neighbor[data-name="%s"]' % nm.replace('"', '\\"')
            page.wait_for_selector(sel, timeout=10000)
            page.click(sel)
            time.sleep(0.35)
            if i == 1:
                print("desktop playing overflow:", overflow(page, "desktop-playing"))
                report["guide_text"]["desktop_playing"] = page.inner_text(".board-guide")
                f = os.path.join(out, "desktop_02_playing.png")
                page.screenshot(path=f); report["shots"].append(f)
        page.wait_for_selector(".result .step-card", timeout=20000)
        page.wait_for_selector(".result .ev-a, .result .ev-b", timeout=20000)
        time.sleep(0.5)
        print("desktop result overflow:", overflow(page, "desktop-result"))
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        page.evaluate("window.scrollBy(0, -72)")
        time.sleep(0.3)
        check_dot(page, "desktop-result")
        f = os.path.join(out, "desktop_03_result.png")
        page.screenshot(path=f); report["shots"].append(f)
        f = os.path.join(out, "desktop_03_result_full.png")
        page.screenshot(path=f, full_page=True); report["shots"].append(f)
        report["result_text"] = page.inner_text("#copy-text")
        report["step_cards"] = page.locator(".step-card").count()
        report["evidence_blocks"] = page.locator(".result .ev").count()
        report["has_next_btn"] = page.locator('[data-action="next"]').count() > 0

        # puzzle page: flag already set -> no auto show; 놀이 방법 reopens
        page.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        t["puzzle_page_no_auto_after_seen"] = page.locator("#tutorial").is_hidden()
        print("desktop p02 overflow:", overflow(page, "desktop-p02"))
        f = os.path.join(out, "desktop_04_puzzle_page.png")
        page.screenshot(path=f); report["shots"].append(f)
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        t["puzzle_page_reopened_by_button"] = page.locator("#tutorial").is_visible()
        t["puzzle_page_cta_label"] = page.inner_text('#tutorial [data-tut="start"]')
        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)

        # free mode picker via giveup -> free
        page.click('[data-action="giveup"]')
        page.wait_for_selector(".result", timeout=20000)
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
        report["free_mode_title"] = page.inner_text("#hero-title")
        f = os.path.join(out, "desktop_05_free_mode.png")
        page.screenshot(path=f); report["shots"].append(f)
        ctx.close()

        # ---------- desktop fresh context: /puzzles/pXX/ first visit ----------
        ctx_f = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        pf = ctx_f.new_page()
        attach(pf, "desktop-fresh-puzzle")
        pf.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        pf.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        pf.wait_for_selector("#neighbors .neighbor", timeout=20000)
        t["puzzle_page_first_visit_visible"] = pf.locator("#tutorial").is_visible()
        t["puzzle_page_flag_before"] = pf.evaluate("() => localStorage.getItem('acp.v1.tutorial')")
        t["puzzle_page_initial_text_head"] = pf.inner_text("#tutorial")[:160]
        t["puzzle_page_cta_first_visit"] = pf.inner_text('#tutorial [data-tut="start"]')
        pf.locator('#tutorial [data-tut="skip"]').click()
        pf.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        pf.reload(wait_until="networkidle")
        pf.wait_for_selector("#neighbors .neighbor", timeout=20000)
        time.sleep(0.4)
        t["puzzle_page_hidden_after_reload"] = pf.locator("#tutorial").is_hidden()
        check_dot(pf, "desktop-fresh-puzzle")
        ctx_f.close()

        # ---------- mobile (fresh localStorage) ----------
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "mobile")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=15000)
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        time.sleep(0.4)
        t["mobile_first_visit_visible"] = page.locator("#tutorial").is_visible()
        t["mobile_overflow_initial"] = overflow(page, "mobile-tutorial-initial")
        t["mobile_fit_initial"] = tut_fit(page)
        t["mobile_targets_initial"] = tut_targets(page)
        check_dot(page, "mobile-tutorial-initial")
        f = os.path.join(out, "mobile_tut_01_initial.png")
        page.screenshot(path=f); report["shots"].append(f)

        page.locator("#tutorial .tut-opt[data-correct='1']").click()
        page.wait_for_selector("#tut-result:not([hidden])", timeout=3000)
        time.sleep(0.2)
        t["mobile_success_text"] = page.inner_text("#tut-result .tut-success")
        t["mobile_evidence_text"] = page.inner_text("#tutorial .tut-ev")
        t["mobile_overflow_done"] = overflow(page, "mobile-tutorial-done")
        t["mobile_fit_done"] = tut_fit(page)
        check_dot(page, "mobile-tutorial-done")
        f = os.path.join(out, "mobile_tut_02_done.png")
        page.screenshot(path=f); report["shots"].append(f)

        page.locator('#tutorial [data-tut="start"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)
        t["mobile_closed_by_start"] = page.locator("#tutorial").is_hidden()
        t["mobile_flag_after"] = page.evaluate("() => localStorage.getItem('acp.v1.tutorial')")

        page.reload(wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        time.sleep(0.5)
        t["mobile_hidden_after_reload"] = page.locator("#tutorial").is_hidden()
        t["mobile_open_btn_box"] = page.locator("[data-action='open-tutorial']").bounding_box()
        report["guide_text"]["mobile"] = page.inner_text(".board-guide")
        print("mobile overflow:", overflow(page, "mobile-start"))
        check_dot(page, "mobile-home")

        # reopen on mobile: overflow + touch targets
        page.click("[data-action='open-tutorial']")
        page.wait_for_selector("#tutorial:not([hidden])", timeout=3000)
        t["mobile_reopened_by_button"] = page.locator("#tutorial").is_visible()
        t["mobile_overflow_reopen"] = overflow(page, "mobile-tutorial-reopen")
        t["mobile_fit_reopen"] = tut_fit(page)
        t["mobile_targets_reopen"] = tut_targets(page)
        page.locator('#tutorial [data-tut="skip"]').click()
        page.wait_for_selector("#tutorial", state="hidden", timeout=3000)

        time.sleep(0.3)
        f = os.path.join(out, "mobile_01_start.png")
        page.screenshot(path=f); report["shots"].append(f)
        for i, nm in enumerate(path_names[1:], start=1):
            sel = '#neighbors .neighbor[data-name="%s"]' % nm.replace('"', '\\"')
            page.wait_for_selector(sel, timeout=10000)
            page.click(sel)
            time.sleep(0.3)
            if i == 1:
                print("mobile playing overflow:", overflow(page, "mobile-playing"))
                f = os.path.join(out, "mobile_02_playing.png")
                page.screenshot(path=f); report["shots"].append(f)
        page.wait_for_selector(".result .step-card", timeout=20000)
        page.wait_for_selector(".result .ev-a, .result .ev-b", timeout=20000)
        time.sleep(0.4)
        print("mobile result overflow:", overflow(page, "mobile-result"))
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        time.sleep(0.3)
        f = os.path.join(out, "mobile_03_result.png")
        page.screenshot(path=f); report["shots"].append(f)
        f = os.path.join(out, "mobile_03_result_full.png")
        page.screenshot(path=f, full_page=True); report["shots"].append(f)

        for rel, nm in (("facts/index.html", "mobile_04_facts.png"), ("about/index.html", "mobile_05_about.png"),
                        ("puzzles/index.html", "mobile_06_puzzle_list.png")):
            page.goto(base + rel, wait_until="networkidle")
            time.sleep(0.3)
            print("mobile", rel, overflow(page, "mobile-" + rel))
            check_dot(page, "mobile-" + rel)
            f = os.path.join(out, nm)
            page.screenshot(path=f); report["shots"].append(f)

        # touch target check on first screen
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        small = page.evaluate("""() => {
            const bad = [];
            document.querySelectorAll('button, a.btn, .nav a, .neighbor').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) return;
                if (r.height < 44 || r.width < 44) bad.push({t: (el.textContent||'').trim().slice(0,20), w: Math.round(r.width), h: Math.round(r.height)});
            });
            return bad;
        }""")
        report["small_touch_targets"] = small[:15]
        report["small_touch_count"] = len(small)
        ctx.close()
        browser.close()

    # ---------- tutorial data check against the real snapshot ----------
    tut_path = os.path.join(ROOT, "docs", "data", "tutorial.json")
    tut = json.load(open(tut_path))
    graph = json.load(open(os.path.join(DATA, "graph.json")))
    evid = json.load(open(os.path.join(DATA, "evidence.json")))
    a, b = tut["start"]["node"], tut["answer"]["node"]
    edge = next((e for e in graph["edges"] if {e[0], e[1]} == {a, b}), None)
    key = "%d-%d" % (min(a, b), max(a, b))
    ev = evid["e"].get(key) or [[], []]
    adj_a = set()
    for e in graph["edges"]:
        if e[0] == a: adj_a.add(e[1])
        if e[1] == a: adj_a.add(e[0])
    snippets_norm = [re.sub(r"\[\d+\]", "", s).strip() for s in evid["snippets"]]
    report["tutorial_data_check"] = {
        "pair": [tut["start"]["name"], tut["answer"]["name"]],
        "nodes_match": graph["nodes"][a][0] == tut["start"]["name"] and graph["nodes"][b][0] == tut["answer"]["name"],
        "edge_in_graph": edge is not None,
        "edge_kind": edge[2] if edge else None,
        "evidence_in_evidence_json": bool(ev[0] or ev[1]),
        "quote_verbatim_from_snippet": tut["evidence"]["quote"] in snippets_norm,
        "model_in_models": tut["evidence"]["model"] in [m[1] for m in graph["models"]],
        "question_in_questions": tut["evidence"]["question"] in [q[1] for q in graph["questions"]],
        "options_count": len(tut["options"]),
        "correct_count": sum(1 for o in tut["options"] if o["correct"]),
        "distractors_not_adjacent": all(o["node"] not in adj_a for o in tut["options"] if not o["correct"]),
    }

    # ---------- static HTML checks + raw middle-dot scan ----------
    def fetch(url):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "verify/1.0"}), timeout=20).read().decode("utf-8", "replace")
        except Exception:
            return ""

    idx_html = fetch(urljoin(base, "index.html"))
    p02_html = fetch(urljoin(base, "puzzles/p02/index.html"))
    report["static_html"] = {
        "index_has_tutorial": 'id="tutorial"' in idx_html,
        "index_has_open_button": "data-action=\"open-tutorial\"" in idx_html,
        "index_has_guide": "아래 중 하나를 누르면 한 단계 이동합니다" in idx_html,
        "p02_has_tutorial": 'id="tutorial"' in p02_html,
        "p02_has_open_button": "data-action=\"open-tutorial\"" in p02_html,
        "p02_has_guide": "아래 중 하나를 누르면 한 단계 이동합니다" in p02_html,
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
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items() if k not in ("shots", "tutorial")}, ensure_ascii=False, indent=1))
    print(json.dumps(report["tutorial"], ensure_ascii=False, indent=1))
    print("console_errors:", report["console_errors"][:5])
    print("page_errors:", report["page_errors"][:5])
    print("failed_requests:", report["failed_requests"][:5])
    print("overflow:", report["overflow"][:5])
    print("links_broken:", report["links_broken"][:10])
    print("small_touch_targets:", report["small_touch_targets"][:10])
    print("middle_dot_pages:", report["middle_dot_pages"])
    print("middle_dot_raw_files:", report["middle_dot_raw_files"])


if __name__ == "__main__":
    main()
