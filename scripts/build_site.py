#!/usr/bin/env python3
"""Static site generator: data/*.json -> docs/**

Pages
  /                       오늘의 퍼즐 + 전체 퍼즐 목록 + 그래프 사실 미리보기
  /puzzles/               퍼즐 목록
  /puzzles/{id}/          퍼즐 하나 (고유 title/description/OG/canonical)
  /facts/                 데이터에서 찾은 사실 6개
  /about/                 규칙, 데이터 구조, API 경로, 한계, 라이선스
  /404.html, /robots.txt, /sitemap.xml, /og-image.png, /favicon.svg
"""
import datetime
import html
import json
import os
import re
import shutil
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
SITE = os.path.join(ROOT, "site")
DOCS = os.path.join(ROOT, "docs")

SITE_URL = "https://yjspheal.github.io/ai-chain-puzzle/"
SITE_NAME = "AI 꼬리물기"
GENRANK = "https://www.genrank.com/ko-kr"
GITHUB_URL = "https://github.com/yjspheal/ai-chain-puzzle"
# set in main() from data/meta.json
WEEK_LABEL = "2026-52주"
WEEK_START = "2026-12-20"
BUILD_DATE = "2026-12-22"
BUILD_DATE_KO = "2026년 12월 22일 화요일"
ROTATION_DAY0 = datetime.date(2026, 12, 22)
TUTORIAL = None  # set in main() from build_tutorial_data(graph, evidence, puzzles)

TUTORIAL_START = "이케아"
TUTORIAL_MID = "월드콘"
TUTORIAL_GOAL = "메로나"
# Real neighbors of 이케아 across 3 categories (아이스크림 및 빙과 / 보험 / 가구), interleaved.
TUTORIAL_NEIGHBORS = ("월드콘", "현대해상", "시몬스", "누가바", "KB손보", "에이스침대")
TUTORIAL_NEIGHBOR_COUNT = 6
TUTORIAL_MAX_MOVES = 2 + 2

PRETENDARD_CSS = "https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/pretendard-dynamic-subset.min.css"

def find_font(weight):
    """Locate a Korean font for the og-image (repo site/fonts -> workspace fonts -> system CJK)."""
    names = {
        "Bold": ["NotoSansKR-Bold.ttf", "NotoSansCJK-Bold.ttc", "NotoSansCJKkr-Bold.ttf", "NotoSansCJK-Bold.ttf"],
        "Medium": ["NotoSansKR-Medium.ttf", "NotoSansKR-Regular.ttf", "NotoSansCJK-Medium.ttc", "NotoSansCJK-Regular.ttc"],
        "Regular": ["NotoSansKR-Regular.ttf", "NotoSansCJK-Regular.ttc", "NotoSansCJKkr-Regular.ttf", "NotoSansCJK-Regular.ttf"],
    }[weight]
    roots = [os.path.join(SITE, "fonts"), os.path.join(os.path.dirname(ROOT), "fonts"),
             "/usr/share/fonts/opentype/noto", "/usr/share/fonts/truetype/noto", "/usr/share/fonts/pickle-hwp"]
    for nm in names:
        for r in roots:
            p = os.path.join(r, nm)
            if os.path.exists(p):
                return p
    raise SystemExit("Korean font not found for og image; put NotoSansKR-Bold.ttf in site/fonts/")

OG_IMAGE_URL = SITE_URL + "og-image.png"

FAVICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
           '<rect width="32" height="32" rx="8" fill="#0F766E"/>'
           '<rect x="6.5" y="12.5" width="8" height="7" rx="2.5" fill="#fff"/>'
           '<rect x="17.5" y="12.5" width="8" height="7" rx="2.5" fill="#fff"/>'
           '<rect x="12" y="14.6" width="8" height="2.8" fill="#fff"/></svg>\n')


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def e_url(node):
    return GENRANK + "/e/" + quote(node[1] or node[0], safe="")


def c_url(cats, idx):
    return GENRANK + "/c/" + quote(cats[idx][0], safe="")


def q_url(q):
    return GENRANK + "/q/" + quote(q[0], safe="")


def num(n):
    return format(int(n), ",")


def pub_fact_body(text):
    """Display wording: GenRank 분야를 회사의 사업 분류(업종)처럼 부르지 않는다."""
    return str(text).replace("업종을", "산업 분야를").replace("업종", "산업 분야")


# ---------------------------------------------------------------------------
# shared layout
# ---------------------------------------------------------------------------
def head(title, desc, canonical_path, base, jsonld=None):
    canonical = SITE_URL + canonical_path
    ld = ""
    if jsonld:
        ld = '<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False) + "</script>\n"
    return (
        '<!DOCTYPE html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>' + esc(title) + '</title>\n'
        '<meta name="description" content="' + esc(desc) + '">\n'
        '<link rel="canonical" href="' + esc(canonical) + '">\n'
        '<meta property="og:type" content="website">\n'
        '<meta property="og:site_name" content="' + SITE_NAME + '">\n'
        '<meta property="og:title" content="' + esc(title) + '">\n'
        '<meta property="og:description" content="' + esc(desc) + '">\n'
        '<meta property="og:image" content="' + OG_IMAGE_URL + '">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        '<meta property="og:url" content="' + esc(canonical) + '">\n'
        '<meta property="og:locale" content="ko_KR">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        '<meta name="twitter:title" content="' + esc(title) + '">\n'
        '<meta name="twitter:description" content="' + esc(desc) + '">\n'
        '<meta name="twitter:image" content="' + OG_IMAGE_URL + '">\n'
        '<meta name="theme-color" content="#0F766E">\n'
        '<link rel="icon" href="' + base + 'favicon.svg" type="image/svg+xml">\n'
        '<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>\n'
        '<link rel="stylesheet" href="' + PRETENDARD_CSS + '">\n'
        '<link rel="stylesheet" href="' + base + 'assets/style.css">\n'
        + ld +
        '</head>\n'
    )


def header(base, current):
    items = [("index.html", "오늘의 퍼즐", "home"),
             ("puzzles/index.html", "퍼즐 목록", "puzzles"),
             ("facts/index.html", "그래프에서 찾은 사실", "facts"),
             ("about/index.html", "소개", "about")]
    nav = "".join(
        '<a href="' + base + href + '"' + (' aria-current="page"' if key == current else '') + '>' + label + '</a>'
        for href, label, key in items)
    return (
        '<header class="site-header">\n<div class="wrap header-inner">\n'
        '<a class="brand" href="' + base + 'index.html" aria-label="AI 꼬리물기 홈">'
        '<span class="brand-mark" aria-hidden="true"></span><span class="brand-name">AI 꼬리물기</span></a>\n'
        '<nav class="nav" aria-label="주요 메뉴">' + nav + '</nav>\n'
        '<span class="week-chip">측정 주 ' + WEEK_LABEL + ' (' + WEEK_START + ') <span class="sep">/</span> 출처: GenRank.com</span>\n'
        '</div>\n</header>\n'
    )


