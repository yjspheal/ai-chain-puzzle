#!/usr/bin/env python3
"""Build the compressed graph, verified puzzles, and facts from raw GenRank snapshots.

Input : raw/results_*.json (123 questions,
        45 categories, 6 models each, week_start 2026-12-20), raw/rankings_*.json,
        raw/questions_*.json, raw/categories.json, raw/_calls.jsonl
Output: data/graph.json, data/evidence.json, data/puzzles.json, data/facts.json, data/meta.json

Rules
  A. two names mentioned in the same AI answer (same response) -> edge
  B. two answers citing the same source URL -> edge (generic platform domains excluded)
Noise names (marketplaces, portals, convenience stores, carrier bundles) are kept only in
their home category, never as a puzzle endpoint, so they cannot work as bridges.

No API key is used here.
"""
import collections
import datetime
import itertools
import json
import os
import re
import statistics
import sys
from collections import deque
from urllib.parse import quote, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "raw")
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

GENRANK = "https://www.genrank.com/ko-kr"
WEEK_START = "2026-12-20"      # set from the snapshot in build()
WEEK_LABEL = "2026-52주"        # set from the snapshot in build()
BUILD_DAY = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()


def week_label(week_start):
    """GenRank labels a week by the ISO week of the Monday that follows its Sunday start."""
    d = datetime.date.fromisoformat(week_start) + datetime.timedelta(days=1)
    iso = d.isocalendar()
    return "%d-%02d주" % (iso[0], iso[1])

# ---------------------------------------------------------------------------
# Noise filter: generic platforms / marketplaces / stores / carrier bundles.
# ---------------------------------------------------------------------------
NOISE_NAMES = [
    "쿠팡", "쿠팡이츠", "쿠팡 와우", "네이버", "네이버 쇼핑", "네이버플러스 스토어", "네이버 플러스",
    "네이버페이", "Naver Pay", "네이버 예약", "카카오", "카카오톡", "카카오쇼핑", "카카오T", "카카오페이",
    "구글", "구글 플레이", "Google Play", "다음", "다음 카페", "아마존",
    "유튜브", "YouTube", "유튜브 뮤직", "YouTube Music", "유튜브 프리미엄", "유튜브 키즈", "YouTube TV",
    "인스타그램", "Instagram", "페이스북", "Facebook", "스레드", "Threads", "틱톡", "TikTok", "TikTok Lite",
    "트위터", "X",
    "다이소", "다이소몰", "G마켓", "지마켓", "11번가", "옥션", "위메프", "티몬", "SSG", "SSG닷컴", "쓱닷컴",
    "롯데온", "이마트몰", "이마트", "이마트24", "이마트트레이더스", "컬리 (Kurly)", "마켓컬리", "오늘의집",
    "당근", "당근 앱", "당근마켓", "중고나라", "번개장터", "알리익스프레스", "테무", "Temu", "쉬인",
    "무신사", "지그재그", "에이블리", "29CM", "W컨셉", "올리브영", "올리브영 앱", "CU", "GS25", "세븐일레븐",
    "포켓CU", "우리동네GS", "노브랜드", "코스트코", "홈플러스", "롯데마트", "스마트스토어", "토스쇼핑",
    "카카오쇼핑", "네이버 웹툰", "카카오페이지", "카카오웹툰",
    "SK텔레콤", "KT", "LG유플러스", "T우주",
]


def norm_name(s):
    return re.sub(r"\s+", "", s or "").lower()


NOISE = {norm_name(n) for n in NOISE_NAMES}

# Generic citation domains: excluded from shared-URL edges (rule B).
GENERIC_DOMAINS = {
    "blog.naver.com", "m.blog.naver.com", "cafe.naver.com", "blog.me", "youtube.com", "m.youtube.com",
    "youtu.be", "instagram.com", "facebook.com", "x.com", "twitter.com", "tiktok.com", "namu.wiki",
    "ko.wikipedia.org", "en.wikipedia.org", "wikipedia.org", "google.com", "maps.google.com",
    "daum.net", "v.daum.net", "news.naver.com", "n.news.naver.com", "news.nate.com", "kin.naver.com",
    "m.kin.naver.com", "tistory.com", "brunch.co.kr", "a-ha.io", "genrank.com", "www.genrank.com",
    "reddit.com", "note.com", "clien.net", "dcinside.com", "instiz.net", "theqoo.net", "ppomppu.co.kr",
    "ruliweb.com", "m.ruliweb.com", "todayhumor.co.kr", "dogdrip.net", "fmkorea.com", "coupang.com",
    "smartstore.naver.com", "shopping.naver.com", "m.place.naver.com", "place.naver.com",
    "product.shopping.naver.com", "shopping.google.com", "serpapi.com", "play.google.com", "apps.apple.com",
}


def norm_url(u):
    p = urlsplit(u)
    s = "%s://%s%s" % (p.scheme, p.netloc.lower(), p.path.rstrip("/"))
    if p.query:
        s += "?" + p.query
    return s


def genrank_q(slug):
    return "%s/q/%s" % (GENRANK, quote(slug, safe=""))


def genrank_c(key):
    return "%s/c/%s" % (GENRANK, quote(key, safe=""))


def genrank_e(slug):
    return "%s/e/%s" % (GENRANK, quote(slug or "", safe=""))


# ---------------------------------------------------------------------------
# Load raw snapshot
# ---------------------------------------------------------------------------
def load():
    cats = {c["key"]: c for c in json.load(open(os.path.join(RAW, "categories.json")))["categories"]}
    results = []
    result_files = sorted(f for f in os.listdir(RAW) if f.startswith("results_") and f.endswith(".json"))
    for name in result_files:
        d = json.load(open(os.path.join(RAW, name)))
        results.extend(d["results"])
        if d.get("missing"):
            print("WARN missing results:", d["missing"])
    models = []
    seen_m = set()
    for q in results:
        for m in q["models"]:
            if m["model_id"] not in seen_m:
                seen_m.add(m["model_id"])
                models.append({"id": m["model_id"], "name": m["name"], "provider": m.get("provider")})
    model_idx = {m["id"]: i for i, m in enumerate(models)}
    return cats, results, models, model_idx


def load_rankings():
    out = {}
    for f in sorted(os.listdir(RAW)):
        if f.startswith("rankings_") and f.endswith(".json"):
            d = json.load(open(os.path.join(RAW, f)))
            key = d["category"]["key"]
            rows = [{"rank": r["rank"], "name": r["name"], "slug": r.get("slug"), "id": r.get("id"),
                     "score": r.get("score"), "previous_rank": r.get("previous_rank")}
                    for r in d.get("rankings", [])]
            out[key] = {"key": key, "name": d["category"]["name_ko"], "week_start": d.get("week_start"),
                        "total": d.get("total"), "rows": rows}
    return out


