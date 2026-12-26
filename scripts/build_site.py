#!/usr/bin/env python3
"""Static site generator: data/*.json -> docs/**

Pages
  /                       오늘의 퍼즐 + 내 브랜드 경로 확인하기 + 최단 연결 6가지 + 분야/브랜드 허브
  /puzzles/               퍼즐 목록
  /puzzles/{id}/          퍼즐 하나 (고유 title/description/OG/canonical)
  /custom/                내 브랜드 경로 확인하기 (출발/도착 브랜드 선택, 분야 필터, 허브/대안 경로)
  /brand/{slug}/          브랜드별 정적 페이지 (2,681개)
  /category/{key}/        분야별 정적 페이지 (45개)
  /brands/, /categories/  브랜드/분야 목록 페이지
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


def site_text(s):
    """Escape text for generated HTML, and keep the middle dot out of the raw file.

    A node name such as DALL·E is written as an HTML entity so the browser still shows
    the real name while generated HTML/JS/CSS files never contain the middle dot character.
    """
    return esc(s).replace("·", "&#183;")


def node_slug(nd):
    return nd[1] or nd[0]


def has_batchim(name):
    s = str(name or "").strip()[-1:]
    if not s:
        return False
    c = ord(s)
    if 0xAC00 <= c <= 0xD7A3:
        return (c - 0xAC00) % 28 != 0
    if s.isdigit():
        return int(s) in (0, 1, 3, 6, 7, 8)
    if s.isalpha() and s.isascii():
        return s.lower() in "bcdfgklmnpqrstxz"
    return False


def josa(name, with_b, without_b):
    return str(name) + (with_b if has_batchim(name) else without_b)


def brand_path_abs(slug):
    """Site-root-relative URL path of a brand page (percent-encoded for href/canonical)."""
    return "brand/" + quote(str(slug), safe="") + "/"


def category_path_abs(key):
    return "category/" + quote(str(key), safe="") + "/"


# v10: each brand, category, puzzle and hub page gets its own 1200x630 share image.
def og_brand_url(slug):
    return SITE_URL + "og/brand/" + quote(str(slug), safe="") + ".png"


def og_category_url(key):
    return SITE_URL + "og/category/" + quote(str(key), safe="") + ".png"


def og_puzzle_url(pid):
    return SITE_URL + "og/puzzle/" + quote(str(pid), safe="") + ".png"


def og_page_url(name):
    return SITE_URL + "og/page/" + quote(str(name), safe="") + ".png"


# ---------------------------------------------------------------------------
# deterministic first board (Python copy of app.js selectNeighbors + tagPlan)
# The static HTML must show exactly the tiles the browser script draws first.
# ---------------------------------------------------------------------------
MAX_CHOICES = 8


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


def static_board_for(pz, graph, evidence):
    """First-turn choices for a puzzle, identical to app.js selectNeighbors + tagPlan."""
    nodes = graph["nodes"]
    n = len(nodes)
    adj = [[] for _ in range(n)]
    for a, b, _k in graph["edges"]:
        adj[a].append(b)
        adj[b].append(a)
    evmap = evidence.get("e", {})

    def dist_to(src):
        d = [-1] * n
        d[src] = 0
        q = [src]
        h = 0
        while h < len(q):
            x = q[h]
            h += 1
            for y in adj[x]:
                if d[y] < 0:
                    d[y] = d[x] + 1
                    q.append(y)
        return d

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

    start, end = pz["start"], pz["end"]
    dist_end = dist_to(end)
    cur = start
    pool = [x for x in adj[cur] if x != cur]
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
    seed = (pz["id"] if not pz.get("free") else "free:%d-%d" % (start, end)) + ":" + str(cur)
    choices = seeded_shuffle(chosen, seed)

    tags = [repcat(cur_cat, x) for x in choices]
    cnt = {}
    for t in tags:
        cnt[t] = cnt.get(t, 0) + 1
    top = max(cnt.values()) if cnt else 0
    dc = dist_end[cur] if dist_end else -1
    singleton_answer = any(cnt[tags[i]] == 1 and dist_end[x] == dc - 1 for i, x in enumerate(choices))
    show = not (top >= 6 or singleton_answer)
    return {
        "choices": [{"node": x, "tag_idx": tags[i], "target": x == end} for i, x in enumerate(choices)],
        "show_tags": show,
    }


def pub_fact_body(text):
    """Display wording: GenRank 분야를 회사의 사업 분류(업종)처럼 부르지 않는다."""
    return str(text).replace("업종을", "산업 분야를").replace("업종", "산업 분야")


# short field tags for choice tiles (2-6 chars); kept in sync with app.js CAT_SHORT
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


def short_cat_name(name):
    return CAT_SHORT.get(name, name)


# ---------------------------------------------------------------------------
# shared layout
# ---------------------------------------------------------------------------
def head(title, desc, canonical_path, base, jsonld=None, og_image=None, og_image_alt=None):
    canonical = SITE_URL + canonical_path
    ogimg = og_image or OG_IMAGE_URL
    ogalt = og_image_alt or (SITE_NAME + " 공유 그림")
    ld = ""
    if jsonld:
        ld = ('<script type="application/ld+json">'
              + json.dumps(jsonld, ensure_ascii=False).replace("<", "\\u003c").replace("·", "\\u00b7")
              + "</script>\n")
    return (
        '<!DOCTYPE html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>' + site_text(title) + '</title>\n'
        '<meta name="description" content="' + site_text(desc) + '">\n'
        '<link rel="canonical" href="' + esc(canonical) + '">\n'
        '<meta property="og:type" content="website">\n'
        '<meta property="og:site_name" content="' + SITE_NAME + '">\n'
        '<meta property="og:title" content="' + site_text(title) + '">\n'
        '<meta property="og:description" content="' + site_text(desc) + '">\n'
        '<meta property="og:image" content="' + esc(ogimg) + '">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        '<meta property="og:image:alt" content="' + site_text(ogalt) + '">\n'
        '<meta property="og:url" content="' + esc(canonical) + '">\n'
        '<meta property="og:locale" content="ko_KR">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        '<meta name="twitter:title" content="' + site_text(title) + '">\n'
        '<meta name="twitter:description" content="' + site_text(desc) + '">\n'
        '<meta name="twitter:image" content="' + esc(ogimg) + '">\n'
        '<meta name="twitter:image:alt" content="' + site_text(ogalt) + '">\n'
        '<meta name="theme-color" content="#0F766E">\n'
        '<link rel="icon" href="' + base + 'favicon.svg" type="image/svg+xml">\n'
        '<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>\n'
        '<link rel="stylesheet" href="' + PRETENDARD_CSS + '">\n'
        '<link rel="stylesheet" href="' + base + 'assets/style.css">\n'
        + ld +
        '</head>\n'
    )


def header(base, current):
    items = [("index.html", "오늘의 퍼즐", "오늘", "home"),
             ("puzzles/index.html", "퍼즐 목록", "목록", "puzzles"),
             ("facts/index.html", "그래프에서 찾은 사실", "사실", "facts"),
             ("about/index.html", "소개", "소개", "about")]
    nav = "".join(
        '<a href="' + base + href + '"' + (' aria-current="page"' if key == current else '') + '>'
        '<span class="nl">' + label + '</span><span class="ns">' + short + '</span></a>'
        for href, label, short, key in items)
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
        '<a href="' + base + 'design/index.html">디자인과 데이터 근거</a><span class="sep">/</span>'
        '<a href="' + GITHUB_URL + '" rel="noopener">GitHub 저장소</a><span class="sep">/</span>'
        '<a href="https://www.genrank.com/ko-kr/contest" rel="noopener">GenRank 개발 공모전 2027</a></p>\n'
        '</div>\n</footer>\n'
    )


def page(*, base, page_key, puzzle_id, title, desc, canonical_path, body, jsonld=None, og_image=None, og_image_alt=None):
    pdata = (' data-page="' + page_key + '" data-puzzle="' + esc(puzzle_id) + '"') if puzzle_id else (' data-page="' + page_key + '"')
    return (
        head(title, desc, canonical_path, base, jsonld, og_image=og_image, og_image_alt=og_image_alt)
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
def game_top_html(pz):
    max_moves = pz["steps"] + 2
    return (
        '<div class="game-top">'
        '<h1 class="game-h1" id="hero-title"><span class="gt-word">' + esc(pz["start_name"]) + '</span>'
        '<span class="gt-arrow" aria-hidden="true">→</span>'
        '<span class="gt-word gt-end">' + esc(pz["end_name"]) + '</span></h1>'
        '<div class="gt-meta"><span class="ep-steps" id="ep-progress">남은 ' + str(max_moves) + '칸</span>'
        '<span class="ep-optimal" id="ep-optimal">최단 ' + str(pz["steps"]) + '칸</span></div>'
        '</div>'
    )


def endpoint_src(node_idx, other_idx, graph, evidence):
    """GenRank.com pages that carry the data for one endpoint (brand, field ranking, question)."""
    node = graph["nodes"][node_idx]
    out = {
        "name": node[0],
        "brand_url": e_url(node),
        "cat": graph["cats"][node[2]][1],
        "cat_url": c_url(graph["cats"], node[2]),
        "question": None,
    }
    if other_idx is not None:
        key = "%d-%d" % (min(node_idx, other_idx), max(node_idx, other_idx))
        ev = evidence.get("e", {}).get(key) or [[], []]
        A, B = ev[0] or [], ev[1] or []
        qi = A[0][0] if A else (B[0][0] if B else None)
        if qi is not None:
            qn = graph["questions"][qi]
            out["question"] = {"text": qn[1], "url": q_url(qn)}
    return out


def src_strip_html(pz, graph, evidence):
    """Direct GenRank.com links shown right under the puzzle header (never a plain home link)."""
    path = pz.get("path") or []
    first_other = path[1] if len(path) > 1 else None
    last_other = path[-2] if len(path) > 1 else None
    rows = []
    for label, idx, other in (("출발", pz["start"], first_other), ("목표", pz["end"], last_other)):
        s = endpoint_src(idx, other, graph, evidence)
        pills = (
            '<a class="src-pill src-brand" href="' + esc(s["brand_url"]) + '" target="_blank" rel="noopener" '
            'title="GenRank.com 브랜드 페이지">' + site_text(s["name"]) + '</a>'
            '<a class="src-pill" href="' + esc(s["cat_url"]) + '" target="_blank" rel="noopener" '
            'title="GenRank.com 질문 분야 순위">' + site_text(s["cat"]) + ' 순위</a>'
        )
        if s["question"]:
            pills += ('<a class="src-pill src-q" href="' + esc(s["question"]["url"]) + '" target="_blank" rel="noopener" '
                      'title="GenRank.com 질문 페이지">' + site_text(s["question"]["text"]) + '</a>')
        rows.append('<div class="src-row"><span class="src-k">' + label + '</span>' + pills + '</div>')
    return (
        '<div class="src-strip" aria-label="이 퍼즐이 나온 GenRank.com 페이지">' + "".join(rows) +
        '<p class="src-week">출처: GenRank.com / 측정 주 ' + esc(WEEK_LABEL) + ' (' + esc(WEEK_START) + ')</p></div>'
    )


def static_pathbar_html(pz):
    return (
        '<div class="pathbar" aria-label="지금까지 이은 경로">'
        '<span class="pchip is-start is-current">' + esc(pz["start_name"]) + '</span>'
        '<span class="parrow" aria-hidden="true">→</span>'
        '<span class="pchip is-end">' + esc(pz["end_name"]) + '</span>'
        '</div>'
    )


def static_neighbor_tile(node_idx, tag_idx, show_tag, is_target, graph):
    nd = graph["nodes"][node_idx]
    tag = short_cat_name(graph["cats"][tag_idx][1])
    name = site_text(nd[0])
    return (
        '<button type="button" class="neighbor' + (' is-target' if is_target else '') + '" data-action="pick" '
        'data-node="' + str(node_idx) + '" data-name="' + name + '">'
        '<span class="nb-name">' + name + '</span>' +
        ('' if not show_tag else '<span class="nb-tag">' + site_text(tag) + '</span>') +
        '</button>'
    )


def static_game_html(pz, graph, evidence=None):
    """Server-rendered first board: start/goal words, real GenRank links and the 8 choice tiles.

    app.js picks up from the same state (same deterministic choice rule), so the page is
    readable and playable-looking before the script loads and for crawlers."""
    evidence = evidence or {"e": {}}
    board = static_board_for(pz, graph, evidence)
    tiles = "".join(
        static_neighbor_tile(c["node"], c["tag_idx"], board["show_tags"], c["target"], graph)
        for c in board["choices"])
    return (
        '<section id="game" class="game play-board" aria-live="polite">\n'
        '<div class="game-static">\n'
        + game_top_html(pz) + src_strip_html(pz, graph, evidence) + '\n'
        + static_pathbar_html(pz) +
        '<div class="board">'
        '<div class="board-controls">'
        '<button type="button" class="link-btn" data-action="undo" disabled aria-label="한 칸 되돌리기">← 뒤로</button>'
        '<button type="button" class="link-btn" data-action="restart">다시 시작</button>'
        '<button type="button" class="link-btn" data-action="hint">힌트</button>'
        '<button type="button" class="link-btn link-giveup" data-action="giveup">포기하고 정답 보기</button>'
        '</div>'
        '<div class="neighbors" id="neighbors" data-tags="' + ('shown' if board['show_tags'] else 'hidden') + '">'
        + tiles + '</div>'
        '</div>'
        '<noscript><p class="noscript-note">이 퍼즐은 자바스크립트로 동작합니다. 브라우저에서 자바스크립트를 허용해 주세요.</p></noscript>'
        '</div>\n</section>'
    )


def puzzle_card(pz, cats, base, today_id=None):
    cls = "puzzle-card" + (" is-today" if pz["id"] == today_id else "")  # is-today = home's first puzzle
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


# ---------------------------------------------------------------------------
# v8: facts with a real shortest connection (path + AI answer snippet + GenRank links)
# ---------------------------------------------------------------------------
# Each fact in data/facts.json gets a `connection` built from the same weekly graph:
#   출발 → 경유 → 도착 real path, the AI answer snippet (or same-source citation) for each
#   hop, and direct GenRank.com brand / question / field links.
# Curated names are verified on every build; if a weekly refresh removes a name, the
# builder falls back to the top connection with real evidence so the section never breaks.
FACT_CONNECTION_PATHS = {
    "bridge-champions": ["코오롱스포츠", "Hoka", "ASICS"],
    "cross-category-scarcity": ["Google Gemini", "Adobe Firefly", "Photoshop"],
    "model-agreement": ["ChatGPT", "뤼튼 (Wrtn)", "클로바 X"],
    "model-length": ["Technivorm Moccamaster KBGV Select", "필립스 1200 시리즈", "Breville Bambino Plus"],
    "two-category-bridges": ["전북은행", "KB증권", "토스증권"],
}

NAME_HTML_ALIASES = {
    "häagen-dazs": ["하겐다즈"],
}


def _clean_snippet(text):
    s = re.sub(r"\[강조 표시 (?:시작|끝)\]\s*", "", str(text or ""))
    return re.sub(r"\s+", " ", s).strip()


def _highlight_variants(names):
    vs = []
    for nm in names or []:
        nm = str(nm or "")
        if not nm:
            continue
        cands = [nm]
        base = re.sub(r"\s*\(.*?\)\s*", " ", nm).strip()
        if base and base != nm:
            cands.append(base)
        for a in NAME_HTML_ALIASES.get(base.strip().lower(), []):
            cands.append(a)
        for v in cands:
            if v and v not in vs:
                vs.append(v)
    vs.sort(key=lambda x: -len(x))
    return vs


def highlight_quote_html(text, names):
    """Same highlight rule as app.js highlightQuote; middle dots become &#183; in the file."""
    text = str(text if text is not None else "")
    vs = _highlight_variants(names)
    if not vs:
        return site_text(text)
    pat = re.compile("(" + "|".join(re.escape(v) for v in vs) + ")", re.IGNORECASE)
    parts = pat.split(text)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append('<mark class="rel-mark">' + site_text(part) + "</mark>")
        else:
            out.append(site_text(part))
    return "".join(out)