def footer(base):
    return (
        '<footer class="site-footer">\n<div class="wrap">\n'
        '<div class="footer-brand">AI 꼬리물기</div>\n'
        '<p class="footer-line">데이터 출처: <a href="' + GENRANK + '" rel="noopener">GenRank.com</a> / 측정 주 '
        + WEEK_LABEL + ' (' + WEEK_START + '), 방법론 v7.2 / GenRank API v2</p>\n'
        '<p class="footer-line">AI가 더 자주, 함께 부른 이름이며 품질이나 판매 순위가 아닙니다. '
        'GenRank.com 데이터는 이용약관 제3조에 따라 출처를 표시해 사용합니다.</p>\n'
        '<p class="footer-links"><a href="' + base + 'about/index.html">소개와 데이터 구조</a><span class="sep">/</span>'
        '<a href="' + GITHUB_URL + '" rel="noopener">GitHub 저장소</a><span class="sep">/</span>'
        '<a href="https://www.genrank.com/ko-kr/contest" rel="noopener">GenRank 개발 공모전 2027</a></p>\n'
        '</div>\n</footer>\n'
    )


def page(*, base, page_key, puzzle_id, title, desc, canonical_path, body, jsonld=None):
    pdata = (' data-page="' + page_key + '" data-puzzle="' + esc(puzzle_id) + '"') if puzzle_id else (' data-page="' + page_key + '"')
    return (
        head(title, desc, canonical_path, base, jsonld)
        + '<body data-base="' + base + '"' + pdata + '>\n'
        + header(base, page_key)
        + body
        + footer(base)
        + '<script src="' + base + 'assets/app.js" defer></script>\n'
        + '</body>\n</html>\n'
    )


# ---------------------------------------------------------------------------
# blocks
# ---------------------------------------------------------------------------
def endpoints_html(pz, cats):
    mode = "오늘의 퍼즐" if pz.get("_today") else ("퍼즐 " + pz["id"])
    max_moves = pz["steps"] + 2
    return (
        '<div class="endpoints">'
        '<div class="endpoint start"><span class="ep-label">출발</span>'
        '<strong class="ep-name">' + esc(pz["start_name"]) + '</strong>'
        '<span class="ep-cat">' + esc(cats[pz["start_cat"]][1]) + '</span></div>'
        '<div class="ep-arrow" aria-hidden="true">→</div>'
        '<div class="endpoint end"><span class="ep-label">목표</span>'
        '<strong class="ep-name">' + esc(pz["end_name"]) + '</strong>'
        '<span class="ep-cat">' + esc(cats[pz["end_cat"]][1]) + '</span></div>'
        '<div class="ep-meta"><span class="ep-steps">남은 이동 ' + str(max_moves) + '칸</span>'
        '<span class="ep-usage">현재 0 / 최대 ' + str(max_moves) + '칸</span>'
        '<span class="ep-optimal">최단 ' + str(pz["steps"]) + '칸</span>'
        '<span class="ep-mode">' + esc(mode) + '</span></div>'
        '</div>'
    )


def static_game_html(pz, cats):
    return (
        '<section id="game" class="game" aria-live="polite">\n'
        '<div class="game-static">\n'
        + endpoints_html(pz, cats) +
        '\n<div class="game-loading"><span class="spinner" aria-hidden="true"></span>'
        '<p>퍼즐 데이터를 불러오는 중입니다…</p>'
        '<p class="board-guide">지금 단어에 실제로 연결된 이웃만 보여 줍니다. 누르면 한 칸 이동하고 두 단어의 관계 카드가 표시됩니다 (AI 답변에 함께 언급 또는 같은 출처 사이트 인용). 이동 횟수는 최단 ' + str(pz["steps"]) + '칸 + 2칸 = ' + str(pz["steps"] + 2) + '칸까지입니다.</p>'
        '<p class="board-note">참고: AI가 실제로 한 답변에 함께 언급한 단어를 연결해서, 예상 밖의 분야로 이어질 수 있어요.</p>'
        '<p class="hero-sub">AI 6곳의 답변에서 실제로 이어진 이웃을 눌러 '
        + esc(pz["start_name"]) + '에서 ' + esc(pz["end_name"]) + '까지 최단 '
        + str(pz["steps"]) + '칸으로 건너가는 퍼즐입니다.</p>'
        '<noscript><p>이 퍼즐은 자바스크립트로 동작합니다. 브라우저에서 자바스크립트를 허용해 주세요.</p></noscript>'
        '</div>\n</div>\n</section>'
    )


def puzzle_card(pz, cats, base, today_id=None):
    cls = "puzzle-card" + (" is-today" if pz["id"] == today_id else "")
    return (
        '<a class="' + cls + '" data-pid="' + pz["id"] + '" href="' + base + 'puzzles/' + pz["id"] + '/">'
        '<span class="pc-top"><span>퍼즐 ' + pz["id"] + '</span><span class="pc-steps">최단 ' + str(pz["steps"]) + '칸</span></span>'
        '<span class="pc-pair">' + esc(pz["start_name"]) + '<span class="arrow">→</span>' + esc(pz["end_name"]) + '</span>'
        '<span class="pc-cats">' + esc(cats[pz["start_cat"]][1]) + ' → ' + esc(cats[pz["end_cat"]][1]) + '</span>'
        '</a>'
    )


def fact_mini(fact, idx, base):
    return (
        '<a class="fact-mini" href="' + base + 'facts/index.html#' + fact["id"] + '">'
        '<span class="fm-headline">' + esc(fact["headline"]) + '</span>'
        '<span class="fm-title">' + esc(fact["title"]) + '</span>'
        '<span class="fm-more">사실 ' + str(idx + 1) + ' / 근거 보기 →</span>'
        '</a>'
    )


def fact_card(fact, idx):
    stats = "".join(
        '<div><dt>' + esc(s["label"]) + '</dt><dd>' + esc(s["value"]) + '</dd></div>' for s in fact.get("stats", []))
    groups = ""
    if fact.get("groups"):
        rows = "".join(
            '<tr><td>' + esc(g["cats"][0]) + ' ↔ ' + esc(g["cats"][1]) + '</td><td>' + esc(", ".join(g["names"])) + '</td></tr>'
            for g in fact["groups"])
        groups = ('<table class="fact-table"><thead><tr><th>두 분야</th><th>함께 나온 이름</th></tr></thead>'
                  '<tbody>' + rows + '</tbody></table>')
    ev = "".join(
        '<li><a href="' + esc(e["url"]) + '" target="_blank" rel="noopener">' + esc(e["label"]) + '</a></li>'
        for e in fact.get("evidence", []))
    return (
        '<article class="fact-card" id="' + esc(fact["id"]) + '">'
        '<div class="fact-head"><span class="fact-kicker">사실 ' + str(idx + 1).zfill(2) + '</span>'
        '<span class="fact-headline">' + esc(fact["headline"]) + '</span></div>'
        '<h2 class="fact-title">' + esc(fact["title"]) + '</h2>'
        '<p class="fact-body">' + esc(pub_fact_body(fact["body"])) + '</p>'
        + ('<dl class="fact-stats">' + stats + '</dl>' if stats else '') +
        groups +
        '<ul class="fact-evidence">' + ev + '</ul>'
        '</article>'
    )


# ---------------------------------------------------------------------------
# pages
# ---------------------------------------------------------------------------
def today_puzzle(puzzles):
    plist = puzzles["puzzles"]
    if not plist:
        return None
    idx = (datetime.date.fromisoformat(BUILD_DATE) - ROTATION_DAY0).days % len(plist)
    return plist[idx]