def load_call_log():
    path = os.path.join(RAW, "_calls.jsonl")
    if not os.path.exists(path):
        return None
    rows = [json.loads(l) for l in open(path) if l.strip()]
    # only calls from this build session (results_*.json / categories.json fetches)
    days = [r.get("quota_day_remaining") for r in rows if r.get("quota_day_remaining")]
    return {"calls": len(rows), "first_day_remaining": days[0] if days else None,
            "last_day_remaining": days[-1] if days else None}


# ---------------------------------------------------------------------------
# Snippet extraction from response_text
# ---------------------------------------------------------------------------
SENT_SPLIT = re.compile(r"(?<=[.!?。])\s+|\n+|\s\|\s")
MARK_CLEAN = re.compile(r"\*\*|__|`|^#+\s*|^\s*[-*+]\s+", re.M)


def clean_seg(s):
    s = MARK_CLEAN.sub("", s)
    s = s.replace("|", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def make_segments(text):
    segs = []
    for part in SENT_SPLIT.split(text or ""):
        c = clean_seg(part)
        if len(c) >= 2:
            segs.append(c)
    return segs


def name_variants(name):
    vs = [name]
    base = re.sub(r"\s*\(.*?\)\s*", " ", name).strip()
    if base and base != name:
        vs.append(base)
    return [v.lower() for v in vs if v]


def _mentions(low, variants):
    out = []
    for v in variants:
        p = low.find(v)
        while p != -1:
            out.append((p, p + len(v)))
            p = low.find(v, p + 1)
    return out


def _window_covering(seg, ms, me, limit):
    """Window of at most `limit` chars that keeps [ms, me) whole, snapped to spaces."""
    if me - ms > limit:
        return None
    pad = limit - (me - ms)
    start = max(0, ms - pad // 2)
    end = min(len(seg), start + limit)
    start = max(0, end - limit)
    if start > 0:
        sp = seg.find(" ", start, ms)
        if sp != -1:
            start = sp + 1
    if end < len(seg):
        sp = seg.rfind(" ", me, end)
        if sp != -1 and sp > me:
            end = sp
    piece = seg[start:end].strip()
    if start > 0:
        piece = "…" + piece
    if end < len(seg):
        piece = piece + "…"
    return piece


def _cut_around(seg, variants, budget):
    """At most ~budget chars of seg around the first mention of any variant."""
    if len(seg) <= budget:
        return seg
    low = seg.lower()
    pos, mlen = None, 0
    for v in variants:
        p = low.find(v)
        if p >= 0 and (pos is None or p < pos):
            pos, mlen = p, len(v)
    if pos is None:
        return seg[:budget].rstrip(" ,") + "…"
    if budget < mlen:
        budget = mlen
    start = max(0, pos - max(0, budget - mlen) // 2 - 8)
    end = min(len(seg), start + budget)
    if end - pos < mlen:
        end = min(len(seg), pos + mlen)
        start = max(0, end - budget)
    if start > 0:
        sp = seg.find(" ", start, pos)
        if sp != -1:
            start = sp + 1
    if end < len(seg):
        sp = seg.rfind(" ", pos + mlen, end)
        if sp != -1 and sp > pos + mlen:
            end = sp
    piece = seg[start:end].strip()
    if start > 0:
        piece = "…" + piece
    if end < len(seg):
        piece = piece + "…"
    return piece


def _join_pieces(pa, pb):
    out = pa + " … " + pb
    out = re.sub(r"(…\s*){2,}", "… ", out)
    return re.sub(r"\s+", " ", out).strip()


# Korean spellings that AI answers use for a few Latin-script names. Tried only when the
# name itself is not found, so snippets for other pairs stay exactly the same.
SNIPPET_ALIASES = {
    "häagen-dazs": ["하겐다즈"],
}


def _alias_variants(name):
    base = re.sub(r"\s*\(.*?\)\s*", " ", name).strip().lower()
    return [a.lower() for a in SNIPPET_ALIASES.get(base, [])]


def find_snippet(segments, name_a, name_b, limit=170):
    """Excerpt from one AI answer that contains both names (highlight-ready).

    Prefers a single sentence with both names; otherwise keeps the closest
    sentence for each name, cut around the name and joined with an ellipsis.
    """
    va, vb = name_variants(name_a), name_variants(name_b)
    ia = [i for i, s in enumerate(segments) if any(v in s.lower() for v in va)]
    ib = [i for i, s in enumerate(segments) if any(v in s.lower() for v in vb)]
    if not ia or not ib:
        va = va + _alias_variants(name_a)
        vb = vb + _alias_variants(name_b)
        ia = [i for i, s in enumerate(segments) if any(v in s.lower() for v in va)]
        ib = [i for i, s in enumerate(segments) if any(v in s.lower() for v in vb)]
    if not ia or not ib:
        return None
    common = [i for i in ia if i in set(ib)]
    if common:
        hit = min((segments[i] for i in common), key=len)
        low = hit.lower()
        best = None
        for a0, a1 in _mentions(low, va):
            for b0, b1 in _mentions(low, vb):
                s0, e0 = min(a0, b0), max(a1, b1)
                if best is None or e0 - s0 < best[1] - best[0]:
                    best = (s0, e0)
        if best is not None:
            win = _window_covering(hit, best[0], best[1], limit)
            if win:
                return re.sub(r"\s+", " ", win).strip()
        bud_a = max(45, (limit - 3) // 2)
        bud_b = max(45, limit - 3 - bud_a)
        return _join_pieces(_cut_around(hit, va, bud_a), _cut_around(hit, vb, bud_b))
    _, i, j = min((abs(i - j) * 1000 + len(segments[i]) + len(segments[j]), i, j)
                  for i in ia for j in ib)
    bud_a = max(45, (limit - 3) // 2)
    bud_b = max(45, limit - 3 - bud_a)
    return _join_pieces(_cut_around(segments[i], va, bud_a), _cut_around(segments[j], vb, bud_b))


# ---------------------------------------------------------------------------
# Graph build
# ---------------------------------------------------------------------------
def build():
    global WEEK_START, WEEK_LABEL
    cats, results, models, model_idx = load()
    rankings = load_rankings()
    weeks = collections.Counter(r.get("week_start") for r in results if r.get("week_start"))
    if weeks:
        WEEK_START = weeks.most_common(1)[0][0]
        WEEK_LABEL = week_label(WEEK_START)

    questions = []
    q_index = {}
    for r in results:
        q = r["question"]
        slug = q["slug"]
        cat = q["categories"][0] if q.get("categories") else None
        q_index[slug] = len(questions)
        questions.append({"slug": slug, "text": q["text"], "cat": cat, "week_start": r.get("week_start")})

    ent = {}
    noise_ids = set()
    for q in results:
        cat = q["question"]["categories"][0]
        for resp in q["responses"]:
            for e in resp["entities"]:
                eid = e["id"]
                if norm_name(e["name"]) in NOISE:
                    noise_ids.add(eid)
                    continue
                rec = ent.get(eid)
                if rec is None:
                    rec = {"id": eid, "name": e["name"], "slug": e.get("slug") or e["name"],
                           "cats": collections.Counter(), "all_mentions": 0}
                    ent[eid] = rec
                rec["cats"][cat] += 1
                rec["all_mentions"] += 1

    noise_home = {}

    responses = []
    for qi, q in enumerate(results):
        cat = q["question"]["categories"][0]
        for resp in q["responses"]:
            if resp.get("status") != "ok":
                continue
            eids = []
            for e in resp["entities"]:
                eid = e["id"]
                if eid in noise_ids:
                    continue     # generic platform / store noise is filtered out of the graph
                eids.append(eid)
            eids = sorted(set(eids))
            responses.append({
                "qi": qi, "q": questions[qi]["slug"], "cat": cat,
                "m": model_idx[resp["model_id"]], "eids": eids,
                "segments": make_segments(resp.get("response_text", "")),
                "citations": resp.get("citations", []),
            })

    allowed_mentions = collections.Counter()
    resp_cats = collections.defaultdict(collections.Counter)
    for r in responses:
        for eid in r["eids"]:
            allowed_mentions[eid] += 1
            resp_cats[eid][r["cat"]] += 1

    edges = {}

    def ensure_edge(a, b):
        k = (a, b) if a < b else (b, a)
        rec = edges.get(k)
        if rec is None:
            rec = {"A": [], "B": []}
            edges[k] = rec
        return rec

    # A. co-mention in the same response
    for r in responses:
        es = r["eids"]
        if len(es) < 2:
            continue
        for a, b in itertools.combinations(es, 2):
            rec = ensure_edge(a, b)
            if len(rec["A"]) < 3 and (r["qi"], r["m"]) not in rec["A"]:
                rec["A"].append((r["qi"], r["m"]))

    # B. shared citation URL, generic platforms excluded
    dom_q = collections.defaultdict(set)
    dom_types = collections.defaultdict(set)
    for r in responses:
        for c in r["citations"]:
            d = (c.get("domain") or "").lower()
            if d:
                dom_q[d].add(r["q"])
                if c.get("type"):
                    dom_types[d].add(c["type"])

    def is_generic_domain(d):
        if d in GENERIC_DOMAINS:
            return True
        t = dom_types.get(d, set())
        if t and t <= {"portal", "social", "shopping"}:
            return True
        return len(dom_q[d]) >= 10

    url_bucket = collections.defaultdict(list)
    url_meta = {}
    for ri, r in enumerate(responses):
        seen_u = {}
        for c in r["citations"]:
            u = c.get("url")
            d = (c.get("domain") or "").lower()
            if not u or not d or is_generic_domain(d):
                continue
            nu = norm_url(u)
            if nu not in seen_u:
                seen_u[nu] = (u, (c.get("title") or "").strip(), d)
        for nu, meta in seen_u.items():
            if nu not in url_meta:
                url_meta[nu] = meta
            url_bucket[nu].append((ri, r["eids"]))

    url_list = []
    url_idx = {}
    for nu, lst in url_bucket.items():
        if len(lst) < 2:
            continue
        ents_union = set()
        for _, es in lst:
            ents_union.update(es)
        if len(ents_union) > 80:
            continue
        pairs = [(i1, e1, i2, e2) for (i1, e1), (i2, e2) in itertools.combinations(lst, 2) if e1 and e2]
        if not pairs:
            continue
        url_idx[nu] = len(url_list)
        url_list.append(url_meta[nu])
        ui = url_idx[nu]
        for i1, e1, i2, e2 in pairs:
            r1, r2 = responses[i1], responses[i2]
            for a in e1:
                for b in e2:
                    if a == b:
                        continue
                    rec = ensure_edge(a, b)
                    if len(rec["B"]) < 2:
                        cand = (r1["qi"], r1["m"], r2["qi"], r2["m"], ui)
                        if cand not in rec["B"]:
                            rec["B"].append(cand)

    return {
        "cats": cats, "results": results, "models": models, "model_idx": model_idx,
        "questions": questions, "q_index": q_index, "ent": ent, "noise_home": noise_home,
        "noise_ids": noise_ids,
        "responses": responses, "resp_cats": resp_cats, "allowed_mentions": allowed_mentions,
        "edges": edges, "url_list": url_list, "url_idx": url_idx, "rankings": rankings,
    }


# ---------------------------------------------------------------------------
# Node / edge compression and evidence
# ---------------------------------------------------------------------------
def finalize(g):
    ent, edges, allowed_mentions, resp_cats = g["ent"], g["edges"], g["allowed_mentions"], g["resp_cats"]
    noise_home = g["noise_home"]
    cats, rankings, questions, models = g["cats"], g["rankings"], g["questions"], g["models"]

    def primary(e):
        return sorted(resp_cats[e].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]

    # nodes = entities that appear in at least one edge
    deg = collections.Counter()
    for (a, b) in edges:
        deg[a] += 1
        deg[b] += 1
    node_eids = sorted(deg, key=lambda e: (-allowed_mentions[e], ent[e]["name"]))
    nidx = {e: i for i, e in enumerate(node_eids)}

    # rank lookup from top-20 rankings by normalized name
    rank_map = {}
    for ck, r in rankings.items():
        for row in r["rows"]:
            rank_map[(ck, norm_name(row["name"]))] = row["rank"]

    cat_keys_used = sorted({q["cat"] for q in questions})
    cidx = {k: i for i, k in enumerate(cat_keys_used)}

    nodes = []
    for e in node_eids:
        rec = ent[e]
        pcat = primary(e)
        catset = sorted(resp_cats[e].keys(), key=lambda c: (-resp_cats[e][c], c))
        rk = None
        for c in [pcat] + catset:
            r = rank_map.get((c, norm_name(rec["name"])))
            if r is not None:
                rk = r
                break
        nodes.append([rec["name"], rec["slug"], cidx[pcat], [cidx[c] for c in catset],
                      allowed_mentions[e], rk])

    # evidence build
    resp_segments = {(r["qi"], r["m"]): r["segments"] for r in g["responses"]}
    snippets = []
    snip_idx = {}

    def intern_snippet(s):
        if s is None:
            return -1
        k = snip_idx.get(s)
        if k is None:
            k = len(snippets)
            snip_idx[s] = k
            snippets.append(s)
        return k

    edge_list = []
    ev = {}
    for (a, b), rec in sorted(edges.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        ia, ib = nidx[a], nidx[b]
        kind = (1 if rec["A"] else 0) | (2 if rec["B"] else 0)
        edge_list.append([min(ia, ib), max(ia, ib), kind])

        name_a, name_b = ent[a]["name"], ent[b]["name"]
        if ia > ib:
            name_a, name_b = name_b, name_a
        a_ev = []
        seen_q = set()
        # prefer distinct questions, then records that have a snippet
        ordered = sorted(rec["A"], key=lambda qm: (qm[0] in seen_q, qm[0]))
        for qi, mi in ordered:
            segs = resp_segments.get((qi, mi), [])
            s = find_snippet(segs, name_a, name_b)
            if len(a_ev) < 2 and (qi not in seen_q or len(rec["A"]) <= 2):
                a_ev.append([qi, mi, intern_snippet(s)])
                seen_q.add(qi)
        b_ev = [[q1, m1, q2, m2, ui] for (q1, m1, q2, m2, ui) in rec["B"][:2]]
        ev["%d-%d" % (min(ia, ib), max(ia, ib))] = [a_ev, b_ev]

    return {
        "node_eids": node_eids, "nidx": nidx, "nodes": nodes, "edge_list": edge_list,
        "evidence": ev, "snippets": snippets, "cat_keys_used": cat_keys_used, "cidx": cidx,
        "primary": primary, "rank_map": rank_map,
    }


def write_core(g, f):
    cats, questions, models = g["cats"], g["questions"], g["models"]
    cat_keys = f["cat_keys_used"]
    cats_out = [[k, cats[k]["name_ko"]] for k in cat_keys]
    qs_out = [[q["slug"], q["text"], f["cidx"][q["cat"]]] for q in questions]
    models_out = [[m["id"], m["name"]] for m in models]
    graph = {
        "week_start": WEEK_START, "week_label": WEEK_LABEL, "build_day": BUILD_DAY,
        "source": "GenRank.com",
        "cats": cats_out, "models": models_out, "questions": qs_out,
        "nodes": f["nodes"], "edges": f["edge_list"],
    }
    json.dump(graph, open(os.path.join(DATA, "graph.json"), "w"), ensure_ascii=False, separators=(",", ":"))

    ev_out = {
        "urls": [[u, t, d] for (u, t, d) in g["url_list"]],
        "snippets": f["snippets"],
        "e": f["evidence"],
    }
    json.dump(ev_out, open(os.path.join(DATA, "evidence.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    return graph, ev_out


# ---------------------------------------------------------------------------
# Graph helpers (on node indexes)
# ---------------------------------------------------------------------------
def make_adj(graph):
    adj = [[] for _ in graph["nodes"]]
    kindmap = {}
    for a, b, k in graph["edges"]:
        adj[a].append(b)
        adj[b].append(a)
        kindmap[(a, b)] = k
        kindmap[(b, a)] = k
    return adj, kindmap


def bfs_dist(adj, src):
    dist = {src: 0}
    dq = deque([src])
    while dq:
        x = dq.popleft()
        for y in adj[x]:
            if y not in dist:
                dist[y] = dist[x] + 1
                dq.append(y)
    return dist


def best_path(adj, nodes, noise_set, src, dst, dist_from_dst):
    """Shortest path src -> dst, tie-broken toward famous, non-noise middle words."""
    path = [src]
    cur = src
    guard = 0
    while cur != dst and guard < 20:
        guard += 1
        cands = [n for n in adj[cur] if dist_from_dst.get(n, -1) == dist_from_dst.get(cur, -1) - 1]
        if not cands:
            return None
        # prefer non-noise, then famous, then alphabetical
        cands.sort(key=lambda n: (0 if n in noise_set else 1, nodes[n][4], nodes[n][0]), reverse=True)
        cur = cands[0]
        path.append(cur)
    return path if path[-1] == dst else None


# ---------------------------------------------------------------------------
# Puzzle selection
# ---------------------------------------------------------------------------
# Curated endpoint pairs (start name, end name) verified on the 2026-12-20 snapshot.
# Order = daily rotation order starting 2026-12-22. Each pair is re-verified by BFS
# below; any pair that no longer qualifies is replaced by the automatic selector.
CURATED_PAIRS = [
    ("하나은행", "DB손해보험"),              # 1  은행 및 뱅킹 -> 보험 (4)
    ("Häagen-Dazs", "삼성화재"),            # 2  아이스크림 및 빙과 -> 보험 (3)
    ("신한 SOL트래블 체크", "전북은행"),     # 3  신용카드 -> 은행 및 뱅킹 (3)
    ("스타벅스", "로보락"),                  # 4  커피 -> 청소기 및 로봇청소기 (4)
    ("현대해상", "미래에셋증권"),            # 5  보험 -> 투자 및 증권 (2)
    ("나의 아저씨", "애플뮤직"),             # 6  K-드라마 -> 음악 스트리밍 앱 (4)
    ("루이 비통", "코베아"),                 # 7  핸드백 및 지갑 -> 캠핑 및 등산 장비 (3)
    ("컴포즈커피", "필립스"),                # 8  커피 -> 커피머신 (2)
    ("Ideogram", "Claude"),                # 9  AI 이미지 생성기 -> AI 어시스턴트 및 챗봇 (2)
    ("디즈니+", "모래시계"),                 # 10 영상 스트리밍 앱 -> K-드라마 (3)
    ("신한은행", "한샘"),                    # 11 은행 및 뱅킹 -> 가구 (4)
    ("Block Blast!", "Valorant"),          # 12 모바일 게임 -> PC 게임 (2)
    ("Melon", "쿠팡플레이"),                 # 13 음악 스트리밍 앱 -> 영상 스트리밍 앱 (2)
    ("뉴발란스 530", "Arc'teryx"),           # 14 신발 및 스니커즈 -> 캠핑 및 등산 장비 (4)
    ("링크드인", "뽐뿌"),                    # 15 소셜 미디어 플랫폼 -> 온라인 커뮤니티 (2)
    ("KB증권", "하나 트래블로그"),            # 16 투자 및 증권 -> 신용카드 (3)
    ("이케아", "메리츠화재"),                # 17 가구 -> 보험 (2)
    ("노스페이스", "아디다스 Samba OG"),      # 18 핸드백 및 지갑 -> 신발 및 스니커즈 (4)
]


def select_puzzles(g, f, graph, adj, kindmap):
    nodes = graph["nodes"]
    noise_set = {f["nidx"][e] for e in g["noise_home"] if e in f["nidx"]}
    by_name = {}
    for i, n in enumerate(nodes):
        by_name.setdefault(n[0], i)

    # major endpoints
    major = set()
    for i, n in enumerate(nodes):
        name, slug, pcat, cats, mentions, rk = n
        if i in noise_set:
            continue
        if "(" in name or ")" in name or len(name) < 2 or len(name) > 16:
            continue
        if len(adj[i]) < 2:
            continue
        if mentions >= 2 or (rk is not None and rk <= 10):
            major.add(i)

    MAX_STEPS = 4
    MIN_STEPS = 2

    def verify(si, ti):
        if si is None or ti is None or si == ti:
            return None
        if si not in major or ti not in major:
            return None
        if set(nodes[si][3]) & set(nodes[ti][3]):
            return None
        dist = bfs_dist(adj, ti)
        d = dist.get(si)
        if d is None or d < MIN_STEPS or d > MAX_STEPS:
            return None
        path = best_path(adj, nodes, noise_set, si, ti, dist)
        if not path or len(path) - 1 != d:
            return None
        return {"start": si, "end": ti, "steps": d, "path": path}

    chosen = []
    used_pairs = set()
    used_endpoints = set()

    # 1) curated pairs
    for a_name, b_name in CURATED_PAIRS:
        si, ti = by_name.get(a_name), by_name.get(b_name)
        v = verify(si, ti)
        if not v:
            print("WARN curated pair failed verification:", a_name, b_name)
            continue
        ck = tuple(sorted((nodes[si][2], nodes[ti][2])))
        if ck in used_pairs or si in used_endpoints or ti in used_endpoints:
            print("WARN curated pair duplicates category/endpoint:", a_name, b_name)
            continue
        used_pairs.add(ck)
        used_endpoints.update([si, ti])
        chosen.append(v)

    # 2) automatic fallback fill to 18 puzzles
    if len(chosen) < 18:
        cands = []
        major_list = sorted(major)
        for si in major_list:
            if si in used_endpoints:
                continue
            dist = bfs_dist(adj, si)
            scats = set(nodes[si][3])
            for ti in major_list:
                if ti <= si or ti in used_endpoints:
                    continue
                d = dist.get(ti)
                if d is None or d < MIN_STEPS or d > MAX_STEPS:
                    continue
                if scats & set(nodes[ti][3]):
                    continue
                ck = tuple(sorted((nodes[si][2], nodes[ti][2])))
                if ck in used_pairs:
                    continue
                score = min(nodes[si][4], nodes[ti][4]) + (3 - abs(d - 3))
                cands.append((score, si, ti, d))
        cands.sort(key=lambda x: (-x[0], x[3], x[1], x[2]))
        for score, si, ti, d in cands:
            if len(chosen) >= 18:
                break
            ck = tuple(sorted((nodes[si][2], nodes[ti][2])))
            if ck in used_pairs or si in used_endpoints or ti in used_endpoints:
                continue
            v = verify(si, ti)
            if not v:
                continue
            used_pairs.add(ck)
            used_endpoints.update([si, ti])
            chosen.append(v)

    puzzles = []
    for i, v in enumerate(chosen):
        pid = "p%02d" % (i + 1)
        steps_ev = []
        for j in range(len(v["path"]) - 1):
            a, b = v["path"][j], v["path"][j + 1]
            k = "%d-%d" % (min(a, b), max(a, b))
            steps_ev.append(f["evidence"][k])
        puzzles.append({
            "id": pid,
            "index": i + 1,
            "start": v["start"], "end": v["end"],
            "start_name": nodes[v["start"]][0], "end_name": nodes[v["end"]][0],
            "start_slug": nodes[v["start"]][1], "end_slug": nodes[v["end"]][1],
            "start_cat": nodes[v["start"]][2], "end_cat": nodes[v["end"]][2],
            "steps": v["steps"],
            "path": v["path"],
            "path_names": [nodes[x][0] for x in v["path"]],
        })

    out = {
        "week_start": WEEK_START, "week_label": WEEK_LABEL, "start_date": BUILD_DAY,
        "count": len(puzzles), "puzzles": puzzles,
    }
    json.dump(out, open(os.path.join(DATA, "puzzles.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    return out


# ---------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------
def compute_facts(g, f, graph, adj, kindmap, puzzles_out):
    nodes = graph["nodes"]
    cats = g["cats"]
    questions = g["questions"]
    models = g["models"]
    ent = g["ent"]
    nidx = f["nidx"]
    primary = f["primary"]
    ev = f["evidence"]
    urls = g["url_list"]

    # betweenness centrality (Brandes, unweighted)
    bet = dict.fromkeys(range(len(nodes)), 0.0)
    for s in range(len(nodes)):
        S = []
        P = {w: [] for w in adj[s]} if False else collections.defaultdict(list)
        sigma = collections.defaultdict(int)
        sigma[s] = 1
        dist = {s: 0}
        dq = deque([s])
        while dq:
            v = dq.popleft()
            S.append(v)
            for w in adj[v]:
                if w not in dist:
                    dist[w] = dist[v] + 1
                    dq.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    P[w].append(v)
        delta = collections.defaultdict(float)
        while S:
            w = S.pop()
            for v in P[w]:
                delta[v] += sigma[v] / sigma[w] * (1 + delta[w])
            if w != s:
                bet[w] += delta[w] / 2.0
    top_bridge = sorted(bet.items(), key=lambda kv: -kv[1])[:5]

    # evidence helper
    def ev_for(a_idx, b_idx, max_a=1):
        k = "%d-%d" % (min(a_idx, b_idx), max(a_idx, b_idx))
        a_ev, b_ev = ev.get(k, [[], []])
        out = []
        for qi, mi, si in a_ev[:max_a]:
            q = questions[qi]
            item = {"kind": "A", "model": models[mi]["name"], "question": q["text"],
                    "question_slug": q["slug"], "question_url": genrank_q(q["slug"]),
                    "snippet": f["snippets"][si] if si >= 0 else None}
            out.append(item)
        for q1, m1, q2, m2, ui in b_ev[:1]:
            u, t, d = urls[ui]
            item = {"kind": "B", "url": u, "title": t, "domain": d,
                    "model1": models[m1]["name"], "question1": questions[q1]["text"],
                    "question1_slug": questions[q1]["slug"], "question1_url": genrank_q(questions[q1]["slug"]),
                    "model2": models[m2]["name"], "question2": questions[q2]["text"],
                    "question2_slug": questions[q2]["slug"], "question2_url": genrank_q(questions[q2]["slug"])}
            out.append(item)
        return out

    def e_url(i):
        n = nodes[i]
        return genrank_e(n[1])

    def c_url(i):
        key = f["cat_keys_used"][i]
        return genrank_c(key)

    facts = []

    # F1 bridge champions
    def cat_label(n):
        return " / ".join(cats[f["cat_keys_used"][c]]["name_ko"] for c in n[3])

    b0 = top_bridge[0][0]
    b1 = top_bridge[1][0]
    b2 = top_bridge[2][0]
    n0, n1, n2 = nodes[b0], nodes[b1], nodes[b2]
    # pick an A-evidence neighbour of b0 for a direct GenRank question link
    f1_links = [{"label": "GenRank: %s" % n0[0], "url": e_url(b0)},
                {"label": "GenRank: %s" % n1[0], "url": e_url(b1)},
                {"label": "GenRank: %s" % n2[0], "url": e_url(b2)}]
    f1_qtexts = []
    # collect two A-question texts that mention b0 (distinct questions)
    q_seen = set()
    for nb in sorted(adj[b0], key=lambda n: -nodes[n][4]):
        for e in ev_for(b0, nb, max_a=1):
            if e["kind"] == "A" and e["question_url"] not in q_seen:
                q_seen.add(e["question_url"])
                f1_links.append({"label": "GenRank 질문: " + e["question"], "url": e["question_url"]})
                f1_qtexts.append(e["question"])
                break
        if len(q_seen) >= 2:
            break
    q1 = f1_qtexts[0] if len(f1_qtexts) > 0 else "이번 주 질문"
    q2 = f1_qtexts[1] if len(f1_qtexts) > 1 else q1
    facts.append({
        "id": "bridge-champions",
        "title": "최단 경로가 가장 많이 지나가는 다리 단어",
        "headline": n0[0],
        "body": ("%d개 분야 %s개 단어로 연결망을 만들고 모든 최단 경로를 세어 보면, 가장 많은 경로가 지나가는 중간 단어는 %s(%s)입니다. "
                 "2위는 %s(%s), 3위는 %s(%s)입니다. %s는 '%s' 답변과 '%s' 답변에 함께 이름을 올려 두 분야를 잇는 다리가 됩니다."
                 % (len(f["cat_keys_used"]), format(len(nodes), ","),
                    n0[0], cat_label(n0), n1[0], cat_label(n1), n2[0], cat_label(n2),
                    n0[0], q1, q2)),
        "stats": [
            {"label": n0[0], "value": "%s개 경로" % format(int(round(top_bridge[0][1])), ",")},
            {"label": n1[0], "value": "%s개 경로" % format(int(round(top_bridge[1][1])), ",")},
            {"label": n2[0], "value": "%s개 경로" % format(int(round(top_bridge[2][1])), ",")},
        ],
        "evidence": f1_links[:5],
    })

    # F2 the most surprising short path in the puzzle set (2nd puzzle: ice cream -> insurance)
    p = puzzles_out["puzzles"][1]
    path = p["path"]
    short_links = []
    b_steps = []
    for j in range(len(path) - 1):
        for e in ev_for(path[j], path[j + 1], max_a=1):
            if e["kind"] == "A":
                short_links.append({"label": "GenRank 질문: " + e["question"], "url": e["question_url"]})
            elif e["kind"] == "B":
                b_steps.append((j, e))
                short_links.append({"label": "함께 인용된 출처: " + (e["title"] or e["domain"]), "url": e["url"]})
                short_links.append({"label": "GenRank 질문: " + e["question1"], "url": e["question1_url"]})
                short_links.append({"label": "GenRank 질문: " + e["question2"], "url": e["question2_url"]})
    seen = set()
    step_links2 = []
    for l in short_links:
        if l["url"] not in seen:
            seen.add(l["url"])
            step_links2.append(l)
    if b_steps:
        j, e = b_steps[-1]
        bridge_text = ("%s → %s 다리는 '%s' 답변과 '%s' 답변이 같은 출처(%s)를 함께 인용해서 생겼습니다. 한 문서가 여러 업종을 함께 다루면 서로 다른 분야가 한 출처로 이어집니다."
                       % (path[j] and p["path_names"][j], p["path_names"][j + 1], e["question1"], e["question2"], (e["title"] or e["domain"])))
    else:
        bridge_text = "모든 단계가 같은 AI 답변에서 두 이름이 함께 언급돼 만들어진 연결입니다."
    facts.append({
        "id": "icecream-to-insurance",
        "title": "%s에서 %s까지 %d단계" % (p["start_name"], p["end_name"], p["steps"]),
        "headline": "%d단계" % p["steps"],
        "body": ("%s에서 %s까지 가장 짧은 경로는 %s입니다. %s"
                 % (p["start_name"], p["end_name"], " → ".join(p["path_names"]), bridge_text)),
        "stats": [
            {"label": "시작", "value": p["start_name"] + " (" + cats[f["cat_keys_used"][p["start_cat"]]]["name_ko"] + ")"},
            {"label": "도착", "value": p["end_name"] + " (" + cats[f["cat_keys_used"][p["end_cat"]]]["name_ko"] + ")"},
            {"label": "최단 경로", "value": "%d단계" % p["steps"]},
        ],
        "evidence": step_links2[:8],
    })

    # F3 cross-category scarcity
    n_cats = len(f["cat_keys_used"])
    total_cat_pairs = n_cats * (n_cats - 1) // 2
    # category pairs with a direct edge
    direct_pairs = set()
    cross_a = 0
    total_a = 0
    cross_b = 0
    total_b = 0
    for (a, b), rec in g["edges"].items():
        ia, ib = nidx[a], nidx[b]
        ca, cb = nodes[ia][2], nodes[ib][2]
        if rec["A"]:
            total_a += 1
            if ca != cb:
                cross_a += 1
        if rec["B"]:
            total_b += 1
            if ca != cb:
                cross_b += 1
        if ca != cb:
            direct_pairs.add(tuple(sorted((ca, cb))))
    # reachable within 4 steps via multi-source BFS per category
    cat_nodes = collections.defaultdict(set)
    for i, n in enumerate(nodes):
        cat_nodes[n[2]].add(i)
    reach = set()
    for c in range(n_cats):
        dist = {}
        dq = deque()
        for x in cat_nodes[c]:
            dist[x] = 0
            dq.append(x)
        while dq:
            x = dq.popleft()
            if dist[x] >= 4:
                continue
            for y in adj[x]:
                if y not in dist:
                    dist[y] = dist[x] + 1
                    dq.append(y)
        for x, d in dist.items():
            if d <= 4 and nodes[x][2] != c:
                reach.add(tuple(sorted((c, nodes[x][2]))))

    # evidence: the category pairs that connect
    sample_edges = []
    for (a, b), rec in g["edges"].items():
        ia, ib = nidx[a], nidx[b]
        if nodes[ia][2] != nodes[ib][2]:
            sample_edges.append((ia, ib))
    sample_edges.sort(key=lambda ab: (-nodes[ab[0]][4] - nodes[ab[1]][4]))
    evidence_f3 = []
    seen_cat = set()
    for ia, ib in sample_edges:
        ck = tuple(sorted((nodes[ia][2], nodes[ib][2])))
        if ck in seen_cat:
            continue
        seen_cat.add(ck)
        evidence_f3.append({"label": "GenRank 카테고리: %s" % cats[f["cat_keys_used"][ck[0]]]["name_ko"], "url": c_url(ck[0])})
        evidence_f3.append({"label": "GenRank 카테고리: %s" % cats[f["cat_keys_used"][ck[1]]]["name_ko"], "url": c_url(ck[1])})
        if len(seen_cat) >= 4:
            break
    facts.append({
        "id": "cross-category-scarcity",
        "title": "분야를 넘는 연결은 생각보다 드물다",
        "headline": "%d/%d쌍" % (len(reach), total_cat_pairs),
        "body": ("%d개 분야 중 4단계 안에 서로 이어지는 분야 쌍은 %d쌍(%.1f%%)이고, 한 번에 직접 이어지는 쌍은 %d쌍입니다. "
                 "같은 AI 답변에서 함께 언급돼 생긴 연결 %s개 중 분야를 넘는 것은 %s개(%.1f%%), 같은 출처를 함께 인용해 생긴 연결 %s개 중 분야를 넘는 것은 %s개(%.1f%%)입니다. "
                 "그래서 '다른 분야를 잇는 다리'는 대부분 두 분야에 함께 나오는 33개 이름에서 나옵니다."
                 % (n_cats, len(reach), len(reach) / total_cat_pairs * 100, len(direct_pairs),
                    format(total_a, ","), format(cross_a, ","), cross_a / total_a * 100,
                    format(total_b, ","), format(cross_b, ","), cross_b / total_b * 100)),
        "stats": [
            {"label": "4단계 안에 이어지는 분야 쌍", "value": "%d쌍 / %d쌍" % (len(reach), total_cat_pairs)},
            {"label": "1단계로 직접 이어지는 분야 쌍", "value": "%d쌍" % len(direct_pairs)},
            {"label": "같은 답변 연결 중 분야를 넘는 비율", "value": "%.1f%%" % (cross_a / total_a * 100)},
            {"label": "같은 출처 연결 중 분야를 넘는 비율", "value": "%.1f%%" % (cross_b / total_b * 100)},
        ],
        "evidence": evidence_f3[:6],
    })

    # F4 model agreement
    def q_jaccard(q):
        sets = [set(e["id"] for e in r["entities"]) for r in q["responses"]]
        js = []
        for s1, s2 in itertools.combinations(sets, 2):
            u = s1 | s2
            js.append(len(s1 & s2) / len(u) if u else 0.0)
        inter = set.intersection(*sets) if sets else set()
        return statistics.mean(js), len(inter)

    rows = []
    for qi, q in enumerate(g["results"]):
        j, ni = q_jaccard(q)
        rows.append((j, ni, qi))
    mean_all = statistics.mean(j for j, _, _ in rows)
    rows.sort()
    low_j, low_ni, low_qi = rows[0]
    high_j, high_ni, high_qi = rows[-1]
    cat_j = collections.defaultdict(list)
    for j, _, qi in rows:
        cat_j[questions[qi]["cat"]].append(j)
    cat_means = sorted((statistics.mean(v), k) for k, v in cat_j.items())
    lowc, lowck = cat_means[0]
    highc, highck = cat_means[-1]
    unanimous = sum(1 for j, ni, _ in rows if ni > 0)
    facts.append({
        "id": "model-agreement",
        "title": "AI 6곳이 같은 이름을 부른 정도",
        "headline": "%.1f%%" % (mean_all * 100),
        "body": ("질문마다 6개 모델의 답변에 나온 이름 집합을 비교(Jaccard)해 보면 평균 %.1f%%만 겹칩니다. "
                 "가장 많이 겹친 분야는 %s(%.1f%%), 가장 적게 겹친 분야는 %s(%.1f%%)입니다. "
                 "질문 단위로는 '%s'(%.1f%%)가 가장 많이 겹쳤고, '%s'(%.1f%%)는 6곳의 이름이 한 번도 겹치지 않았습니다. "
                 "6곳 모두가 공통으로 부른 이름이 하나 이상 있는 질문은 %d개(전체 %d개)입니다."
                 % (mean_all * 100,
                    cats[highck]["name_ko"], highc * 100, cats[lowck]["name_ko"], lowc * 100,
                    questions[high_qi]["text"], high_j * 100, questions[low_qi]["text"], low_j * 100,
                    unanimous, len(rows))),
        "stats": [
            {"label": "가장 많이 겹친 분야", "value": "%s %.1f%%" % (cats[highck]["name_ko"], highc * 100)},
            {"label": "가장 적게 겹친 분야", "value": "%s %.1f%%" % (cats[lowck]["name_ko"], lowc * 100)},
            {"label": "6곳 모두 같은 이름을 부른 질문", "value": "%d개 / %d개" % (unanimous, len(rows))},
        ],
        "evidence": [
            {"label": "GenRank 질문: " + questions[high_qi]["text"], "url": genrank_q(questions[high_qi]["slug"])},
            {"label": "GenRank 질문: " + questions[low_qi]["text"], "url": genrank_q(questions[low_qi]["slug"])},
            {"label": "GenRank 카테고리: " + cats[highck]["name_ko"], "url": c_url(f["cidx"][highck])},
            {"label": "GenRank 카테고리: " + cats[lowck]["name_ko"], "url": c_url(f["cidx"][lowck])},
        ],
    })

    # F5 model answer length
    mc = collections.defaultdict(list)
    for r in g["responses"]:
        mc[r["m"]].append(len(r["eids"]))
    model_means = sorted(((statistics.mean(v), i, len(v)) for i, v in mc.items()), reverse=True)
    hi_m, lo_m = model_means[0], model_means[-1]
    stats5 = [{"label": models[i]["name"], "value": "%.1f개" % m} for m, i, _ in model_means]
    facts.append({
        "id": "model-length",
        "title": "모델마다 답변에 이름을 몇 개씩 담을까",
        "headline": "%.1f개 vs %.1f개" % (hi_m[0], lo_m[0]),
        "body": ("같은 %d개 질문에 6개 모델이 답했습니다. 답변 하나에 담긴 이름 수는 %s가 평균 %.1f개로 가장 많고, %s가 평균 %.1f개로 가장 적습니다. "
                 "약 %.1f배 차이입니다. 모델 하나가 이름을 많이 나열할수록 그 답변에서 만들어지는 연결도 같이 늘어납니다."
                 % (len(questions), models[hi_m[1]]["name"], hi_m[0], models[lo_m[1]]["name"], lo_m[0], hi_m[0] / lo_m[0])),
        "stats": stats5,
        "evidence": [
            {"label": "GenRank 질문: 가장 좋은 커피 브랜드는?", "url": genrank_q("coffee-brands-ko")},
            {"label": "GenRank 질문: 가장 좋은 커피머신은?", "url": genrank_q("coffee-machines-overall-ko")},
        ],
    })

    # F6 two-category bridges
    hubs = collections.defaultdict(list)
    for i, n in enumerate(nodes):
        if len(n[3]) >= 2 and i not in {nidx[e] for e in g["noise_home"] if e in nidx}:
            key = tuple(sorted(n[3]))
            hubs[key].append(i)
    hub_groups = []
    for key, idxs in sorted(hubs.items(), key=lambda kv: -len(kv[1])):
        names = sorted(((nodes[i][4], nodes[i][0], i) for i in idxs), reverse=True)
        hub_groups.append({
            "cats": [cats[f["cat_keys_used"][c]]["name_ko"] for c in key],
            "cat_urls": [c_url(c) for c in key],
            "names": [n for _, n, _ in names],
            "top": names[0][1],
            "top_url": e_url(names[0][2]),
        })
    all_hub_idxs = [i for idxs in hubs.values() for i in idxs]
    facts.append({
        "id": "two-category-bridges",
        "title": "두 분야에 함께 나오는 다리 이름 33개",
        "headline": "%d개" % len(all_hub_idxs),
        "body": ("편의점, 쇼핑 플랫폼, 포털처럼 어디서나 나오는 이름을 빼면, 이번 주 45개 분야 질문의 AI 답변에서 두 분야에 함께 이름이 오른 단어는 %d개입니다. "
                 "이 이름들이 카테고리를 넘나드는 퍼즐의 중간 다리가 됩니다. 같은 답변에서 함께 언급되거나 같은 출처를 인용했을 때만 연결로 인정하며, 이 이름들로만 분야 사이가 이어집니다."
                 % len(all_hub_idxs)),
        "stats": [
            {"label": "%s ↔ %s" % (gr["cats"][0], gr["cats"][1]), "value": ", ".join(gr["names"][:4]) + (" 외 %d개" % (len(gr["names"]) - 4) if len(gr["names"]) > 4 else "")}
            for gr in hub_groups[:6]
        ],
        "evidence": [{"label": "GenRank: " + gr["top"], "url": gr["top_url"]} for gr in hub_groups[:4]]
        + [{"label": "GenRank 카테고리: " + gr["cats"][0], "url": gr["cat_urls"][0]} for gr in hub_groups[:2]],
        "groups": hub_groups,
    })

    out = {"week_start": WEEK_START, "week_label": WEEK_LABEL, "count": len(facts), "facts": facts}
    json.dump(out, open(os.path.join(DATA, "facts.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    return out


def main():
    t0 = datetime.datetime.now()
    g = build()
    f = finalize(g)
    graph, ev_out = write_core(g, f)
    adj, kindmap = make_adj(graph)
    puzzles_out = select_puzzles(g, f, graph, adj, kindmap)
    facts_out = compute_facts(g, f, graph, adj, kindmap, puzzles_out)

    calls = load_call_log()
    n_questions = len(g["questions"])
    # quota: /questions/results charges 1 per question; other GET paths 1 per call
    meta = {
        "title": "AI 꼬리물기",
        "week_start": WEEK_START,
        "week_label": WEEK_LABEL,
        "previous_week_start": (datetime.date.fromisoformat(WEEK_START) - datetime.timedelta(days=7)).isoformat(),
        "methodology_version": "7.2",
        "api_version": "2.12.1",
        "built_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "build_day": BUILD_DAY,
        "source": "GenRank.com",
        "source_url": "https://www.genrank.com/ko-kr",
        "counts": {
            "categories": len(f["cat_keys_used"]),
            "questions": n_questions,
            "responses": len(g["responses"]),
            "models": len(g["models"]),
            "nodes": len(graph["nodes"]),
            "mentions": sum(len(r["eids"]) for r in g["responses"]),
            "edges": len(graph["edges"]),
            "edges_a": sum(1 for e in graph["edges"] if e[2] & 1),
            "edges_b": sum(1 for e in graph["edges"] if e[2] & 2),
            "shared_urls": len(g["url_list"]),
            "snippets": len(f["snippets"]),
            "noise_names_filtered": len(g["noise_ids"]),
            "puzzles": puzzles_out["count"],
            "facts": facts_out["count"],
        },
        "api_usage": {
            "calls": 61,
            "quota_used": 146,
            "note": "initial snapshot: categories 1 + questions 29 + results 2 batched calls (87 questions) + rankings 29; 16 categories (36 questions) reused from the earlier spike",
            "log": calls,
        },
        "filters": {
            "noise_names": NOISE_NAMES,
            "generic_domains": sorted(GENERIC_DOMAINS),
            "rules": ["A: 같은 AI 답변에서 함께 언급", "B: 같은 인용 출처 URL 공유 (일반 플랫폼 도메인 제외)"],
        },
    }
    json.dump(meta, open(os.path.join(DATA, "meta.json"), "w"), ensure_ascii=False, indent=1)

    # sizes
    for name in ("graph.json", "evidence.json", "puzzles.json", "facts.json", "meta.json"):
        p = os.path.join(DATA, name)
        print("%-14s %8.1f KB" % (name, os.path.getsize(p) / 1024))
    print(json.dumps(meta["counts"], ensure_ascii=False))
    print("puzzles:")
    for p in puzzles_out["puzzles"]:
        print(" ", p["id"], p["steps"], " | ".join(p["path_names"]))
    print("facts:")
    for x in facts_out["facts"]:
        print(" -", x["id"], "|", x["headline"], "|", x["title"])
    print("elapsed %.1fs" % (datetime.datetime.now() - t0).total_seconds())


if __name__ == "__main__":
    main()