def build_fact_connections(graph, puzzles, facts, evidence):
    nodes, cats, questions, models = graph["nodes"], graph["cats"], graph["questions"], graph["models"]
    byname = {}
    for i, n in enumerate(nodes):
        byname.setdefault(n[0], i)
    kindmap = {}
    adj = {}
    for a, b, k in graph["edges"]:
        kindmap[(min(a, b), max(a, b))] = k
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    evmap = evidence.get("e", {})
    snippets, urls = evidence.get("snippets", []), evidence.get("urls", [])

    def has_snippet(a, b):
        ev = evmap.get("%d-%d" % (min(a, b), max(a, b))) or [[], []]
        return any(r[2] is not None and 0 <= r[2] < len(snippets) for r in (ev[0] or []))

    def step_obj(a, b):
        key = (min(a, b), max(a, b))
        k = kindmap.get(key, 0)
        ev = evmap.get("%d-%d" % key) or [[], []]
        A, B = ev[0] or [], ev[1] or []
        badges = []
        if k & 1:
            badges.append({"text": "AI 답변에 함께 언급", "src": False})
        if k & 2:
            dom = ""
            for r in B[:1]:
                if 0 <= r[4] < len(urls):
                    u = urls[r[4]]
                    dom = u[2] or u[1] or u[0]
            badges.append({"text": "같은 출처 사이트 인용" + (" (" + dom + ")" if dom else ""), "src": True})
        qobj, model, snip = None, None, None
        for rec in A:
            if rec[2] is not None and 0 <= rec[2] < len(snippets):
                qn = questions[rec[0]]
                qobj = {"text": qn[1], "url": q_url(qn)}
                model = models[rec[1]][1]
                snip = snippets[rec[2]]
                break
        if qobj is None and A:
            qn = questions[A[0][0]]
            qobj = {"text": qn[1], "url": q_url(qn)}
            model = models[A[0][1]][1]
        brecs = []
        if snip is None:
            for r in B[:1]:
                q1, m1, q2, m2, ui = r[:5]
                u = urls[ui] if 0 <= ui < len(urls) else ["", "", ""]
                qn1, qn2 = questions[q1], questions[q2]
                brecs.append({
                    "domain": u[2] or u[1] or u[0], "url": u[0],
                    "q1": qn1[1], "q1u": q_url(qn1), "m1": models[m1][1],
                    "q2": qn2[1], "q2u": q_url(qn2), "m2": models[m2][1],
                })
        return k, badges, qobj, model, snip, brecs

    def conn_from_ids(idx_list):
        if not idx_list or len(idx_list) < 2:
            return None
        for a, b in zip(idx_list, idx_list[1:]):
            if (min(a, b), max(a, b)) not in kindmap:
                return None
        steps = []
        for j, (a, b) in enumerate(zip(idx_list, idx_list[1:])):
            k, badges, qobj, model, snip, brecs = step_obj(a, b)
            if not (snip or brecs):
                return None
            steps.append({
                "no": j + 1, "a_idx": a, "b_idx": b, "kind": k,
                "a_name": nodes[a][0], "b_name": nodes[b][0],
                "badges": badges, "question": qobj, "model": model,
                "snippet": snip, "b_records": brecs,
            })
        out_nodes = []
        for j, i in enumerate(idx_list):
            nd = nodes[i]
            pos = "출발" if j == 0 else ("도착" if j == len(idx_list) - 1 else "경유")
            out_nodes.append({
                "idx": i, "name": nd[0], "slug": nd[1] or nd[0],
                "cat": cats[nd[2]][1], "cats": [cats[c][1] for c in nd[3]],
                "url": e_url(nd), "pos": pos,
            })
        brand_links, seen = [], set()
        for s in steps:
            for i in (s["a_idx"], s["b_idx"]):
                if i not in seen:
                    seen.add(i)
                    brand_links.append({"name": nodes[i][0], "url": e_url(nodes[i])})
        cat_links, seen_cat = [], set()
        for i in idx_list:
            for c in nodes[i][3]:
                if c not in seen_cat:
                    seen_cat.add(c)
                    cat_links.append({"name": cats[c][1], "url": c_url(cats, c)})
        qlinks, qseen = [], set()
        for s in steps:
            if s["question"] and s["question"]["url"] not in qseen:
                qseen.add(s["question"]["url"])
                qlinks.append(s["question"])
            for b in s["b_records"]:
                for txt, u in ((b["q1"], b["q1u"]), (b["q2"], b["q2u"])):
                    if u not in qseen:
                        qseen.add(u)
                        qlinks.append({"text": txt, "url": u})
        return {
            "steps": steps, "nodes": out_nodes, "steps_count": len(idx_list) - 1,
            "brand_links": brand_links, "cat_links": cat_links, "question_links": qlinks,
            "week": "%s (%s)" % (WEEK_LABEL, WEEK_START),
        }

    def resolve_names(names):
        idx = []
        for nm in names:
            if nm not in byname:
                return None
            idx.append(byname[nm])
        if len(set(idx)) != len(idx):
            return None
        return conn_from_ids(idx)

    facts_list = facts.get("facts", [])
    plist = puzzles.get("puzzles", [])
    out = {}
    for f in facts_list:
        cid = f["id"]
        conn = None
        if cid == "icecream-to-insurance" and len(plist) > 1:
            conn = conn_from_ids(plist[1]["path"])
        if conn is None and cid in FACT_CONNECTION_PATHS:
            conn = resolve_names(FACT_CONNECTION_PATHS[cid])
        if conn is None:
            best = None
            for (a, b), k in kindmap.items():
                if not (k & 1) or not has_snippet(a, b):
                    continue
                sc = nodes[a][4] + nodes[b][4]
                if best is None or sc > best[0]:
                    best = (sc, a, b)
            if best is not None:
                _, a, b = best
                ext = None
                for c in sorted(adj.get(b, []), key=lambda x: -nodes[x][4]):
                    if c != a and has_snippet(b, c):
                        ext = c
                        break
                conn = conn_from_ids([a, b] + ([ext] if ext is not None else []))
            if conn is None and plist:
                conn = conn_from_ids(plist[0]["path"])
        if conn:
            conn["fact_id"] = cid
            out[cid] = conn
    return out


def conn_block_html(conn):
    parts = ['<div class="conn-path" aria-label="최단 연결 경로">']
    for j, nd in enumerate(conn["nodes"]):
        pos = nd["pos"]
        cls = "is-start" if pos == "출발" else ("is-end" if pos == "도착" else "is-via")
        parts.append(
            '<a class="conn-node ' + cls + '" href="' + esc(nd["url"]) + '" target="_blank" rel="noopener" '
            'title="GenRank.com 브랜드 페이지"><span class="cn-pos">' + pos + '</span>'
            '<span class="cn-name">' + site_text(nd["name"]) + '</span>'
            '<span class="cn-cat">' + site_text(nd["cat"]) + '</span></a>'
        )
        if j < len(conn["nodes"]) - 1:
            parts.append('<span class="conn-arrow" aria-hidden="true">→</span>')
    parts.append('</div><ol class="conn-steps">')
    for st in conn["steps"]:
        badge_html = "".join(
            '<span class="rel-badge' + (' rel-badge-src' if b["src"] else '') + '">' + site_text(b["text"]) + '</span>'
            for b in st["badges"])
        head = '<div class="conn-step-head"><span class="step-no">' + str(st["no"]) + '칸</span>' + badge_html
        if st.get("question"):
            head += ('<a class="conn-q" href="' + esc(st["question"]["url"]) + '" target="_blank" rel="noopener">'
                     + site_text(st["question"]["text"]) + '</a>')
        if st.get("model"):
            head += '<span class="rel-model">' + site_text(st["model"]) + '</span>'
        head += '</div>'
        body = ""
        if st.get("snippet"):
            body += ('<blockquote class="conn-quote">'
                     + highlight_quote_html(_clean_snippet(st["snippet"]), [st["a_name"], st["b_name"]]) + '</blockquote>')
        if not st.get("snippet"):
            if st.get("b_records"):
                for b in st["b_records"]:
                    body += (
                        '<div class="conn-src">'
                        '<div class="conn-src-head"><span class="rel-tag">같은 출처 사이트 인용</span>'
                        '<a class="rel-domain" href="' + esc(b["url"]) + '" target="_blank" rel="noopener nofollow">'
                        + site_text(b["domain"]) + '</a></div>'
                        '<div class="conn-src-row"><span class="rel-cmp-k">질문 1</span><a class="rel-q" href="' + esc(b["q1u"])
                        + '" target="_blank" rel="noopener">' + site_text(b["q1"]) + '</a><span class="rel-model">'
                        + site_text(b["m1"]) + '</span></div>'
                        '<div class="conn-src-row"><span class="rel-cmp-k">질문 2</span><a class="rel-q" href="' + esc(b["q2u"])
                        + '" target="_blank" rel="noopener">' + site_text(b["q2"]) + '</a><span class="rel-model">'
                        + site_text(b["m2"]) + '</span></div>'
                        '<p class="conn-src-note">서로 다른 두 질문의 답변이 이 출처를 함께 인용했습니다.</p></div>'
                    )
            else:
                body += '<p class="rel-note">이 답변에서 두 이름이 함께 언급됐어요.</p>'
        parts.append('<li class="conn-step" data-a="' + str(st["a_idx"]) + '" data-b="' + str(st["b_idx"]) + '">'
                     + head + body + '</li>')
    parts.append('</ol><div class="conn-links">')
    parts.append('<span class="rel-link-set"><span class="rel-lk-label">GenRank 브랜드</span><span class="rel-pills">'
                 + "".join('<a class="rel-pill" href="' + esc(x["url"]) + '" target="_blank" rel="noopener">'
                           + site_text(x["name"]) + '</a>' for x in conn["brand_links"])
                 + '</span></span>')
    parts.append('<span class="rel-link-set"><span class="rel-lk-label">GenRank 질문</span><span class="rel-pills">'
                 + "".join('<a class="rel-pill conn-pill-q" href="' + esc(x["url"]) + '" target="_blank" rel="noopener">'
                           + site_text(x["text"]) + '</a>' for x in conn["question_links"])
                 + '</span></span>')
    parts.append('<span class="rel-link-set"><span class="rel-lk-label">GenRank 질문 분야</span><span class="rel-pills">'
                 + "".join('<a class="rel-pill" href="' + esc(x["url"]) + '" target="_blank" rel="noopener">'
                           + site_text(x["name"]) + '</a>' for x in conn["cat_links"])
                 + '</span></span>')
    parts.append('<span class="rel-week">측정 주 ' + esc(conn["week"]) + '</span></div>')
    return "".join(parts)


def connection_card_html(fact, idx, conn, show_stats=False, show_groups=False):
    stats = ""
    if show_stats:
        st = "".join('<div><dt>' + site_text(s["label"]) + '</dt><dd>' + site_text(s["value"]) + '</dd></div>'
                     for s in fact.get("stats", []))
        if st:
            stats = '<dl class="fact-stats">' + st + '</dl>'
    groups = ""
    if show_groups and fact.get("groups"):
        rows = "".join(
            '<tr><td>' + site_text(g["cats"][0]) + ' ↔ ' + site_text(g["cats"][1]) + '</td><td>'
            + site_text(", ".join(g["names"])) + '</td></tr>' for g in fact["groups"])
        groups = ('<details class="conn-groups"><summary>두 분야에 함께 나온 이름 ' + str(len(fact["groups"]))
                  + '쌍 전체 보기</summary><table class="fact-table"><thead><tr><th>두 분야</th><th>함께 나온 이름</th>'
                  '</tr></thead><tbody>' + rows + '</tbody></table></details>')
    return (
        '<article class="conn-card" id="conn-' + esc(fact["id"]) + '" data-fact="' + esc(fact["id"]) + '">'
        '<span class="fact-anchor" id="' + esc(fact["id"]) + '"></span>'
        '<div class="conn-head"><span class="fact-kicker">사실 ' + str(idx + 1).zfill(2) + '</span>'
        '<span class="fact-headline">' + site_text(fact["headline"]) + '</span></div>'
        '<h3 class="conn-title">' + site_text(fact["title"]) + '</h3>'
        '<p class="conn-result">' + site_text(pub_fact_body(fact["body"])) + '</p>'
        + (conn_block_html(conn) if conn else '') +
        stats + groups +
        '</article>'
    )


def connections_section_html(facts, meta, base, link_to_facts=True):
    c = meta["counts"]
    cards = "".join(
        connection_card_html(f, i, f.get("connection"), show_stats=False) for i, f in enumerate(facts["facts"]))
    more = ('<a href="' + base + 'facts/index.html">사실 수치와 표까지 보기 →</a>') if link_to_facts else ''
    return (
        '<section class="section" id="connections" aria-labelledby="connections-title">\n'
        '<div class="section-head"><h2 id="connections-title">데이터에서 찾은 최단 연결 '
        + str(facts["count"]) + '가지</h2>' + more + '</div>\n'
        '<p class="conn-intro">' + str(c["categories"]) + '개 분야, ' + num(c["questions"]) + '개 질문, AI '
        + str(c["models"]) + '곳의 답변 ' + num(c["responses"])
        + '개를 연결망으로 엮어 찾은 결과입니다. 연결마다 실제 경로와 AI 답변 원문 발췌, '
        'GenRank.com 원문 링크를 붙였습니다. 경로의 단어를 누르면 GenRank.com 브랜드 페이지가 열립니다.</p>\n'
        '<div class="conn-list">' + cards + '</div>\n'
        '</section>\n'
    )


def flow_guide_html():
    return (
        '<section class="section prose flow-guide" id="after-solve">\n'
        '<h2>퍼즐을 풀면</h2>\n'
        '<ol>'
        '<li>목표에 닿으면 <strong>성공! N칸 만에 도착 (최단 K칸)</strong>과 지나온 칸마다의 연결 근거(질문, AI 답변 발췌, GenRank 링크)가 나옵니다.</li>'
        '<li><strong>다음 할 일</strong> 카드에서 경유한 브랜드의 GenRank.com 페이지를 열고, '
        '<strong>내가 찾은 경로와 AI 최단 경로</strong>를 한 칸씩 나란히 비교합니다.</li>'
        '<li>같은 카드에서 <strong>다음 퍼즐 바로 풀기</strong>, <strong>오늘의 퍼즐 결과 복사</strong>, '
        '<strong>사실 근거 보러 가기</strong>로 바로 이어집니다.</li>'
        '</ol>\n'
        '<p>막히면 <strong>힌트</strong>를 한 번 쓸 수 있고, <strong>포기하고 정답 보기</strong>를 누르면 최단 경로와 같은 결과 화면이 열립니다.</p>\n'
        '</section>\n'
    )