# ---------------------------------------------------------------------------
# first-visit tutorial (from the real graph + evidence snapshot)
# ---------------------------------------------------------------------------
def edge_summary(a, b, graph, evidence):
    """One real edge as the relation-card payload (same shape app.js builds for the game)."""
    na, nb = graph["nodes"][a], graph["nodes"][b]
    key = "%d-%d" % (min(a, b), max(a, b))
    ev = evidence.get("e", {}).get(key) or [[], []]
    A, B = ev[0] or [], ev[1] or []
    if not A and not B:
        return None
    cats, models, questions = graph["cats"], graph["models"], graph["questions"]
    urls, snippets = evidence["urls"], evidence["snippets"]
    a_records = []
    for r in A[:2]:
        qi, mi, si = r[0], r[1], r[2]
        qn = questions[qi]
        a_records.append({
            "q": qn[1], "qu": GENRANK + "/q/" + quote(qn[0], safe=""),
            "model": models[mi][1],
            "quote": snippets[si] if 0 <= si < len(snippets) else "",
        })
    b_records = []
    for r in B[:2]:
        q1, m1, q2, m2, ui = r
        u = urls[ui]
        qn1, qn2 = questions[q1], questions[q2]
        b_records.append({
            "domain": u[2] or u[1] or u[0], "url": u[0],
            "q1": qn1[1], "q1u": GENRANK + "/q/" + quote(qn1[0], safe=""), "m1": models[m1][1],
            "q2": qn2[1], "q2u": GENRANK + "/q/" + quote(qn2[0], safe=""), "m2": models[m2][1],
        })
    cat_set = []
    for c in list(na[3]) + list(nb[3]):
        if c not in cat_set:
            cat_set.append(c)
    qs, seen = [], set()
    for r in A[:2]:
        if r[0] not in seen:
            seen.add(r[0]); qs.append({"text": questions[r[0]][1], "url": GENRANK + "/q/" + quote(questions[r[0]][0], safe="")})
    for r in B[:2]:
        for qi in (r[0], r[2]):
            if qi not in seen:
                seen.add(qi); qs.append({"text": questions[qi][1], "url": GENRANK + "/q/" + quote(questions[qi][0], safe="")})
    return {
        "a": {"name": na[0], "cat": cats[na[2]][1], "cats": [cats[c][1] for c in na[3]]},
        "b": {"name": nb[0], "cat": cats[nb[2]][1], "cats": [cats[c][1] for c in nb[3]]},
        "shared": [cats[c][1] for c in na[3] if c in nb[3]],
        "kind": (1 if A else 0) | (2 if B else 0),
        "a_records": a_records, "b_records": b_records,
        "brand_links": [{"name": na[0], "url": e_url(na)}, {"name": nb[0], "url": e_url(nb)}],
        "cat_links": [{"name": cats[c][1], "url": GENRANK + "/c/" + quote(cats[c][0], safe="")} for c in cat_set],
        "questions": qs[:3],
        "week": "%s (%s)" % (graph.get("week_label", ""), graph.get("week_start", "")),
    }


def build_tutorial_data(graph, evidence, puzzles=None):
    """Real 2-hop tutorial: 출발 이케아 -> 목표 메로나 via 실제 이웃 월드콘.
    Shows 6 real neighbors across 3 categories (아이스크림 및 빙과 / 보험 / 가구)."""
    nodes = graph["nodes"]
    by_name = {}
    for i, n in enumerate(nodes):
        by_name.setdefault(n[0], i)
    adj = {}
    for a, b, _k in graph["edges"]:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    if TUTORIAL_START not in by_name or TUTORIAL_MID not in by_name or TUTORIAL_GOAL not in by_name:
        return None
    s, m, g = by_name[TUTORIAL_START], by_name[TUTORIAL_MID], by_name[TUTORIAL_GOAL]
    if m not in adj.get(s, ()) or g not in adj.get(m, ()) or g in adj.get(s, ()):
        return None
    nbrs = []
    for nm in TUTORIAL_NEIGHBORS:
        i = by_name.get(nm)
        if i is None or i not in adj.get(s, ()) or i in (s, g) or i in nbrs:
            continue
        if edge_summary(s, i, graph, evidence) is None:
            continue
        nbrs.append(i)
    if m not in nbrs:
        nbrs.insert(0, m)
    # fill up to the count with real neighbors from categories not yet represented
    seen_cats = {c for i in nbrs for c in nodes[i][3]}
    pool = sorted((i for i in adj.get(s, ()) if i not in nbrs and i != g), key=lambda i: (-nodes[i][4], nodes[i][0]))
    for i in pool:
        if len(nbrs) >= TUTORIAL_NEIGHBOR_COUNT:
            break
        if edge_summary(s, i, graph, evidence) is None:
            continue
        if any(c not in seen_cats for c in nodes[i][3]) or len(nbrs) < 3:
            nbrs.append(i)
            seen_cats.update(nodes[i][3])
    for i in pool:
        if len(nbrs) >= TUTORIAL_NEIGHBOR_COUNT:
            break
        if i not in nbrs and edge_summary(s, i, graph, evidence) is not None:
            nbrs.append(i)
    nbrs = nbrs[:TUTORIAL_NEIGHBOR_COUNT]
    if m not in nbrs:
        return None
    ids = [s, m, g] + [i for i in nbrs if i not in (s, m, g)]
    out_nodes = {}
    for i in ids:
        n = nodes[i]
        out_nodes[str(i)] = {
            "name": n[0], "slug": n[1] or n[0],
            "cat": graph["cats"][n[2]][1], "cat_idx": n[2],
            "cats": [graph["cats"][c][1] for c in n[3]], "mentions": n[4],
        }
    out_ev = {}
    for i in nbrs:
        out_ev["%d-%d" % (min(s, i), max(s, i))] = edge_summary(s, i, graph, evidence)
    out_ev["%d-%d" % (min(m, g), max(m, g))] = edge_summary(m, g, graph, evidence)
    return {
        "week_label": graph.get("week_label"),
        "week_start": graph.get("week_start"),
        "week_text": "%s (%s)" % (graph.get("week_label", ""), graph.get("week_start", "")),
        "start": s, "mid": m, "goal": g, "optimal": 2, "max_moves": TUTORIAL_MAX_MOVES,
        "nodes": out_nodes,
        "adj": {str(s): list(nbrs), str(m): [g]},
        "ev": out_ev,
    }


