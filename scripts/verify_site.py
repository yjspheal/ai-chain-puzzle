#!/usr/bin/env python3
"""Playwright verification for AI 꼬리물기.

Usage:
  python3 scripts/verify_site.py <base_url> <out_dir>

Checks at 1280x800 and 390x844:
  - first screen loads, no console errors / page errors / failed requests
  - no horizontal overflow (375/390 mobile)
  - plays the first puzzle along its verified path, reaches the result with evidence
  - screenshots: desktop start / playing / result, mobile start / playing / result
  - internal link check (href/src) and HTTP status for every page
"""
import json
import os
import sys
import time
import urllib.request
from urllib.parse import urljoin, urlparse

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
              "overflow": [], "links_checked": 0, "links_broken": [], "shots": []}

    def attach(page, tag):
        page.on("console", lambda m: report["console_errors"].append({"tag": tag, "type": m.type, "text": m.text}) if m.type == "error" else None)
        page.on("pageerror", lambda e: report["page_errors"].append({"tag": tag, "text": str(e)}))
        page.on("requestfailed", lambda r: report["failed_requests"].append({"tag": tag, "url": r.url, "err": r.failure}))

    def overflow(page, tag):
        res = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, iw: window.innerWidth})")
        if res["sw"] > res["cw"] + 1:
            report["overflow"].append({"tag": tag, **res})
        return res

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # ---------- desktop ----------
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "desktop")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        time.sleep(0.6)
        print("desktop overflow:", overflow(page, "desktop-start"))
        f = os.path.join(out, "desktop_01_start.png")
        page.screenshot(path=f); report["shots"].append(f)

        # play: click each intermediate node by name, then the destination
        for i, nm in enumerate(path_names[1:], start=1):
            sel = '#neighbors .neighbor[data-name="%s"]' % nm.replace('"', '\\"')
            page.wait_for_selector(sel, timeout=10000)
            page.click(sel)
            time.sleep(0.35)
            if i == 1:
                print("desktop playing overflow:", overflow(page, "desktop-playing"))
                f = os.path.join(out, "desktop_02_playing.png")
                page.screenshot(path=f); report["shots"].append(f)
        page.wait_for_selector(".result .step-card", timeout=20000)
        page.wait_for_selector(".result .ev-a, .result .ev-b", timeout=20000)
        time.sleep(0.5)
        print("desktop result overflow:", overflow(page, "desktop-result"))
        page.evaluate("document.querySelector('.result').scrollIntoView({block:'start'})")
        page.evaluate("window.scrollBy(0, -72)")
        time.sleep(0.3)
        f = os.path.join(out, "desktop_03_result.png")
        page.screenshot(path=f); report["shots"].append(f)
        f = os.path.join(out, "desktop_03_result_full.png")
        page.screenshot(path=f, full_page=True); report["shots"].append(f)
        # capture the result text
        report["result_text"] = page.inner_text("#copy-text")
        report["step_cards"] = page.locator(".step-card").count()
        report["evidence_blocks"] = page.locator(".result .ev").count()
        # check scrollWidth full page too
        # test next puzzle button exists
        report["has_next_btn"] = page.locator('[data-action="next"]').count() > 0
        # play puzzle page directly
        page.goto(base + "puzzles/p02/index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        print("desktop p02 overflow:", overflow(page, "desktop-p02"))
        f = os.path.join(out, "desktop_04_puzzle_page.png")
        page.screenshot(path=f); report["shots"].append(f)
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

        # ---------- mobile ----------
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        attach(page, "mobile")
        page.goto(base + "index.html", wait_until="networkidle")
        page.wait_for_selector("#neighbors .neighbor", timeout=20000)
        time.sleep(0.6)
        print("mobile overflow:", overflow(page, "mobile-start"))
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
        # mobile facts & about pages overflow
        for rel, nm in (("facts/index.html", "mobile_04_facts.png"), ("about/index.html", "mobile_05_about.png"),
                        ("puzzles/index.html", "mobile_06_puzzle_list.png")):
            page.goto(base + rel, wait_until="networkidle")
            time.sleep(0.3)
            print("mobile", rel, overflow(page, "mobile-" + rel))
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

    # ---------- internal link check ----------
    visited = set()
    pages = ["index.html", "puzzles/index.html", "facts/index.html", "about/index.html"] + \
            ["puzzles/%s/index.html" % p["id"] for p in puzzles["puzzles"]]
    for rel in pages:
        url = urljoin(base, rel)
        st = http_status(url)
        report["links_checked"] += 1
        if st != 200:
            report["links_broken"].append({"url": url, "status": st})
        # parse links quickly with regex on the fetched html
    # check href/src targets via HTTP
    import re
    targets = set()
    for rel in pages:
        url = urljoin(base, rel)
        try:
            html = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "verify/1.0"}), timeout=20).read().decode("utf-8", "replace")
        except Exception:
            continue
        for m in re.finditer(r'(?:href|src)="([^"]+)"', html):
            h = m.group(1)
            if h.startswith("http") or h.startswith("#") or h.startswith("mailto:"):
                continue
            targets.add(urljoin(url, h))
    for t in sorted(targets):
        st = http_status(t)
        report["links_checked"] += 1
        if st != 200:
            report["links_broken"].append({"url": t, "status": st})

    report["http_index"] = http_status(base)
    json.dump(report, open(os.path.join(out, "verify_report.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items() if k not in ("shots",)}, ensure_ascii=False, indent=1))
    print("console_errors:", report["console_errors"][:5])
    print("page_errors:", report["page_errors"][:5])
    print("failed_requests:", report["failed_requests"][:5])
    print("overflow:", report["overflow"][:5])
    print("links_broken:", report["links_broken"][:10])
    print("small_touch_targets:", report["small_touch_targets"][:10])


if __name__ == "__main__":
    main()