def surprise_section_html(facts, puzzles, base=""):
    """v10: the most surprising shortest connection (ice cream to car insurance) on the home top.

    Only real data from the weekly snapshot: path nodes, per-hop question, AI service name,
    quote excerpt, same-source citation domain, and the scarcity counts from fact 03.
    """
    flist = facts.get("facts", [])
    f = next((x for x in flist if x.get("id") == "icecream-to-insurance" and x.get("connection")), None)
    if not f:
        return ""
    conn = f["connection"]
    nodes = conn["nodes"]
    start, end = nodes[0], nodes[-1]
    steps = conn.get("steps", [])
    if len(nodes) < 3 or not steps:
        return ""
    sc = next((x for x in flist if x.get("id") == "cross-category-scarcity"), None)
    scarcity = sc["stats"][0]["value"] if sc and sc.get("stats") else ""
    models = []
    for st in steps:
        if st.get("model") and st["model"] not in models:
            models.append(st["model"])
        for b in st.get("b_records") or []:
            for m in (b.get("m1"), b.get("m2")):
                if m and m not in models:
                    models.append(m)
    src_step = next((st for st in steps if st.get("b_records")), None)
    lead = (site_text(start["name"]) + "(" + site_text(start["cat"]) + ")에서 " + site_text(end["name"])
            + "(" + site_text(end["cat"]) + ")까지 " + str(conn["steps_count"]) + "칸으로 이어집니다.")
    if scarcity:
        parts = [p.strip() for p in str(scarcity).split("/")]
        if len(parts) == 2:
            lead += (" 45개 분야 " + site_text(parts[1]) + " 가운데 4단계 안에 서로 이어지는 쌍은 "
                     + site_text(parts[0]) + "뿐이고, 이 경로는 그 안에 듭니다.")
        else:
            lead += (" 45개 분야 중 4단계 안에 서로 이어지는 쌍은 " + site_text(scarcity) + "뿐이고, 이 경로는 그 안에 듭니다.")
    if src_step and src_step.get("b_records"):
        b = src_step["b_records"][0]
        lead += (" 마지막 다리는 '" + site_text(b["q1"]) + "'과 '" + site_text(b["q2"]) + "' 답변이 같은 출처("
                 + site_text(b["domain"]) + ")를 함께 인용해서 생겼습니다.")
    model_line = ", ".join(site_text(m) for m in models[:5])
    pz = next((p for p in puzzles.get("puzzles", [])
               if p["start_name"] == start["name"] and p["end_name"] == end["name"]), None)
    btn = ""
    if pz:
        btn = ('<a class="btn btn-primary" id="surprise-puzzle" href="' + base + 'puzzles/' + pz["id"] + '/">'
               '이 연결을 퍼즐로 풀기: ' + pz["id"] + ' ' + site_text(pz["start_name"]) + ' → ' + site_text(pz["end_name"])
               + ' (' + str(pz["steps"]) + '칸)</a>')
    return (
        '<section class="section spot" id="surprise" aria-labelledby="surprise-title">\n'
        '<div class="spot-card">\n'
        '<p class="spot-kicker">이번 주 가장 의외의 연결</p>\n'
        '<h2 class="spot-title" id="surprise-title">아이스크림에서 자동차 보험까지, '
        + str(conn["steps_count"]) + '칸</h2>\n'
        '<p class="spot-lead">' + lead + '</p>\n'
        '<p class="spot-model-line"><span class="spot-model-k">답한 AI 서비스</span>' + model_line + '</p>\n'
        + conn_block_html(conn) + '\n'
        '<p class="spot-actions">' + btn
        + '<a class="btn" href="' + base + 'facts/index.html#' + esc(f["id"]) + '">사실 페이지에서 수치까지 보기</a></p>\n'
        '</div>\n'
        '</section>\n'
    )


def daily_bar_html(puzzles):
    pz = today_puzzle(puzzles)
    d = datetime.date.fromisoformat(BUILD_DATE)
    date_ko = "%d월 %d일 %s" % (d.month, d.day, "월화수목금토일"[d.weekday()] + "요일")
    link = ""
    if pz:
        link = ('<a class="db-link" id="daily-link" data-pid="' + pz["id"] + '" href="puzzles/' + pz["id"] + '/">퍼즐 '
                + pz["id"] + ' ' + site_text(pz["start_name"]) + ' → ' + site_text(pz["end_name"])
                + ' (최단 ' + str(pz["steps"]) + '칸) 풀기 →</a>')
    return (
        '<div class="daily-bar" id="daily-bar" aria-label="오늘의 퍼즐과 기록">'
        '<span class="db-main"><span class="db-k">오늘의 퍼즐</span>'
        '<span class="db-date" id="daily-date">' + date_ko + '</span>' + link + '</span>'
        '<span class="db-side"><span class="db-stats" id="daily-stats">아직 푼 퍼즐이 없습니다</span>'
        '<a class="db-rand" id="daily-random" href="puzzles/index.html" data-action="random-puzzle">랜덤 한 판</a></span>'
        '</div>'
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
        '<button type="button" class="tut-opt" data-tut-node="' + str(i) + '" data-tut-cat="' + esc(nodes[str(i)]["cat"]) + '">'
        '<span class="tut-name">' + esc(nodes[str(i)]["name"]) + '</span>'
        '<span class="tut-cat">' + esc(short_cat_name(nodes[str(i)]["cat"])) + '</span></button>'
        for i in opt_ids)
    data_json = json.dumps(tut, ensure_ascii=False).replace("</", "<\\/")
    cta = "퍼즐 시작하기"
    return (
        '<div class="tut-overlay" id="tutorial" hidden>\n'
        '<div class="tut-card" role="dialog" aria-modal="true" aria-labelledby="tut-title" tabindex="-1">\n'
        '<h2 class="tut-title" id="tut-title">놀이 방법</h2>\n'
        '<ol class="tut-rules">\n'
        '<li>지금 단어와 이어진 이웃을 눌러 목표까지 이동해요. 최단 거리보다 <strong>2번까지 더</strong> 누를 수 있고, '
        '못 가면 <strong>처음부터 다시</strong> 하거나 <strong>정답 보기</strong>를 할 수 있어요.</li>\n'
        '<li><strong>AI 답변에 함께 언급된 단어</strong>를 따라가는 퍼즐이라, <strong>예상 밖의 분야</strong>로도 이어져요.</li>\n'
        '</ol>\n'
        '<div class="tut-try">\n'
        '<p class="tut-try-title">' + esc(s["name"]) + '와 실제로 연결된 이웃 ' + str(len(opt_ids)) + '개 누르기</p>\n'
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
    return ('<button type="button" class="tut-open" data-action="open-tutorial" '
            'aria-haspopup="dialog" aria-controls="tutorial">놀이 방법</button>\n')


# ---------------------------------------------------------------------------
# v9: brand & category static pages, custom path builder, internal link hubs
# ---------------------------------------------------------------------------
PERSONA_LINE = ("주간 마케팅 회의 10분 전, AI 답변에서 내 브랜드가 어떤 경쟁 브랜드와 함께 묶이는지 확인하는 브랜드 담당자를 위한 퍼즐입니다.")
CUSTOM_INTRO = ("회의 10분 전, 출발에 내 브랜드를 넣고 도착에 비교할 브랜드를 고르세요. 이번 주 데이터에서 두 브랜드가 실제로 이어지는지 계산해 최단 경로를 바로 한 판으로 열어 줍니다. "
                "이어지지 않으면 가장 가까운 허브 브랜드와 대안 경로를 안내합니다.")


class SiteCtx:
    """Precomputed lookups shared by the brand / category / custom page builders."""

    def __init__(self, graph, puzzles, facts, meta, evidence):
        self.graph = graph
        self.puzzles = puzzles
        self.facts = facts
        self.meta = meta
        self.evidence = evidence
        self.nodes = graph["nodes"]
        self.cats = graph["cats"]
        self.questions = graph["questions"]
        self.models = graph["models"]
        n = len(self.nodes)
        self.adj = [[] for _ in range(n)]
        self.kind = {}
        for a, b, k in graph["edges"]:
            self.adj[a].append(b)
            self.adj[b].append(a)
            self.kind[(min(a, b), max(a, b))] = k
        self.evmap = evidence.get("e", {})
        self.urls = evidence.get("urls", [])
        self.deg = [len(x) for x in self.adj]
        self.by_name = {}
        for i, nd in enumerate(self.nodes):
            self.by_name.setdefault(nd[0], i)
        self.by_cat = {c: [] for c in range(len(self.cats))}
        for i, nd in enumerate(self.nodes):
            self.by_cat.setdefault(nd[2], []).append(i)
        for c in self.by_cat:
            self.by_cat[c].sort(key=lambda i: (self.nodes[i][5] if self.nodes[i][5] is not None else 999,
                                               -self.nodes[i][4], self.nodes[i][0]))
        self.questions_by_cat = {c: [] for c in range(len(self.cats))}
        for qi, q in enumerate(self.questions):
            self.questions_by_cat.setdefault(q[2], []).append(qi)
        self.puzzles_by_node = {}
        for pz in puzzles["puzzles"]:
            for i in pz["path"]:
                self.puzzles_by_node.setdefault(i, []).append(pz)
        self.puzzles_by_cat = {c: [] for c in range(len(self.cats))}
        for pz in puzzles["puzzles"]:
            for c in (pz["start_cat"], pz["end_cat"]):
                lst = self.puzzles_by_cat.setdefault(c, [])
                if pz not in lst:
                    lst.append(pz)
        self.edges_by_cat = {c: [] for c in range(len(self.cats))}
        for (a, b), k in self.kind.items():
            for c in sorted(set(self.nodes[a][3]) & set(self.nodes[b][3])):
                self.edges_by_cat.setdefault(c, []).append((a, b, k))
        for c in self.edges_by_cat:
            self.edges_by_cat[c].sort(key=lambda t: (-self.edge_strength(t[0], t[1]),
                                                     -self.nodes[t[0]][4] - self.nodes[t[1]][4],
                                                     self.nodes[t[0]][0], self.nodes[t[1]][0]))
        self.top_brands = sorted(range(n), key=lambda i: (-self.nodes[i][4], -self.deg[i], self.nodes[i][0]))

    def edge_strength(self, a, b):
        ev = self.evmap.get("%d-%d" % (min(a, b), max(a, b))) or [[], []]
        return len(ev[0] or []) + len(ev[1] or [])

    def edge_relation(self, a, b):
        key = (min(a, b), max(a, b))
        k = self.kind.get(key, 0)
        ev = self.evmap.get("%d-%d" % key) or [[], []]
        A, B = ev[0] or [], ev[1] or []
        domain = ""
        for r in B[:1]:
            if 0 <= r[4] < len(self.urls):
                u = self.urls[r[4]]
                domain = u[2] or u[1] or u[0]
        badges = []
        if k & 1:
            badges.append({"text": "AI 답변에 함께 언급", "src": False})
        if k & 2:
            badges.append({"text": "같은 출처 사이트 인용" + (" (" + domain + ")" if domain else ""), "src": True})
        qi = None
        if A:
            qi = A[0][0]
        elif B:
            qi = B[0][0]
        q = None
        if qi is not None and 0 <= qi < len(self.questions):
            qn = self.questions[qi]
            q = {"text": qn[1], "url": q_url(qn)}
        return {"kind": k, "badges": badges, "domain": domain, "question": q, "strength": len(A) + len(B)}


def _badge_spans(badges):
    return "".join(
        '<span class="rel-badge' + (' rel-badge-src' if b["src"] else '') + '">' + site_text(b["text"]) + '</span>'
        for b in badges)


def custom_path_form_html(graph):
    cats = graph["cats"]
    opts = "".join('<option value="' + esc(c[0]) + '">' + site_text(c[1]) + '</option>' for c in cats)
    return (
        '<div class="cp-form" id="cp-form" role="group" aria-label="출발 브랜드와 도착 브랜드 고르기">\n'
        '<div class="free-fields">\n'
        '<div class="fp-field"><label for="fp-from">출발 브랜드</label>'
        '<input id="fp-from" type="text" autocomplete="off" placeholder="예: 하나은행" aria-describedby="fp-msg">'
        '<div class="fp-suggest" id="fp-from-list" hidden></div></div>\n'
        '<div class="fp-field"><label for="fp-to">도착 브랜드</label>'
        '<input id="fp-to" type="text" autocomplete="off" placeholder="예: DB손해보험" aria-describedby="fp-msg">'
        '<div class="fp-suggest" id="fp-to-list" hidden></div></div>\n'
        '<button type="button" class="btn btn-primary" id="fp-go" data-action="fp-start">경로 확인하고 한 판 풀기</button>\n'
        '</div>\n'
        '<div class="cp-filters">\n'
        '<div class="cp-cat-field"><label for="fp-cat">분야로 좁히기</label>'
        '<select id="fp-cat"><option value="">전체 분야 (' + str(len(cats)) + '개)</option>' + opts + '</select></div>\n'
        '<button type="button" class="btn btn-sm" data-action="fp-random">아무 두 브랜드</button>\n'
        '</div>\n'
        '</div>\n'
        '<div class="free-msg" id="fp-msg" role="status"></div>\n'
        '<div class="cp-quick" id="fp-quick" aria-label="빠른 선택"></div>\n'
        '<div class="cp-result" id="fp-result" hidden></div>\n'
    )


def custom_path_section_html(graph, base, page_key="home"):
    more = ('<a href="' + base + 'custom/index.html">전용 페이지에서 크게 보기 →</a>') if page_key != "custom" else ''
    return (
        '<section class="section custom-path" id="custom-path" aria-labelledby="custom-title">\n'
        '<div class="section-head"><h2 id="custom-title">내 브랜드 경로 확인하기</h2>' + more + '</div>\n'
        '<p class="cp-intro">' + site_text(CUSTOM_INTRO) + '</p>\n'
        '<div class="free-panel cp-panel">\n' + custom_path_form_html(graph) + '</div>\n'
        '</section>\n'
    )


def categories_section_html(ctx, base):
    cards = []
    for cidx, c in enumerate(ctx.cats):
        key, name = c[0], c[1]
        n_brands = len(ctx.by_cat.get(cidx, []))
        n_q = len(ctx.questions_by_cat.get(cidx, []))
        cards.append(
            '<a class="cat-card" href="' + base + category_path_abs(key) + '">'
            '<span class="cc-name">' + site_text(name) + '</span>'
            '<span class="cc-meta">브랜드 ' + str(n_brands) + '개 / 질문 ' + str(n_q) + '개</span></a>')
    return (
        '<section class="section" id="categories" aria-labelledby="categories-title">\n'
        '<div class="section-head"><h2 id="categories-title">분야별로 보기</h2>'
        '<a href="' + base + 'categories/index.html">분야 페이지 ' + str(len(ctx.cats)) + '개 →</a></div>\n'
        '<p class="conn-intro">분야마다 따로 열리는 페이지에서 그 분야의 브랜드, 질문, 자주 이어진 연결을 봅니다. 분야 이름을 누르면 분야 페이지로 갑니다.</p>\n'
        '<div class="cat-grid">' + "".join(cards) + '</div>\n'
        '</section>\n'
    )


def brands_section_html(ctx, base, limit=24):
    items = []
    for i in ctx.top_brands[:limit]:
        nd = ctx.nodes[i]
        items.append(
            '<a class="brand-card" href="' + base + brand_path_abs(node_slug(nd)) + '">'
            '<span class="bc-name">' + site_text(nd[0]) + '</span>'
            '<span class="bc-meta">' + site_text(short_cat_name(ctx.cats[nd[2]][1])) + ' / AI 답변 '
            + str(nd[4]) + '개</span></a>')
    return (
        '<section class="section" id="brands" aria-labelledby="brands-title">\n'
        '<div class="section-head"><h2 id="brands-title">브랜드별로 보기</h2>'
        '<a href="' + base + 'brands/index.html">전체 브랜드 ' + num(len(ctx.nodes)) + '개 →</a></div>\n'
        '<p class="conn-intro">이번 주 AI 답변에서 이름이 많이 오른 브랜드입니다. 브랜드 이름을 누르면 그 브랜드만 따로 정리한 페이지로 갑니다.</p>\n'
        '<div class="brand-grid">' + "".join(items) + '</div>\n'
        '</section>\n'
    )


def build_brand_page(ctx, idx):
    nd = ctx.nodes[idx]
    name, _slab, cat, cats, mentions, rk = nd
    slug = node_slug(nd)
    base = "../../"
    cat_name = ctx.cats[cat][1]
    cat_key = ctx.cats[cat][0]
    deg = ctx.deg[idx]
    self_path = brand_path_abs(slug)
    nbrs = [(o, ctx.edge_relation(idx, o)) for o in ctx.adj[idx]]
    nbrs.sort(key=lambda t: (-t[1]["strength"], -ctx.nodes[t[0]][4], ctx.nodes[t[0]][0]))
    top_nbrs = nbrs[:12]

    nb_items = []
    for o, rel in top_nbrs:
        ond = ctx.nodes[o]
        q = rel["question"]
        nb_items.append(
            '<li class="bn-item" data-node="' + str(o) + '">'
            '<div class="bn-head">'
            '<a class="bn-name" href="' + base + brand_path_abs(node_slug(ond)) + '">' + site_text(ond[0]) + '</a>'
            '<span class="bn-cat">' + site_text(short_cat_name(ctx.cats[ond[2]][1])) + '</span>'
            + _badge_spans(rel["badges"]) + '</div>'
            + ('<a class="bn-q" href="' + esc(q["url"]) + '" target="_blank" rel="noopener">' + site_text(q["text"]) + '</a>' if q else '')
            + '</li>')

    siblings = [i for i in ctx.by_cat.get(cat, []) if i != idx][:12]
    sibling_chips = "".join(
        '<a class="chip" href="' + base + brand_path_abs(node_slug(ctx.nodes[i])) + '">' + site_text(ctx.nodes[i][0]) + '</a>'
        for i in siblings)
    other_cat_links = "".join(
        '<a class="rel-pill" href="' + base + category_path_abs(ctx.cats[c][0]) + '">' + site_text(ctx.cats[c][1]) + '</a>'
        for c in cats if c != cat)

    pz_list = ctx.puzzles_by_node.get(idx, [])
    if pz_list:
        pz_title = "이 브랜드가 나오는 퍼즐 " + str(len(pz_list)) + "개"
    else:
        pz_list = ctx.puzzles_by_cat.get(cat, []) or ctx.puzzles["puzzles"][:3]
        pz_title = "이 분야 퍼즐 " + str(len(pz_list)) + "개"
    pz_html = "".join(puzzle_card(p, ctx.cats, base) for p in pz_list)

    rank_txt = (str(rk) + "위") if rk is not None else "20위 밖"
    nbr_names = ", ".join(ctx.nodes[o][0] for o, _ in top_nbrs[:3])
    title = name + ": AI 답변 연결 " + str(deg) + "개, " + cat_name + " 분야 / AI 꼬리물기"
    desc = (WEEK_LABEL + " (" + WEEK_START + ") GenRank.com AI 6곳 답변에서 " + str(mentions) + "개 답변에 이름이 오른 " + name
            + ". " + cat_name + " 분야 순위 " + rank_txt + ", AI 답변에 함께 언급된 이웃 " + str(deg) + "개(" + nbr_names
            + "). 이 브랜드에서 시작하는 최단 경로 퍼즐과 같은 분야 브랜드 페이지로 이어집니다.")
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span>'
        '<a href="' + base + 'brands/index.html">브랜드</a><span class="sep">/</span><span>' + site_text(name) + '</span></nav>\n'
        '<section class="hero brand-hero">\n'
        '<p class="eyebrow">브랜드 / ' + site_text(cat_name) + '</p>\n'
        '<h1 class="hero-title">' + site_text(name) + '</h1>\n'
        '<p class="hero-sub">' + WEEK_LABEL + ' (' + WEEK_START + ') GenRank.com AI 6곳 답변 ' + str(mentions)
        + '개에서 이름이 오른 브랜드입니다. ' + site_text(cat_name) + ' 분야 순위 ' + rank_txt + ', 실제로 이어진 이웃 ' + str(deg) + '개.</p>\n'
        '<dl class="brand-stats">'
        '<div><dt>AI 답변 언급</dt><dd>' + str(mentions) + '개 답변</dd></div>'
        '<div><dt>연결된 이웃</dt><dd>' + str(deg) + '개</dd></div>'
        '<div><dt>GenRank 질문 분야</dt><dd>' + site_text(cat_name) + '</dd></div>'
        '<div><dt>분야 순위</dt><dd>' + rank_txt + '</dd></div>'
        '</dl>\n'
        '<p class="brand-actions">'
        '<a class="btn btn-primary" href="' + base + 'custom/index.html?from=' + quote(slug, safe="") + '">이 브랜드에서 경로 만들기</a>'
        '<a class="btn" href="' + base + 'custom/index.html?to=' + quote(slug, safe="") + '">이 브랜드로 가는 경로 찾기</a>'
        + ('<a class="btn" href="' + base + 'puzzles/' + pz_list[0]["id"] + '/">퍼즐 ' + pz_list[0]["id"] + ' 바로 풀기</a>' if pz_list else '')
        + '<a class="btn btn-quiet" href="' + esc(e_url(nd)) + '" target="_blank" rel="noopener">GenRank.com 브랜드 페이지 ↗</a>'
        '</p>\n'
        '</section>\n'
        '<section class="section" aria-labelledby="bn-title">\n'
        '<div class="section-head"><h2 id="bn-title">AI 답변에 함께 언급된 이웃 ' + str(deg) + '개</h2></div>\n'
        '<p class="conn-intro">' + site_text(josa(name, "과", "와")) + ' 실제로 이어진 이름 중 상위 ' + str(len(top_nbrs))
        + '개입니다. 이름을 누르면 그 브랜드 페이지로, 질문을 누르면 GenRank.com 질문 원문으로 갑니다.</p>\n'
        '<ol class="bn-list">' + "".join(nb_items) + '</ol>\n'
        '</section>\n'
        '<section class="section" aria-labelledby="sib-title">\n'
        '<div class="section-head"><h2 id="sib-title">같은 분야 브랜드</h2>'
        '<a href="' + base + category_path_abs(cat_key) + '">' + site_text(cat_name) + ' 분야 페이지 →</a></div>\n'
        '<div class="chip-list">' + sibling_chips + '</div>\n'
        '</section>\n'
        '<section class="section" aria-labelledby="pz-title">\n'
        '<div class="section-head"><h2 id="pz-title">' + pz_title + '</h2>'
        '<a href="' + base + 'puzzles/index.html">퍼즐 목록 →</a></div>\n'
        '<div class="puzzle-grid">' + pz_html + '</div>\n'
        '</section>\n'
        '<section class="section prose">\n'
        '<h2>이 페이지의 데이터</h2>\n'
        '<ul>'
        '<li>GenRank.com 브랜드: <a href="' + esc(e_url(nd)) + '" target="_blank" rel="noopener">' + site_text(name) + '</a></li>'
        '<li>GenRank.com 질문 분야: <a href="' + esc(c_url(ctx.cats, cat)) + '" target="_blank" rel="noopener">' + site_text(cat_name)
        + '</a> / 이 사이트 분야 페이지: <a href="' + base + category_path_abs(cat_key) + '">' + site_text(cat_name) + '</a></li>'
        + ('<li>함께 나온 다른 분야: ' + other_cat_links + '</li>' if other_cat_links else '')
        + '<li>측정 주: ' + WEEK_LABEL + ' (' + WEEK_START + ') / 출처: GenRank.com / 방법론 v7.2</li>'
        '</ul>\n'
        '<p>GenRank 질문 분야는 이 이름이 나온 질문의 분류이며, 회사의 사업 분류가 아닙니다. AI가 더 자주, 함께 부른 이름은 품질이나 판매 순위가 아닙니다.</p>\n'
        '<p>다른 브랜드와 이어 보려면 <a href="' + base + 'custom/index.html?from=' + quote(slug, safe="") + '">이 브랜드에서 경로 만들기</a> 또는 <a href="'
        + base + 'custom/index.html?to=' + quote(slug, safe="") + '">이 브랜드로 가는 경로 찾기</a>를 누르세요.</p>\n'
        '</section>\n'
        '</main>\n'
    )
    jsonld = {
        "@context": "https://schema.org", "@type": "WebPage",
        "name": title, "description": desc, "url": SITE_URL + self_path,
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL},
        "inLanguage": "ko",
        "breadcrumb": {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "오늘의 퍼즐", "item": SITE_URL},
                {"@type": "ListItem", "position": 2, "name": "브랜드", "item": SITE_URL + "brands/"},
                {"@type": "ListItem", "position": 3, "name": name, "item": SITE_URL + self_path},
            ],
        },
    }
    return page(base=base, page_key="brands", puzzle_id="", title=title, desc=desc,
                canonical_path=self_path, body=body, jsonld=jsonld,
                og_image=og_brand_url(slug), og_image_alt=name + ", " + cat_name + " 분야 브랜드 페이지")