def tutorial_modal_html(tut, page_key):
    nodes = tut["nodes"]
    s = nodes[str(tut["start"])]
    g = nodes[str(tut["goal"])]
    opt_ids = tut["adj"][str(tut["start"])]
    cats_in_options = []
    for i in opt_ids:
        c = nodes[str(i)]["cat"]
        if c not in cats_in_options:
            cats_in_options.append(c)
    opts = "".join(
        '<button type="button" class="tut-opt" data-tut-node="' + str(i) + '" data-tut-cat="' + esc(nodes[str(i)]["cat"]) + '"><span>' + esc(nodes[str(i)]["name"]) + '</span>'
        '<span class="tut-cat">' + esc(nodes[str(i)]["cat"]) + '</span></button>'
        for i in opt_ids)
    data_json = json.dumps(tut, ensure_ascii=False).replace("</", "<\\/")
    cta = "오늘의 퍼즐 시작하기" if page_key == "home" else "퍼즐 시작하기"
    return (
        '<div class="tut-overlay" id="tutorial" hidden>\n'
        '<div class="tut-card" role="dialog" aria-modal="true" aria-labelledby="tut-title" tabindex="-1">\n'
        '<h2 class="tut-title" id="tut-title">놀이 방법</h2>\n'
        '<ol class="tut-rules">\n'
        '<li>출발 단어에서 목표 단어까지, 지금 단어와 실제로 연결된 이웃만 눌러 한 칸씩 이동합니다.</li>\n'
        '<li>이동 횟수는 최단 거리 + 2칸까지입니다. 다 쓰면 그 자리에서 멈추고, 뒤로가기 (한 칸)는 남은 이동 1칸을 돌려줍니다.</li>\n'
        '<li>이웃을 누르면 두 단어의 관계 카드가 바로 뜹니다. AI 답변에 함께 언급됐거나 같은 출처 사이트를 인용한 연결만 보여 줍니다.</li>\n'
        '</ol>\n'
        '<p class="tut-note">참고: AI가 실제로 한 답변에 함께 언급한 단어를 연결해서, 예상 밖의 분야로 이어질 수 있어요.</p>\n'
        '<div class="tut-try">\n'
        '<p class="tut-try-title">' + esc(s["name"]) + '와 실제로 연결된 이웃 ' + str(len(opt_ids)) + '개 누르기</p>\n'
        '<p class="tut-try-q">' + esc(", ".join(cats_in_options)) + ' 질문의 단어가 모두 ' + esc(s["name"]) + '와 실제로 이어져 있습니다.</p>\n'
        # real evidence for the fixed 이케아 tutorial: the '가성비 좋은 아이스크림은?' answer mentions 이케아's 700원 soft cone next to 월드콘
        '<p class="tut-example">예: 700원 소프트 콘 덕분에 가구 브랜드 이케아가 아이스크림 질문 답변에 월드콘과 함께 나왔어요.</p>\n'
        '<div class="tut-endpoints">'
        '<span class="tut-ep"><span class="ep-label">출발</span><strong>' + esc(s["name"]) + '</strong></span>'
        '<span class="tut-arrow" aria-hidden="true">→</span>'
        '<span class="tut-ep is-goal"><span class="ep-label">목표</span><strong>' + esc(g["name"]) + '</strong></span>'
        '<span class="tut-max">최단 ' + str(tut["optimal"]) + '칸 / 최대 ' + str(tut["max_moves"]) + '칸</span>'
        '</div>\n'
        '<p class="tut-path" id="tut-path">' + esc(s["name"]) + '</p>\n'
        '<div class="tut-options" id="tut-options" role="group" aria-label="' + esc(s["name"]) + '와 실제로 연결된 이웃">' + opts + '</div>\n'
        '<p class="tut-msg" id="tut-msg" role="status"></p>\n'
        '<div class="tut-ev rel-card" id="tut-ev" hidden></div>\n'
        '<div class="tut-result" id="tut-result" hidden></div>\n'
        '<button type="button" class="btn btn-sm btn-quiet tut-back" data-tut="back" hidden>뒤로가기 (한 칸)</button>\n'
        '</div>\n'
        '<div class="tut-actions">\n'
        '<button type="button" class="btn btn-quiet" data-tut="skip">건너뛰기</button>\n'
        '<button type="button" class="btn btn-primary" data-tut="start">' + cta + '</button>\n'
        '</div>\n'
        '</div>\n'
        '<script type="application/json" id="tut-data">' + data_json + '</script>\n'
        '</div>\n'
    )


def tutorial_open_button_html():
    if not TUTORIAL:
        return ""
    return ('<button type="button" class="btn tut-open" data-action="open-tutorial" '
            'aria-haspopup="dialog" aria-controls="tutorial">놀이 방법</button>\n')


def build_home(graph, puzzles, facts, meta):
    cats = graph["cats"]
    plist = puzzles["puzzles"]
    today = dict(today_puzzle(puzzles))
    today["_today"] = True

    hero = (
        '<main class="wrap main">\n'
        '<section class="hero">\n'
        '<div class="hero-top">\n'
        '<p class="eyebrow"><span id="hero-eyebrow-label">오늘의 퍼즐</span><span class="dot">/</span>'
        '<span class="eyebrow-date" id="today-date">' + BUILD_DATE_KO + '</span></p>\n'
        + tutorial_open_button_html() +
        '</div>\n'
        '<h1 class="hero-title" id="hero-title">' + esc(today["start_name"]) + '에서 ' + esc(today["end_name"]) + '까지</h1>\n'
        '<p class="hero-sub" id="hero-sub">AI가 한 답변에서 함께 언급한 단어로 목표까지 건너가세요. 이동 횟수는 최단 + 2칸까지입니다.</p>\n'
        '<p class="hero-stats" id="hero-stats" hidden></p>\n'
        '</section>\n'
        + static_game_html(today, cats) + '\n'
    )

    facts_prev = (
        '<section class="section">\n'
        '<div class="section-head"><h2>그래프에서 찾은 사실</h2>'
        '<a href="facts/index.html">사실 6개 전체 보기 →</a></div>\n'
        '<div class="facts-preview">' + "".join(fact_mini(f, i, "") for i, f in enumerate(facts["facts"][:3])) + '</div>\n'
        '</section>\n'
    )

    cards = "".join(puzzle_card(p, cats, "", today_id=today["id"]) for p in plist)
    plist_sec = (
        '<section class="section" id="puzzles">\n'
        '<div class="section-head"><h2>퍼즐 ' + str(len(plist)) + '개</h2>'
        '<a href="puzzles/index.html">퍼즐 목록 페이지 →</a></div>\n'
        '<div class="puzzle-grid">' + cards + '</div>\n'
        '<p class="hero-sub" style="margin-top:14px;font-size:14px;color:var(--muted)">'
        '퍼즐을 다 풀면 결과 화면에서 <strong>임의의 두 단어 이어 보기</strong>로 아무 단어나 골라 이어 볼 수도 있습니다.</p>\n'
        '</section>\n'
    )

    body = hero + facts_prev + plist_sec + '</main>\n'
    if TUTORIAL:
        body += tutorial_modal_html(TUTORIAL, "home")
    jsonld = {
        "@context": "https://schema.org", "@type": "WebApplication",
        "name": SITE_NAME,
        "url": SITE_URL,
        "description": "AI가 한 답변에서 함께 언급한 단어로 출발 단어에서 목표 단어까지 건너가는 데일리 퍼즐.",
        "applicationCategory": "Game", "operatingSystem": "Any",
        "inLanguage": "ko",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
    }
    title = "AI 꼬리물기 / " + today["start_name"] + "에서 " + today["end_name"] + "까지, AI 답변 길찾기 퍼즐"
    desc = ("출발 " + today["start_name"] + "에서 목표 " + today["end_name"]
            + "까지, AI 6곳의 답변에서 실제로 연결된 이웃을 눌러 최소 " + str(today["steps"]) + "칸으로 잇는 오늘의 퍼즐. 측정 주 " + WEEK_LABEL + " (" + WEEK_START + "), 출처 GenRank.com.")
    return page(base="", page_key="home", puzzle_id="", title=title, desc=desc, canonical_path="",
                body=body, jsonld=jsonld)


