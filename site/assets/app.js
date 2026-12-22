/* AI 꼬리물기 — client game (wikipedia-race style pathfinding)
   Loads data/graph.json, data/puzzles.json, data/evidence.json.
   Every shown neighbor is a real edge of the weekly GenRank graph; no fake options. */
(function () {
  'use strict';

  var SITE = 'https://yjspheal.github.io/ai-chain-puzzle/';
  var GENRANK = 'https://www.genrank.com/ko-kr';

  var BASE = document.body.getAttribute('data-base') || '';
  var PAGE = document.body.getAttribute('data-page') || 'home';
  var PAGE_PUZZLE = document.body.getAttribute('data-puzzle') || '';

  var STORE_KEY = 'acp.v1.records';
  var TUT_KEY = 'acp.v3.tutorial';
  var DAY_MS = 86400000;
  var DAY0 = Math.floor(Date.UTC(2026, 11, 22) / DAY_MS); // 2026-12-22 KST

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function norm(s) { return String(s || '').toLowerCase().replace(/\s+/g, ''); }

  // KST date helpers
  function kstNow() { return new Date(Date.now() + 9 * 3600 * 1000); }
  function dayNumberKST() {
    var d = kstNow();
    return Math.floor(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) / DAY_MS);
  }
  function dateKeyKST() {
    var d = kstNow();
    return d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0') + '-' + String(d.getUTCDate()).padStart(2, '0');
  }
  function todayLabel() {
    try {
      return new Intl.DateTimeFormat('ko-KR', { dateStyle: 'full', timeZone: 'Asia/Seoul' }).format(new Date());
    } catch (e) { return ''; }
  }

  // ---------- fetching with timeout + friendly errors ----------
  function fetchJSON(url, timeout) {
    timeout = timeout || 15000;
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, timeout);
    return fetch(url, { signal: ctrl.signal, cache: 'no-cache' }).then(function (r) {
      clearTimeout(timer);
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }, function (err) {
      clearTimeout(timer);
      throw err;
    });
  }

  var CORE = null;     // { graph, puzzles }
  var M = null;        // graph model
  var EVID = null;     // evidence
  var EVID_ERROR = false;
  var S = null;        // current game session
  var FREE = { from: null, to: null };

  function loadCore() {
    if (CORE) return Promise.resolve(CORE);
    return Promise.all([
      fetchJSON(BASE + 'data/graph.json'),
      fetchJSON(BASE + 'data/puzzles.json'),
      fetchJSON(BASE + 'data/evidence.json', 20000).catch(function () { EVID_ERROR = true; return null; })
    ]).then(function (arr) {
      CORE = { graph: arr[0], puzzles: arr[1] };
      if (arr[2]) EVID = arr[2];
      return CORE;
    });
  }
  function ensureEvidence() {
    if (EVID) return Promise.resolve(EVID);
    EVID_ERROR = false;
    return fetchJSON(BASE + 'data/evidence.json', 20000).then(function (e) { EVID = e; return e; },
      function (err) { EVID_ERROR = true; throw err; });
  }

  function buildModel(graph) {
    var nodes = graph.nodes.map(function (n) {
      return { name: n[0], slug: n[1], cat: n[2], cats: n[3], mentions: n[4], rank: n[5] };
    });
    var adj = nodes.map(function () { return []; });
    var kind = {};
    graph.edges.forEach(function (e) {
      var a = e[0], b = e[1];
      adj[a].push(b); adj[b].push(a);
      kind[a < b ? a + '-' + b : b + '-' + a] = e[2];
    });
    return {
      nodes: nodes, adj: adj, kind: kind, cats: graph.cats, questions: graph.questions,
      models: graph.models, week_label: graph.week_label || '', week_start: graph.week_start || ''
    };
  }
  function edgeKey(a, b) { return a < b ? a + '-' + b : b + '-' + a; }
  function edgeKind(a, b) { return M.kind[edgeKey(a, b)] || 0; }
  function edgeEv(a, b) { return EVID && EVID.e ? (EVID.e[edgeKey(a, b)] || null) : null; }
  function weekText() { return (M.week_label || '') + (M.week_start ? ' (' + M.week_start + ')' : ''); }
  function bfsFrom(src) {
    var n = M.nodes.length;
    var dist = new Int16Array(n);
    dist.fill(-1);
    dist[src] = 0;
    var q = [src], h = 0;
    while (h < q.length) {
      var x = q[h++];
      var ax = M.adj[x];
      for (var i = 0; i < ax.length; i++) {
        var y = ax[i];
        if (dist[y] === -1) { dist[y] = dist[x] + 1; q.push(y); }
      }
    }
    return dist;
  }
  function eUrl(node) { return GENRANK + '/e/' + encodeURIComponent(node.slug || node.name); }
  function qUrl(q) { return GENRANK + '/q/' + encodeURIComponent(q[0]); }
  function catName(idx) { return M.cats[idx] ? M.cats[idx][1] : ''; }
  function catUrl(idx) { return GENRANK + '/c/' + encodeURIComponent(M.cats[idx][0]); }

  // ---------- localStorage records ----------
  function loadRecords() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function saveWin(P, steps) {
    try {
      var rec = loadRecords();
      var key = dateKeyKST();
      rec[key] = rec[key] || {};
      rec[key][P.id] = { steps: steps, optimal: P.steps, free: !!P.free };
      localStorage.setItem(STORE_KEY, JSON.stringify(rec));
    } catch (e) { /* storage may be unavailable */ }
  }
  function computeStreak(rec) {
    var day = dayNumberKST();
    var st = 0;
    for (var i = 0; i < 400; i++) {
      var d = new Date((day - i) * DAY_MS);
      var k = d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0') + '-' + String(d.getUTCDate()).padStart(2, '0');
      if (rec[k] && Object.keys(rec[k]).length) st++;
      else break;
    }
    return st;
  }
  function updateHeroStats() {
    var el = $('#hero-stats');
    var rec = loadRecords();
    var days = Object.keys(rec);
    $$('.puzzle-card').forEach(function (a) {
      var pid = a.getAttribute('data-pid');
      var done = days.some(function (k) { return rec[k] && rec[k][pid]; });
      a.classList.toggle('is-done', !!done);
    });
    if (!el) return;
    if (!days.length) { el.hidden = true; return; }
    var total = 0;
    days.forEach(function (k) { total += Object.keys(rec[k]).length; });
    var st = computeStreak(rec);
    el.hidden = false;
    el.innerHTML = (st > 0 ? '연속 <strong>' + st + '일</strong> / ' : '') + '완료한 퍼즐 <strong>' + total + '개</strong>';
  }

  // ---------- daily puzzle ----------
  function dailyPuzzle(puzzles) {
    var list = puzzles.puzzles;
    var n = list.length;
    if (!n) return null;
    var idx = ((dayNumberKST() - DAY0) % n + n) % n;
    return list[idx];
  }

  // ---------- hero update ----------
  function setHero(mode, P) {
    var t = $('#hero-title'), sub = $('#hero-sub'), eb = $('#hero-eyebrow-label'), dt = $('#today-date');
    if (mode === 'daily' && P) {
      if (eb) eb.textContent = '오늘의 퍼즐';
      if (dt) dt.textContent = todayLabel();
      if (t) t.textContent = P.start_name + '에서 ' + P.end_name + '까지';
      if (sub) sub.textContent = '출발 단어에서 목표 단어까지, 지금 단어와 실제로 연결된 이웃을 눌러 최소 칸수로 이어 보세요. 이동 횟수는 최단 + 2칸까지입니다.';
    } else if (mode === 'puzzle' && P) {
      if (eb) eb.textContent = '퍼즐 ' + P.id + ' / 최단 ' + P.steps + '칸';
      if (dt) dt.textContent = '';
      if (t) t.textContent = P.start_name + ' → ' + P.end_name;
      if (sub) sub.textContent = catName(P.start_cat) + ' 분야의 ' + P.start_name + '에서 ' + catName(P.end_cat) + ' 분야의 ' + P.end_name + '까지, 이번 주 AI 6곳의 답변을 따라 최단 ' + P.steps + '칸으로 잇는 퍼즐입니다. 이동 횟수는 최단 ' + P.steps + '칸 + 2칸 = ' + (P.steps + 2) + '칸까지입니다.';
    } else if (mode === 'free' && P) {
      if (eb) eb.textContent = '자유 모드';
      if (dt) dt.textContent = '직접 고른 두 단어';
      if (t) t.textContent = P.start_name + '에서 ' + P.end_name + '까지';
      if (sub) sub.textContent = '임의로 고른 두 단어를 이어 보는 자유 모드입니다. 최단 ' + P.steps + '칸 / 최대 ' + (P.steps + 2) + '칸입니다.';
    }
  }

  // ---------- game rendering ----------
  function loadingHTML() {
    return '<div class="game-loading"><span class="spinner" aria-hidden="true"></span><p>퍼즐 데이터를 불러오는 중입니다…</p></div>';
  }
  function errorHTML(msg) {
    return '<div class="game-error" role="alert"><h2>퍼즐 데이터를 불러오지 못했습니다</h2><p>' + esc(msg || '네트워크 연결을 확인하고 다시 시도해 주세요.') + '</p>' +
      '<p><button type="button" class="btn btn-primary" data-action="retry">다시 시도</button></p></div>';
  }
  function emptyHTML() {
    return '<div class="game-empty"><h2>이번 주에는 열 수 있는 퍼즐이 없습니다</h2><p>측정 주가 바뀌는 중일 수 있습니다. 잠시 후 다시 불러와 주세요.</p>' +
      '<p><button type="button" class="btn btn-primary" data-action="retry">다시 불러오기</button></p></div>';
  }

  function maxMovesOf(P) { return P.steps + 2; }
  function remainingMoves() { return Math.max(0, maxMovesOf(S.P) - (S.path.length - 1)); }

  function endpointsHTML(P, curSteps, opts) {
    opts = opts || {};
    var mode = P.free ? '자유 모드' : (P.id === (CORE && dailyPuzzle(CORE.puzzles) || {}).id ? '오늘의 퍼즐' : '퍼즐 ' + P.id);
    var maxMoves = maxMovesOf(P);
    var used = (typeof curSteps === 'number') ? curSteps : 0;
    var remaining = Math.max(0, maxMoves - used);
    var warn = !opts.noWarn && remaining <= 2;
    var wc = warn ? ' is-warn' : '';
    return '<div class="endpoints' + wc + '">' +
      '<div class="endpoint start"><span class="ep-label">출발</span><strong class="ep-name">' + esc(P.start_name) + '</strong><span class="ep-cat">' + esc(catName(P.start_cat)) + '</span></div>' +
      '<div class="ep-arrow" aria-hidden="true">→</div>' +
      '<div class="endpoint end"><span class="ep-label">목표</span><strong class="ep-name">' + esc(P.end_name) + '</strong><span class="ep-cat">' + esc(catName(P.end_cat)) + '</span></div>' +
      '<div class="ep-meta">' +
      '<span class="ep-steps' + wc + '" id="ep-progress">남은 이동 ' + remaining + '칸</span>' +
      '<span class="ep-usage' + wc + '" id="ep-usage">현재 ' + used + ' / 최대 ' + maxMoves + '칸</span>' +
      '<span class="ep-optimal" id="ep-optimal">최단 ' + P.steps + '칸</span>' +
      '<span class="ep-mode">' + esc(mode) + '</span></div>' +
      '</div>';
  }

  function pathbarHTML(P, path) {
    var out = [];
    for (var i = 0; i < path.length; i++) {
      var n = M.nodes[path[i]];
      var cls = 'pchip' + (i === 0 ? ' is-start' : '') + (i === path.length - 1 ? ' is-current' : '');
      out.push('<span class="' + cls + '">' + (i === 0 ? '' : '<span class="pno">' + i + '</span>') + esc(n.name) + '</span>');
      out.push('<span class="parrow" aria-hidden="true">→</span>');
    }
    out.push('<span class="pchip is-end">목표 / ' + esc(P.end_name) + '</span>');
    return '<div class="pathbar" aria-label="지금까지 이은 경로">' + out.join('') + '</div>';
  }

  // ---------- relation (evidence) card ----------
  function reEsc(s) { return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function highlightQuote(text, names) {
    var vs = [];
    names.forEach(function (nm) {
      if (!nm) return;
      vs.push(nm);
      var base = nm.replace(/\s*\(.*?\)\s*/g, ' ').trim();
      if (base && base !== nm) vs.push(base);
    });
    vs = vs.filter(function (v, i, arr) { return v && arr.indexOf(v) === i; })
           .sort(function (x, y) { return y.length - x.length; });
    if (!vs.length) return esc(text);
    var re = new RegExp('(' + vs.map(reEsc).join('|') + ')', 'gi');
    return String(text).split(re).map(function (part, i) {
      return (i % 2 === 1) ? '<mark class="rel-mark">' + esc(part) + '</mark>' : esc(part);
    }).join('');
  }

  // normalized relation payload for one real edge (same shape as docs/data/tutorial.json ev)
  function edgeRelData(a, b) {
    var na = M.nodes[a], nb = M.nodes[b];
    var ev = edgeEv(a, b) || [[], []];
    var A = ev[0] || [], B = ev[1] || [];
    var a_records = A.slice(0, 2).map(function (r) {
      var qn = M.questions[r[0]] || ['', ''];
      return {
        q: qn[1], qu: qUrl(qn),
        model: (M.models[r[1]] || [])[1] || '',
        quote: (r[2] >= 0 && EVID && EVID.snippets[r[2]]) ? EVID.snippets[r[2]] : ''
      };
    });
    var b_records = B.slice(0, 2).map(function (r) {
      var u = (EVID && EVID.urls[r[4]]) || ['', '', ''];
      var qn1 = M.questions[r[0]] || ['', ''], qn2 = M.questions[r[2]] || ['', ''];
      return {
        domain: u[2] || u[1] || u[0], url: u[0],
        q1: qn1[1], q1u: qUrl(qn1), m1: (M.models[r[1]] || [])[1] || '',
        q2: qn2[1], q2u: qUrl(qn2), m2: (M.models[r[3]] || [])[1] || ''
      };
    });
    var shared = [], seenC = {};
    na.cats.forEach(function (c) {
      if (nb.cats.indexOf(c) !== -1 && !seenC[c]) { seenC[c] = true; shared.push(catName(c)); }
    });
    var catSet = {}, catLinks = [];
    na.cats.concat(nb.cats).forEach(function (c) {
      if (!catSet[c]) { catSet[c] = true; catLinks.push({ name: catName(c), url: catUrl(c) }); }
    });
    var qSeen = {}, qs = [];
    function addQ(text, url) {
      if (text && !qSeen[url]) { qSeen[url] = true; qs.push({ text: text, url: url }); }
    }
    a_records.forEach(function (r) { addQ(r.q, r.qu); });
    b_records.forEach(function (r) { addQ(r.q1, r.q1u); addQ(r.q2, r.q2u); });
    return {
      a: { name: na.name, cat: catName(na.cat), cats: na.cats.map(catName) },
      b: { name: nb.name, cat: catName(nb.cat), cats: nb.cats.map(catName) },
      shared: shared,
      kind: edgeKind(a, b),
      a_records: a_records, b_records: b_records,
      brand_links: [{ name: na.name, url: eUrl(na) }, { name: nb.name, url: eUrl(nb) }],
      cat_links: catLinks,
      questions: qs.slice(0, 3),
      week: weekText()
    };
  }

  // concrete one-line relation badges from verified data only (same category / different category / same source)
  function relBadgesHTML(d) {
    var same = d.shared && d.shared.length > 0;
    var rel = same ? ('같은 업종 (' + d.shared.join(', ') + ')')
                   : ('다른 업종 연결 (' + d.a.cat + ' → ' + d.b.cat + ')');
    var out = [];
    var dom = (d.b_records[0] && d.b_records[0].domain) || '';
    if (d.kind & 1) {
      out.push('<span class="rel-badge">' + esc(rel) + ' / AI 답변 함께 언급</span>');
    }
    if (d.kind & 2) {
      if (d.kind & 1) {
        out.push('<span class="rel-badge rel-badge-src">같은 출처 인용 (' + esc(dom) + ')</span>');
      } else if (same) {
        out.push('<span class="rel-badge">' + esc(rel) + ' / 같은 출처 인용 (' + esc(dom) + ')</span>');
      } else {
        out.push('<span class="rel-badge">같은 출처 인용 (' + esc(dom) + ') / 두 업종이 한 글에 등장 (' + esc(d.a.cat) + ' → ' + esc(d.b.cat) + ')</span>');
      }
    }
    if (!out.length) out.push('<span class="rel-badge">연결 근거</span>');
    return out.join('');
  }

  function relLinksHTML(d) {
    var brands = (d.brand_links || []).map(function (x) {
      return '<a class="rel-pill" href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.name) + '</a>';
    }).join('');
    var cats = (d.cat_links || []).map(function (x) {
      return '<a class="rel-pill" href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.name) + '</a>';
    }).join('');
    var ql = d.questions || [];
    var qs = ql.map(function (x, i) {
      var label = (ql.length > 1) ? ('질문 원문 ' + (i + 1)) : '질문 원문';
      return '<a class="rel-pill" href="' + esc(x.url) + '" target="_blank" rel="noopener">' + label + '</a>';
    }).join('');
    return '<div class="rel-links">' +
      '<span class="rel-link-set"><span class="rel-lk-label">GenRank 브랜드</span><span class="rel-pills">' + brands + '</span></span>' +
      '<span class="rel-link-set"><span class="rel-lk-label">GenRank 분야</span><span class="rel-pills">' + cats + '</span></span>' +
      (qs ? '<span class="rel-link-set"><span class="rel-lk-label">GenRank 질문</span><span class="rel-pills">' + qs + '</span></span>' : '') +
      '<span class="rel-week">측정 주 ' + esc(d.week) + '</span>' +
      '</div>';
  }

  function relCardHTML(d, opts) {
    opts = opts || {};
    var out = [];
    var kick = [];
    if (opts.step) kick.push('<span class="step-no">' + opts.step + '칸</span>');
    if (opts.kicker) kick.push('<span class="rel-kicker">' + esc(opts.kicker) + '</span>');
    if (kick.length) out.push('<div class="rel-kicker-row">' + kick.join('') + '</div>');
    out.push('<header class="rel-head">' +
      '<span class="rel-word rel-word-a">' + esc(d.a.name) + '</span>' +
      '<span class="rel-bridge"><span class="rel-badges">' + relBadgesHTML(d) + '</span></span>' +
      '<span class="rel-arrow" aria-hidden="true">→</span>' +
      '<span class="rel-word rel-word-b">' + esc(d.b.name) + '</span>' +
      '</header>');

    var Ar = d.a_records || [], Br = d.b_records || [];
    var mainA = null;
    for (var i = 0; i < Ar.length; i++) { if (Ar[i].quote) { mainA = Ar[i]; break; } }
    if (!mainA && Ar.length) mainA = Ar[0];

    if (mainA) {
      out.push('<p class="rel-meta"><a class="rel-q" href="' + esc(mainA.qu) + '" target="_blank" rel="noopener">' + esc(mainA.q) + '</a>' +
        '<span class="rel-model">' + esc(mainA.model) + '</span></p>');
      if (mainA.quote) {
        out.push('<blockquote class="rel-quote">' + highlightQuote(mainA.quote, [d.a.name, d.b.name]) + '</blockquote>');
      } else {
        out.push('<p class="rel-note">이 답변에서 두 이름이 함께 언급되었습니다. 질문 원문에서 전체 답변을 확인할 수 있습니다.</p>');
      }
      Ar.forEach(function (r) {
        if (r === mainA) return;
        out.push('<p class="rel-meta rel-meta-extra"><span class="rel-tag">같은 AI 답변</span>' +
          '<a class="rel-q" href="' + esc(r.qu) + '" target="_blank" rel="noopener">' + esc(r.q) + '</a>' +
          '<span class="rel-model">' + esc(r.model) + '</span></p>');
        if (r.quote) out.push('<blockquote class="rel-quote rel-quote-extra">' + highlightQuote(r.quote, [d.a.name, d.b.name]) + '</blockquote>');
      });
    } else if (Br.length) {
      out.push('<p class="rel-meta"><a class="rel-q" href="' + esc(Br[0].q1u) + '" target="_blank" rel="noopener">' + esc(Br[0].q1) + '</a>' +
        '<a class="rel-domain" href="' + esc(Br[0].url) + '" target="_blank" rel="noopener nofollow">' + esc(Br[0].domain) + '</a></p>');
    }

    Br.forEach(function (b) {
      out.push('<div class="rel-src">' +
        '<div class="rel-src-head"><span class="rel-tag">같은 출처 인용</span>' +
        '<a class="rel-domain" href="' + esc(b.url) + '" target="_blank" rel="noopener nofollow">' + esc(b.domain) + '</a></div>' +
        '<div class="rel-cmp">' +
        '<div class="rel-cmp-row"><span class="rel-cmp-k">질문 1</span><a class="rel-q" href="' + esc(b.q1u) + '" target="_blank" rel="noopener">' + esc(b.q1) + '</a><span class="rel-model">' + esc(b.m1) + '</span></div>' +
        '<div class="rel-cmp-row"><span class="rel-cmp-k">질문 2</span><a class="rel-q" href="' + esc(b.q2u) + '" target="_blank" rel="noopener">' + esc(b.q2) + '</a><span class="rel-model">' + esc(b.m2) + '</span></div>' +
        '</div>' +
        '<p class="rel-src-note">서로 다른 두 질문의 답변이 이 출처를 함께 인용했습니다.</p>' +
        '</div>');
    });

    if (!Ar.length && !Br.length) out.push('<p class="rel-note">근거 기록을 찾지 못했습니다.</p>');
    out.push(relLinksHTML(d));
    return out.join('');
  }

  function hopEvidenceHTML(a, b) {
    if (!EVID) {
      return '<div class="ev-line">근거 기록을 불러오지 못했습니다. ' +
        '<button type="button" class="btn btn-sm" data-action="retry-evidence">근거 다시 불러오기</button></div>';
    }
    return relCardHTML(edgeRelData(a, b), {});
  }

  function stepsHTML(path) {
    var out = [];
    for (var i = 0; i < path.length - 1; i++) {
      var a = path[i], b = path[i + 1];
      out.push('<article class="step-card rel-card" data-a="' + a + '" data-b="' + b + '">' +
        (EVID ? relCardHTML(edgeRelData(a, b), { step: i + 1 })
              : '<div class="rel-kicker-row"><span class="step-no">' + (i + 1) + '칸</span></div><div class="ev">연결 근거를 불러오는 중입니다…</div>') +
        '</article>');
    }
    return '<div class="steps">' + out.join('') + '</div>';
  }

  // ---------- neighbor list ----------
  function kindLabel(mask) {
    var a = mask & 1, b = mask & 2;
    if (a && b) return '같은 AI 답변, 같은 출처';
    if (a) return '같은 AI 답변';
    if (b) return '같은 출처';
    return '';
  }
  function neighborList(cur) {
    var inPath = {};
    S.path.forEach(function (x) { inPath[x] = true; });
    var out = [];
    M.adj[cur].forEach(function (n) {
      if (inPath[n]) return;
      var ev = edgeEv(cur, n);
      var count = ev ? ((ev[0] || []).length + (ev[1] || []).length) : 0;
      out.push({
        node: n, name: M.nodes[n].name, cat: catName(M.nodes[n].cat), mask: edgeKind(cur, n),
        count: count, mentions: M.nodes[n].mentions, target: n === S.P.end
      });
    });
    return out;
  }
  function filteredNeighbors(cur) {
    var nv = S.nv;
    var list = neighborList(cur);
    if (nv.kind === 'a') list = list.filter(function (x) { return x.mask & 1; });
    if (nv.kind === 'b') list = list.filter(function (x) { return x.mask & 2; });
    var q = norm(nv.q);
    if (q) list = list.filter(function (x) { return norm(x.name).indexOf(q) !== -1; });
    if (nv.sort === 'name') {
      list.sort(function (a, b) { return a.name.localeCompare(b.name, 'ko'); });
    } else {
      list.sort(function (a, b) {
        if (a.target !== b.target) return a.target ? -1 : 1;
        if (b.count !== a.count) return b.count - a.count;
        if (b.mentions !== a.mentions) return b.mentions - a.mentions;
        return a.name.localeCompare(b.name, 'ko');
      });
    }
    return list;
  }
  function renderNvList() {
    if (!S || S.status !== 'playing') return;
    var cur = S.path[S.path.length - 1];
    var list = filteredNeighbors(cur);
    var nv = S.nv;
    var limit = nv.expanded ? list.length : 12;
    var shown = list.slice(0, limit);
    var items = shown.map(function (x) {
      var cls = 'neighbor' + (x.target ? ' is-target' : '');
      return '<button type="button" class="' + cls + '" data-action="pick" data-node="' + x.node + '" data-name="' + esc(x.name) + '" data-kind="' + x.mask + '" data-strength="' + x.count + '">' +
        '<span class="nb-name">' + esc(x.name) + '</span>' +
        '<span class="nb-meta"><span class="nb-cat">' + (x.target ? '목표' : esc(x.cat)) + '</span>' +
        '<span class="nb-kind">' + (x.count ? esc(kindLabel(x.mask)) + ' ' + x.count : '') + '</span></span></button>';
    });
    if (!shown.length) items.push('<div class="neighbors-empty">조건에 맞는 이웃이 없습니다. 검색어나 연결 유형을 바꿔 보세요.</div>');
    var inPath = {};
    S.path.forEach(function (x) { inPath[x] = true; });
    M.adj[cur].forEach(function (n) {
      if (!inPath[n]) return;
      items.push('<button type="button" class="neighbor" disabled><span class="nb-name">' + esc(M.nodes[n].name) + '</span><span class="nb-meta"><span class="nb-cat">지나온 단어</span></span></button>');
    });
    var box = $('#neighbors');
    if (box) box.innerHTML = items.join('');
    var more = $('#nv-more-wrap');
    if (more) {
      more.innerHTML = list.length > 12
        ? '<button type="button" class="btn btn-sm nv-more" data-action="nv-more">' + (nv.expanded ? '접기' : '더 보기 (' + (list.length - 12) + '개)') + '</button>'
        : '';
    }
  }
  function updateNvControls() {
    if (!S || S.status !== 'playing') return;
    var cur = S.path[S.path.length - 1];
    var all = neighborList(cur).length;
    var count = filteredNeighbors(cur).length;
    var c = $('#tools-count');
    if (c) c.textContent = (norm(S.nv.q) || S.nv.kind !== 'all') ? ('이웃 ' + count + '개 / 전체 ' + all + '개') : ('연결된 이웃 ' + all + '개');
    $$('.nv-kind').forEach(function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-kind') === S.nv.kind ? 'true' : 'false');
    });
    var sb = $('#nv-sort');
    if (sb) sb.textContent = S.nv.sort === 'name' ? '가나다순' : '연결 강도순';
  }

  function hintBoxHTML() {
    if (!S.hint) return '';
    var short = S.hint.left < S.hint.remain;
    return '<div class="hint-box" role="status"><strong>힌트</strong> / 다음 단어는 <strong>' + esc(S.hint.first) +
      '</strong>로 시작하고 <strong>' + esc(S.hint.cat) + '</strong> 분야입니다. 지금 위치에서 목표까지 최단 ' + S.hint.remain + '칸입니다.' +
      (short ? ' 남은 이동 ' + S.hint.left + '칸으로는 최단 거리에 닿지 못하니 다시 시작을 눌러 보세요.' : '') + '</div>';
  }

  function lastEvHTML() {
    var path = S.path;
    if (path.length <= 1) return '';
    var pa = path[path.length - 2], pb = path[path.length - 1];
    return '<div class="last-ev rel-card is-hop" id="last-ev">' +
      relCardHTML(edgeRelData(pa, pb), { kicker: '방금 이어진 근거' }) + '</div>';
  }

  function playingHTML() {
    var P = S.P, path = S.path;
    var cur = path[path.length - 1];
    var cn = M.nodes[cur];

    var canUndo = path.length > 1;
    var nv = S.nv;
    return endpointsHTML(P, path.length - 1) + pathbarHTML(P, path) +
      '<div class="board">' +
      '<div class="board-head">' +
      '<div class="board-now"><span class="board-label">지금</span><strong>' + esc(cn.name) + '</strong>' +
      '<span class="board-cat">' + esc(catName(cn.cat)) + (cn.rank ? ' / 이 분야 ' + cn.rank + '위' : '') + ' / AI 답변 ' + cn.mentions + '개에서 언급</span></div>' +
      '<div class="board-actions">' +
      '<button type="button" class="btn btn-quiet btn-sm" data-action="undo"' + (canUndo ? '' : ' disabled') + ' aria-label="한 칸 되돌리기">뒤로가기 (한 칸)</button>' +
      '<button type="button" class="btn btn-sm" data-action="restart">다시 시작</button>' +
      '<button type="button" class="btn btn-sm" data-action="hint"' + (S.hintUsed ? ' disabled' : '') + '>' + (S.hintUsed ? '힌트 사용함' : '힌트 1회') + '</button>' +
      '<button type="button" class="btn btn-quiet btn-sm" data-action="giveup">포기하고 정답 보기</button>' +
      '</div></div>' +
      hintBoxHTML() + lastEvHTML() +
      '<p class="board-guide">지금 단어에 실제로 연결된 이웃만 보여 줍니다. 누르면 한 칸 이동하고 두 단어의 관계 카드가 표시됩니다. 이동 횟수는 최단 + 2칸까지입니다.</p>' +
      '<div class="tools">' +
      '<label class="search"><span class="search-label">이웃 찾기</span><input type="search" id="nb-search" value="' + esc(nv.q) + '" placeholder="이름으로 빨리 찾기" autocomplete="off" aria-label="이웃 이름으로 찾기"></label>' +
      '<span class="tools-count" id="tools-count"></span>' +
      '</div>' +
      '<div class="nv-filters">' +
      '<div class="nv-seg" role="group" aria-label="연결 유형">' +
      '<button type="button" class="nv-kind" data-action="nv-kind" data-kind="all" aria-pressed="' + (nv.kind === 'all') + '">전체</button>' +
      '<button type="button" class="nv-kind" data-action="nv-kind" data-kind="a" aria-pressed="' + (nv.kind === 'a') + '">같은 AI 답변</button>' +
      '<button type="button" class="nv-kind" data-action="nv-kind" data-kind="b" aria-pressed="' + (nv.kind === 'b') + '">같은 출처</button>' +
      '</div>' +
      '<button type="button" class="btn btn-sm nv-sort" id="nv-sort" data-action="nv-sort">' + (nv.sort === 'name' ? '가나다순' : '연결 강도순') + '</button>' +
      '</div>' +
      '<div class="neighbors" id="neighbors"></div>' +
      '<div class="nv-more-wrap" id="nv-more-wrap"></div>' +
      '</div>';
  }

  function gameOverHTML() {
    var P = S.P, path = S.path;
    var cur = path[path.length - 1];
    var cn = M.nodes[cur];
    var locked = neighborList(cur).slice(0, 12).map(function (x) {
      return '<button type="button" class="neighbor" disabled aria-disabled="true">' +
        '<span class="nb-name">' + esc(x.name) + '</span>' +
        '<span class="nb-meta"><span class="nb-cat">' + (x.target ? '목표' : esc(x.cat)) + '</span>' +
        '<span class="nb-kind">' + esc(kindLabel(x.mask)) + '</span></span></button>';
    }).join('');
    return endpointsHTML(P, path.length - 1) + pathbarHTML(P, path) +
      '<div class="board">' +
      '<div class="board-head">' +
      '<div class="board-now"><span class="board-label">지금</span><strong>' + esc(cn.name) + '</strong>' +
      '<span class="board-cat">' + esc(catName(cn.cat)) + (cn.rank ? ' / 이 분야 ' + cn.rank + '위' : '') + ' / AI 답변 ' + cn.mentions + '개에서 언급</span></div>' +
      '</div>' +
      '<div class="gameover" id="gameover" role="alert">' +
      '<span class="gameover-kicker">이동 횟수 소진</span>' +
      '<h3 class="gameover-title">아쉽지만 이동 횟수를 다 썼어요</h3>' +
      '<p class="gameover-sub">남은 이동 0칸입니다. 최단 ' + P.steps + '칸 경로를 다시 떠올려 보거나, 최단 경로를 확인해 보세요.</p>' +
      '<div class="gameover-actions">' +
      '<button type="button" class="btn btn-primary" data-action="restart">다시 도전하기</button>' +
      '<button type="button" class="btn" data-action="show-optimal">최단 경로 보기</button>' +
      '</div></div>' +
      lastEvHTML() +
      '<p class="board-guide">이동 횟수를 다 써서 이웃 버튼이 잠겼습니다. 다시 도전하기를 누르면 출발 단어로 돌아갑니다.</p>' +
      '<div class="neighbors neighbors-locked" aria-disabled="true">' + locked + '</div>' +
      '</div>';
  }

  function shareUrl() {
    var P = S.P;
    if (P.free) {
      return SITE + '?from=' + encodeURIComponent(P.start_slug) + '&to=' + encodeURIComponent(P.end_slug);
    }
    return SITE + 'puzzles/' + P.id + '/';
  }
  function puzzleNumber(P) {
    var m = /(\d+)/.exec(P.id || '');
    return m ? String(parseInt(m[1], 10)) : '';
  }
  function resultText() {
    var P = S.P;
    var usePath = S.status === 'won' ? S.path : (P.path || S.path);
    var names = usePath.map(function (i) { return M.nodes[i].name; }).join(' → ');
    var steps = usePath.length - 1;
    var head = P.free ? 'AI 꼬리물기 / 자유 모드' : 'AI 꼬리물기 #' + puzzleNumber(P);
    return head + ' / ' + P.start_name + '→' + P.end_name + ' ' + steps + '/' + P.steps + '칸\n' + names + '\n' + shareUrl();
  }

  function nextPuzzle(P) {
    var list = CORE.puzzles.puzzles;
    if (P.free) return dailyPuzzle(CORE.puzzles);
    var i = list.findIndex(function (x) { return x.id === P.id; });
    return list[(i + 1) % list.length];
  }

  function resultHTML() {
    var P = S.P, path = S.path, won = S.status === 'won';
    var steps = path.length - 1, optimal = P.steps;
    var title, kicker;
    if (won) {
      kicker = '도착';
      title = '성공! ' + steps + '칸 만에 도착 (최단 ' + optimal + '칸)';
    } else {
      kicker = '정답 경로';
      title = P.start_name + '에서 ' + P.end_name + '까지 최단 ' + optimal + '칸';
    }
    var badge = '';
    if (won) {
      badge = steps === optimal ? '<span class="result-badge">최단 경로와 같은 ' + steps + '칸</span>'
        : '<span class="result-badge">최단보다 ' + (steps - optimal) + '칸 더 걸렸습니다</span>';
    }
    var head = '<div class="result-head"><div>' +
      '<p class="result-kicker">' + esc(kicker) + '</p>' +
      '<h2 class="result-title" id="result-title">' + esc(title) + '</h2>' +
      '<p class="result-meta">' + (won ? '내가 이은 경로: ' : '데이터가 보장하는 최단 경로: ') +
      esc((won ? path : (P.path || path)).map(function (i) { return M.nodes[i].name; }).join(' → ')) + '</p>' +
      badge +
      '</div>' +
      '<div class="result-share">' +
      '<button type="button" class="btn btn-primary btn-sm" data-action="copy-result">결과 공유 (텍스트 복사)</button>' +
      '<button type="button" class="btn btn-sm" data-action="copy-link">링크 복사</button>' +
      '</div></div>';

    var evNote = (!EVID) ? '<p class="result-note">연결 근거를 불러오지 못했습니다. <button type="button" class="btn btn-sm" data-action="retry-evidence">근거 다시 불러오기</button></p>' : '';
    var mainSteps = won ? stepsHTML(path) : stepsHTML(P.path || path);

    var alt = '';
    if (won && P.path && P.path.join(',') !== path.join(',')) {
      alt = '<details class="alt-path" id="alt-path"><summary>최단 경로 보기 (' + optimal + '칸)</summary>' +
        '<p class="result-meta">' + esc(P.path_names.join(' → ')) + '</p>' + stepsHTML(P.path) + '</details>';
    }

    var actions = '<div class="result-actions">' +
      '<button type="button" class="btn btn-primary" data-action="next">' + (P.free ? '오늘의 퍼즐 풀기' : '다음 퍼즐 풀기') + '</button>' +
      '<button type="button" class="btn" data-action="free">임의의 두 단어 이어 보기</button>' +
      '<button type="button" class="btn btn-quiet" data-action="restart">다시 도전</button>' +
      '<a class="btn btn-quiet" href="' + BASE + 'puzzles/index.html">퍼즐 목록</a>' +
      '</div>';

    return endpointsHTML(P, path.length - 1, { noWarn: won }) + '<div class="result">' + head + evNote + mainSteps + alt +
      '<div class="copy-text" id="copy-text">' + esc(resultText()) + '</div>' + actions + '</div>';
  }

  function renderGame() {
    var el = $('#game');
    if (!el) return;
    if (S.status === 'playing') {
      el.innerHTML = playingHTML();
      renderNvList();
      updateNvControls();
    } else if (S.status === 'over') {
      el.innerHTML = gameOverHTML();
    } else {
      el.innerHTML = resultHTML();
    }
    updateHeroStats();
  }

  function scrollBoardIntoView() {
    var el = $('#game');
    if (!el) return;
    var r = el.getBoundingClientRect();
    if (r.top < 0) {
      try { window.scrollTo(0, window.scrollY + r.top - 8); } catch (e) {}
    }
  }

  // ---------- actions ----------
  function pickNeighbor(n) {
    if (S.status !== 'playing') return;
    if (S.path.indexOf(n) !== -1) return;
    var cur = S.path[S.path.length - 1];
    if (M.adj[cur].indexOf(n) === -1) return; // only real neighbors of the current node
    if (remainingMoves() <= 0) return;
    S.path.push(n);
    S.nv.q = '';
    S.nv.expanded = false;
    if (n === S.P.end) {
      S.status = 'won';
      saveWin(S.P, S.path.length - 1);
      loadEvidenceAndRender();
      return;
    }
    if (remainingMoves() <= 0) {
      S.status = 'over';
      renderGame();
      scrollBoardIntoView();
      return;
    }
    renderGame();
    scrollBoardIntoView();
  }
  function undo() {
    if (S.status !== 'playing' || S.path.length <= 1) return;
    S.path.pop();
    S.nv.q = '';
    S.nv.expanded = false;
    renderGame();
  }
  function restartGame() {
    if (!S) return;
    S.path = [S.P.start];
    S.status = 'playing';
    S.hintUsed = false;
    S.hint = null;
    S.nv.q = '';
    S.nv.expanded = false;
    renderGame();
  }
  function showOptimal() {
    if (!S) return;
    S.status = 'gaveup';
    loadEvidenceAndRender();
  }
  function hint() {
    if (S.status !== 'playing' || S.hintUsed) return;
    var cur = S.path[S.path.length - 1];
    var remain = S.distEnd[cur];
    if (remain <= 0) return;
    var cands = M.adj[cur].filter(function (n) { return S.distEnd[n] === remain - 1 && S.path.indexOf(n) === -1; });
    if (!cands.length) {
      cands = M.adj[cur].filter(function (n) { return S.distEnd[n] === remain - 1; });
    }
    cands.sort(function (a, b) { return M.nodes[b].mentions - M.nodes[a].mentions; });
    var nxt = M.nodes[cands[0]];
    S.hintUsed = true;
    S.hint = { first: nxt.name.charAt(0), cat: catName(nxt.cat), remain: remain, left: remainingMoves() };
    renderGame();
  }
  function giveup() {
    if (S.status !== 'playing' && S.status !== 'over') return;
    S.status = 'gaveup';
    loadEvidenceAndRender();
  }
  function loadEvidenceAndRender() {
    renderGame(); // draws result immediately
    if (EVID) return;
    ensureEvidence().then(function () { renderGame(); },
      function () { renderGame(); });
  }

  function copyToClipboard(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return fallbackCopy(text); });
    }
    return Promise.resolve(fallbackCopy(text));
  }
  function fallbackCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }
  function flash(btn, msg) {
    if (!btn) return;
    var old = btn.textContent;
    btn.textContent = msg;
    setTimeout(function () { btn.textContent = old; }, 1600);
  }

  // ---------- free mode ----------
  function openFreePanel() {
    var panel = $('#free-panel');
    if (!panel) {
      panel = document.createElement('div');
      panel.id = 'free-panel';
      panel.className = 'free-panel';
      var g = $('#game');
      g.parentNode.insertBefore(panel, g.nextSibling);
    }
    panel.hidden = false;
    renderFreePanel();
    try { panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } catch (e) {}
  }
  function renderFreePanel() {
    var panel = $('#free-panel');
    if (!panel) return;
    panel.innerHTML = '<h3>임의의 두 단어 이어 보기</h3>' +
      '<p>이번 주 그래프의 어떤 두 단어든 골라 이어 볼 수 있습니다. 이름을 입력하면 추천 목록이 나옵니다.</p>' +
      '<div class="free-fields">' +
      '<div class="fp-field"><label for="fp-from">출발 단어</label><input id="fp-from" type="text" autocomplete="off" placeholder="예: 스타벅스"><div class="fp-suggest" id="fp-from-list" hidden></div></div>' +
      '<div class="fp-field"><label for="fp-to">목표 단어</label><input id="fp-to" type="text" autocomplete="off" placeholder="예: 로보락"><div class="fp-suggest" id="fp-to-list" hidden></div></div>' +
      '<button type="button" class="btn btn-primary" data-action="fp-start">이어 보기</button>' +
      '</div>' +
      '<div class="free-actions"><button type="button" class="btn btn-sm" data-action="fp-random">아무 두 단어</button><span class="free-msg" id="fp-msg"></span></div>';
    FREE = { from: null, to: null };
    bindFreeField('fp-from', 'fp-from-list', 'from');
    bindFreeField('fp-to', 'fp-to-list', 'to');
  }
  function bindFreeField(inputId, listId, which) {
    var input = document.getElementById(inputId), list = document.getElementById(listId);
    if (!input || !list) return;
    function update() {
      var q = norm(input.value);
      FREE[which] = null;
      if (!q) { list.hidden = true; list.innerHTML = ''; return; }
      var hits = [];
      for (var i = 0; i < M.nodes.length; i++) {
        var nm = M.nodes[i].name;
        if (norm(nm).indexOf(q) !== -1) {
          hits.push(i);
          if (hits.length > 400) break;
        }
      }
      hits.sort(function (a, b) {
        var na = norm(M.nodes[a].name), nb = norm(M.nodes[b].name);
        var ea = na === q ? 0 : (na.indexOf(q) === 0 ? 1 : 2);
        var eb = nb === q ? 0 : (nb.indexOf(q) === 0 ? 1 : 2);
        if (ea !== eb) return ea - eb;
        return M.nodes[b].mentions - M.nodes[a].mentions;
      });
      hits = hits.slice(0, 8);
      if (!hits.length) { list.hidden = true; list.innerHTML = ''; return; }
      list.innerHTML = hits.map(function (i) {
        return '<button type="button" data-idx="' + i + '"><span>' + esc(M.nodes[i].name) + '</span><span class="s-cat">' + esc(catName(M.nodes[i].cat)) + '</span></button>';
      }).join('');
      list.hidden = false;
      $$('button', list).forEach(function (b) {
        b.addEventListener('click', function () {
          FREE[which] = parseInt(b.getAttribute('data-idx'), 10);
          input.value = M.nodes[FREE[which]].name;
          list.hidden = true;
        });
      });
    }
    input.addEventListener('input', update);
    input.addEventListener('focus', update);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (FREE[which] == null) {
          var q = norm(input.value), best = null;
          for (var i = 0; i < M.nodes.length; i++) {
            if (norm(M.nodes[i].name) === q) { best = i; break; }
          }
          if (best != null) FREE[which] = best;
        }
      }
    });
  }
  function startFreeFromInputs() {
    var msg = $('#fp-msg');
    var a = FREE.from, b = FREE.to;
    if (a == null) {
      var va = norm(($('#fp-from') || {}).value);
      for (var i = 0; i < M.nodes.length; i++) if (norm(M.nodes[i].name) === va) { a = i; break; }
    }
    if (b == null) {
      var vb = norm(($('#fp-to') || {}).value);
      for (var j = 0; j < M.nodes.length; j++) if (norm(M.nodes[j].name) === vb) { b = j; break; }
    }
    if (a == null || b == null) { if (msg) msg.textContent = '두 단어 모두 목록에서 골라 주세요.'; return; }
    if (a === b) { if (msg) msg.textContent = '같은 단어입니다. 다른 단어를 골라 주세요.'; return; }
    var dist = bfsFrom(b);
    var d = dist[a];
    if (d < 1) { if (msg) msg.textContent = '이 두 단어는 이번 주 데이터에서 이어지지 않습니다. 다른 단어를 골라 보세요.'; return; }
    if (d === 1) { if (msg) msg.textContent = '두 단어가 바로 이어집니다(1칸). 출발과 목표를 다르게 골라 보세요.'; return; }
    if (d > 6) { if (msg) msg.textContent = '두 단어가 ' + d + '칸으로 멀어 조금 어렵습니다. 다른 단어를 골라 보세요.'; return; }
    startFreeGame(a, b, d);
  }
  function startFreeGame(a, b, d) {
    var A = M.nodes[a], B = M.nodes[b];
    var P = {
      id: 'free', free: true, start: a, end: b, steps: d,
      start_name: A.name, end_name: B.name,
      start_slug: A.slug || A.name, end_slug: B.slug || B.name,
      start_cat: A.cat, end_cat: B.cat
    };
    if (PAGE === 'home' && window.history && history.replaceState) {
      try { history.replaceState(null, '', '?from=' + encodeURIComponent(P.start_slug) + '&to=' + encodeURIComponent(P.end_slug)); } catch (e) {}
    }
    startGame(P, 'free');
  }
  function randomFreePair() {
    var msg = $('#fp-msg');
    var pool = [];
    for (var i = 0; i < M.nodes.length; i++) {
      var n = M.nodes[i];
      if (n.mentions >= 2 && n.name.length >= 2 && n.name.length <= 14 && n.name.indexOf('(') === -1 && M.adj[i].length >= 3) pool.push(i);
    }
    if (!pool.length) pool = M.adj.map(function (_, i) { return i; });
    for (var t = 0; t < 40; t++) {
      var s = pool[Math.floor(Math.random() * pool.length)];
      var dist = bfsFrom(s);
      var ends = [];
      for (var k = 0; k < M.nodes.length; k++) {
        var d = dist[k];
        if (d >= 3 && d <= 4 && pool.indexOf(k) !== -1) {
          var shared = M.nodes[k].cats.some(function (c) { return M.nodes[s].cats.indexOf(c) !== -1; });
          if (!shared) ends.push(k);
        }
      }
      if (ends.length) {
        var e = ends[Math.floor(Math.random() * ends.length)];
        startFreeGame(s, e, dist[e]);
        return;
      }
    }
    if (msg) msg.textContent = '무작위 쌍을 찾지 못했습니다. 직접 골라 주세요.';
  }

  // ---------- game start ----------
  function greedyPathToEnd(start, end, distEnd) {
    var path = [start], cur = start, guard = 0;
    while (cur !== end && guard < 30) {
      guard++;
      var remain = distEnd[cur];
      var cands = M.adj[cur].filter(function (n) { return distEnd[n] === remain - 1; });
      if (!cands.length) break;
      cands.sort(function (a, b) { return M.nodes[b].mentions - M.nodes[a].mentions; });
      cur = cands[0];
      path.push(cur);
    }
    return path;
  }

  function startGame(P, mode) {
    S = {
      P: P, path: [P.start], hintUsed: false, hint: null, status: 'playing',
      distEnd: bfsFrom(P.end), mode: mode,
      nv: { q: '', kind: 'all', sort: 'strength', expanded: false }
    };
    if (!P.path) {
      P.path = greedyPathToEnd(P.start, P.end, S.distEnd);
      P.path_names = P.path.map(function (i) { return M.nodes[i].name; });
    }
    if (P.free) {
      setHero('free', P);
    } else if (mode !== 'puzzle') {
      setHero(mode === 'daily' ? 'daily' : 'puzzle', P);
    }
    renderGame();
    var el = $('#game');
    if (el && el.scrollIntoView) {
      var r = el.getBoundingClientRect();
      if (r.top < 0 || r.top > window.innerHeight * 0.8) {
        try { el.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) {}
      }
    }
  }

  // ---------- first-visit tutorial (real 2-hop pathfinding try, no fake options) ----------
  var TUT = { lastFocus: null };
  var TUTD = null;   // tutorial data from #tut-data
  var TUTS = null;   // tutorial session {cur, path[], lastKey, done}

  function tutorialSeen() {
    try { return localStorage.getItem(TUT_KEY) === '1'; } catch (e) { return false; }
  }
  function markTutorialSeen() {
    try { localStorage.setItem(TUT_KEY, '1'); } catch (e) { /* storage may be unavailable */ }
  }
  function loadTutData() {
    var el = document.getElementById('tut-data');
    if (!el) return null;
    try { return JSON.parse(el.textContent); } catch (e) { return null; }
  }
  function tutSummaryHTML(s) {
    if (!s) return '';
    return relCardHTML(s, { kicker: '누른 이웃과의 관계' });
  }
  function tutReset() {
    if (!TUTD) TUTD = loadTutData();
    if (!TUTD) return;
    TUTS = { cur: TUTD.start, path: [TUTD.start], lastKey: null, done: false };
    renderTut();
  }
  function renderTut() {
    var ov = $('#tutorial');
    if (!ov || !TUTD || !TUTS) return;
    var nodes = TUTD.nodes;
    var pathEl = $('#tut-path', ov);
    if (pathEl) pathEl.textContent = TUTS.path.map(function (id) { return nodes[String(id)].name; }).join(' → ');
    var evEl = $('#tut-ev', ov);
    if (evEl) {
      if (TUTS.lastKey && TUTD.ev[TUTS.lastKey]) { evEl.innerHTML = tutSummaryHTML(TUTD.ev[TUTS.lastKey]); evEl.hidden = false; }
      else { evEl.innerHTML = ''; evEl.hidden = true; }
    }
    var optEl = $('#tut-options', ov);
    var msg = $('#tut-msg', ov);
    var backBtn = $('[data-tut="back"]', ov);
    var resEl = $('#tut-result', ov);
    var cur = TUTS.cur, goal = TUTD.goal;
    if (TUTS.done) {
      if (optEl) { optEl.innerHTML = ''; optEl.hidden = true; }
      if (msg) msg.textContent = '';
      if (resEl) {
        resEl.hidden = false;
        resEl.innerHTML = '<p class="tut-success">성공! ' + (TUTS.path.length - 1) + '칸 만에 도착 (최단 ' + TUTD.optimal + '칸)</p>' +
          '<p class="tut-success-sub">이제 오늘의 퍼즐에서 직접 이어 보세요.</p>';
      }
      if (backBtn) backBtn.hidden = false;
      return;
    }
    if (resEl) { resEl.hidden = true; resEl.innerHTML = ''; }
    if (optEl) {
      var adj = TUTD.adj[String(cur)] || [];
      optEl.hidden = adj.length === 0;
      optEl.innerHTML = adj.map(function (id) {
        var nd = nodes[String(id)];
        var isGoal = id === goal;
        return '<button type="button" class="tut-opt' + (isGoal ? ' is-target' : '') + '" data-tut-node="' + id + '" data-tut-cat="' + esc(nd.cat) + '">' +
          '<span>' + esc(nd.name) + '</span><span class="tut-cat">' + (isGoal ? '목표' : esc(nd.cat)) + '</span></button>';
      }).join('');
    }
    if (backBtn) backBtn.hidden = TUTS.path.length <= 1;
    if (msg) {
      if (cur === TUTD.start) {
        var opts = TUTD.adj[String(TUTD.start)] || [];
        var cats = [];
        opts.forEach(function (id) { var c = nodes[String(id)].cat; if (cats.indexOf(c) === -1) cats.push(c); });
        msg.textContent = nodes[String(TUTD.start)].name + '와 실제로 연결된 이웃 ' + opts.length + '개입니다. ' + cats.join(', ') + ' 분야가 모두 실제로 이어져 있습니다. 하나를 눌러 관계 카드를 보세요.';
      } else if (cur === goal) {
        msg.textContent = '';
      } else if ((TUTD.adj[String(cur)] || []).indexOf(goal) !== -1) {
        msg.textContent = '목표 ' + nodes[String(goal)].name + '가 바로 이웃입니다. 눌러서 도착해 보세요.';
      } else {
        msg.textContent = '실제로 연결된 이웃이라 여기로도 이동합니다. 튜토리얼은 2칸까지 체험하니 뒤로가기로 돌아가 다른 이웃을 눌러 보세요.';
      }
    }
  }
  function openTutorial(isFirst) {
    var ov = $('#tutorial');
    if (!ov) return;
    if (!TUTD) TUTD = loadTutData();
    var skip = $('[data-tut="skip"]', ov);
    if (skip) skip.textContent = isFirst ? '건너뛰기' : '닫기';
    TUT.lastFocus = document.activeElement;
    ov.hidden = false;
    document.body.classList.add('tut-active');
    var card = $('.tut-card', ov);
    if (card) { try { card.focus({ preventScroll: true }); } catch (e) {} }
    tutReset();
  }
  function closeTutorial(markSeen) {
    var ov = $('#tutorial');
    if (!ov || ov.hidden) return;
    ov.hidden = true;
    document.body.classList.remove('tut-active');
    if (markSeen) markTutorialSeen();
    var lf = TUT.lastFocus;
    if (lf && lf.focus && document.contains(lf)) { try { lf.focus({ preventScroll: true }); } catch (e) {} }
    TUT.lastFocus = null;
  }
  function initTutorial() {
    var ov = $('#tutorial');
    if (!ov) return;
    ov.addEventListener('click', function (e) {
      var tn = e.target.closest ? e.target.closest('[data-tut-node]') : null;
      if (tn && TUTS && !TUTS.done && TUTD) {
        var id = parseInt(tn.getAttribute('data-tut-node'), 10);
        var adj = TUTD.adj[String(TUTS.cur)] || [];
        if (adj.indexOf(id) === -1) return;
        var a = TUTS.cur, b = id;
        TUTS.path.push(id);
        TUTS.cur = id;
        TUTS.lastKey = a < b ? a + '-' + b : b + '-' + a;
        if (id === TUTD.goal) TUTS.done = true;
        renderTut();
        return;
      }
      var btn = e.target.closest ? e.target.closest('[data-tut]') : null;
      if (btn) {
        var act = btn.getAttribute('data-tut');
        if (act === 'back') {
          if (TUTS && TUTS.path.length > 1) {
            TUTS.path.pop();
            TUTS.cur = TUTS.path[TUTS.path.length - 1];
            TUTS.done = false;
            if (TUTS.path.length > 1) {
              var x = TUTS.path[TUTS.path.length - 2], y = TUTS.cur;
              TUTS.lastKey = x < y ? x + '-' + y : y + '-' + x;
            } else {
              TUTS.lastKey = null;
            }
            renderTut();
          }
          return;
        }
        closeTutorial(true);
        return;
      }
      if (e.target === ov) closeTutorial(true);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !ov.hidden) closeTutorial(true);
    });
    if (!tutorialSeen()) openTutorial(true);
  }

  // ---------- events (delegated) ----------
  document.addEventListener('click', function (e) {
    // close free-mode suggestion lists when clicking outside a field
    if (!(e.target.closest && e.target.closest('.fp-field'))) {
      $$('.fp-suggest').forEach(function (l) { l.hidden = true; });
    }
    var t = e.target.closest ? e.target.closest('[data-action]') : null;
    if (!t) return;
    var act = t.getAttribute('data-action');
    if (act === 'open-tutorial') { openTutorial(false); return; }
    if (act === 'retry') { initGame(); return; }
    if (act === 'retry-evidence') { ensureEvidence().then(function () { renderGame(); }, function () { renderGame(); }); return; }
    if (!S) return;
    if (act === 'pick') {
      var n = parseInt(t.getAttribute('data-node'), 10);
      if (!isNaN(n)) pickNeighbor(n);
    } else if (act === 'undo') { undo(); }
    else if (act === 'hint') { hint(); }
    else if (act === 'giveup') { giveup(); }
    else if (act === 'nv-kind') {
      S.nv.kind = t.getAttribute('data-kind') || 'all';
      S.nv.expanded = false;
      renderNvList(); updateNvControls();
    }
    else if (act === 'nv-sort') {
      S.nv.sort = S.nv.sort === 'name' ? 'strength' : 'name';
      S.nv.expanded = false;
      renderNvList(); updateNvControls();
    }
    else if (act === 'nv-more') {
      S.nv.expanded = !S.nv.expanded;
      renderNvList();
    }
    else if (act === 'restart') { restartGame(); }
    else if (act === 'show-optimal') { showOptimal(); }
    else if (act === 'next') {
      var np = nextPuzzle(S.P);
      if (np) window.location.href = BASE + 'puzzles/' + np.id + '/';
    }
    else if (act === 'free') { openFreePanel(); }
    else if (act === 'copy-result') {
      copyToClipboard(resultText()).then(function (ok) { flash(t, ok ? '복사했습니다' : '복사 실패'); });
    }
    else if (act === 'copy-link') {
      copyToClipboard(shareUrl()).then(function (ok) { flash(t, ok ? '복사했습니다' : '복사 실패'); });
    }
    else if (act === 'fp-start') { startFreeFromInputs(); }
    else if (act === 'fp-random') { randomFreePair(); }
  });

  document.addEventListener('input', function (e) {
    if (e.target && e.target.id === 'nb-search') {
      if (!S || S.status !== 'playing') return;
      S.nv.q = e.target.value;
      S.nv.expanded = false;
      renderNvList();
      updateNvControls();
    }
  });

  // ---------- init ----------
  function initGame() {
    var el = $('#game');
    if (!el) return;
    el.innerHTML = loadingHTML();
    loadCore().then(function (core) {
      M = buildModel(core.graph);
      var puzzles = core.puzzles;
      if (!puzzles.puzzles || !puzzles.puzzles.length) { el.innerHTML = emptyHTML(); return; }

      var params = new URLSearchParams(window.location.search);
      var pid = PAGE_PUZZLE || params.get('p') || '';
      var fromSlug = params.get('from'), toSlug = params.get('to');

      if (fromSlug && toSlug) {
        var a = -1, b = -1;
        for (var i = 0; i < M.nodes.length; i++) {
          if (M.nodes[i].slug === fromSlug || M.nodes[i].name === fromSlug) a = i;
          if (M.nodes[i].slug === toSlug || M.nodes[i].name === toSlug) b = i;
        }
        if (a >= 0 && b >= 0 && a !== b) {
          var dist = bfsFrom(b);
          var d = dist[a];
          if (d >= 1) {
            var A = M.nodes[a], B = M.nodes[b];
            startGame({
              id: 'free', free: true, start: a, end: b, steps: d,
              start_name: A.name, end_name: B.name, start_slug: A.slug, end_slug: B.slug,
              start_cat: A.cat, end_cat: B.cat
            }, 'free');
            return;
          }
        }
        el.innerHTML = '<div class="game-empty"><h2>요청한 두 단어를 이을 수 없습니다</h2>' +
          '<p>이번 주 데이터에서 두 단어가 이어지지 않거나, 주소의 단어 이름이 올바르지 않습니다.</p>' +
          '<p><a class="btn btn-primary" href="' + BASE + 'index.html">오늘의 퍼즐로 돌아가기</a></p></div>';
        return;
      }

      if (pid) {
        var p = puzzles.puzzles.filter(function (x) { return x.id === pid; })[0];
        if (!p) {
          el.innerHTML = '<div class="game-empty"><h2>요청한 퍼즐을 찾을 수 없습니다</h2>' +
            '<p>퍼즐 번호가 바뀌었을 수 있습니다. 오늘의 퍼즐이나 전체 목록에서 골라 주세요.</p>' +
            '<p><a class="btn btn-primary" href="' + BASE + 'index.html">오늘의 퍼즐</a> <a class="btn" href="' + BASE + 'puzzles/index.html">퍼즐 목록</a></p></div>';
          return;
        }
        if (PAGE !== 'puzzle') setHero('puzzle', p);
        startGame(p, 'puzzle');
        return;
      }

      var daily = dailyPuzzle(puzzles);
      setHero('daily', daily);
      startGame(daily, 'daily');
    }).catch(function (err) {
      el.innerHTML = errorHTML('');
    });
  }

  function markTodayCard(puzzles) {
    var d = dailyPuzzle(puzzles);
    if (!d) return;
    $$('.puzzle-card').forEach(function (a) {
      a.classList.toggle('is-today', a.getAttribute('data-pid') === d.id);
    });
  }

  function init() {
    var dt = $('#today-date');
    if (dt && PAGE === 'home') dt.textContent = todayLabel();
    var hasGame = !!$('#game');
    if (!hasGame) return;
    initTutorial();
    loadCore().then(function (core) { markTodayCard(core.puzzles); }, function () {});
    initGame();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

})();