def build_brands_index(ctx):
    base = "../"
    parts = []
    for cidx, c in enumerate(ctx.cats):
        key, cname = c[0], c[1]
        lst = ctx.by_cat.get(cidx, [])
        chips = "".join(
            '<a class="chip" href="' + base + brand_path_abs(node_slug(ctx.nodes[i])) + '">' + site_text(ctx.nodes[i][0])
            + ' <span class="chip-n">' + str(ctx.nodes[i][4]) + '</span></a>' for i in lst[:30])
        more = ('<p class="section-note">이 분야 브랜드는 모두 ' + str(len(lst)) + '개입니다. '
                '<a href="' + base + category_path_abs(key) + '">' + site_text(cname) + ' 분야 페이지에서 더 보기 →</a></p>') if len(lst) > 30 else ''
        parts.append(
            '<section class="section brand-group">\n'
            '<div class="section-head"><h2>' + site_text(cname) + '</h2>'
            '<a href="' + base + category_path_abs(key) + '">분야 페이지 →</a></div>\n'
            '<div class="chip-list">' + chips + '</div>' + more + '\n'
            '</section>\n')
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>브랜드</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">브랜드별로 보기</p>\n'
        '<h1 class="hero-title">브랜드 페이지 ' + num(len(ctx.nodes)) + '개</h1>\n'
        '<p class="hero-sub">이번 주 GenRank.com 데이터에 나온 이름마다 따로 열리는 페이지입니다. 분야별로 묶었고, '
        '이름을 누르면 그 브랜드의 AI 답변 연결과 이웃, 같은 분야 브랜드, 바로 풀 수 있는 퍼즐이 보입니다. '
        '이름 옆 숫자는 AI 6곳 답변 중 그 이름이 오른 답변 수입니다.</p>\n'
        '</section>\n'
        + "".join(parts) +
        '</main>\n'
    )
    title = "브랜드별로 보기: 브랜드 " + num(len(ctx.nodes)) + "개 / AI 꼬리물기"
    desc = (WEEK_LABEL + " (" + WEEK_START + ") GenRank.com 데이터에 나온 브랜드 " + num(len(ctx.nodes))
            + "개를 분야별로 정리한 목록. 브랜드마다 AI 답변에 함께 언급된 이웃과 최단 경로 퍼즐 페이지가 따로 있습니다.")
    return page(base=base, page_key="brands", puzzle_id="", title=title, desc=desc,
                canonical_path="brands/", body=body, og_image=og_page_url("brands"),
                og_image_alt="브랜드별로 보기: 브랜드 " + num(len(ctx.nodes)) + "개")