def build_puzzle_page(graph, puzzles, facts, meta, pz, idx):
    cats = graph["cats"]
    base = "../../"
    plist = puzzles["puzzles"]
    prev = plist[(idx - 1) % len(plist)]
    nxt = plist[(idx + 1) % len(plist)]
    title = pz["start_name"] + " → " + pz["end_name"] + " AI 꼬리물기 퍼즐 (" + str(pz["steps"]) + "칸) / AI 꼬리물기"
    desc = (cats[pz["start_cat"]][1] + " 분야의 " + pz["start_name"] + "에서 " + cats[pz["end_cat"]][1] + " 분야의 "
            + pz["end_name"] + "까지, AI 6곳의 답변에서 실제로 연결된 이웃을 따라 최단 " + str(pz["steps"]) + "칸으로 잇는 꼬리물기 퍼즐. 측정 주 "
            + WEEK_LABEL + " (" + WEEK_START + "), 출처 GenRank.com.")
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span>'
        '<a href="' + base + 'puzzles/index.html">퍼즐 목록</a><span class="sep">/</span><span>퍼즐 ' + pz["id"] + '</span></nav>\n'
        '<section class="hero">\n'
        '<div class="hero-top">\n'
        '<p class="eyebrow">퍼즐 ' + pz["id"] + ' / 최단 ' + str(pz["steps"]) + '칸</p>\n'
        + tutorial_open_button_html() +
        '</div>\n'
        '<h1 class="hero-title" id="hero-title">' + esc(pz["start_name"]) + ' → ' + esc(pz["end_name"]) + '</h1>\n'
        '<p class="hero-sub" id="hero-sub">AI 6곳의 답변에서 실제로 이어진 이웃을 눌러 ' + esc(pz["start_name"])
        + '에서 ' + esc(pz["end_name"]) + '까지 최단 '
        + str(pz["steps"]) + '칸으로 건너가는 퍼즐입니다. 이동 횟수는 최단 ' + str(pz["steps"]) + '칸 + 2칸 = ' + str(pz["steps"] + 2) + '칸까지입니다.</p>\n'
        '</section>\n'
        + static_game_html(pz, cats) + '\n'
        '<section class="section prose">\n'
        '<h2>이 퍼즐에 쓰인 데이터</h2>\n'
        '<ul>'
        '<li>출발: <a href="' + e_url(graph["nodes"][pz["start"]]) + '" target="_blank" rel="noopener">GenRank.com '
        + esc(pz["start_name"]) + '</a> / 분야 <a href="' + c_url(cats, pz["start_cat"]) + '" target="_blank" rel="noopener">'
        + esc(cats[pz["start_cat"]][1]) + '</a></li>'
        '<li>목표: <a href="' + e_url(graph["nodes"][pz["end"]]) + '" target="_blank" rel="noopener">GenRank.com '
        + esc(pz["end_name"]) + '</a> / 분야 <a href="' + c_url(cats, pz["end_cat"]) + '" target="_blank" rel="noopener">'
        + esc(cats[pz["end_cat"]][1]) + '</a></li>'
        '<li>측정 주: ' + WEEK_LABEL + ' (' + WEEK_START + ') / 출처: GenRank.com / 방법론 v7.2</li>'
        '</ul>\n'
        '<h2>노는 법</h2>\n'
        '<ol>'
        '<li>출발 단어에서 시작해, 지금 단어와 실제로 연결된 이웃 중 하나를 눌러 한 칸씩 이동합니다. 목록에 없는 단어는 누를 수 없습니다.</li>'
        '<li>이동 횟수는 최단 거리 + 2칸까지입니다. 다 쓰고 목표에 닿지 못하면 그 자리에서 멈춥니다. 뒤로가기 (한 칸)는 이동 횟수 1을 돌려주고, 다시 시작은 언제든 누를 수 있습니다.</li>'
        '<li>두 단어가 같은 AI 답변에서 함께 언급됐거나, 두 답변이 같은 출처 사이트를 인용했으면 연결로 인정합니다. 이웃을 누르면 두 단어의 관계(AI 답변에 함께 언급 / 같은 출처 사이트 인용)와 AI 답변 원문을 관계 카드로 바로 보여 줍니다.</li>'
        '<li>목표에 닿으면 칸마다 같은 관계 카드와 GenRank 링크(브랜드, 질문 분야, 질문 원문)를 함께 보여 줍니다. 막히면 힌트를 한 번 쓸 수 있고, 포기하고 정답 보기도 있습니다.</li>'
        '</ol>\n'
        '<p>규칙과 데이터 구조, 필터 기준은 <a href="' + base + 'about/index.html">소개 페이지</a>에 정리했습니다.</p>\n'
        '</section>\n'
        '<nav class="pager" aria-label="다른 퍼즐">'
        '<a href="' + base + 'puzzles/' + prev["id"] + '/"><span class="pg-label">이전 퍼즐 ' + prev["id"] + '</span>'
        '<span class="pg-name">' + esc(prev["start_name"]) + ' → ' + esc(prev["end_name"]) + '</span></a>'
        '<a class="pg-next" href="' + base + 'puzzles/' + nxt["id"] + '/"><span class="pg-label">다음 퍼즐 ' + nxt["id"] + '</span>'
        '<span class="pg-name">' + esc(nxt["start_name"]) + ' → ' + esc(nxt["end_name"]) + '</span></a>'
        '</nav>\n'
        '</main>\n'
        + (tutorial_modal_html(TUTORIAL, "puzzles") if TUTORIAL else '')
    )
    jsonld = {
        "@context": "https://schema.org", "@type": "WebPage",
        "name": title, "description": desc, "url": SITE_URL + "puzzles/" + pz["id"] + "/",
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL},
        "inLanguage": "ko",
    }
    return page(base=base, page_key="puzzles", puzzle_id=pz["id"], title=title, desc=desc,
                canonical_path="puzzles/" + pz["id"] + "/", body=body, jsonld=jsonld)


def build_puzzles_index(graph, puzzles, facts, meta):
    cats = graph["cats"]
    base = "../"
    plist = puzzles["puzzles"]
    today = today_puzzle(puzzles)
    cards = "".join(puzzle_card(p, cats, base, today_id=today["id"]) for p in plist)
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>퍼즐 목록</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">퍼즐 목록</p>\n'
        '<h1 class="hero-title">이번 주 퍼즐 ' + str(len(plist)) + '개</h1>\n'
        '<p class="hero-sub">측정 주 ' + WEEK_LABEL + ' (' + WEEK_START + ') 데이터로 만든 퍼즐입니다. '
        '서로 다른 두 분야의 단어를 최단 ' + str(min(p["steps"] for p in plist)) + '~' + str(max(p["steps"] for p in plist))
        + '칸으로 잇습니다. 날짜마다 하나씩 오늘의 퍼즐이 돌아가고, 목록에서 아무 퍼즐이나 골라도 됩니다.</p>\n'
        '</section>\n'
        '<section class="section"><div class="puzzle-grid">' + cards + '</div></section>\n'
        '</main>\n'
    )
    title = "퍼즐 목록 (" + str(len(plist)) + "개) / AI 꼬리물기"
    desc = ("측정 주 " + WEEK_LABEL + " 데이터로 만든 AI 꼬리물기 퍼즐 " + str(len(plist)) + "개. 외식, 커피, 가전, 금융, 게임, 패션 등 "
            "서로 다른 분야를 최단 2~4칸으로 잇는 퍼즐 목록.")
    return page(base=base, page_key="puzzles", puzzle_id="", title=title, desc=desc,
                canonical_path="puzzles/", body=body)