def build_category_page(ctx, cidx):
    c = ctx.cats[cidx]
    key, name = c[0], c[1]
    base = "../../"
    self_path = category_path_abs(key)
    brands = ctx.by_cat.get(cidx, [])
    qs = ctx.questions_by_cat.get(cidx, [])
    pz_list = ctx.puzzles_by_cat.get(cidx, [])
    edges = ctx.edges_by_cat.get(cidx, [])[:8]

    brand_chips = "".join(
        '<a class="chip" href="' + base + brand_path_abs(node_slug(ctx.nodes[i])) + '">' + site_text(ctx.nodes[i][0])
        + ' <span class="chip-n">' + str(ctx.nodes[i][4]) + '</span></a>' for i in brands)
    q_items = "".join(
        '<li><a href="' + esc(q_url(ctx.questions[qi])) + '" target="_blank" rel="noopener">'
        + site_text(ctx.questions[qi][1]) + '</a></li>' for qi in qs)
    edge_items = []
    for a, b, _k in edges:
        rel = ctx.edge_relation(a, b)
        q = rel["question"]
        edge_items.append(
            '<li class="be-item">'
            '<div class="bn-head">'
            '<a class="bn-name" href="' + base + brand_path_abs(node_slug(ctx.nodes[a])) + '">' + site_text(ctx.nodes[a][0]) + '</a>'
            '<span class="be-arrow" aria-hidden="true">↔</span>'
            '<a class="bn-name" href="' + base + brand_path_abs(node_slug(ctx.nodes[b])) + '">' + site_text(ctx.nodes[b][0]) + '</a>'
            + _badge_spans(rel["badges"]) + '</div>'
            + ('<a class="bn-q" href="' + esc(q["url"]) + '" target="_blank" rel="noopener">' + site_text(q["text"]) + '</a>' if q else '')
            + '</li>')
    pz_html = "".join(puzzle_card(p, ctx.cats, base) for p in pz_list) if pz_list else (
        '<p class="section-note">이 분야가 출발 또는 도착인 퍼즐은 아직 없습니다. '
        '<a href="' + base + 'custom/index.html?cat=' + quote(key, safe="") + '">이 분야 브랜드로 직접 경로를 만들어 보세요.</a></p>')

    title = name + " 분야 AI 답변 브랜드 " + str(len(brands)) + "개와 연결 지도 / AI 꼬리물기"
    desc = (WEEK_LABEL + " (" + WEEK_START + ") GenRank.com 기준 " + name + " 분야 브랜드 " + str(len(brands))
            + "개, 질문 " + str(len(qs)) + "개. AI 답변에 함께 언급된 연결과 최단 경로 퍼즐, 브랜드별 페이지로 이어집니다.")
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span>'
        '<a href="' + base + 'categories/index.html">분야</a><span class="sep">/</span><span>' + site_text(name) + '</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">분야 / ' + site_text(name) + '</p>\n'
        '<h1 class="hero-title">' + site_text(name) + '</h1>\n'
        '<p class="hero-sub">' + WEEK_LABEL + ' (' + WEEK_START + ') 기준: 브랜드 ' + str(len(brands)) + '개, 질문 ' + str(len(qs))
        + '개, 퍼즐 ' + str(len(pz_list)) + '개. 이 분야 브랜드가 AI 답변에서 어떤 이름과 함께 묶이는지 확인하세요.</p>\n'
        '<p class="brand-actions">'
        '<a class="btn btn-primary" href="' + base + 'custom/index.html?cat=' + quote(key, safe="") + '">이 분야 브랜드로 경로 만들기</a>'
        '<a class="btn btn-quiet" href="' + esc(c_url(ctx.cats, cidx)) + '" target="_blank" rel="noopener">GenRank.com ' + site_text(name) + ' 순위 ↗</a>'
        '</p>\n'
        '</section>\n'
        '<section class="section" aria-labelledby="cb-title">\n'
        '<div class="section-head"><h2 id="cb-title">이 분야 브랜드 ' + str(len(brands)) + '개</h2></div>\n'
        '<div class="chip-list">' + brand_chips + '</div>\n'
        '<p class="section-note">이름 옆 숫자는 이번 주 AI 6곳 답변 중 그 이름이 오른 답변 수입니다. 이름을 누르면 브랜드 페이지로 갑니다.</p>\n'
        '</section>\n'
        '<section class="section" aria-labelledby="ce-title">\n'
        '<div class="section-head"><h2 id="ce-title">이 분야에서 자주 이어진 연결</h2></div>\n'
        '<ol class="bn-list">' + "".join(edge_items) + '</ol>\n'
        '</section>\n'
        '<section class="section" aria-labelledby="cq-title">\n'
        '<div class="section-head"><h2 id="cq-title">이 분야 질문 ' + str(len(qs)) + '개</h2></div>\n'
        '<ul class="cat-questions">' + q_items + '</ul>\n'
        '</section>\n'
        '<section class="section" aria-labelledby="cpz-title">\n'
        '<div class="section-head"><h2 id="cpz-title">이 분야 퍼즐</h2>'
        '<a href="' + base + 'puzzles/index.html">퍼즐 목록 →</a></div>\n'
        '<div class="puzzle-grid">' + pz_html + '</div>\n'
        '</section>\n'
        '<section class="section prose">\n'
        '<h2>이 페이지의 데이터</h2>\n'
        '<ul>'
        '<li>GenRank.com 질문 분야: <a href="' + esc(c_url(ctx.cats, cidx)) + '" target="_blank" rel="noopener">' + site_text(name) + '</a></li>'
        '<li>측정 주: ' + WEEK_LABEL + ' (' + WEEK_START + ') / 출처: GenRank.com / 방법론 v7.2</li>'
        '</ul>\n'
        '<p>분야는 GenRank.com 질문의 분류이며, 회사의 사업 분류가 아닙니다.</p>\n'
        '</section>\n'
        '</main>\n'
    )
    jsonld = {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": title, "description": desc, "url": SITE_URL + self_path,
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL},
        "inLanguage": "ko",
        "breadcrumb": {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "오늘의 퍼즐", "item": SITE_URL},
                {"@type": "ListItem", "position": 2, "name": "분야", "item": SITE_URL + "categories/"},
                {"@type": "ListItem", "position": 3, "name": name, "item": SITE_URL + self_path},
            ],
        },
    }
    return page(base=base, page_key="categories", puzzle_id="", title=title, desc=desc,
                canonical_path=self_path, body=body, jsonld=jsonld,
                og_image=og_category_url(key), og_image_alt=name + " 분야 페이지")


def build_categories_index(ctx):
    base = "../"
    cards = []
    for cidx, c in enumerate(ctx.cats):
        key, name = c[0], c[1]
        n_brands = len(ctx.by_cat.get(cidx, []))
        n_q = len(ctx.questions_by_cat.get(cidx, []))
        top = ", ".join(ctx.nodes[i][0] for i in ctx.by_cat.get(cidx, [])[:3])
        cards.append(
            '<a class="cat-card" href="' + base + category_path_abs(key) + '">'
            '<span class="cc-name">' + site_text(name) + '</span>'
            '<span class="cc-meta">브랜드 ' + str(n_brands) + '개 / 질문 ' + str(n_q) + '개</span>'
            '<span class="cc-top">' + site_text(top) + '</span></a>')
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>분야</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">분야별로 보기</p>\n'
        '<h1 class="hero-title">분야 페이지 ' + str(len(ctx.cats)) + '개</h1>\n'
        '<p class="hero-sub">GenRank.com 질문 분야마다 따로 열리는 페이지입니다. 분야를 누르면 그 분야의 브랜드, 질문, '
        '자주 이어진 연결, 이 분야 퍼즐을 볼 수 있습니다.</p>\n'
        '</section>\n'
        '<section class="section"><div class="cat-grid">' + "".join(cards) + '</div></section>\n'
        '</main>\n'
    )
    title = "분야별로 보기: 분야 " + str(len(ctx.cats)) + "개 / AI 꼬리물기"
    desc = (WEEK_LABEL + " (" + WEEK_START + ") GenRank.com 질문 분야 " + str(len(ctx.cats))
            + "개를 분야마다 따로 정리한 목록. 분야별 브랜드, 질문, 연결, 퍼즐 페이지로 이어집니다.")
    return page(base=base, page_key="categories", puzzle_id="", title=title, desc=desc,
                canonical_path="categories/", body=body, og_image=og_page_url("categories"),
                og_image_alt="분야별로 보기: 분야 " + str(len(ctx.cats)) + "개")


def build_custom_page(ctx):
    base = "../"
    ex = ctx.puzzles["puzzles"][:5]
    ex_html = "".join(
        '<a class="chip" href="' + base + 'custom/index.html?from=' + quote(node_slug(ctx.nodes[p["start"]]), safe="")
        + '&amp;to=' + quote(node_slug(ctx.nodes[p["end"]]), safe="") + '">'
        + site_text(p["start_name"]) + ' → ' + site_text(p["end_name"]) + ' (' + str(p["steps"]) + '칸)</a>' for p in ex)
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>내 브랜드 경로 확인하기</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">직접 경로 만들기</p>\n'
        '<h1 class="hero-title">내 브랜드 경로 확인하기</h1>\n'
        '<p class="hero-sub">' + site_text(PERSONA_LINE) + ' 출발에 내 브랜드를, 도착에 비교할 브랜드를 넣으면 이번 주 데이터에서 실제로 이어진 최단 경로를 한 판으로 열어 줍니다.</p>\n'
        '</section>\n'
        + custom_path_section_html(ctx.graph, base, page_key="custom") +
        '<section id="game" class="game play-board" aria-live="polite">\n'
        '<div class="cp-placeholder"><h2>여기에 퍼즐이 열립니다</h2>'
        '<p>위에서 출발 브랜드와 도착 브랜드를 고르고 <strong>경로 확인하고 한 판 풀기</strong>를 누르면 최단 경로 퍼즐이 이 자리에 열립니다.</p></div>\n'
        '</section>\n'
        '<section class="section">\n'
        '<div class="section-head"><h2>이번 주 예시 경로</h2><a href="' + base + 'puzzles/index.html">퍼즐 목록 →</a></div>\n'
        '<div class="chip-list">' + ex_html + '</div>\n'
        '</section>\n'
        '<section class="section prose">\n'
        '<h2>이어지지 않을 때</h2>\n'
        '<p>이번 주 데이터에서 두 브랜드가 한 연결망 안에 없으면, 출발 브랜드와 도착 브랜드 각각에서 가장 가까운 허브 브랜드를 찾아 대신 이어 볼 수 있는 경로를 버튼으로 안내합니다. 같은 출발 브랜드에서 다른 도착 브랜드를 골라 이어 볼 수도 있습니다.</p>\n'
        '<h2>분야로 좁히기</h2>\n'
        '<p>분야를 고르면 출발과 도착을 고를 때 그 분야 브랜드만 추천합니다. 분야마다 따로 열리는 페이지는 <a href="' + base + 'categories/index.html">분야별로 보기</a>에, 브랜드마다 따로 열리는 페이지는 <a href="' + base + 'brands/index.html">브랜드별로 보기</a>에 있습니다.</p>\n'
        '</section>\n'
        '</main>\n'
    )
    title = "내 브랜드 경로 확인하기: 두 브랜드를 골라 AI 답변 최단 경로 퍼즐 / AI 꼬리물기"
    desc = ("주간 마케팅 회의 10분 전, 내 브랜드가 AI 답변에서 어떤 브랜드와 함께 묶이는지 확인하는 화면. 출발과 도착 브랜드를 골라 "
            "최단 경로 퍼즐을 바로 풀고, 이어지지 않으면 가장 가까운 허브 브랜드와 대안 경로를 안내합니다. 측정 주 " + WEEK_LABEL + " (" + WEEK_START + "), 출처 GenRank.com.")
    return page(base=base, page_key="custom", puzzle_id="", title=title, desc=desc,
                canonical_path="custom/", body=body, og_image=og_page_url("custom"),
                og_image_alt="내 브랜드 경로 확인하기")


def build_home(graph, puzzles, facts, meta, evidence, ctx):
    cats = graph["cats"]
    plist = puzzles["puzzles"]
    # 홈 첫 화면은 대표 퍼즐 p01(하나은행 → DB손해보험)로 고정한다.
    # 정적 HTML과 app.js가 같은 퍼즐로 시작하며, 측정 주가 바뀌면 18개 퍼즐이 다시 만들어진다.
    today = dict(plist[0])
    today["_today"] = True

    hero = (
        '<main class="wrap main">\n'
        + daily_bar_html(puzzles) + '\n'
        '<div class="topline">\n'
        '<p class="eyebrow"><span id="hero-eyebrow-label">대표 퍼즐</span>'
        '<span class="eyebrow-sep">/</span>'
        '<span class="eyebrow-date" id="today-date">' + BUILD_DATE_KO + '</span></p>\n'
        '<div class="topline-actions">'
        '<a class="btn btn-primary btn-cp-top" id="top-custom-link" href="#custom-path" data-action="open-custom">내 브랜드 경로 확인하기</a>'
        + tutorial_open_button_html() +
        '</div>\n'
        '</div>\n'
        '<p class="intro-line" id="intro-line">주간 마케팅 회의 10분 전, 브랜드 담당자가 AI 답변에서 내 브랜드가 어떤 경쟁 브랜드와 함께 묶이는지 3분 안에 확인하는 퍼즐입니다.</p>\n'
        '<p class="intro-note" id="intro-note">출발에 내 브랜드를, 도착에 비교할 브랜드를 넣으면 최단 경로가 한 판으로 열립니다. '
        '브랜드 담당자가 아니어도 오늘의 퍼즐과 랜덤 한 판을 바로 즐길 수 있고, 푼 퍼즐과 연속 도전 일수는 이 브라우저에만 저장됩니다.</p>\n'
        + static_game_html(today, graph, evidence) + '\n'
        + surprise_section_html(facts, puzzles)
        + custom_path_section_html(graph, "", page_key="home")
        + flow_guide_html()
    )

    conn_sec = connections_section_html(facts, meta, "", link_to_facts=True)

    cards = "".join(puzzle_card(p, cats, "", today_id=today["id"]) for p in plist)
    plist_sec = (
        '<section class="section" id="puzzles">\n'
        '<div class="section-head"><h2>퍼즐 ' + str(len(plist)) + '개</h2>'
        '<a href="puzzles/index.html">퍼즐 목록 페이지 →</a></div>\n'
        '<div class="puzzle-grid">' + cards + '</div>\n'
        '<p class="section-note" style="margin-top:14px;font-size:14px;color:var(--muted)">'
        '퍼즐을 풀면 결과 화면의 <strong>다음 할 일</strong>에서 출발 브랜드의 브랜드 페이지로 가거나, '
        '<strong>같은 출발에서 다른 도착 브랜드로 이어 풀기</strong>로 다른 경로를 바로 열 수 있습니다.</p>\n'
        '</section>\n'
    )

    body = (hero + conn_sec + plist_sec + categories_section_html(ctx, "") + brands_section_html(ctx, "")
            + '<p class="home-design-link"><a href="design/index.html">이 사이트의 디자인 원칙과 데이터 근거 보기 →</a></p>\n'
            + '</main>\n')
    if TUTORIAL:
        body += tutorial_modal_html(TUTORIAL, "home")
    jsonld = {
        "@context": "https://schema.org", "@type": "WebApplication",
        "name": SITE_NAME,
        "url": SITE_URL,
        "description": "주간 마케팅 회의 10분 전, AI 답변에서 내 브랜드가 어떤 경쟁 브랜드와 함께 묶이는지 확인하는 브랜드 담당자를 위한 퍼즐.",
        "applicationCategory": "Game", "operatingSystem": "Any",
        "inLanguage": "ko",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
    }
    title = "AI 꼬리물기 / " + today["start_name"] + "에서 " + today["end_name"] + "까지, AI 답변 길찾기 퍼즐"
    desc = ("주간 마케팅 회의 10분 전, AI 답변에서 내 브랜드가 어떤 브랜드와 함께 묶이는지 3분 안에 확인하는 퍼즐. 출발 "
            + today["start_name"] + "에서 목표 " + today["end_name"]
            + "까지, AI 6곳의 답변에서 실제로 연결된 이웃을 눌러 최소 " + str(today["steps"]) + "칸으로 잇습니다. 내 브랜드를 출발로 넣어 직접 경로를 만들 수도 있습니다. 측정 주 " + WEEK_LABEL + " (" + WEEK_START + "), 출처 GenRank.com.")
    return page(base="", page_key="home", puzzle_id="", title=title, desc=desc, canonical_path="",
                body=body, jsonld=jsonld)


def build_puzzle_page(graph, puzzles, facts, meta, pz, idx, evidence):
    cats = graph["cats"]
    base = "../../"
    plist = puzzles["puzzles"]
    prev = plist[(idx - 1) % len(plist)]
    nxt = plist[(idx + 1) % len(plist)]
    title = pz["start_name"] + " → " + pz["end_name"] + " AI 꼬리물기 퍼즐 (" + str(pz["steps"]) + "칸) / AI 꼬리물기"
    desc = (cats[pz["start_cat"]][1] + " 분야의 " + pz["start_name"] + "에서 " + cats[pz["end_cat"]][1] + " 분야의 "
            + pz["end_name"] + "까지, AI 6곳의 답변에서 실제로 연결된 이웃을 따라 최단 " + str(pz["steps"]) + "칸으로 잇는 꼬리물기 퍼즐. 측정 주 "
            + WEEK_LABEL + " (" + WEEK_START + "), 출처 GenRank.com.")
    sn = graph["nodes"][pz["start"]]
    en = graph["nodes"][pz["end"]]
    path_brand_links = " → ".join(
        '<a href="' + base + brand_path_abs(node_slug(graph["nodes"][i])) + '">' + site_text(graph["nodes"][i][0]) + '</a>'
        for i in pz["path"])
    body = (
        '<main class="wrap main">\n'
        '<div class="topline">\n'
        '<p class="eyebrow"><span id="hero-eyebrow-label">퍼즐 ' + pz["id"] + '</span>'
        '<span class="eyebrow-date" id="today-date"></span></p>\n'
        + tutorial_open_button_html() +
        '</div>\n'
        + static_game_html(pz, graph, evidence) + '\n'
        + flow_guide_html() +
        '<section class="section prose">\n'
        '<h2>이 퍼즐에 쓰인 데이터</h2>\n'
        '<ul>'
        '<li>출발: <a href="' + base + brand_path_abs(node_slug(sn)) + '">' + site_text(pz["start_name"]) + ' 브랜드 페이지</a> / <a href="'
        + e_url(sn) + '" target="_blank" rel="noopener">GenRank.com ' + esc(pz["start_name"]) + '</a> / 분야 <a href="'
        + base + category_path_abs(cats[pz["start_cat"]][0]) + '">' + site_text(cats[pz["start_cat"]][1]) + '</a> (<a href="'
        + c_url(cats, pz["start_cat"]) + '" target="_blank" rel="noopener">GenRank.com 순위</a>)</li>'
        '<li>목표: <a href="' + base + brand_path_abs(node_slug(en)) + '">' + site_text(pz["end_name"]) + ' 브랜드 페이지</a> / <a href="'
        + e_url(en) + '" target="_blank" rel="noopener">GenRank.com ' + esc(pz["end_name"]) + '</a> / 분야 <a href="'
        + base + category_path_abs(cats[pz["end_cat"]][0]) + '">' + site_text(cats[pz["end_cat"]][1]) + '</a> (<a href="'
        + c_url(cats, pz["end_cat"]) + '" target="_blank" rel="noopener">GenRank.com 순위</a>)</li>'
        '<li>이 퍼즐의 경로(브랜드 페이지): ' + path_brand_links + '</li>'
        '<li>측정 주: ' + WEEK_LABEL + ' (' + WEEK_START + ') / 출처: GenRank.com / 방법론 v7.2</li>'
        '</ul>\n'
        '<h2>노는 법</h2>\n'
        '<ol>'
        '<li>출발 단어에서 시작해, 매 턴 지금 단어와 실제로 연결된 진짜 이웃 중 6~8개를 보여 줍니다. 그중 하나를 눌러 한 칸씩 이동하고, 목록에 없는 단어는 누를 수 없습니다.</li>'
        '<li>최단 거리보다 2번 더 누를 수 있고, 그 안에 목표에 닿지 못하면 그 자리에서 멈춥니다. 뒤로 가면 쓴 횟수 1번을 돌려받고, 다시 시작은 언제든 누를 수 있습니다.</li>'
        '<li>두 단어가 같은 AI 답변에서 함께 언급됐거나, 두 답변이 같은 출처 사이트를 인용했으면 연결로 인정합니다. 이웃을 누르면 두 단어의 관계와 질문, 인용 원문을 관계 카드로 보여 줍니다. 인용문은 중요한 부분만 짧게 발췌해서 보여 주고, 원문 전체 보기(또는 인용문을 눌러서)를 열면 스크롤되는 큰 창에서 AI 답변 원문 전체와 GenRank 브랜드, 질문 분야, 질문 링크, 측정 주를 함께 볼 수 있습니다. 출처 링크 보기에는 같은 정보를 접힌 채로 둡니다.</li>'
        '<li>목표에 닿으면 칸마다 같은 관계 카드를 함께 보여 줍니다. 막히면 힌트를 한 번 쓸 수 있고, 포기하고 정답 보기도 있습니다.</li>'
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
                canonical_path="puzzles/" + pz["id"] + "/", body=body, jsonld=jsonld,
                og_image=og_puzzle_url(pz["id"]), og_image_alt=pz["start_name"] + " → " + pz["end_name"] + " 퍼즐 (최단 " + str(pz["steps"]) + "칸)")


def build_puzzles_index(graph, puzzles, facts, meta):
    cats = graph["cats"]
    base = "../"
    plist = puzzles["puzzles"]
    today = plist[0]
    cards = "".join(puzzle_card(p, cats, base, today_id=today["id"]) for p in plist)
    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>퍼즐 목록</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">퍼즐 목록</p>\n'
        '<h1 class="hero-title">이번 주 퍼즐 ' + str(len(plist)) + '개</h1>\n'
        '<p class="hero-sub">측정 주 ' + WEEK_LABEL + ' (' + WEEK_START + ') 데이터로 만든 퍼즐입니다. '
        '서로 다른 두 분야의 단어를 최단 ' + str(min(p["steps"] for p in plist)) + '~' + str(max(p["steps"] for p in plist))
        + '칸으로 잇습니다. 날짜마다 하나씩 오늘의 퍼즐이 돌아가고, 목록에서 아무 퍼즐이나 골라도 됩니다. '
        '푼 퍼즐은 카드에 <strong>완료</strong> 표시가 붙고, 푼 수와 연속 도전 일수는 홈 맨 위에 쌓입니다.</p>\n'
        '<p class="puzzles-actions"><a class="btn btn-primary" id="random-puzzle-btn" href="p02/" data-action="random-puzzle">아무 퍼즐이나 한 판 뽑기</a></p>\n'
        '</section>\n'
        '<section class="section"><div class="puzzle-grid">' + cards + '</div></section>\n'
        '</main>\n'
    )
    title = "퍼즐 목록 (" + str(len(plist)) + "개) / AI 꼬리물기"
    desc = ("측정 주 " + WEEK_LABEL + " 데이터로 만든 AI 꼬리물기 퍼즐 " + str(len(plist)) + "개. 외식, 커피, 가전, 금융, 게임, 패션 등 "
            "서로 다른 분야를 최단 2~4칸으로 잇는 퍼즐 목록.")
    return page(base=base, page_key="puzzles", puzzle_id="", title=title, desc=desc,
                canonical_path="puzzles/", body=body, og_image=og_page_url("puzzles"),
                og_image_alt="퍼즐 목록 " + str(len(plist)) + "개")


def build_facts_page(graph, puzzles, facts, meta):
    base = "../"
    cards = "".join(
        connection_card_html(f, i, f.get("connection"), show_stats=True, show_groups=True)
        for i, f in enumerate(facts["facts"]))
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
                canonical_path="facts/", body=body, og_image=og_page_url("facts"),
                og_image_alt="그래프에서 찾은 사실 6개")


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
        '<h2>오늘의 퍼즐과 대표 퍼즐</h2>\n'
        '<p>맨 위 한 줄 바에 오늘의 퍼즐(날짜 기준으로 18개 중 하나가 매일 00:00 KST에 바뀝니다)과 푼 퍼즐 수, 연속 도전 일수를 보여 줍니다. '
        '그 아래에는 대표 퍼즐 p01(하나은행 → DB손해보험)이 항상 열려 있어 정적 HTML과 브라우저 화면이 같고, 오늘의 퍼즐 바를 누르면 그날의 퍼즐 페이지로 바로 갑니다. '
        '두 단어는 서로 이름이 오른 분야가 겹치지 않는 곳에서 고르고, '
        '최단 2~4칸으로 이어집니다. 위키백과 게임처럼, 매 턴 지금 단어와 실제로 연결된 이웃 중 6~8개만 보여 주고 그중에서 최소 칸수로 목표에 닿으면 됩니다. '
        '목표가 바로 이웃이면 목표를, 아니면 최단 경로로 이어지는 이웃을 반드시 넣고, 나머지는 질문 분야가 최대한 겹치지 않게 골라 섞습니다. '
        '이동 횟수는 최단 거리보다 2번까지 더 누를 수 있고, 그 안에 닿지 못하면 그 자리에서 멈춥니다. 뒤로 가면 쓴 횟수 1번을 돌려받습니다.</p>\n'
        '<h2>연결 규칙</h2>\n'
        '<ul>'
        '<li><strong>같은 AI 답변에서 함께 언급</strong>: 한 질문의 한 모델 답변에 두 이름이 모두 나오면 연결입니다.</li>'
        '<li><strong>같은 출처를 함께 인용</strong>: 서로 다른 두 답변이 같은 URL을 인용했고, 각 답변에 두 이름이 하나씩 나오면 연결입니다. '
        '블로그, 포털, 커뮤니티, 쇼핑몰, 위키, 유튜브처럼 어디서나 인용되는 일반 플랫폼 도메인은 뺐습니다.</li>'
        '</ul>\n'
        '<p>관계 카드에는 두 가지 배지가 붙습니다. <code>AI 답변에 함께 언급</code>은 한 질문의 한 AI 답변에 두 이름이 같이 나왔다는 뜻이고, '
        '<code>같은 출처 사이트 인용 (도메인)</code>은 서로 다른 두 답변이 같은 출처 페이지를 인용했다는 뜻입니다. '
        '관계 카드에는 두 단어, 관계 배지, 질문과 인용 원문 발췌만 먼저 보이고, 인용문 아래 <code>원문 전체 보기</code>를 누르면(인용문을 눌러도 열립니다) 스크롤되는 큰 창에서 AI 답변 원문 전체를 넉넉한 줄간격으로 보고 <code>GenRank 브랜드</code>, <code>GenRank 질문 분야</code>, <code>GenRank 질문</code> 링크와 측정 주까지 바로 열 수 있습니다. '
        '<code>출처 링크 보기</code>를 열면 같은 GenRank 링크와 측정 주, 같은 출처의 두 질문 비교가 접힌 채로 들어 있습니다. '
        '선택지 타일의 옅은 분야 태그는 화면에 분야가 고루 섞인 턴에서만 보이고, 정답 하나만 다른 태그로 튀는 턴에서는 태그를 아예 표시하지 않아 태그가 정답을 가리키지 않습니다. '
        '<code>GenRank 질문 분야</code>는 그 이름이 나온 GenRank 질문의 분류이며, 회사가 실제로 하는 사업 분류가 아닙니다. '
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
        '<p><code>scripts/fetch_genrank.py</code>가 <code>https://www.genrank.com/api/v2</code>를 <code>Authorization: Bearer &lt;GENRANK_API_KEY&gt;</code> 헤더로 직접 호출합니다. 키는 환경변수 <code>GENRANK_API_KEY</code>에서만 읽고 저장소와 화면에는 넣지 않습니다.</p>\n'
        '<table><thead><tr><th>경로</th><th>쓰는 곳</th><th>이번 스냅샷</th></tr></thead><tbody>' + api_html + '</tbody></table>\n'
        '<p>주간 갱신 1회에 약 215 쿼터(분야 질문 목록 45 + 질문 123문항 + 분야 순위 45 + runs/categories 2)를 씁니다. '
        '이번 첫 스냅샷은 앞선 스파이크에서 받아 둔 16개 분야 36문항을 재사용해 추가 쿼터 146으로 마쳤습니다. '
        'API 키는 GitHub Actions 시크릿에만 두고 저장소와 화면에는 넣지 않습니다.</p>\n'
        '<h2>갱신과 한계</h2>\n'
        '<ul>'
        '<li>매주 월요일 GitHub Actions(<code>.github/workflows/refresh.yml</code>)가 <code>scripts/fetch_genrank.py refresh</code>를 실행해 새 측정 주를 받고 같은 스크립트로 그래프, 퍼즐, 사실, 정적 페이지를 다시 만듭니다.</li>'
        '<li>' + str(c["questions"]) + '개 질문은 이번 주 전체 2,938개 질문의 일부(약 4%)입니다. 표본이 바뀌면 최단 경로와 퍼즐도 달라질 수 있습니다.</li>'
        '<li>AI가 더 자주, 함께 부른 이름은 품질, 판매, 추천 순위가 아닙니다.</li>'
        '<li>분야를 넘는 연결은 ' + str(c["categories"]) + '개 분야 중 4단계 안에 이어지는 ' + str(facts["facts"][2]["headline"])
        + '에 불과하고, 대부분 두 분야에 함께 나오는 33개 이름에서 나옵니다.</li>'
        '<li>같은 출처로 이어지는 다리 일부는 여러 산업 분야를 나란히 담은 산업 보고서(KCSI) 한 문서를 여러 질문이 함께 인용해서 생겼습니다. '
        '같은 문서를 근거로 한 연결이라 인정했지만, 문서 하나의 영향이 크다는 점은 퍼즐을 볼 때 알아 두면 좋습니다.</li>'
        '<li>퍼즐의 출발과 목표 단어는 사람이 고른 뒤 BFS로 최단 거리와 근거를 검증했고, 데이터가 바뀌어 검증에 실패한 쌍은 자동 선택으로 채웁니다.</li>'
        '</ul>\n'
        '<h2>데이터에서 찾은 최단 연결 6가지</h2>\n'
        '<p>홈과 <a href="' + base + 'facts/index.html">사실 페이지</a>에 이번 주 그래프에서 찾은 사실 6개를 최단 연결로 펼쳐 보여 줍니다. '
        '연결마다 출발, 경유, 도착 단어를 실제 경로로 그리고, 각 칸을 만든 AI 답변 원문 발췌(질문, 모델)와 같은 출처 비교, '
        'GenRank.com 브랜드(/ko-kr/e/), 질문(/ko-kr/q/), 질문 분야(/ko-kr/c/) 링크를 붙였습니다. 정적 HTML에 그대로 들어 있어 자바스크립트 없이도 근거를 읽을 수 있습니다. '
        '경로와 문구는 <code>data/facts.json</code>의 각 사실에 <code>connection</code>으로 저장됩니다.</p>\n'
        '<h2>퍼즐을 푼 뒤 다음 할 일</h2>\n'
        '<p>목표에 닿거나 정답 보기를 누르면 결과 화면에 <strong>다음 할 일</strong> 카드가 붙습니다. '
        '경유한 브랜드의 GenRank.com 브랜드 페이지와 질문 분야 순위, <strong>내가 찾은 경로와 AI 최단 경로</strong>의 단계별 비교(칸마다 두 경로의 단어를 나란히 두고 각 단어를 GenRank.com 브랜드 페이지로 연결), '
        '경로에 쓰인 질문 원문 링크, <strong>출발 브랜드 페이지(/brand/{slug}/)로 가기</strong>, <strong>같은 출발에서 다른 도착 브랜드로 이어 풀기</strong> 버튼, '
        '<strong>다음 퍼즐 바로 풀기</strong>, <strong>오늘의 퍼즐 결과 복사</strong>(공유용 텍스트), <strong>사실 근거 보러 가기</strong> 스크롤 이동을 제공합니다.</p>\n'
        '<h2>내 브랜드 경로 확인하기 (직접 경로)</h2>\n'
        '<p>홈 첫 화면 위쪽의 <strong>내 브랜드 경로 확인하기</strong>를 누르면 출발 브랜드와 도착 브랜드를 골라 직접 한 판을 만들 수 있습니다. '
        '분야로 좁히기에서 분야를 고르면 그 분야 브랜드만 추천하고, 이름을 넣으면 추천 목록이 바로 뜰니다. '
        '경로 확인하고 한 판 풀기를 누르면 이번 주 그래프에서 두 브랜드 사이 최단 경로를 BFS로 계산해 바로 퍼즐을 엽니다.</p>\n'
        '<p>두 브랜드가 이번 주 데이터에서 이어지지 않으면, 출발 쪽과 도착 쪽 각각에서 가장 가까운 허브 브랜드와 같은 출발에서 이어지는 다른 도착 브랜드를 버튼으로 안내합니다. '
        '검색 결과가 없거나 같은 브랜드일 때도 화면에 안내 문구를 보여 줍니다. 전용 주소는 <a href="' + base + 'custom/index.html">/custom/</a>입니다.</p>\n'
        '<h2>브랜드별 페이지와 분야별 페이지</h2>\n'
        '<p>브랜드마다 따로 열리는 페이지(<code>/brand/{slug}/</code>)와 분야마다 따로 열리는 페이지(<code>/category/{key}/</code>)를 이번 주 데이터로 모두 만듭니다. '
        '브랜드 페이지에는 AI 답변에 함께 언급된 이웃과 관계 배지, 질문 링크, 같은 분야 브랜드, 바로 풀 수 있는 퍼즐, GenRank.com 브랜드와 질문 분야 링크가 들어 있습니다. '
        '분야 페이지에는 그 분야 브랜드 전체, 질문, 자주 이어진 연결, 이 분야 퍼즐이 들어 있습니다. '
        '모든 페이지가 고유한 제목, 설명, Open Graph, canonical 주소, JSON-LD를 갖고 sitemap.xml에 들어갑니다. '
        '홈의 <a href="' + base + 'categories/index.html">분야별로 보기</a>와 <a href="' + base + 'brands/index.html">브랜드별로 보기</a>에서 모든 분야와 브랜드 페이지로 이어집니다.</p>\n'
        '<h2>출처와 라이선스</h2>\n'
        '<p>데이터 출처: <a href="' + GENRANK + '" rel="noopener">GenRank.com</a>. GenRank.com 이용약관 제3조에 따라 출처를 표시하고, '
        '인덱스 전체가 아니라 이 화면에 보여 주는 ' + str(c["categories"]) + '개 분야 ' + str(c["questions"]) + '개 질문의 결과만 사용합니다. '
        'GenRank.com은 이 퍼즐의 내용을 보증하지 않습니다.</p>\n'
        '<h2>만든 방법</h2>\n'
        '<p>유정님이 Pickle(AI 비서)과 함께 만들었습니다. 데이터 수집(<code>scripts/fetch_genrank.py</code>가 GenRank.com API v2를 직접 호출), 그래프 계산(<code>scripts/build_graph.py</code>), '
        '퍼즐과 사실 생성, 정적 페이지 생성(<code>scripts/build_site.py</code>)은 저장소의 Python 스크립트가 맡고, '
        '화면의 게임은 <code>site/assets/app.js</code>가 <code>docs/data/*.json</code>을 읽어 동작합니다. '
        '글꼴은 Pretendard(오픈소스)이고, 코드는 <a href="' + GITHUB_URL + '" rel="noopener">GitHub 저장소</a>에 있습니다.</p>\n'
        '<h2>화면이 막혔을 때</h2>\n'
        '<p>퍼즐 데이터를 불러오지 못하면 화면에 이유(시간 초과, HTTP 상태, JSON 오류, 네트워크)와 <strong>다시 불러오기</strong> 버튼이 나옵니다. 응답이 7초 넘게 느리면 느리다는 안내와 다시 시도 버튼이 함께 뜨고, 15초 안에 오지 않으면 오류 화면으로 바뀝니다. 주소의 퍼즐 번호가 바뀌었으면 오늘의 퍼즐 안내가 나오고, '
        '이어 갈 이웃이 없으면 한 칸 되돌리기를 안내합니다. 이동 횟수를 다 쓰면 게임 오버 카드에서 다시 도전하거나 최단 경로를 볼 수 있습니다. '
        '퍼즐 데이터와 이번 주 퍼즐이 비어 있으면 목록 대신 안내 문구와 다시 불러오기 버튼을 보여 줍니다. '
        '브랜드 검색 결과가 없으면 그렇다는 안내를 목록 자리에 보여 주고, 근거 파일을 불러오지 못하면 근거 다시 불러오기 버튼이 나옵니다.</p>\n'
        '</section>\n'
        '</main>\n'
    )
    title = "소개와 데이터 구조 / AI 꼬리물기"
    desc = ("AI 꼬리물기 규칙, 연결 그래프(A 같은 AI 답변 공동 언급, B 같은 출처 인용), 노이즈 필터, 사용한 GenRank API v2 경로와 "
            "측정 주 " + WEEK_LABEL + " 데이터 구조, 한계와 라이선스.")
    return page(base=base, page_key="about", puzzle_id="", title=title, desc=desc,
                canonical_path="about/", body=body, og_image=og_page_url("about"),
                og_image_alt="소개와 데이터 구조")