def build_facts_page(graph, puzzles, facts, meta):
    base = "../"
    cards = "".join(fact_card(f, i) for i, f in enumerate(facts["facts"]))
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>그래프에서 찾은 사실</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">그래프에서 찾은 사실</p>\n'
        '<h1 class="hero-title">이번 주 데이터에서 처음 확인한 것</h1>\n'
        '<p class="hero-sub">45개 분야, 123개 질문, AI 6곳의 답변 738개를 연결망으로 엮어 찾은 사실 '
        + str(facts["count"]) + '개입니다. 모든 수치는 측정 주 ' + WEEK_LABEL + ' (' + WEEK_START
        + ') 스냅샷에서 직접 계산했고, 근거는 GenRank.com 페이지로 이어집니다.</p>\n'
        '</section>\n'
        '<section class="section">' + cards + '</section>\n'
        '</main>\n'
    )
    title = "그래프에서 찾은 사실 6개 / AI 꼬리물기"
    desc = ("AI 답변 공동 언급과 인용 출처로 만든 연결망에서 찾은 사실: 최단 경로를 가장 많이 잇는 다리 단어, 아이스크림에서 보험까지 3단계, "
            "분야를 넘는 연결 30쌍, AI 6곳의 합의율. 측정 주 " + WEEK_LABEL + ", 출처 GenRank.com.")
    return page(base=base, page_key="facts", puzzle_id="", title=title, desc=desc,
                canonical_path="facts/", body=body)


def build_about_page(graph, puzzles, facts, meta):
    base = "../"
    c = meta["counts"]
    api_rows = [
        ("GET /runs?language=ko&weeks=2", "측정 주가 completed 상태인지 확인 (2026-12-20 판)", "1회"),
        ("GET /categories?language=ko&limit=1000", "분야(카테고리) 목록과 질문 수", "1회"),
        ("GET /categories/{key}/questions?language=ko&limit=200", "분야별 질문 목록, 질문이 있는 분야 45개", "45회"),
        ("GET /questions/results?language=ko&slugs=...", "질문별 AI 6곳 답변 원문, 엔티티, 인용 출처 (50문항씩 묶음)", "3회 / 123문항"),
        ("GET /categories/{key}/rankings?language=ko&limit=20", "분야별 상위 20위 (단어의 분야 순위 표시)", "45회"),
    ]
    api_html = "".join(
        '<tr><td><code>' + esc(a) + '</code></td><td>' + esc(b) + '</td><td>' + esc(d) + '</td></tr>' for a, b, d in api_rows)
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>소개</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">소개</p>\n'
        '<h1 class="hero-title">AI 꼬리물기</h1>\n'
        '<p class="hero-sub">AI가 한 답변에서 함께 언급한 단어로 출발 단어에서 목표 단어까지 건너가는 데일리 퍼즐입니다. '
        '측정 주 ' + WEEK_LABEL + ' (' + WEEK_START + '), 데이터 출처 GenRank.com.</p>\n'
        '</section>\n'
        '<section class="section prose">\n'
        '<h2>오늘의 퍼즐</h2>\n'
        '<p>매일 00:00 KST에 출발 단어와 목표 단어가 바뀝니다. 두 단어는 서로 이름이 오른 분야가 겹치지 않는 곳에서 고르고, '
        '최단 2~4칸으로 이어집니다. 위키백과 게임처럼, 지금 단어와 실제로 연결된 이웃만 보여 주고 그중에서 최소 칸수로 목표에 닿으면 됩니다. '
        '이동 횟수는 최단 거리 + 2칸까지이고, 다 쓰면 그 자리에서 멈춥니다. 뒤로가기 (한 칸)는 이동 횟수 1을 돌려줍니다.</p>\n'
        '<h2>연결 규칙</h2>\n'
        '<ul>'
        '<li><strong>같은 AI 답변에서 함께 언급</strong>: 한 질문의 한 모델 답변에 두 이름이 모두 나오면 연결입니다.</li>'
        '<li><strong>같은 출처를 함께 인용</strong>: 서로 다른 두 답변이 같은 URL을 인용했고, 각 답변에 두 이름이 하나씩 나오면 연결입니다. '
        '블로그, 포털, 커뮤니티, 쇼핑몰, 위키, 유튜브처럼 어디서나 인용되는 일반 플랫폼 도메인은 뺐습니다.</li>'
        '</ul>\n'
        '<p>관계 카드에는 두 가지 배지가 붙습니다. <code>AI 답변에 함께 언급</code>은 한 질문의 한 AI 답변에 두 이름이 같이 나왔다는 뜻이고, '
        '<code>같은 출처 사이트 인용 (도메인)</code>은 서로 다른 두 답변이 같은 출처 페이지를 인용했다는 뜻입니다. '
        '카드 하단의 <code>GenRank 질문 분야</code>는 그 이름이 나온 GenRank 질문의 분류이며, 회사가 실제로 하는 사업 분류가 아닙니다. '
        '참고: AI가 실제로 한 답변에 함께 언급한 단어를 연결해서, 예상 밖의 분야로 이어질 수 있어요.</p>\n'
        '<p>두 규칙으로 만든 그래프에서 너비 우선 탐색(BFS)으로 최단 경로를 계산합니다. 화면에 "최단 N칸"이라고 적힌 숫자가 이 최단 거리이고, '
        '이웃을 누르면 그 연결을 만든 답변, 질문, 출처가 관계 카드로 바로 표시되며(AI 답변에 함께 언급 / 같은 출처 사이트 인용, AI 답변 원문의 두 단어 하이라이트), 목표에 닿으면 칸마다 GenRank 브랜드, 질문 분야, 질문 링크와 함께 정리합니다. '
        '퍼즐 18개 모두 출발과 목표 사이 최단 거리와 칸별 근거가 이번 주 데이터에 있는지 빌드와 검증에서 BFS로 확인합니다.</p>\n'
        '<h2>노이즈 필터</h2>\n'
        '<p>쿠팡, 네이버, 카카오, 구글, 유튜브, 인스타그램, 다음, 아마존 같은 범용 포털/플랫폼 이름과 편의점(CU, GS25, 세븐일레븐, 이마트24), '
        '마켓, 스토어, 통신 결합 상품 이름 ' + str(c["noise_names_filtered"]) + '개는 다른 분야를 잇는 가짜 다리가 되기 쉬워 그래프에서 뺐습니다. '
        '이름 목록은 저장소의 <code>scripts/build_graph.py</code>에 있습니다.</p>\n'
        '<h2>이번 주 스냅샷</h2>\n'
        '<table><thead><tr><th>항목</th><th>값</th></tr></thead><tbody>'
        '<tr><td>측정 주</td><td>' + WEEK_LABEL + ' (' + WEEK_START + '), 방법론 v7.2, API v2</td></tr>'
        '<tr><td>분야 / 질문 / 답변</td><td>' + str(c["categories"]) + '개 분야 / ' + str(c["questions"]) + '개 질문 / '
        + str(c["responses"]) + '개 답변 (모델 ' + str(c["models"]) + '곳)</td></tr>'
        '<tr><td>단어(노드)</td><td>' + num(c["nodes"]) + '개, 답변 안 등장 ' + num(c["mentions"]) + '건</td></tr>'
        '<tr><td>연결(엣지)</td><td>' + num(c["edges"]) + '개 (같은 답변 ' + num(c["edges_a"]) + ' / 같은 출처 '
        + num(c["edges_b"]) + ' / 공유 출처 URL ' + str(c["shared_urls"]) + '개)</td></tr>'
        '<tr><td>퍼즐 / 사실</td><td>' + str(c["puzzles"]) + '개 / ' + str(c["facts"]) + '개</td></tr>'
        '<tr><td>필터한 노이즈 이름</td><td>' + str(c["noise_names_filtered"]) + '개</td></tr>'
        '</tbody></table>\n'
        '<h2>사용한 GenRank API v2 경로</h2>\n'
        '<table><thead><tr><th>경로</th><th>쓰는 곳</th><th>이번 스냅샷</th></tr></thead><tbody>' + api_html + '</tbody></table>\n'
        '<p>주간 갱신 1회에 약 215 쿼터(분야 질문 목록 45 + 질문 123문항 + 분야 순위 45 + runs/categories 2)를 씁니다. '
        '이번 첫 스냅샷은 앞선 스파이크에서 받아 둔 16개 분야 36문항을 재사용해 추가 쿼터 146으로 마쳤습니다. '
        'API 키는 GitHub Actions 시크릿에만 두고 저장소와 화면에는 넣지 않습니다.</p>\n'
        '<h2>갱신과 한계</h2>\n'
        '<ul>'
        '<li>매주 월요일 GitHub Actions가 새 측정 주를 확인하고 같은 스크립트로 그래프, 퍼즐, 사실을 다시 만듭니다.</li>'
        '<li>' + str(c["questions"]) + '개 질문은 이번 주 전체 2,938개 질문의 일부(약 4%)입니다. 표본이 바뀌면 최단 경로와 퍼즐도 달라질 수 있습니다.</li>'
        '<li>AI가 더 자주, 함께 부른 이름은 품질, 판매, 추천 순위가 아닙니다.</li>'
        '<li>분야를 넘는 연결은 ' + str(c["categories"]) + '개 분야 중 4단계 안에 이어지는 ' + str(facts["facts"][2]["headline"])
        + '에 불과하고, 대부분 두 분야에 함께 나오는 33개 이름에서 나옵니다.</li>'
        '<li>같은 출처로 이어지는 다리 일부는 여러 산업 분야를 나란히 담은 산업 보고서(KCSI) 한 문서를 여러 질문이 함께 인용해서 생겼습니다. '
        '같은 문서를 근거로 한 연결이라 인정했지만, 문서 하나의 영향이 크다는 점은 퍼즐을 볼 때 알아 두면 좋습니다.</li>'
        '<li>퍼즐의 출발과 목표 단어는 사람이 고른 뒤 BFS로 최단 거리와 근거를 검증했고, 데이터가 바뀌어 검증에 실패한 쌍은 자동 선택으로 채웁니다.</li>'
        '</ul>\n'
        '<h2>출처와 라이선스</h2>\n'
        '<p>데이터 출처: <a href="' + GENRANK + '" rel="noopener">GenRank.com</a>. GenRank.com 이용약관 제3조에 따라 출처를 표시하고, '
        '인덱스 전체가 아니라 이 화면에 보여 주는 ' + str(c["categories"]) + '개 분야 ' + str(c["questions"]) + '개 질문의 결과만 사용합니다. '
        'GenRank.com은 이 퍼즐의 내용을 보증하지 않습니다.</p>\n'
        '<h2>만든 방법</h2>\n'
        '<p>유정님이 Pickle(AI 비서)과 함께 만들었습니다. 데이터 수집, 그래프 계산, 퍼즐과 사실 생성, 정적 페이지 생성은 저장소의 '
        'Python 스크립트(<code>scripts/fetch_data.py</code>, <code>scripts/build_graph.py</code>, <code>scripts/build_site.py</code>)가 맡고, '
        '화면의 게임은 <code>site/assets/app.js</code>가 <code>docs/data/*.json</code>을 읽어 동작합니다. '
        '글꼴은 Pretendard(오픈소스)이고, 코드는 <a href="' + GITHUB_URL + '" rel="noopener">GitHub 저장소</a>에 있습니다.</p>\n'
        '<h2>화면이 막혔을 때</h2>\n'
        '<p>퍼즐 데이터를 불러오지 못하면 화면에 다시 시도 버튼이 나옵니다. 주소의 퍼즐 번호가 바뀌었으면 오늘의 퍼즐 안내가 나오고, '
        '이어 갈 이웃이 없으면 한 칸 되돌리기를 안내합니다. 이동 횟수를 다 쓰면 게임 오버 카드에서 다시 도전하거나 최단 경로를 볼 수 있습니다. '
        '이번 주 퍼즐이 비어 있으면 목록 대신 안내 문구를 보여 줍니다.</p>\n'
        '</section>\n'
        '</main>\n'
    )
    title = "소개와 데이터 구조 / AI 꼬리물기"
    desc = ("AI 꼬리물기 규칙, 연결 그래프(A 같은 AI 답변 공동 언급, B 같은 출처 인용), 노이즈 필터, 사용한 GenRank API v2 경로와 "
            "측정 주 " + WEEK_LABEL + " 데이터 구조, 한계와 라이선스.")
    return page(base=base, page_key="about", puzzle_id="", title=title, desc=desc,
                canonical_path="about/", body=body)