def _contrast_ratio(c1, c2):
    """WCAG 2.1 contrast ratio between two #RRGGBB colours (for the design page table)."""
    def lum(h):
        h = h.lstrip("#")
        r, g, b = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    l1, l2 = lum(c1), lum(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 1)


def _meta_from_file(rel_path):
    """Read the generated title / description / og:image of a page (for the design page samples)."""
    p = os.path.join(DOCS, rel_path)
    txt = open(p, encoding="utf-8").read()
    t = re.search(r"<title>(.*?)</title>", txt, flags=re.S)
    d = re.search(r'<meta name="description" content="(.*?)">', txt, flags=re.S)
    o = re.search(r'<meta property="og:image" content="(.*?)">', txt, flags=re.S)
    return {
        "title": html.unescape(t.group(1)) if t else "",
        "desc": html.unescape(d.group(1)) if d else "",
        "og": html.unescape(o.group(1)) if o else "",
    }


def build_design_page(ctx):
    """v10 /design/: design system, excluded AI patterns, screenshots, data use, per-page meta samples."""
    from urllib.parse import unquote
    base = "../"
    c = ctx.meta["counts"]
    ratio = _contrast_ratio

    system_rows = [
        ("바탕", "#FFFFFF", "순백. 색 띠, 그림자, 그라데이션을 쓰지 않습니다."),
        ("보조면", "#F6F7F9 / 놀이판 #EEF6F5", "영역은 1px 테두리로 나눕니다."),
        ("테두리", "1px solid #E5E7EB / 놀이판 1.5px #CFE3DF", "층을 그림자 대신 선으로 만듭니다."),
        ("포인트 색", "#0F766E 한 가지", "선택과 도착에는 #F0FDFA 바탕과 #99F6E4 테두리를 씁니다."),
        ("경고 색", "#B45309 / #FEF3C7", "남은 칸이 2칸 이하일 때만 나타납니다."),
        ("글꼴", "Pretendard, 자간 -0.02em", "숫자는 tabular-nums로 자리를 고정합니다."),
        ("글자 크기", "PC 제목 40px / 22px, 본문 16px. 모바일 퍼즐 제목 19px, 선택지 16px, 안내 12~14px", "모바일 390px 폭에서 한 줄에 들어가는 크기로 정했습니다."),
        ("행간", "본문 1.6, 안내 1.55, 선택지 1.25", "긴 원문은 1.75로 더 넓힙니다."),
        ("여백", "4, 8, 12, 16, 24, 32, 56px", "8px 눈금만 씁니다."),
        ("모서리", "놀이판 16px, 선택지 12px, 버튼 10px, 배지 999px", ""),
        ("터치 영역", "선택지 54px 이상, 주요 버튼 44px 이상", "모바일에서 손가락으로 누르는 요소 기준입니다."),
        ("본문 대비", "#111827 on #FFFFFF " + str(ratio("#111827", "#FFFFFF")) + ":1", "WCAG AA 4.5:1 이상"),
        ("보조 글자 대비", "#6B7280 on #FFFFFF " + str(ratio("#6B7280", "#FFFFFF")) + ":1", "WCAG AA 4.5:1 이상"),
        ("포인트 대비", "#0F766E on #FFFFFF " + str(ratio("#0F766E", "#FFFFFF")) + ":1", "WCAG AA 4.5:1 이상"),
        ("놀이판 글자 대비", "#5B6B68 on #FFFFFF " + str(ratio("#5B6B68", "#FFFFFF")) + ":1 / on #EEF6F5 " + str(ratio("#5B6B68", "#EEF6F5")) + ":1", "분야 태그와 최단 칸 같은 작은 글자"),
    ]
    system_html = "".join(
        '<tr><th scope="row">' + esc(a) + '</th><td><code>' + esc(b) + '</code></td><td>' + esc(d) + '</td></tr>'
        for a, b, d in system_rows)

    excluded_rows = [
        ("보라와 파랑 그라데이션", "단색 #0F766E", "데이터와 근거가 주인공이라 색이 시선을 가리지 않게"),
        ("유리 효과(반투명 흐림)", "불투명한 흰 면과 1px 테두리", "글자가 배경에 섞이지 않게"),
        ("그림자로 띄운 카드", "1px 테두리와 8px 간격", "층을 선으로만 구분"),
        ("이모지 아이콘", "활자 라벨과 1px 선", "기기마다 다른 이모지로 기준선이 흔들리지 않게"),
        ("아이콘 3열 카드 나열", "실제 경로, 질문 원문, AI 답변 발췌", "근거 없이 요약한 카드를 두지 않음"),
        ("형용사 홍보 문구", "측정 주, 데이터 수, 원문 링크", "확인할 수 없는 표현을 쓰지 않음"),
        ("가운데 점 구분", "빗금(/)과 줄바꿈", "화면 문구 전체에서 가운데 점 0개"),
    ]
    excluded_html = "".join(
        '<tr><td>' + esc(a) + '</td><td><strong>' + esc(b) + '</strong></td><td>' + esc(d) + '</td></tr>'
        for a, b, d in excluded_rows)

    shots = [
        ("mobile_home.png", "모바일 홈 390x844: 오늘의 퍼즐 바, 대표 퍼즐 첫 화면"),
        ("mobile_surprise.png", "모바일 가장 의외의 연결: 경로, 질문 원문, AI 서비스, 인용 도메인"),
        ("mobile_result_next_actions.png", "모바일 결과: 다음 할 일과 단계별 경로 비교"),
        ("mobile_connections.png", "모바일 최단 연결 6가지"),
        ("mobile_brand_page.png", "모바일 브랜드 페이지"),
        ("mobile_custom_path.png", "모바일 내 브랜드 경로 확인하기"),
    ]
    dshots = [
        ("desktop_home.png", "PC 홈 1280x800"),
        ("desktop_surprise.png", "PC 가장 의외의 연결"),
        ("desktop_result_next_actions.png", "PC 결과 다음 할 일"),
        ("desktop_connections.png", "PC 최단 연결 6가지"),
        ("desktop_brand_page.png", "PC 브랜드 페이지"),
        ("desktop_custom_path.png", "PC 내 브랜드 경로 확인하기"),
    ]
    mob_html = "".join(
        '<figure class="shot"><img src="' + base + 'screenshots/' + n + '" alt="' + esc(a)
        + '" width="390" height="844" loading="lazy"><figcaption>' + esc(a) + '</figcaption></figure>' for n, a in shots)
    desk_html = "".join(
        '<figure class="shot shot-wide"><img src="' + base + 'screenshots/' + n + '" alt="' + esc(a)
        + '" width="1280" height="800" loading="lazy"><figcaption>' + esc(a) + '</figcaption></figure>' for n, a in dshots)

    # per-page meta samples: read the actual generated files so the table cannot drift
    samples = []
    for label, rel in ctx.design_samples:
        mm = _meta_from_file(rel)
        samples.append((label, rel.rsplit("index.html", 1)[0], mm))
    sample_rows = "".join(
        '<tr><td><a href="' + base + esc(unquote(rel)) + '">' + esc(label) + '</a></td>'
        '<td>' + esc(mm["title"]) + '</td><td>' + esc(mm["desc"][:150]) + ('…' if len(mm["desc"]) > 150 else '') + '</td>'
        '<td><code>' + esc(unquote(mm["og"]).split("/ai-chain-puzzle/")[-1]) + '</code></td></tr>'
        for label, rel, mm in samples)

    spot = next((x for x in ctx.facts.get("facts", []) if x.get("id") == "icecream-to-insurance"), None)
    spot_names = " → ".join(n["name"] for n in spot["connection"]["nodes"]) if spot and spot.get("connection") else ""

    body = (
        '<main class="wrap main">\n'
        '<nav class="crumbs" aria-label="위치"><a href="' + base + 'index.html">오늘의 퍼즐</a><span class="sep">/</span><span>디자인과 데이터 근거</span></nav>\n'
        '<section class="hero">\n'
        '<p class="eyebrow">디자인과 데이터 근거</p>\n'
        '<h1 class="hero-title">이 화면을 어떻게 만들었는지</h1>\n'
        '<p class="hero-sub">흰 바탕, 1px 테두리, 한 가지 포인트 색(#0F766E), Pretendard. 화면의 모든 수치와 문장은 '
        + WEEK_LABEL + ' (' + WEEK_START + ') GenRank.com 스냅샷에서 계산한 값이고, 이 페이지에서 디자인 기준과 화면 캡처, '
        '페이지마다 다른 메타 태그 표본, 검증 방법을 한 번에 확인할 수 있습니다.</p>\n'
        '</section>\n'
        '<section class="section prose" id="system">\n'
        '<h2>디자인 시스템 한눈에 보기</h2>\n'
        '<div class="table-wrap"><table class="design-table"><thead><tr><th>항목</th><th>값</th><th>기준</th></tr></thead><tbody>'
        + system_html + '</tbody></table></div>\n'
        '<h2>흔한 AI 디자인과 무엇이 다른가</h2>\n'
        '<div class="table-wrap"><table class="design-table"><thead><tr><th>흔한 AI 디자인</th><th>이 사이트</th><th>이유</th></tr></thead><tbody>'
        + excluded_html + '</tbody></table></div>\n'
        '<h2>화면 캡처</h2>\n'
        '<p>모바일 390x844와 PC 1280x800에서 검증 스크립트(Playwright)가 직접 찍은 화면입니다. '
        '같은 캡처를 저장소 <code>docs/screenshots/</code>와 <a href="' + GITHUB_URL + '" rel="noopener">README</a> 맨 위에도 두었습니다.</p>\n'
        '<h3 class="shot-h3">모바일 390x844</h3>\n'
        '<div class="shot-grid">' + mob_html + '</div>\n'
        '<h3 class="shot-h3">PC 1280x800</h3>\n'
        '<div class="shot-grid shot-grid-wide">' + desk_html + '</div>\n'
        '<h2>데이터의 새 쓰임</h2>\n'
        '<ul>'
        '<li><strong>이번 주 가장 의외의 연결</strong>: 홈 상단 <a href="' + base + 'index.html#surprise">가장 의외의 연결</a>에 '
        + site_text(spot_names) + ' 경로를 펼칩니다. 칸마다 질문 원문, 답한 AI 서비스 이름, 답변 원문 발췌, 같은 출처 도메인('
        'kcsi.kmac.co.kr)과 GenRank.com 링크를 함께 둡니다. 45개 분야 990쌍 중 4단계 안에 이어지는 쌍은 30쌍뿐이라는 '
        '사실과 나란히 보여 줘서 왜 의외인지 수치로 확인할 수 있습니다.</li>'
        '<li><strong>최단 연결 6가지</strong>: <a href="' + base + 'facts/index.html">사실 페이지</a>에 실제 경로, AI 답변 발췌, '
        '같은 출처 비교, 측정 주를 정적으로 담았습니다.</li>'
        '<li><strong>브랜드 ' + num(len(ctx.nodes)) + '개와 분야 ' + str(len(ctx.cats)) + '개 페이지</strong>: 이름마다 따로 열리는 정적 페이지에 '
        'AI 답변 이웃, 질문 원문, 같은 분야 브랜드, 퍼즐로 가는 링크를 두고, 페이지마다 고유한 제목, 설명, og:image, canonical, JSON-LD를 넣습니다.</li>'
        '<li><strong>검색 노출</strong>: 아래 표본처럼 브랜드와 분야 페이지마다 제목, 설명, 공유 그림이 모두 다릅니다. '
        '공유 그림 ' + num(len(ctx.nodes) + len(ctx.cats) + len(ctx.puzzles["puzzles"]) + 7) + '장을 빌더가 1200x630 PNG로 직접 그립니다.</li>'
        '</ul>\n'
        '<h2>페이지마다 다른 메타 태그 (표본)</h2>\n'
        '<div class="table-wrap"><table class="design-table meta-table"><thead><tr><th>페이지</th><th>title</th><th>description</th><th>og:image</th></tr></thead><tbody>'
        + sample_rows + '</tbody></table></div>\n'
        '<h2>검증</h2>\n'
        '<pre class="cmd"><code>python3 scripts/verify_site.py http://127.0.0.1:8765/ downloads/ai_chain_puzzle_v10/verify_local\n'
        'python3 scripts/verify_site.py https://yjspheal.github.io/ai-chain-puzzle/ downloads/ai_chain_puzzle_v10/verify_live</code></pre>\n'
        '<ul>'
        '<li>브랜드 ' + num(len(ctx.nodes)) + '개, 분야 ' + str(len(ctx.cats)) + '개 페이지 전부의 title, description, og:title, og:description, og:image, canonical, JSON-LD가 채워져 있는지와 og:image가 페이지마다 겹치지 않는지 확인합니다.</li>'
        '<li>모바일 390x844와 PC 1280x800에서 가로 넘침 0건, 첫 화면 선택지 8개 모두 보임, 콘솔 오류 0건.</li>'
        '<li>화면 문구와 생성 파일에 가운데 점 0개, 사업 분류를 단정하는 표현 0개, GenRank API 키 노출 0건.</li>'
        '</ul>\n'
        '<h2>저장소</h2>\n'
        '<p>정적 페이지와 공유 그림은 <code>scripts/build_site.py</code>가 <code>data/*.json</code>에서 모두 만듭니다. '
        '코드와 이번 주 스냅샷은 <a href="' + GITHUB_URL + '" rel="noopener">GitHub 저장소</a>에 있고, '
        '데이터 규칙과 GenRank API v2 호출 경로는 <a href="' + base + 'about/index.html">소개 페이지</a>에 정리했습니다.</p>\n'
        '</section>\n'
        '</main>\n'
    )
    title = "디자인과 데이터 근거: 디자인 시스템, 화면 캡처, 페이지별 메타 태그 / AI 꼬리물기"
    desc = ("흰 바탕과 1px 테두리, 포인트 색 #0F766E, Pretendard 글꼴, 여백과 대비 기준, 흔한 AI 디자인 배제 내역, "
            "모바일 390x844와 PC 1280x800 화면 캡처, 브랜드와 분야 페이지의 고유 title/description/og:image 표본을 한 페이지에 정리했습니다.")
    return page(base=base, page_key="design", puzzle_id="", title=title, desc=desc,
                canonical_path="design/", body=body, og_image=og_page_url("design"),
                og_image_alt="디자인과 데이터 근거")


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
# v10: per-page share images (1200x630 PNG, flat palette, quantized to keep size small)
# ---------------------------------------------------------------------------
_OG_FONT_CACHE = {}


def _og_font(weight, size):
    key = (weight, size)
    if key not in _OG_FONT_CACHE:
        from PIL import ImageFont
        _OG_FONT_CACHE[key] = ImageFont.truetype(find_font(weight), size)
    return _OG_FONT_CACHE[key]


def _og_text_w(d, text, font):
    bb = d.textbbox((0, 0), text, font=font)
    return bb[2] - bb[0]


def _og_fit_lines(d, text, sizes, max_w=1080, weight="Bold", max_lines=2):
    """Pick the largest font size that fits in one line, or split into two lines at a word/char boundary."""
    text = str(text or "").strip()
    for sz in sizes:
        f = _og_font(weight, sz)
        if _og_text_w(d, text, f) <= max_w:
            return [text], f
    sz = sizes[-1]
    f = _og_font(weight, sz)
    if max_lines >= 2 and len(text) > 2:
        words = text.split(" ")
        cands = []
        for i in range(1, len(words)):
            cands.append((" ".join(words[:i]), " ".join(words[i:])))
        if not cands:
            mid = len(text) // 2
            cands = [(text[:mid], text[mid:])]
        for l1, l2 in cands:
            if _og_text_w(d, l1, f) <= max_w and _og_text_w(d, l2, f) <= max_w:
                return [l1, l2], f
        while sz > 26:
            sz -= 4
            f = _og_font(weight, sz)
            mid = len(text) // 2
            l1, l2 = text[:mid].strip(), text[mid:].strip()
            if _og_text_w(d, l1, f) <= max_w and _og_text_w(d, l2, f) <= max_w:
                return [l1, l2], f
    return [text], f


def _og_canvas(kicker_right):
    from PIL import Image, ImageDraw
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#FFFFFF")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([60, 48, 92, 80], radius=8, fill="#0F766E")
    d.rectangle([69, 62, 83, 66], fill="#FFFFFF")
    d.text((104, 64), "AI 꼬리물기", font=_og_font("Bold", 28), fill="#111827", anchor="lm")
    d.text((1140, 64), kicker_right, font=_og_font("Regular", 22), fill="#6B7280", anchor="rm")
    d.line([60, 540, 1140, 540], fill="#E5E7EB", width=2)
    d.text((60, 582), "GenRank.com " + WEEK_LABEL + " (" + WEEK_START + ") 기준", font=_og_font("Regular", 22), fill="#6B7280", anchor="lm")
    d.text((1140, 582), "yjspheal.github.io/ai-chain-puzzle", font=_og_font("Regular", 22), fill="#0F766E", anchor="rm")
    return img, d


def _og_save(img, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    q = img.quantize(colors=24, method=0)  # 24-color palette keeps the flat design at about 9 KB
    q.save(out_path, "PNG", optimize=True)


def make_og_page(kicker, title, sub, out_path):
    """Share image for one page: small kicker (top right), large title, one or two sub lines, footer source."""
    img, d = _og_canvas(kicker)
    lines, f = _og_fit_lines(d, title, [76, 66, 58, 52, 46, 40, 36], 1080, "Bold", 2)
    y = 150 if len(lines) == 1 else 128
    for ln in lines:
        d.text((60, y), ln, font=f, fill="#111827")
        y += int(f.size * 1.22)
    sub_lines, sf = _og_fit_lines(d, sub, [30, 27, 24], 1080, "Regular", 2)
    sy = max(y + 18, 340)
    for ln in sub_lines:
        d.text((60, sy), ln, font=sf, fill="#374151")
        sy += int(sf.size * 1.4)
    _og_save(img, out_path)
    return out_path


def generate_page_og_images(ctx):
    """Create og/brand/{slug}.png (2,681), og/category/{key}.png (45), og/puzzle/{pXX}.png (18), og/page/{name}.png."""
    og_root = os.path.join(DOCS, "og")
    counts = {"brand": 0, "category": 0, "puzzle": 0, "page": 0}
    for idx, nd in enumerate(ctx.nodes):
        name, _slab, cat, _cats, mentions, rk = nd
        slug = node_slug(nd)
        cat_name = ctx.cats[cat][1]
        rank_txt = (str(rk) + "위") if rk is not None else "20위 밖"
        sub = (cat_name + " 분야 순위 " + rank_txt + " / AI 답변 " + str(mentions) + "개에 이름 / 이어진 이웃 "
               + str(ctx.deg[idx]) + "개")
        make_og_page("브랜드 페이지", name, sub, os.path.join(og_root, "brand", slug + ".png"))
        counts["brand"] += 1
    for cidx, c in enumerate(ctx.cats):
        key, name = c[0], c[1]
        nb = len(ctx.by_cat.get(cidx, []))
        nq = len(ctx.questions_by_cat.get(cidx, []))
        npz = len(ctx.puzzles_by_cat.get(cidx, []))
        make_og_page("분야 페이지", name,
                     "브랜드 " + str(nb) + "개 / 질문 " + str(nq) + "개 / 퍼즐 " + str(npz) + "개",
                     os.path.join(og_root, "category", key + ".png"))
        counts["category"] += 1
    for pz in ctx.puzzles["puzzles"]:
        cats = ctx.cats
        sub = ("최단 " + str(pz["steps"]) + "칸 / " + cats[pz["start_cat"]][1] + " → " + cats[pz["end_cat"]][1])
        make_og_page("퍼즐 " + pz["id"], pz["start_name"] + " → " + pz["end_name"], sub,
                     os.path.join(og_root, "puzzle", pz["id"] + ".png"))
        counts["puzzle"] += 1
    cc = ctx.meta["counts"]
    pages = [
        ("puzzles", "퍼즐 목록", "이번 주 퍼즐 " + str(len(ctx.puzzles["puzzles"])) + "개, 최단 2~4칸"),
        ("facts", "그래프에서 찾은 사실", str(ctx.facts["count"]) + "가지 최단 연결과 근거"),
        ("about", "소개와 데이터 구조", "연결 규칙, 노이즈 필터, GenRank API v2 경로"),
        ("custom", "내 브랜드 경로 확인하기", "두 브랜드를 골라 최단 경로를 한 판으로"),
        ("brands", "브랜드별로 보기", "브랜드 " + num(cc["nodes"]) + "개를 분야별로"),
        ("categories", "분야별로 보기", "분야 " + str(cc["categories"]) + "개"),
        ("design", "디자인과 데이터 근거", "디자인 시스템, 화면 캡처, 페이지별 메타 태그"),
    ]
    for name, title, sub in pages:
        make_og_page("AI 꼬리물기", title, sub, os.path.join(og_root, "page", name + ".png"))
        counts["page"] += 1
    return counts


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

    # v8: attach a real shortest connection (path + AI answer snippet + GenRank links) to each fact
    conns = build_fact_connections(graph, puzzles, facts, evidence)
    for f in facts.get("facts", []):
        if f["id"] in conns:
            f["connection"] = conns[f["id"]]
        else:
            print("WARNING: no connection for fact", f["id"])
    for fid, cn in conns.items():
        print("fact connection:", fid, "->", " → ".join(n["name"] for n in cn["nodes"]),
              "(%d칸)" % cn["steps_count"])

    # clean generated pages but keep assets/data/screenshots dirs
    if os.path.isdir(DOCS):
        for name in os.listdir(DOCS):
            p = os.path.join(DOCS, name)
            if os.path.isdir(p):
                if name in ("assets", "data", "screenshots"):
                    continue
                shutil.rmtree(p)
            else:
                os.remove(p)
    os.makedirs(os.path.join(DOCS, "assets"), exist_ok=True)
    os.makedirs(os.path.join(DOCS, "data"), exist_ok=True)
    os.makedirs(os.path.join(DOCS, "screenshots"), exist_ok=True)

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
    ctx = SiteCtx(graph, puzzles, facts, meta, evidence)
    write("index.html", build_home(graph, puzzles, facts, meta, evidence, ctx))
    write("puzzles/index.html", build_puzzles_index(graph, puzzles, facts, meta))
    for i, pz in enumerate(puzzles["puzzles"]):
        write("puzzles/" + pz["id"] + "/index.html", build_puzzle_page(graph, puzzles, facts, meta, pz, i, evidence))
    write("facts/index.html", build_facts_page(graph, puzzles, facts, meta))
    write("about/index.html", build_about_page(graph, puzzles, facts, meta))
    write("custom/index.html", build_custom_page(ctx))
    write("brands/index.html", build_brands_index(ctx))
    write("categories/index.html", build_categories_index(ctx))
    brand_urls = []
    for idx, nd in enumerate(ctx.nodes):
        slug_raw = node_slug(nd)
        rel = brand_path_abs(slug_raw)
        write("brand/" + slug_raw + "/index.html", build_brand_page(ctx, idx))
        brand_urls.append(rel)
    category_urls = []
    for cidx, c in enumerate(ctx.cats):
        rel = category_path_abs(c[0])
        write("category/" + c[0] + "/index.html", build_category_page(ctx, cidx))
        category_urls.append(rel)
    write("404.html", build_404())

    # v10: design page (reads the generated page meta samples) + per-page share images
    def _slug_of(nm):
        return node_slug(ctx.nodes[ctx.by_name[nm]]) if nm in ctx.by_name else None
    design_samples = []
    for nm in ("하나은행", "Häagen-Dazs", "ChatGPT"):
        sl = _slug_of(nm)
        if sl:
            design_samples.append(("브랜드 " + nm, "brand/" + sl + "/index.html"))
    for ck in ("services-financial-banks", "products-food-snacks", "products-home-furniture"):
        cc0 = next((c for c in ctx.cats if c[0] == ck), None)
        if cc0:
            design_samples.append(("분야 " + cc0[1], "category/" + ck + "/index.html"))
    design_samples.append(("퍼즐 p02 Häagen-Dazs → 삼성화재", "puzzles/p02/index.html"))
    ctx.design_samples = [x for x in design_samples if os.path.isfile(os.path.join(DOCS, x[1]))]
    write("design/index.html", build_design_page(ctx))
    og_counts = generate_page_og_images(ctx)
    print("v10 og images:", og_counts)

    # robots & sitemap
    write("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: " + SITE_URL + "sitemap.xml\n")
    base_urls = [""] + ["puzzles/"] + ["puzzles/" + pz["id"] + "/" for pz in puzzles["puzzles"]] + ["facts/", "about/", "custom/", "brands/", "categories/", "design/"]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in base_urls:
        pr = "1.0" if u == "" else ("0.7" if u in ("custom/", "brands/", "categories/", "design/") else "0.8")
        sm.append("  <url><loc>" + SITE_URL + u + "</loc><lastmod>" + BUILD_DATE + "</lastmod><changefreq>weekly</changefreq><priority>" + pr + "</priority></url>")
    for u in category_urls:
        sm.append("  <url><loc>" + SITE_URL + u + "</loc><lastmod>" + BUILD_DATE + "</lastmod><changefreq>weekly</changefreq><priority>0.7</priority></url>")
    for u in brand_urls:
        sm.append("  <url><loc>" + SITE_URL + u + "</loc><lastmod>" + BUILD_DATE + "</lastmod><changefreq>weekly</changefreq><priority>0.6</priority></url>")
    sm.append("</urlset>\n")
    write("sitemap.xml", "\n".join(sm))

    # og image
    make_og(graph, puzzles, os.path.join(DOCS, "og-image.png"))

    # .nojekyll
    write(".nojekyll", "")

    # summary
    total_files = 0
    total_bytes = 0
    for root, _, files in os.walk(DOCS):
        for f in files:
            p = os.path.join(root, f)
            total_files += 1
            total_bytes += os.path.getsize(p)
    print("docs pages:", total_files, "files, %.1f MB" % (total_bytes / 1024.0 / 1024.0))
    print("brand pages:", len(brand_urls), "| category pages:", len(category_urls),
          "| sitemap urls:", len(base_urls) + len(category_urls) + len(brand_urls))
    for rel in ("index.html", "brands/index.html", "categories/index.html", "custom/index.html", "sitemap.xml"):
        p = os.path.join(DOCS, rel)
        print("  %-28s %8.1f KB" % (rel, os.path.getsize(p) / 1024))
    for sample in (ctx.nodes[ctx.by_name["하나은행"]], ctx.nodes[ctx.by_name["Häagen-Dazs"]], ctx.nodes[ctx.by_name["ChatGPT"]]) if all(
            k in ctx.by_name for k in ("하나은행", "Häagen-Dazs", "ChatGPT")) else ():
        p = os.path.join(DOCS, "brand", node_slug(sample), "index.html")
        print("  %-28s %8.1f KB" % ("brand/" + node_slug(sample) + "/", os.path.getsize(p) / 1024))


if __name__ == "__main__":
    main()