def build_404():
    body = (
        '<main class="wrap main">\n'
        '<section class="hero"><p class="eyebrow">404</p><h1 class="hero-title">페이지를 찾을 수 없습니다</h1>'
        '<p class="hero-sub">주소가 바뀌었거나 없는 페이지입니다. 오늘의 퍼즐로 돌아가세요.</p>'
        '<p style="margin-top:18px"><a class="btn btn-primary" href="' + SITE_URL + '">오늘의 퍼즐</a> '
        '<a class="btn" href="' + SITE_URL + 'puzzles/">퍼즐 목록</a></p></section>\n'
        '</main>\n'
    )
    return (
        '<!DOCTYPE html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>페이지를 찾을 수 없습니다 / AI 꼬리물기</title>\n'
        '<meta name="robots" content="noindex">\n'
        '<link rel="icon" href="' + SITE_URL + 'favicon.svg" type="image/svg+xml">\n'
        '<link rel="stylesheet" href="' + PRETENDARD_CSS + '">\n'
        '<link rel="stylesheet" href="' + SITE_URL + 'assets/style.css">\n'
        '</head>\n<body data-base="' + SITE_URL + '" data-page="none">\n'
        + header(SITE_URL, "") + body + footer(SITE_URL) +
        '</body>\n</html>\n'
    )


# ---------------------------------------------------------------------------
# og image
# ---------------------------------------------------------------------------
def make_og(graph, puzzles, out_path):
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#FFFFFF")
    d = ImageDraw.Draw(img)

    def font(path, size):
        return ImageFont.truetype(path, size)

    f_brand = font(find_font("Bold"), 30)
    f_h1 = font(find_font("Bold"), 58)
    f_sub = font(find_font("Regular"), 25)
    f_chip = font(find_font("Bold"), 28)
    f_chip_sub = font(find_font("Medium"), 19)
    f_small = font(find_font("Regular"), 21)
    f_link = font(find_font("Medium"), 21)

    teal = "#0F766E"
    ink = "#111827"
    muted = "#6B7280"
    line = "#E5E7EB"
    soft = "#F0FDFA"
    teal_line = "#99F6E4"

    # brand
    d.rounded_rectangle([68, 50, 98, 80], radius=8, fill=teal)
    d.rectangle([76, 63, 90, 67], fill="#FFFFFF")
    d.text((112, 64), "AI 꼬리물기", font=f_brand, fill=ink, anchor="lm")
    d.text((W - 68, 64), "측정 주 " + WEEK_LABEL + " (" + WEEK_START + ")", font=f_small, fill=muted, anchor="rm")

    # headline
    d.text((68, 150), "AI 6곳의 답변을 따라", font=f_h1, fill=ink)
    d.text((68, 228), "단어에서 단어로 꼬리를 잇는 퍼즐", font=f_h1, fill=ink)
    d.text((68, 322), "같은 답변에서 함께 불린 이름과 같은 출처를 인용한 답변을 따라 최단 경로를 찾습니다.", font=f_sub, fill=muted)

    # chain of nodes from today's puzzle
    pz = puzzles["puzzles"][0]
    path = pz["path_names"]
    names = path if len(path) <= 5 else path[:5]
    chip_h = 62
    cy = 430
    x = 68
    arrow_w = 44
    gap = 14
    widths = []
    for nm in names:
        bb = d.textbbox((0, 0), nm, font=f_chip)
        widths.append(max(120, bb[2] - bb[0] + 52))
    total = sum(widths) + arrow_w * (len(names) - 1)
    if total > W - 136:
        # shrink chips proportionally
        scale = (W - 136 - arrow_w * (len(names) - 1)) / sum(widths)
        widths = [int(w * scale) for w in widths]
        total = sum(widths) + arrow_w * (len(names) - 1)
    x = 68
    for i, nm in enumerate(names):
        w = widths[i]
        is_first = i == 0
        is_last = i == len(names) - 1
        if is_first:
            d.rounded_rectangle([x, cy, x + w, cy + chip_h], radius=14, fill=teal)
            d.text((x + w / 2, cy + chip_h / 2), nm, font=f_chip, fill="#FFFFFF", anchor="mm")
        elif is_last:
            d.rounded_rectangle([x, cy, x + w, cy + chip_h], radius=14, fill=soft, outline=teal, width=2)
            d.text((x + w / 2, cy + chip_h / 2), nm, font=f_chip, fill=teal, anchor="mm")
        else:
            d.rounded_rectangle([x, cy, x + w, cy + chip_h], radius=14, fill="#FFFFFF", outline=line, width=2)
            d.text((x + w / 2, cy + chip_h / 2), nm, font=f_chip, fill=ink, anchor="mm")
        # small category under the chip
        x += w
        if i < len(names) - 1:
            d.text((x + arrow_w / 2, cy + chip_h / 2), "→", font=f_chip, fill=teal, anchor="mm")
            x += arrow_w

    # tags under chain
    t_y = cy + chip_h + 28
    d.text((68, t_y), "출발: " + pz["start_name"] + " (" + graph["cats"][pz["start_cat"]][1] + ")", font=f_chip_sub, fill=muted)
    d.text((W - 68, t_y), "목표: " + pz["end_name"] + " (" + graph["cats"][pz["end_cat"]][1] + ") / 최단 " + str(pz["steps"]) + "칸",
           font=f_chip_sub, fill=muted, anchor="ra")

    # footer line
    d.line([68, 556, W - 68, 556], fill=line, width=1)
    d.text((68, 590), "출처: GenRank.com / 45개 분야, 123개 질문, AI 6곳 답변 738개", font=f_small, fill=muted, anchor="lm")
    d.text((W - 68, 590), "yjspheal.github.io/ai-chain-puzzle", font=f_link, fill=teal, anchor="rm")

    img.save(out_path, "PNG", optimize=True)
    return out_path


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    global WEEK_LABEL, WEEK_START, BUILD_DATE, BUILD_DATE_KO, TUTORIAL
    graph = json.load(open(os.path.join(DATA, "graph.json")))
    puzzles = json.load(open(os.path.join(DATA, "puzzles.json")))
    facts = json.load(open(os.path.join(DATA, "facts.json")))
    meta = json.load(open(os.path.join(DATA, "meta.json")))
    evidence = json.load(open(os.path.join(DATA, "evidence.json")))
    WEEK_LABEL = meta.get("week_label", WEEK_LABEL)
    WEEK_START = meta.get("week_start", WEEK_START)
    BUILD_DATE = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()
    bd = datetime.date.fromisoformat(BUILD_DATE)
    BUILD_DATE_KO = "%d년 %d월 %d일 %s" % (bd.year, bd.month, bd.day, "월화수목금토일"[bd.weekday()] + "요일")

    # clean generated pages but keep assets/data dirs to be rewritten
    if os.path.isdir(DOCS):
        for name in os.listdir(DOCS):
            p = os.path.join(DOCS, name)
            if os.path.isdir(p):
                if name in ("assets", "data"):
                    continue
                shutil.rmtree(p)
            else:
                os.remove(p)
    os.makedirs(os.path.join(DOCS, "assets"), exist_ok=True)
    os.makedirs(os.path.join(DOCS, "data"), exist_ok=True)

    def write(rel, content, binary=False):
        path = os.path.join(DOCS, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        mode = "wb" if binary else "w"
        with open(path, mode) as f:
            f.write(content)

    # assets & data
    for name in os.listdir(os.path.join(SITE, "assets")):
        shutil.copy(os.path.join(SITE, "assets", name), os.path.join(DOCS, "assets", name))
    for name in ("graph.json", "evidence.json", "puzzles.json", "meta.json"):
        shutil.copy(os.path.join(DATA, name), os.path.join(DOCS, "data", name))
    facts_pub = json.loads(json.dumps(facts, ensure_ascii=False))
    for f in facts_pub.get("facts", []):
        f["body"] = pub_fact_body(f["body"])
    write("data/facts.json", json.dumps(facts_pub, ensure_ascii=False, separators=(",", ":")) + "\n")
    TUTORIAL = build_tutorial_data(graph, evidence, puzzles)
    if TUTORIAL:
        write("data/tutorial.json", json.dumps(TUTORIAL, ensure_ascii=False, indent=1) + "\n")
        tn = TUTORIAL["nodes"]
        print("tutorial path:", tn[str(TUTORIAL["start"])]["name"], "->", tn[str(TUTORIAL["adj"][str(TUTORIAL["start"])][0])]["name"],
              "->", tn[str(TUTORIAL["goal"])]["name"],
              "| real neighbors:", [tn[str(i)]["name"] for i in TUTORIAL["adj"][str(TUTORIAL["start"])]])
    else:
        print("WARNING: no tutorial pair with evidence found")
    write("favicon.svg", FAVICON)

    # pages
    write("index.html", build_home(graph, puzzles, facts, meta))
    write("puzzles/index.html", build_puzzles_index(graph, puzzles, facts, meta))
    for i, pz in enumerate(puzzles["puzzles"]):
        write("puzzles/" + pz["id"] + "/index.html", build_puzzle_page(graph, puzzles, facts, meta, pz, i))
    write("facts/index.html", build_facts_page(graph, puzzles, facts, meta))
    write("about/index.html", build_about_page(graph, puzzles, facts, meta))
    write("404.html", build_404())

    # robots & sitemap
    write("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: " + SITE_URL + "sitemap.xml\n")
    urls = [""] + ["puzzles/"] + ["puzzles/" + pz["id"] + "/" for pz in puzzles["puzzles"]] + ["facts/", "about/"]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        pr = "1.0" if u == "" else "0.8"
        sm.append("  <url><loc>" + SITE_URL + u + "</loc><lastmod>" + BUILD_DATE + "</lastmod><changefreq>weekly</changefreq><priority>" + pr + "</priority></url>")
    sm.append("</urlset>\n")
    write("sitemap.xml", "\n".join(sm))

    # og image
    make_og(graph, puzzles, os.path.join(DOCS, "og-image.png"))

    # .nojekyll
    write(".nojekyll", "")

    # summary
    print("docs pages:")
    for root, _, files in os.walk(DOCS):
        for f in sorted(files):
            p = os.path.join(root, f)
            print("  %-52s %8.1f KB" % (os.path.relpath(p, DOCS), os.path.getsize(p) / 1024))


if __name__ == "__main__":
    main()
