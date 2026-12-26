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
  var DAYS_KEY = 'acp.v1.days';
  var TUT_KEY = 'acp.v6.tutorial';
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
  function hasBatchim(name) {
    var s = String(name || '').trim().slice(-1);
    if (!s) return false;
    var c = s.charCodeAt(0);
    if (c >= 0xAC00 && c <= 0xD7A3) return (c - 0xAC00) % 28 !== 0;
    if (/[0-9]/.test(s)) return [0, 1, 3, 6, 7, 8].indexOf(parseInt(s, 10)) !== -1;
    if (/[a-zA-Z]/.test(s)) return 'bcdfgklmnpqrstxz'.indexOf(s.toLowerCase()) !== -1;
    return false;
  }
  function josa(name, withB, withoutB) { return String(name) + (hasBatchim(name) ? withB : withoutB); }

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
  function shortTodayLabel() {
    try {
      return new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', weekday: 'long', timeZone: 'Asia/Seoul' }).format(new Date());
    } catch (e) { return ''; }
  }

  // ---------- fetching with timeout + friendly errors ----------
  function fetchJSON(url, timeout) {
    timeout = timeout || 15000;
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, timeout);
    return fetch(url, { signal: ctrl.signal, cache: 'no-cache' }).then(function (r) {
      clearTimeout(timer);
      if (!r.ok) { var e = new Error('HTTP ' + r.status); e.kind = 'http'; e.status = r.status; throw e; }
      return r.json().catch(function () { var e2 = new Error('JSON'); e2.kind = 'json'; throw e2; });
    }, function (err) {
      clearTimeout(timer);
      var e = new Error('fetch');
      e.kind = (err && err.name === 'AbortError') ? 'timeout' : 'network';
      throw e;
    });
  }
  function fetchErrorText(err) {
    if (!err) return '네트워크 연결을 확인하고 다시 불러와 주세요.';
    if (err.kind === 'timeout') return '응답이 15초 안에 오지 않았습니다. 네트워크가 느리거나 잠시 끊긴 것 같습니다.';
    if (err.kind === 'http') return '서버가 HTTP ' + err.status + ' 오류를 돌려줬습니다. 잠시 후 다시 불러와 주세요.';
    if (err.kind === 'json') return '받은 데이터를 읽지 못했습니다. 잠시 후 다시 불러와 주세요.';
    return '네트워크 연결을 확인하고 다시 불러와 주세요.';
  }

  var CORE = null;     // { graph, puzzles }
  var M = null;        // graph model
  var EVID = null;     // evidence
  var EVID_ERROR = false;
  var S = null;        // current game session
  var FREE = { from: null, to: null, catKey: '' };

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
  // ---------- deterministic 6-8 choices with field diversity ----------
  var MAX_CHOICES = 8;
  function hashSeed(str) {
    var h = 2166136261;
    for (var i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }
  function mulberry32(a) {
    a = a | 0;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function seededShuffle(arr, seedStr) {
    var rnd = mulberry32(hashSeed(seedStr));
    var out = arr.slice();
    for (var i = out.length - 1; i > 0; i--) {
      var j = Math.floor(rnd() * (i + 1));
      var tmp = out[i]; out[i] = out[j]; out[j] = tmp;
    }
    return out;
  }
  function cmpName(a, b) { return a < b ? -1 : (a > b ? 1 : 0); }
  function strengthOf(a, b) {
    var ev = edgeEv(a, b);
    if (!ev) return 0;
    return (ev[0] ? ev[0].length : 0) + (ev[1] ? ev[1].length : 0);
  }
  function pzSeed(P) {
    if (!P) return 'x';
    if (P.free) return 'free:' + P.start + '-' + P.end;
    return P.id || 'x';
  }
  // the field this neighbor brings to the turn: a field other than cur's own if it has one
  function repCat(curCat, n) {
    var cs = M.nodes[n].cats || [];
    for (var i = 0; i < cs.length; i++) { if (cs[i] !== curCat) return cs[i]; }
    return M.nodes[n].cat;
  }
  function isBridge(curCat, n) {
    var cs = M.nodes[n].cats || [];
    for (var i = 0; i < cs.length; i++) { if (cs[i] !== curCat) return true; }
    return false;
  }
  function selectNeighbors(cur, P, path, distEnd) {
    var inPath = {};
    (path || []).forEach(function (x) { inPath[x] = true; });
    var pool = M.adj[cur].filter(function (n) { return !inPath[n]; });
    if (!pool.length) return [];
    var end = P.end;
    var chosen = [];
    function add(n) { if (chosen.indexOf(n) === -1) chosen.push(n); }
    // 1) mandatory: goal if directly adjacent, else up to 2 real shortest-path neighbors
    if (pool.indexOf(end) !== -1) {
      add(end);
    } else {
      var curD = distEnd[cur];
      var sl = pool.filter(function (n) { return distEnd[n] === curD - 1; });
      sl.sort(function (a, b) {
        return (strengthOf(cur, b) - strengthOf(cur, a)) || (M.nodes[b].mentions - M.nodes[a].mentions) ||
          cmpName(M.nodes[a].name, M.nodes[b].name);
      });
      sl.slice(0, 2).forEach(add);
    }
    // 2) diversity-first fill: round-robin over fields (max 1 each, then 2, ...), bridges first
    var curCat = M.nodes[cur].cat;
    var rest = pool.filter(function (n) { return chosen.indexOf(n) === -1; });
    rest.sort(function (a, b) {
      var ba = isBridge(curCat, a) ? 0 : 1, bb = isBridge(curCat, b) ? 0 : 1;
      if (ba !== bb) return ba - bb;
      var ds = strengthOf(cur, b) - strengthOf(cur, a);
      if (ds) return ds;
      var dm = M.nodes[b].mentions - M.nodes[a].mentions;
      if (dm) return dm;
      return cmpName(M.nodes[a].name, M.nodes[b].name);
    });
    var counts = {};
    chosen.forEach(function (n) { var rc = repCat(curCat, n); counts[rc] = (counts[rc] || 0) + 1; });
    var remaining = rest.slice();
    var cap = 1;
    while (chosen.length < MAX_CHOICES && remaining.length) {
      var next = [];
      for (var i = 0; i < remaining.length && chosen.length < MAX_CHOICES; i++) {
        var n = remaining[i];
        var rc = repCat(curCat, n);
        if ((counts[rc] || 0) < cap) { add(n); counts[rc] = (counts[rc] || 0) + 1; }
        else next.push(n);
      }
      remaining = next;
      cap++;
    }
    // 3) fair board: same seed for every visit of (puzzle, node), never always in slot 0
    return seededShuffle(chosen, pzSeed(P) + ':' + cur);
  }
  function eUrl(node) { return GENRANK + '/e/' + encodeURIComponent(node.slug || node.name); }
  function qUrl(q) { return GENRANK + '/q/' + encodeURIComponent(q[0]); }
  function catName(idx) { return M.cats[idx] ? M.cats[idx][1] : ''; }
  function catUrl(idx) { return GENRANK + '/c/' + encodeURIComponent(M.cats[idx][0]); }

  // short field tags for choice tiles (2-6 chars); kept in sync with build_site.py CAT_SHORT
  var CAT_SHORT = {
    '학습 및 스킬 개발': '학습', '한국 영화': '영화', '모바일 게임': '모바일 게임', 'PC 게임': 'PC 게임',
    'K-Pop': 'K-Pop', 'K-드라마': 'K-드라마', '웹툰': '웹툰', '유튜브 채널': '유튜브',
    '온라인 커뮤니티': '커뮤니티', '호텔 및 숙박': '호텔', '관광 명소': '관광', '보드게임 및 퍼즐': '보드게임',
    '스킨케어': '스킨케어', '오디오 및 헤드폰': '오디오', '컴퓨터 및 노트북': '컴퓨터', '스마트폰 및 태블릿': '스마트폰',
    '핸드백 및 지갑': '지갑', '신발 및 스니커즈': '신발', '맥주': '맥주', '커피': '커피',
    '아이스크림 및 빙과': '아이스크림', '라면 및 간편식': '라면', '스낵 및 과자': '스낵', '비타민 및 영양제': '영양제',
    '대형 가전': '가전', '커피머신': '커피머신', '가구': '가구', '청소기 및 로봇청소기': '청소기',
    '강아지 사료 및 간식': '반려견', '캠핑 및 등산 장비': '캠핑', '전기차': '전기차', '은행 및 뱅킹': '은행',
    '신용카드': '신용카드', '보험': '보험', '투자 및 증권': '증권', '헬스장': '헬스장', '치과': '치과',
    '외식 프랜차이즈': '외식', '항공사': '항공사', 'AI 어시스턴트 및 챗봇': 'AI 챗봇', 'AI 이미지 생성기': 'AI 이미지',
    '쇼핑 앱 및 오픈마켓': '쇼핑', '음악 스트리밍 앱': '음악', '영상 스트리밍 앱': '영상', '소셜 미디어 플랫폼': '소셜'
  };
  function shortCatName(name) { return CAT_SHORT[name] || name; }
  function shortCat(idx) { return shortCatName(catName(idx)); }

  // ---------- localStorage records ----------
  function loadRecords() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function loadDays() {
    try {
      var arr = JSON.parse(localStorage.getItem(DAYS_KEY) || '[]');
      return Array.isArray(arr) ? arr : [];
    } catch (e) { return []; }
  }
  function markAttemptDay() {
    try {
      var days = loadDays(), k = dateKeyKST();
      if (days.indexOf(k) === -1) {
        days.push(k);
        localStorage.setItem(DAYS_KEY, JSON.stringify(days));
      }
    } catch (e) { /* storage may be unavailable */ }
  }
  function saveWin(P, steps) {
    try {
      var rec = loadRecords();
      var key = dateKeyKST();
      rec[key] = rec[key] || {};
      rec[key][P.id] = { steps: steps, optimal: P.steps, free: !!P.free };
      localStorage.setItem(STORE_KEY, JSON.stringify(rec));
    } catch (e) { /* storage may be unavailable */ }
    markAttemptDay();
  }
  function computeStreak(rec) {
    var day = dayNumberKST();
    var tried = loadDays();
    var st = 0;
    for (var i = 0; i < 400; i++) {
      var d = new Date((day - i) * DAY_MS);
      var k = d.getUTCFullYear() + '-' + String(d.getUTCMonth() + 1).padStart(2, '0') + '-' + String(d.getUTCDate()).padStart(2, '0');
      var has = (rec[k] && Object.keys(rec[k]).length > 0) || tried.indexOf(k) !== -1;
      if (has) st++;
      else break;
    }
    return st;
  }
  function updateHeroStats() {
    var el = document.getElementById('daily-stats');
    var rec = loadRecords();
    var days = Object.keys(rec);
    var tried = loadDays();
    $$('.puzzle-card').forEach(function (a) {
      var pid = a.getAttribute('data-pid');
      var done = days.some(function (k) { return rec[k] && rec[k][pid]; });
      a.classList.toggle('is-done', !!done);
    });
    var total = 0;
    days.forEach(function (k) { total += Object.keys(rec[k]).length; });
    var st = computeStreak(rec);
    if (el) {
      el.setAttribute('data-solved', String(total));
      el.setAttribute('data-streak', String(st));
      if (!total && !st) el.textContent = '아직 푼 퍼즐이 없습니다';
      else el.innerHTML = '푼 퍼즐 <strong>' + total + '개</strong>' + (st > 0 ? ' / 연속 도전 <strong>' + st + '일</strong>' : '');
    }
  }

  // ---------- home puzzle: the representative p01 (same puzzle as the static HTML) ----------
  function firstPuzzle(puzzles) {
    var list = (puzzles && puzzles.puzzles) || [];
    return list.length ? list[0] : null;
  }

  // ---------- v8: date-seeded daily puzzle + one-line bar (localStorage records) ----------
  function dailyPuzzle(puzzles) {
    var list = (puzzles && puzzles.puzzles) || [];
    if (!list.length) return null;
    var idx = ((dayNumberKST() - DAY0) % list.length + list.length) % list.length;
    return list[idx];
  }
  function updateDailyBar(puzzles) {
    var link = document.getElementById('daily-link');
    var dateEl = document.getElementById('daily-date');
    var p = dailyPuzzle(puzzles);
    if (dateEl) dateEl.textContent = shortTodayLabel();
    if (p && link) {
      var rec = loadRecords(), key = dateKeyKST();
      var solved = !!(rec[key] && rec[key][p.id]);
      link.setAttribute('href', BASE + 'puzzles/' + p.id + '/');
      link.setAttribute('data-pid', p.id);
      link.setAttribute('data-solved', solved ? '1' : '0');
      var head = '퍼즐 ' + p.id + ' ' + p.start_name + ' → ' + p.end_name + ' (최단 ' + p.steps + '칸)';
      link.textContent = solved ? '오늘 퍼즐 완료: ' + head + ' 다시 보기 →' : head + ' 풀기 →';
    }
    updateHeroStats();
  }

  // ---------- hero update (topline label only; start→goal lives in the game bar) ----------
  function setHero(mode, P) {
    var eb = $('#hero-eyebrow-label'), dt = $('#today-date');
    if (mode === 'daily' && P) {
      if (eb) eb.textContent = '대표 퍼즐';
      if (dt) dt.textContent = todayLabel();
    } else if (mode === 'puzzle' && P) {
      if (eb) eb.textContent = '퍼즐 ' + P.id;
      if (dt) dt.textContent = '';
    } else if (mode === 'free' && P) {
      if (eb) eb.textContent = '직접 경로';
      if (dt) dt.textContent = '직접 고른 두 브랜드';
    }
  }

  // ---------- game rendering ----------
  function loadingHTML() {
    return '<div class="game-loading"><span class="spinner" aria-hidden="true"></span>' +
      '<p id="loading-text">퍼즐 데이터를 불러오는 중입니다…</p>' +
      '<div class="slow-note" id="slow-note" hidden><p>응답이 평소보다 늦어지고 있습니다. 잠시만 기다려 주시거나 다시 시도해 주세요.</p>' +
      '<button type="button" class="btn btn-sm" data-action="retry">다시 시도</button></div></div>';
  }
  function errorHTML(msg) {
    return '<div class="game-error" role="alert"><h2>퍼즐 데이터를 불러오지 못했습니다</h2><p>' + esc(msg || '네트워크 연결을 확인하고 다시 불러와 주세요.') + '</p>' +
      '<p class="err-detail">이번 주 스냅샷을 불러오지 못했습니다. 다시 불러오기를 누르면 데이터를 새로 요청합니다.</p>' +
      '<p><button type="button" class="btn btn-primary" data-action="retry">다시 불러오기</button></p></div>';
  }
  function emptyHTML(kind) {
    if (kind === 'graph') {
      return '<div class="game-empty"><h2>이번 주 데이터가 비어 있습니다</h2><p>측정 주가 바뀌는 중일 수 있습니다. 잠시 후 다시 불러와 주세요.</p>' +
        '<p><button type="button" class="btn btn-primary" data-action="retry">다시 불러오기</button></p></div>';
    }
    return '<div class="game-empty"><h2>이번 주에는 열 수 있는 퍼즐이 없습니다</h2><p>측정 주가 바뀌는 중일 수 있습니다. 잠시 후 다시 불러오거나, 직접 경로에서 두 브랜드를 골라 보세요.</p>' +
      '<p><button type="button" class="btn btn-primary" data-action="retry">다시 불러오기</button></p></div>';
  }

  function maxMovesOf(P) { return P.steps + 2; }
  function remainingMoves() { return Math.max(0, maxMovesOf(S.P) - (S.path.length - 1)); }

  // Direct GenRank.com pages for the start and goal words: brand page, field ranking, question.
  function endpointSrcLinks(nodeIdx, otherIdx) {
    var n = M.nodes[nodeIdx];
    var out = { name: n.name, brandUrl: eUrl(n), cat: catName(n.cat), catUrl: catUrl(n.cat), question: null };
    if (otherIdx != null) {
      var ev = edgeEv(nodeIdx, otherIdx);
      if (ev) {
        var A = ev[0] || [], B = ev[1] || [];
        var qi = A.length ? A[0][0] : (B.length ? B[0][0] : null);
        if (qi != null && M.questions[qi]) {
          var qn = M.questions[qi];
          out.question = { text: qn[1], url: qUrl(qn) };
        }
      }
    }
    return out;
  }
  function srcStripHTML(P) {
    var path = P.path || [];
    var s = endpointSrcLinks(P.start, path.length > 1 ? path[1] : null);
    var e = endpointSrcLinks(P.end, path.length > 1 ? path[path.length - 2] : null);
    function row(label, d) {
      return '<div class="src-row"><span class="src-k">' + label + '</span>' +
        '<a class="src-pill src-brand" href="' + esc(d.brandUrl) + '" target="_blank" rel="noopener" title="GenRank.com 브랜드 페이지">' + esc(d.name) + '</a>' +
        '<a class="src-pill" href="' + esc(d.catUrl) + '" target="_blank" rel="noopener" title="GenRank.com 질문 분야 순위">' + esc(d.cat) + ' 순위</a>' +
        (d.question ? '<a class="src-pill src-q" href="' + esc(d.question.url) + '" target="_blank" rel="noopener" title="GenRank.com 질문 페이지">' + esc(d.question.text) + '</a>' : '') +
        '</div>';
    }
    return '<div class="src-strip" aria-label="이 퍼즐이 나온 GenRank.com 페이지">' + row('출발', s) + row('목표', e) +
      '<p class="src-week">출처: GenRank.com / 측정 주 ' + esc(weekText()) + '</p></div>';
  }

  function endpointsHTML(P, curSteps, opts) {
    opts = opts || {};
    var maxMoves = maxMovesOf(P);
    var used = (typeof curSteps === 'number') ? curSteps : 0;
    var remaining = Math.max(0, maxMoves - used);
    var warn = !opts.final && !opts.noWarn && remaining <= 2;
    var wc = warn ? ' is-warn' : '';
    var badge = opts.final ? (opts.finalText || '도착') : ('남은 ' + remaining + '칸');
    return '<div class="game-top">' +
      '<h1 class="game-h1" id="hero-title"><span class="gt-word">' + esc(P.start_name) + '</span>' +
      '<span class="gt-arrow" aria-hidden="true">→</span>' +
      '<span class="gt-word gt-end">' + esc(P.end_name) + '</span></h1>' +
      '<div class="gt-meta">' +
      '<span class="ep-steps' + wc + '" id="ep-progress">' + badge + '</span>' +
      '<span class="ep-optimal" id="ep-optimal">최단 ' + P.steps + '칸</span>' +
      '</div></div>' + srcStripHTML(P);
  }

  function pathbarHTML(P, path) {
    var out = [];
    for (var i = 0; i < path.length; i++) {
      var n = M.nodes[path[i]];
      var cls = 'pchip' + (i === 0 ? ' is-start' : '') + (i === path.length - 1 ? ' is-current' : '');
      out.push('<span class="' + cls + '">' + (i === 0 ? '' : '<span class="pno">' + i + '</span>') + esc(n.name) + '</span>');
      out.push('<span class="parrow" aria-hidden="true">→</span>');
    }
    out.push('<span class="pchip is-end">' + esc(P.end_name) + '</span>');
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

  // honest one-line relation badges from verified data only
  // (same AI answer mention / same source site citation). No industry claims.
  function relBadgesHTML(d) {
    var out = [];
    var dom = (d.b_records[0] && d.b_records[0].domain) || '';
    if (d.kind & 1) {
      out.push('<span class="rel-badge">AI 답변에 함께 언급</span>');
    }
    if (d.kind & 2) {
      out.push('<span class="rel-badge rel-badge-src">같은 출처 사이트 인용 (' + esc(dom) + ')</span>');
    }
    if (!out.length) out.push('<span class="rel-badge">연결 근거</span>');
    return out.join('');
  }

  // clean short excerpt around the first mention (2 lines on mobile, no CSS clipping)
  var EXCERPT_LEN = 48;
  function excerptQuote(text, names, maxLen) {
    text = String(text || '');
    maxLen = maxLen || EXCERPT_LEN;
    if (text.length <= maxLen) return text;
    var low = text.toLowerCase(), idx = -1;
    (names || []).forEach(function (nm) {
      if (!nm) return;
      var i = low.indexOf(String(nm).toLowerCase());
      if (i >= 0 && (idx < 0 || i < idx)) idx = i;
    });
    var start = idx < 0 ? 0 : Math.max(0, idx - 10);
    if (start + maxLen > text.length) start = Math.max(0, text.length - maxLen);
    var end = Math.min(text.length, start + maxLen);
    var piece = text.slice(start, end).replace(/^[\s…]+/, '').replace(/[\s…]+$/, '');
    return (start > 0 ? '…' : '') + piece + (end < text.length ? '…' : '');
  }

  // ---------- full quote dialog (원문 전체 보기) ----------
  var QUOTES = {};
  var QUOTE_SEQ = 0;
  var QMODAL = { lastFocus: null };

  function registerQuote(data) {
    QUOTE_SEQ += 1;
    var id = 'q' + QUOTE_SEQ;
    QUOTES[id] = data;
    return id;
  }
  function quoteModalOpen() {
    var m = document.getElementById('quote-modal');
    return !!(m && !m.hidden);
  }
  function ensureQuoteModal() {
    var ov = document.getElementById('quote-modal');
    if (ov) return ov;
    ov = document.createElement('div');
    ov.id = 'quote-modal';
    ov.className = 'quote-overlay';
    ov.hidden = true;
    ov.innerHTML = '<div class="quote-card" role="dialog" aria-modal="true" aria-labelledby="quote-title" tabindex="-1">' +
      '<div class="quote-head"><p class="quote-kicker" id="quote-title">AI 답변 원문</p>' +
      '<button type="button" class="quote-close" data-action="close-quote" aria-label="원문 닫기">닫기</button></div>' +
      '<div class="quote-body" id="quote-body"></div>' +
      '</div>';
    document.body.appendChild(ov);
    ov.addEventListener('click', function (e) {
      if (e.target === ov) closeQuoteModal();
    });
    return ov;
  }
  function openQuoteModal(id) {
    var data = QUOTES[id];
    if (!data) return;
    var ov = ensureQuoteModal();
    var body = document.getElementById('quote-body');
    var d = data.d || {};
    var names = data.names || [];
    body.innerHTML =
      '<div class="quote-pair">' +
        '<span class="rel-word rel-word-a">' + esc(d.a ? d.a.name : '') + '</span>' +
        '<span class="rel-arrow" aria-hidden="true">→</span>' +
        '<span class="rel-word rel-word-b">' + esc(d.b ? d.b.name : '') + '</span>' +
      '</div>' +
      '<div class="quote-badges rel-badges">' + relBadgesHTML(d) + '</div>' +
      '<p class="quote-meta"><a class="rel-q" href="' + esc(data.qu || '') + '" target="_blank" rel="noopener">' + esc(data.q || '') + '</a>' +
        '<span class="rel-model">' + esc(data.model || '') + '</span></p>' +
      '<div class="quote-scroll"><blockquote class="quote-full">' + highlightQuote(data.text, names) + '</blockquote></div>' +
      relLinksHTML(d) +
      '<div class="quote-actions"><button type="button" class="btn btn-primary btn-sm" data-action="close-quote">닫기</button></div>';
    QMODAL.lastFocus = document.activeElement;
    ov.hidden = false;
    document.body.classList.add('quote-active');
    var card = ov.querySelector('.quote-card');
    if (card) { try { card.focus({ preventScroll: true }); } catch (e) {} }
  }
  function closeQuoteModal() {
    var ov = document.getElementById('quote-modal');
    if (!ov || ov.hidden) return;
    ov.hidden = true;
    document.body.classList.remove('quote-active');
    var lf = QMODAL.lastFocus;
    if (lf && lf.focus && document.contains(lf)) { try { lf.focus({ preventScroll: true }); } catch (e) {} }
    QMODAL.lastFocus = null;
  }
  // excerpt in the card + light button that opens the full scrollable quote
  function relQuoteHTML(fullText, names, opts) {
    opts = opts || {};
    var id = registerQuote({ text: fullText, names: names || [], d: opts.d || null, q: opts.q || '', qu: opts.qu || '', model: opts.model || '' });
    var ex = excerptQuote(fullText, names);
    return '<blockquote class="rel-quote" data-quote-id="' + id + '" role="button" tabindex="0" aria-label="AI 답변 원문 전체 보기">' +
      highlightQuote(ex, names) + '</blockquote>' +
      '<div class="rel-quote-foot"><button type="button" class="rel-quote-open" data-action="open-quote" data-quote-id="' + id + '">원문 전체 보기</button></div>';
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
      '<span class="rel-link-set"><span class="rel-lk-label">GenRank 질문 분야</span><span class="rel-pills">' + cats + '</span></span>' +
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
    var extra = [];

    if (mainA) {
      out.push('<p class="rel-meta"><a class="rel-q" href="' + esc(mainA.qu) + '" target="_blank" rel="noopener">' + esc(mainA.q) + '</a>' +
        '<span class="rel-model">' + esc(mainA.model) + '</span></p>');
      if (mainA.quote) {
        out.push(relQuoteHTML(mainA.quote, [d.a.name, d.b.name], { d: d, q: mainA.q, qu: mainA.qu, model: mainA.model }));
      } else {
        out.push('<p class="rel-note">이 답변에서 두 이름이 함께 언급됐어요.</p>');
      }
      Ar.forEach(function (r) {
        if (r === mainA) return;
        extra.push('<p class="rel-meta rel-meta-extra"><span class="rel-tag">AI 답변에 함께 언급</span>' +
          '<a class="rel-q" href="' + esc(r.qu) + '" target="_blank" rel="noopener">' + esc(r.q) + '</a>' +
          '<span class="rel-model">' + esc(r.model) + '</span></p>');
        if (r.quote) extra.push('<blockquote class="rel-quote rel-quote-extra">' + highlightQuote(r.quote, [d.a.name, d.b.name]) + '</blockquote>');
      });
    } else if (Br.length) {
      out.push('<p class="rel-meta"><a class="rel-q" href="' + esc(Br[0].q1u) + '" target="_blank" rel="noopener">' + esc(Br[0].q1) + '</a>' +
        '<a class="rel-domain" href="' + esc(Br[0].url) + '" target="_blank" rel="noopener nofollow">' + esc(Br[0].domain) + '</a></p>');
      out.push('<p class="rel-note">두 답변이 같은 출처 사이트를 인용했어요.</p>');
    }

    Br.forEach(function (b) {
      extra.push('<div class="rel-src">' +
        '<div class="rel-src-head"><span class="rel-tag">같은 출처 사이트 인용</span>' +
        '<a class="rel-domain" href="' + esc(b.url) + '" target="_blank" rel="noopener nofollow">' + esc(b.domain) + '</a></div>' +
        '<div class="rel-cmp">' +
        '<div class="rel-cmp-row"><span class="rel-cmp-k">질문 1</span><a class="rel-q" href="' + esc(b.q1u) + '" target="_blank" rel="noopener">' + esc(b.q1) + '</a><span class="rel-model">' + esc(b.m1) + '</span></div>' +
        '<div class="rel-cmp-row"><span class="rel-cmp-k">질문 2</span><a class="rel-q" href="' + esc(b.q2u) + '" target="_blank" rel="noopener">' + esc(b.q2) + '</a><span class="rel-model">' + esc(b.m2) + '</span></div>' +
        '</div>' +
        '<p class="rel-src-note">서로 다른 두 질문의 답변이 이 출처를 함께 인용했습니다.</p>' +
        '</div>');
    });

    if (!Ar.length && !Br.length) out.push('<p class="rel-note">근거 기록을 찾지 못했습니다.</p>');
    out.push('<details class="rel-src-details"><summary>출처 링크 보기</summary>' + extra.join('') + relLinksHTML(d) + '</details>');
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

  // ---------- fixed 6-8 choice tiles (no search, no filters, no 더 보기) ----------
  function choicesFor(cur) {
    return selectNeighbors(cur, S.P, S.path, S.distEnd);
  }
  // Field tags only help when the board is actually mixed. When one tag would point straight at
  // the answer (a lone singleton tag on a shortest-path neighbor, or 6+ tiles sharing one tag),
  // hide the tag row for that turn instead of printing an arrow to the answer.
  function tagPlan(cur, chosen, distEnd) {
    var curCat = M.nodes[cur].cat;
    var tags = chosen.map(function (n) { return repCat(curCat, n); });
    var cnt = {}, top = 0, distinct = 0;
    tags.forEach(function (t) {
      cnt[t] = (cnt[t] || 0) + 1;
      if (cnt[t] > top) top = cnt[t];
    });
    for (var k in cnt) { if (Object.prototype.hasOwnProperty.call(cnt, k)) distinct++; }
    var dc = distEnd ? distEnd[cur] : -1;
    var singletonAnswer = false;
    if (distEnd) {
      for (var i = 0; i < chosen.length; i++) {
        if (cnt[tags[i]] === 1 && distEnd[chosen[i]] === dc - 1) { singletonAnswer = true; break; }
      }
    }
    var show = !(top >= 6 || singletonAnswer);
    return { tags: tags, show: show, top: top, distinct: distinct, spoiler: !show };
  }
  function neighborTileHTML(n, cur, disabled, tagIdx, showTag) {
    var nd = M.nodes[n];
    var curCat = (cur != null && M.nodes[cur]) ? M.nodes[cur].cat : nd.cat;
    var tag = (tagIdx != null) ? tagIdx : repCat(curCat, n);
    var cls = 'neighbor' + (n === S.P.end ? ' is-target' : '');
    var dis = disabled ? ' disabled aria-disabled="true"' : '';
    var act = disabled ? '' : ' data-action="pick"';
    return '<button type="button" class="' + cls + '"' + act + ' data-node="' + n + '" data-name="' + esc(nd.name) + '"' + dis + '>' +
      '<span class="nb-name">' + esc(nd.name) + '</span>' +
      (showTag === false ? '' : '<span class="nb-tag">' + esc(shortCat(tag)) + '</span>') + '</button>';
  }
  function renderNvList() {
    if (!S || S.status !== 'playing') return;
    var cur = S.path[S.path.length - 1];
    var list = choicesFor(cur);
    var plan = tagPlan(cur, list, S.distEnd);
    var box = $('#neighbors');
    if (box) {
      box.setAttribute('data-tags', plan.show ? 'shown' : 'hidden');
      box.innerHTML = list.map(function (n, i) { return neighborTileHTML(n, cur, false, plan.tags[i], plan.show); }).join('');
    }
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
    var canUndo = path.length > 1;
    return endpointsHTML(P, path.length - 1) + pathbarHTML(P, path) +
      '<div class="board">' +
      hintBoxHTML() + lastEvHTML() +
      '<div class="board-controls">' +
      '<button type="button" class="link-btn" data-action="undo"' + (canUndo ? '' : ' disabled') + ' aria-label="한 칸 되돌리기">← 뒤로</button>' +
      '<button type="button" class="link-btn" data-action="restart">다시 시작</button>' +
      '<button type="button" class="link-btn" data-action="hint"' + (S.hintUsed ? ' disabled' : '') + '>' + (S.hintUsed ? '힌트 사용함' : '힌트') + '</button>' +
      '<button type="button" class="link-btn link-giveup" data-action="giveup">포기하고 정답 보기</button>' +
      '</div>' +
      '<div class="neighbors" id="neighbors"></div>' +
      '</div>';
  }

  function gameOverHTML() {
    var P = S.P, path = S.path;
    var cur = path[path.length - 1];
    var list = choicesFor(cur);
    var plan = tagPlan(cur, list, S.distEnd);
    var locked = list.map(function (n, i) { return neighborTileHTML(n, cur, true, plan.tags[i], plan.show); }).join('');
    return endpointsHTML(P, path.length - 1) + pathbarHTML(P, path) +
      '<div class="board">' +
      '<div class="gameover" id="gameover" role="alert">' +
      '<span class="gameover-kicker">이동 횟수 소진</span>' +
      '<h3 class="gameover-title">아쉽지만 이동 횟수를 다 썼어요</h3>' +
      '<p class="gameover-sub">최단 ' + P.steps + '칸 경로를 다시 떠올려 보거나, 최단 경로를 확인해 보세요.</p>' +
      '<div class="gameover-actions">' +
      '<button type="button" class="btn btn-primary" data-action="restart">다시 도전하기</button>' +
      '<button type="button" class="btn" data-action="show-optimal">최단 경로 보기</button>' +
      '</div></div>' +
      lastEvHTML() +
      nextActionsHTML(P, path, P.path || path) +
      '<div class="neighbors neighbors-locked" id="neighbors" data-tags="' + (plan.show ? 'shown' : 'hidden') + '" aria-disabled="true">' + locked + '</div>' +
      '</div>';
  }

  function shareUrl() {
    var P = S.P;
    if (P.free) {
      return SITE + 'custom/index.html?from=' + encodeURIComponent(P.start_slug) + '&to=' + encodeURIComponent(P.end_slug);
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
    var head = P.free ? 'AI 꼬리물기 / 직접 경로' : 'AI 꼬리물기 #' + puzzleNumber(P);
    return head + ' / ' + P.start_name + '→' + P.end_name + ' ' + steps + '/' + P.steps + '칸\n' + names + '\n' + shareUrl();
  }

  function nextPuzzle(P) {
    var list = CORE.puzzles.puzzles;
    if (P.free) return firstPuzzle(CORE.puzzles);
    var i = list.findIndex(function (x) { return x.id === P.id; });
    return list[(i + 1) % list.length];
  }

  // ---------- next actions (result screen: what to do right after the puzzle) ----------
  function edgeQuestions(path) {
    var qSeen = {}, out = [];
    function addQ(qn) {
      if (!qn || !qn[0]) return;
      var u = qUrl(qn);
      if (qSeen[u]) return;
      qSeen[u] = true;
      out.push({ text: qn[1], url: u });
    }
    for (var i = 0; i < path.length - 1; i++) {
      var ev = edgeEv(path[i], path[i + 1]);
      if (!ev) continue;
      var A = ev[0] || [], B = ev[1] || [];
      if (A.length) addQ(M.questions[A[0][0]]);
      if (B.length) { addQ(M.questions[B[0][0]]); addQ(M.questions[B[0][2]]); }
    }
    return out;
  }
  function pathCompareHTML(P, myPath, optPath, stateLabel) {
    var mySteps = myPath.length - 1;
    var optSteps = optPath.length - 1;
    function names(p) { return p.map(function (i) { return M.nodes[i].name; }).join(' → '); }
    var same = myPath.join(',') === optPath.join(',');
    var myBadge = (mySteps === 0 ? '이동 없음' : mySteps + '칸') + (stateLabel ? ' / ' + stateLabel : '');
    return '<div class="path-compare">' +
      '<div class="pc-row is-mine"><div class="pc-head"><span class="pc-k">내가 찾은 경로</span><span class="pc-v">' + esc(myBadge) + '</span></div>' +
      '<div class="pc-path">' + esc(names(myPath)) + '</div></div>' +
      '<div class="pc-row is-opt"><div class="pc-head"><span class="pc-k">AI 최단 경로</span><span class="pc-v">' + optSteps + '칸</span></div>' +
      '<div class="pc-path">' + esc(names(optPath)) + '</div></div>' +
      (same ? '<p class="pc-note">내가 찾은 경로가 AI 최단 경로와 같습니다.</p>' : '') +
      '</div>';
  }
  // v8: step-by-step comparison — each hop of my path next to the optimal hop, with brand links
  function stepCompareHTML(myPath, optPath) {
    var n = Math.max(myPath.length - 1, optPath.length - 1);
    var rows = [];
    function nodeLink(i) {
      if (i == null) return '<span class="ns-none">없음</span>';
      var nd = M.nodes[i];
      return '<a class="ns-word" href="' + esc(eUrl(nd)) + '" target="_blank" rel="noopener" title="GenRank.com 브랜드 페이지">' + esc(nd.name) + '</a>';
    }
    function stepCells(p, k) {
      var a = p[k], b = p[k + 1];
      if (a == null || b == null) return '<span class="ns-none">경로 없음</span>';
      return nodeLink(a) + '<span class="ns-arrow" aria-hidden="true">→</span>' + nodeLink(b);
    }
    for (var k = 0; k < n; k++) {
      var ma = myPath[k], mb = myPath[k + 1], oa = optPath[k], ob = optPath[k + 1];
      var same = (ma === oa && mb === ob);
      rows.push('<li class="na-step' + (same ? ' is-same' : ' is-diff') + '" data-step="' + (k + 1) + '">' +
        '<span class="step-no">' + (k + 1) + '칸</span>' +
        '<div class="ns-cols">' +
        '<div class="ns-col ns-mine"><span class="ns-k">내 경로</span>' + stepCells(myPath, k) + '</div>' +
        '<div class="ns-col ns-opt"><span class="ns-k">AI 최단</span>' + stepCells(optPath, k) + '</div>' +
        '<span class="ns-flag">' + (same ? '같음' : '다름') + '</span>' +
        '</div></li>');
    }
    return '<ol class="na-steps" aria-label="단계별 경로 비교">' + rows.join('') + '</ol>';
  }
  function nextActionsHTML(P, myPath, optPath) {
    var opt = optPath || P.path || myPath;
    var nodeOrder = [], seenN = {};
    function addNode(i) { if (!seenN[i]) { seenN[i] = true; nodeOrder.push(i); } }
    myPath.forEach(addNode); opt.forEach(addNode);
    var startNode = M.nodes[P.start];
    var startBrandHref = BASE + 'brand/' + encodeURIComponent(startNode.slug || startNode.name) + '/';
    var brandItems = nodeOrder.map(function (i) {
      var n = M.nodes[i];
      return '<li class="na-brand-item"><a class="na-brand" href="' + esc(eUrl(n)) + '" target="_blank" rel="noopener" title="GenRank.com 브랜드 페이지">' + esc(n.name) + '</a>' +
        '<a class="na-cat" href="' + esc(catUrl(n.cat)) + '" target="_blank" rel="noopener" title="GenRank.com 질문 분야 순위">' + esc(shortCat(n.cat)) + ' 순위</a>' +
        '<a class="na-brand-page" href="' + esc(BASE + 'brand/' + encodeURIComponent(n.slug || n.name) + '/') + '" title="이 사이트 브랜드 페이지">브랜드 페이지</a></li>';
    }).join('');
    var altCards = altGoals(P.start, P.end, 2);
    var altHTML = '<div class="na-block" id="na-alt-block"><p class="na-k">같은 출발에서 다른 도착 브랜드로 이어 풀기</p>' +
      '<div class="na-alt-goals">' +
      '<a class="btn btn-sm na-start-page" id="na-start-brand-page" href="' + esc(startBrandHref) + '">출발 ' + esc(P.start_name) + ' 브랜드 페이지</a>' +
      altCards.map(function (c) {
        return '<button type="button" class="btn btn-sm na-alt-btn" data-action="alt-goal" data-start="' + P.start + '" data-node="' + c.node + '">' +
          esc(M.nodes[c.node].name) + '까지 ' + c.dist + '칸 풀기</button>';
      }).join('') +
      '</div></div>';
    var qSeen = {}, qs = [];
    function collect(path) {
      edgeQuestions(path).forEach(function (q) { if (!qSeen[q.url]) { qSeen[q.url] = true; qs.push(q); } });
    }
    collect(myPath); collect(opt);
    var qItems = qs.map(function (q) {
      return '<li><a class="na-q" href="' + esc(q.url) + '" target="_blank" rel="noopener">' + esc(q.text) + '</a></li>';
    }).join('');
    var lastNode = myPath[myPath.length - 1];
    var stateLabel = (lastNode === P.end) ? '도착' : '도착 못 함';
    var factsHref = (PAGE === 'home') ? '#connections' : (BASE + 'index.html#connections');
    return '<section class="next-actions" id="next-actions" aria-labelledby="next-actions-title">' +
      '<div class="na-head"><h3 class="na-title" id="next-actions-title">다음 할 일</h3>' +
      '<button type="button" class="btn btn-sm na-share-btn" data-action="copy-result">' + (P.free ? '결과 복사 (공유)' : '오늘의 퍼즐 결과 복사') + '</button></div>' +
      '<div class="na-block"><p class="na-k">경유한 브랜드, GenRank.com과 브랜드 페이지에서 비교하기</p>' +
      '<ul class="na-brands">' + brandItems + '</ul></div>' +
      altHTML +
      '<div class="na-block"><p class="na-k">내가 찾은 경로 vs AI 최단 경로</p>' + pathCompareHTML(P, myPath, opt, stateLabel) +
      '<p class="na-sub">단계별 비교 (단어를 누르면 GenRank.com 브랜드 페이지)</p>' + stepCompareHTML(myPath, opt) +
      (qItems ? '<p class="na-sub">경로의 각 질문 원문 열기</p><ul class="na-questions">' + qItems + '</ul>' : '') +
      '</div>' +
      '<div class="na-block na-actions-block"><div class="na-actions">' +
      '<button type="button" class="btn btn-primary btn-sm" id="na-next-btn" data-action="next">' + (P.free ? '오늘의 퍼즐 풀기' : '다음 퍼즐 바로 풀기') + '</button>' +
      '<a class="btn btn-sm btn-quiet" id="na-facts-link" href="' + esc(factsHref) + '" data-action="scroll-facts">사실 근거 보러 가기</a>' +
      '</div></div>' +
      '</section>';
  }

  function resultHTML() {
    var P = S.P, path = S.path, won = S.status === 'won';
    var steps = path.length - 1, optimal = P.steps;
    var myPath = path;
    var optPath = P.path || path;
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
      esc((won ? path : optPath).map(function (i) { return M.nodes[i].name; }).join(' → ')) + '</p>' +
      badge +
      '</div>' +
      '<div class="result-share">' +
      '<button type="button" class="btn btn-primary btn-sm" data-action="copy-result">결과 복사 (공유)</button>' +
      '<button type="button" class="btn btn-sm" data-action="copy-link">링크 복사</button>' +
      '</div></div>';

    var evNote = (!EVID) ? '<p class="result-note">연결 근거를 불러오지 못했습니다. <button type="button" class="btn btn-sm" data-action="retry-evidence">근거 다시 불러오기</button></p>' : '';
    var mainSteps = stepsHTML(won ? path : optPath);
    var nextActions = nextActionsHTML(P, myPath, optPath);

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

    return endpointsHTML(P, path.length - 1, { final: true, finalText: won ? '도착' : '정답' }) + '<div class="result">' + head + nextActions + evNote + mainSteps + alt +
      '<div class="copy-text" id="copy-text">' + esc(resultText()) + '</div>' + actions + '</div>';
  }

  function renderGame() {
    var el = $('#game');
    if (!el) return;
    if (S.status === 'playing') {
      el.innerHTML = playingHTML();
      renderNvList();
    } else if (S.status === 'over') {
      el.innerHTML = gameOverHTML();
    } else {
      el.innerHTML = resultHTML();
    }
    // on narrow phones the intro lines and the GenRank source strip fold away once play starts
    // so the relation card and all 8 choices stay on the first screen
    document.body.classList.toggle('is-playing', !!(S && S.status === 'playing' && S.path.length > 1));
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
    markAttemptDay();
    S.path.push(n);
    if (n === S.P.end) {
      S.status = 'won';
      saveWin(S.P, S.path.length - 1);
      loadEvidenceAndRender();
      updateDailyBar(CORE ? CORE.puzzles : null);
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
    renderGame();
  }
  function restartGame() {
    if (!S) return;
    S.path = [S.P.start];
    S.status = 'playing';
    S.hintUsed = false;
    S.hint = null;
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

  // ---------- free mode / custom path (내 브랜드 경로 확인하기) ----------
  function catIdxByKey(key) {
    for (var i = 0; i < M.cats.length; i++) if (M.cats[i][0] === key) return i;
    return -1;
  }
  function resolveSlug(s) {
    for (var i = 0; i < M.nodes.length; i++) {
      if (M.nodes[i].slug === s || M.nodes[i].name === s) return i;
    }
    return -1;
  }
  function nodeInFreeCat(i) {
    if (!FREE.catKey) return true;
    var ci = catIdxByKey(FREE.catKey);
    if (ci < 0) return true;
    return (M.nodes[i].cats || []).indexOf(ci) !== -1;
  }
  function customBuilderHTML() {
    var cats = (M && M.cats) ? M.cats : [];
    var opts = '<option value="">전체 분야 (' + cats.length + '개)</option>' + cats.map(function (c) {
      return '<option value="' + esc(c[0]) + '">' + esc(c[1]) + '</option>';
    }).join('');
    return '<div class="cp-form" id="cp-form" role="group" aria-label="출발 브랜드와 도착 브랜드 고르기">' +
      '<div class="free-fields">' +
      '<div class="fp-field"><label for="fp-from">출발 브랜드</label><input id="fp-from" type="text" autocomplete="off" placeholder="예: 하나은행" aria-describedby="fp-msg"><div class="fp-suggest" id="fp-from-list" hidden></div></div>' +
      '<div class="fp-field"><label for="fp-to">도착 브랜드</label><input id="fp-to" type="text" autocomplete="off" placeholder="예: DB손해보험" aria-describedby="fp-msg"><div class="fp-suggest" id="fp-to-list" hidden></div></div>' +
      '<button type="button" class="btn btn-primary" id="fp-go" data-action="fp-start">경로 확인하고 한 판 풀기</button>' +
      '</div>' +
      '<div class="cp-filters">' +
      '<div class="cp-cat-field"><label for="fp-cat">분야로 좁히기</label><select id="fp-cat">' + opts + '</select></div>' +
      '<button type="button" class="btn btn-sm" data-action="fp-random">아무 두 브랜드</button>' +
      '</div>' +
      '</div>' +
      '<div class="free-msg" id="fp-msg" role="status"></div>' +
      '<div class="cp-quick" id="fp-quick" aria-label="빠른 선택"></div>' +
      '<div class="cp-result" id="fp-result" hidden></div>';
  }
  function openFreePanel() {
    var sec = document.getElementById('custom-path');
    if (sec) {
      try { sec.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) { sec.scrollIntoView(); }
      var f0 = document.getElementById('fp-from');
      if (f0) setTimeout(function () { try { f0.focus({ preventScroll: true }); } catch (e) { f0.focus(); } }, 320);
      return;
    }
    var panel = $('#free-panel');
    if (!panel) {
      panel = document.createElement('div');
      panel.id = 'free-panel';
      panel.className = 'free-panel cp-panel';
      panel.innerHTML = '<h3>내 브랜드 경로 확인하기</h3>' +
        '<p>이번 주 그래프에서 출발 브랜드와 도착 브랜드를 골라 최단 경로 퍼즐을 바로 열어 볼 수 있습니다. 이름을 입력하면 추천 목록이 나옵니다.</p>' +
        customBuilderHTML();
      var g = $('#game');
      g.parentNode.insertBefore(panel, g.nextSibling);
    }
    panel.hidden = false;
    bindCustomBuilder();
    try { panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } catch (e) {}
  }
  function bindCustomBuilder() {
    if (!$('#fp-from')) return;
    bindFreeField('fp-from', 'fp-from-list', 'from');
    bindFreeField('fp-to', 'fp-to-list', 'to');
    var catSel = $('#fp-cat');
    if (catSel) {
      catSel.value = FREE.catKey || '';
      if (catSel.getAttribute('data-bound') !== '1') {
        catSel.setAttribute('data-bound', '1');
        catSel.addEventListener('change', function () {
          FREE.catKey = catSel.value;
          FREE.from = null; FREE.to = null;
          var f = $('#fp-from'), t = $('#fp-to');
          if (f) f.value = '';
          if (t) t.value = '';
          var l1 = $('#fp-from-list'), l2 = $('#fp-to-list');
          if (l1) { l1.hidden = true; l1.innerHTML = ''; }
          if (l2) { l2.hidden = true; l2.innerHTML = ''; }
          var msg = $('#fp-msg'); if (msg) msg.textContent = '';
          var res = $('#fp-result'); if (res) { res.hidden = true; res.innerHTML = ''; }
          renderQuickChips();
        });
      }
    }
    renderQuickChips();
  }
  function renderQuickChips() {
    var box = $('#fp-quick');
    if (!box || !M) return;
    var ci = FREE.catKey ? catIdxByKey(FREE.catKey) : -1;
    var pool = [], i, seen = {};
    if (ci >= 0) {
      for (i = 0; i < M.nodes.length; i++) if ((M.nodes[i].cats || []).indexOf(ci) !== -1) pool.push(i);
      pool.sort(function (a, b) {
        var ra = M.nodes[a].rank == null ? 999 : M.nodes[a].rank, rb = M.nodes[b].rank == null ? 999 : M.nodes[b].rank;
        return (ra - rb) || (M.nodes[b].mentions - M.nodes[a].mentions) || cmpName(M.nodes[a].name, M.nodes[b].name);
      });
    } else {
      var pz = (CORE && CORE.puzzles && CORE.puzzles.puzzles && CORE.puzzles.puzzles[0]) || null;
      if (pz) [pz.start, pz.end].forEach(function (x) { if (!seen[x]) { seen[x] = 1; pool.push(x); } });
      var order = [];
      for (i = 0; i < M.nodes.length; i++) order.push(i);
      order.sort(function (a, b) {
        return (M.nodes[b].mentions - M.nodes[a].mentions) || (M.adj[b].length - M.adj[a].length) || cmpName(M.nodes[a].name, M.nodes[b].name);
      });
      for (i = 0; i < order.length && pool.length < 10; i++) {
        var nm = M.nodes[order[i]].name;
        if (!seen[order[i]] && nm.length <= 14 && nm.indexOf('(') === -1) { seen[order[i]] = 1; pool.push(order[i]); }
      }
    }
    pool = pool.slice(0, 10);
    box.innerHTML = '<span class="cq-k">' + (ci >= 0 ? esc(catName(ci)) + ' 분야 빠른 선택' : '빠른 선택') + '</span>' +
      pool.map(function (idx) {
        return '<button type="button" class="chip chip-btn" data-action="fp-chip" data-node="' + idx + '">' + esc(M.nodes[idx].name) + '</button>';
      }).join('');
  }
  function applyFreeChip(idx) {
    if (isNaN(idx) || !M.nodes[idx]) return;
    var f = $('#fp-from'), t = $('#fp-to');
    if (!f || !t) return;
    if (FREE.from == null && !f.value.trim()) { f.value = M.nodes[idx].name; FREE.from = idx; }
    else if (FREE.to == null && !t.value.trim()) { t.value = M.nodes[idx].name; FREE.to = idx; }
    else { t.value = M.nodes[idx].name; FREE.to = idx; }
    var msg = $('#fp-msg'); if (msg) msg.textContent = '';
  }
  function bindFreeField(inputId, listId, which) {
    var input = document.getElementById(inputId), list = document.getElementById(listId);
    if (!input || !list || input.getAttribute('data-bound') === '1') return;
    input.setAttribute('data-bound', '1');
    function update() {
      var q = norm(input.value);
      FREE[which] = null;
      if (!q) { list.hidden = true; list.innerHTML = ''; return; }
      var hits = [];
      for (var i = 0; i < M.nodes.length; i++) {
        if (!nodeInFreeCat(i)) continue;
        if (norm(M.nodes[i].name).indexOf(q) !== -1) {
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
      if (!hits.length) {
        list.innerHTML = '<p class="s-empty">' + esc('"' + input.value.trim() + '"에 맞는 브랜드를 찾지 못했습니다. ' + (FREE.catKey ? '분야를 전체 분야로 바꾸거나 ' : '') + '다른 이름을 넣어 보세요.') + '</p>';
        list.hidden = false;
        return;
      }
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
          var q = norm(input.value), best = -1;
          for (var i = 0; i < M.nodes.length; i++) {
            if (!nodeInFreeCat(i)) continue;
            if (norm(M.nodes[i].name) === q) { best = i; break; }
          }
          if (best >= 0) { FREE[which] = best; list.hidden = true; }
        }
        if (FREE.from != null && FREE.to != null) startFreeFromInputs();
      }
    });
  }
  function freeNodeFor(inputId, which) {
    if (which === 'from' && FREE.from != null) return FREE.from;
    if (which === 'to' && FREE.to != null) return FREE.to;
    var input = document.getElementById(inputId);
    if (!input || !input.value.trim()) return null;
    var v = norm(input.value);
    for (var i = 0; i < M.nodes.length; i++) {
      if (!nodeInFreeCat(i)) continue;
      if (norm(M.nodes[i].name) === v || norm(M.nodes[i].slug || '') === v) return i;
    }
    return null;
  }
  function freeNodeOutsideCat(inputId) {
    var input = document.getElementById(inputId);
    if (!input || !input.value.trim()) return -1;
    var v = norm(input.value);
    for (var i = 0; i < M.nodes.length; i++) {
      if (norm(M.nodes[i].name) === v || norm(M.nodes[i].slug || '') === v) return i;
    }
    return -1;
  }
  function startFreeFromInputs() {
    var msg = $('#fp-msg'), res = $('#fp-result');
    if (msg) msg.textContent = '';
    if (res) { res.hidden = true; res.innerHTML = ''; }
    var a = freeNodeFor('fp-from', 'from'), b = freeNodeFor('fp-to', 'to');
    if (a == null || b == null) {
      if (FREE.catKey && (a == null ? freeNodeOutsideCat('fp-from') : freeNodeOutsideCat('fp-to')) >= 0) {
        if (msg) msg.textContent = '선택한 분야에 없는 브랜드입니다. 분야를 전체 분야로 바꾸거나 다른 브랜드를 골라 주세요.';
      } else if (msg) {
        msg.textContent = '목록에서 출발 브랜드와 도착 브랜드를 골라 주세요.';
      }
      return;
    }
    if (a === b) { if (msg) msg.textContent = '같은 브랜드입니다. 다른 브랜드를 골라 주세요.'; return; }
    var dist = bfsFrom(b);
    var d = dist[a];
    if (d >= 1) {
      FREE.from = a; FREE.to = b;
      var fi = $('#fp-from'), ti = $('#fp-to');
      if (fi) fi.value = M.nodes[a].name;
      if (ti) ti.value = M.nodes[b].name;
      startFreeGame(a, b, d);
      return;
    }
    showUnreachable(a, b);
  }
  function nearestHub(idx) {
    var dist = bfsFrom(idx);
    var passes = [[2, 15], [1, 10], [1, 1]];
    for (var p = 0; p < passes.length; p++) {
      var minD = passes[p][0], minDeg = passes[p][1], best = null;
      for (var i = 0; i < M.nodes.length; i++) {
        if (i === idx) continue;
        var d = dist[i];
        if (d < minD || d > 4) continue;
        var dg = M.adj[i].length;
        if (dg < minDeg) continue;
        if (!best || d < best.dist || (d === best.dist && dg > best.deg) ||
            (d === best.dist && dg === best.deg && M.nodes[i].mentions > M.nodes[best.node].mentions)) {
          best = { node: i, dist: d, deg: dg };
        }
      }
      if (best) return best;
    }
    return null;
  }
  function altGoals(startIdx, excludeIdx, limit) {
    var dist = bfsFrom(startIdx);
    var startCats = M.nodes[startIdx].cats || [];
    var cands = [];
    for (var i = 0; i < M.nodes.length; i++) {
      if (i === startIdx || i === excludeIdx) continue;
      var d = dist[i];
      if (d < 2 || d > 4) continue;
      var nd = M.nodes[i];
      if (nd.mentions < 2 || nd.name.length < 2 || nd.name.length > 16 || nd.name.indexOf('(') !== -1) continue;
      var shared = (nd.cats || []).some(function (c) { return startCats.indexOf(c) !== -1; });
      if (shared) continue;
      cands.push({ node: i, dist: d, mentions: nd.mentions });
    }
    cands.sort(function (a, b) {
      return (b.mentions - a.mentions) || (a.dist - b.dist) || cmpName(M.nodes[a.node].name, M.nodes[b.node].name);
    });
    return cands.slice(0, limit);
  }
  function showUnreachable(a, b) {
    var msg = $('#fp-msg'), res = $('#fp-result');
    var A = M.nodes[a], B = M.nodes[b];
    if (msg) msg.textContent = josa(A.name, '과', '와') + ' ' + josa(B.name, '은', '는') + ' 이번 주 데이터에서 이어지지 않습니다. 가장 가까운 허브 브랜드와 대안 경로를 찾았습니다.';
    if (!res) return;
    var hubA = nearestHub(a), hubB = nearestHub(b), alts = altGoals(a, b, 2);
    var btns = [], seen = {};
    function addBtn(from, to, d, label) {
      var k = from + '-' + to;
      if (from === to || seen[k] || !(d >= 1)) return;
      seen[k] = 1;
      btns.push('<button type="button" class="btn btn-sm cp-alt-btn" data-action="fp-alt" data-from="' + from + '" data-to="' + to + '">' + esc(label) + '</button>');
    }
    if (hubA) addBtn(a, hubA.node, hubA.dist, A.name + ' → ' + M.nodes[hubA.node].name + ' (' + hubA.dist + '칸) 풀기');
    if (hubB) addBtn(hubB.node, b, hubB.dist, M.nodes[hubB.node].name + ' → ' + B.name + ' (' + hubB.dist + '칸) 풀기');
    alts.forEach(function (c) { addBtn(a, c.node, c.dist, A.name + ' → ' + M.nodes[c.node].name + ' (' + c.dist + '칸) 풀기'); });
    var hubsTxt = '';
    if (hubA) hubsTxt += A.name + ' 쪽 가까운 허브는 ' + M.nodes[hubA.node].name + '(' + hubA.dist + '칸)';
    if (hubB) hubsTxt += (hubsTxt ? ', ' : '') + B.name + ' 쪽 가까운 허브는 ' + M.nodes[hubB.node].name + '(' + hubB.dist + '칸)';
    res.innerHTML =
      '<div class="cp-alt" id="fp-alt">' +
      '<p class="cp-alt-lead">' + esc(josa(A.name, '과', '와') + ' ' + josa(B.name, '은', '는') + ' 이번 주 데이터에서 한 연결망 안에 없습니다.') + (hubsTxt ? ' ' + esc(hubsTxt + '입니다.') : '') + ' 대신 이 경로로 이어 볼 수 있습니다.</p>' +
      (btns.length ? '<div class="cp-alt-list">' + btns.join('') + '</div>' : '<p class="cp-alt-lead">대신 다른 브랜드를 골라 보세요.</p>') +
      '<p class="cp-alt-links"><a href="' + BASE + 'brand/' + encodeURIComponent(A.slug || A.name) + '/">' + esc(A.name) + ' 브랜드 페이지</a>' +
      '<span class="sep">/</span><a href="' + BASE + 'brand/' + encodeURIComponent(B.slug || B.name) + '/">' + esc(B.name) + ' 브랜드 페이지</a></p>' +
      '</div>';
    res.hidden = false;
    try { res.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } catch (e) {}
  }
  function prefillCustomForm(params) {
    if (!params) return;
    var catKey = params.get('cat');
    if (catKey) {
      var ci = catIdxByKey(catKey);
      if (ci >= 0) { FREE.catKey = M.cats[ci][0]; var sel = $('#fp-cat'); if (sel) sel.value = FREE.catKey; }
    }
    var fromSlug = params.get('from'), toSlug = params.get('to');
    if (fromSlug) { var a = resolveSlug(fromSlug); if (a >= 0) { FREE.from = a; var fi = $('#fp-from'); if (fi) fi.value = M.nodes[a].name; } }
    if (toSlug) { var b = resolveSlug(toSlug); if (b >= 0) { FREE.to = b; var ti = $('#fp-to'); if (ti) ti.value = M.nodes[b].name; } }
    renderQuickChips();
  }
  function startFreeGame(a, b, d) {
    var A = M.nodes[a], B = M.nodes[b];
    var P = {
      id: 'free', free: true, start: a, end: b, steps: d,
      start_name: A.name, end_name: B.name,
      start_slug: A.slug || A.name, end_slug: B.slug || B.name,
      start_cat: A.cat, end_cat: B.cat
    };
    if ((PAGE === 'home' || PAGE === 'custom') && window.history && history.replaceState) {
      try { history.replaceState(null, '', '?from=' + encodeURIComponent(P.start_slug) + '&to=' + encodeURIComponent(P.end_slug)); } catch (e) {}
    }
    startGame(P, 'free');
  }
  function randomFreePair() {
    var msg = $('#fp-msg');
    var pool = [];
    for (var i = 0; i < M.nodes.length; i++) {
      var n = M.nodes[i];
      if (!nodeInFreeCat(i)) continue;
      if (n.mentions >= 2 && n.name.length >= 2 && n.name.length <= 14 && n.name.indexOf('(') === -1 && M.adj[i].length >= 3) pool.push(i);
    }
    if (!pool.length) { for (var j = 0; j < M.nodes.length; j++) if (nodeInFreeCat(j)) pool.push(j); }
    var requireDiff = !FREE.catKey;
    for (var t = 0; t < 60; t++) {
      var s = pool[Math.floor(Math.random() * pool.length)];
      var dist = bfsFrom(s);
      var ends = [];
      for (var k = 0; k < M.nodes.length; k++) {
        var d = dist[k];
        if (d >= 3 && d <= 4 && pool.indexOf(k) !== -1) {
          var shared = M.nodes[k].cats.some(function (c) { return M.nodes[s].cats.indexOf(c) !== -1; });
          if (!requireDiff || !shared) ends.push(k);
        }
      }
      if (ends.length) {
        var e = ends[Math.floor(Math.random() * ends.length)];
        FREE.from = s; FREE.to = e;
        var fi = $('#fp-from'), ti = $('#fp-to');
        if (fi) fi.value = M.nodes[s].name;
        if (ti) ti.value = M.nodes[e].name;
        if (msg) msg.textContent = '';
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
      distEnd: bfsFrom(P.end), mode: mode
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
          '<span class="tut-name">' + esc(nd.name) + '</span><span class="tut-cat">' + (isGoal ? '목표' : esc(shortCatName(nd.cat))) + '</span></button>';
      }).join('');
    }
    if (backBtn) backBtn.hidden = TUTS.path.length <= 1;
    if (msg) {
      if (cur === TUTD.start) {
        var opts = TUTD.adj[String(TUTD.start)] || [];
        msg.textContent = '이웃 ' + opts.length + '개 중 하나를 눌러 관계를 확인해 보세요.';
      } else if (cur === goal) {
        msg.textContent = '';
      } else if ((TUTD.adj[String(cur)] || []).indexOf(goal) !== -1) {
        msg.textContent = '목표 ' + nodes[String(goal)].name + '가 바로 이웃입니다. 눌러서 도착해 보세요.';
      } else {
        msg.textContent = '실제로 이어지는 이웃이에요. 뒤로를 눌러 다른 이웃도 눌러 보세요.';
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
      if (e.key !== 'Escape') return;
      if (quoteModalOpen()) { closeQuoteModal(); return; }
      if (!ov.hidden) closeTutorial(true);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var el = document.activeElement;
      if (el && el.tagName === 'BLOCKQUOTE' && el.hasAttribute('data-quote-id')) {
        e.preventDefault();
        openQuoteModal(el.getAttribute('data-quote-id'));
      }
    });
    if (!tutorialSeen()) openTutorial(true);
  }

  // ---------- events (delegated) ----------
  document.addEventListener('click', function (e) {
    // close free-mode suggestion lists when clicking outside a field
    if (!(e.target.closest && e.target.closest('.fp-field'))) {
      $$('.fp-suggest').forEach(function (l) { l.hidden = true; });
    }
    var qb = e.target.closest ? e.target.closest('blockquote.rel-quote[data-quote-id]') : null;
    if (qb) { openQuoteModal(qb.getAttribute('data-quote-id')); return; }
    var t = e.target.closest ? e.target.closest('[data-action]') : null;
    if (!t) return;
    var act = t.getAttribute('data-action');
    if (act === 'open-quote') { openQuoteModal(t.getAttribute('data-quote-id')); return; }
    if (act === 'close-quote') { closeQuoteModal(); return; }
    if (act === 'open-tutorial') { openTutorial(false); return; }
    if (act === 'retry') { initGame(); return; }
    if (act === 'retry-evidence') { ensureEvidence().then(function () { renderGame(); }, function () { renderGame(); }); return; }
    if (act === 'scroll-facts') {
      var conn = document.getElementById('connections');
      if (conn) {
        e.preventDefault();
        try { conn.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (err) { conn.scrollIntoView(); }
      }
      return;
    }
    if (act === 'open-custom') {
      e.preventDefault();
      var cpSec = document.getElementById('custom-path');
      if (cpSec) { try { cpSec.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (err) { cpSec.scrollIntoView(); } }
      var cpFrom = document.getElementById('fp-from');
      if (cpFrom) setTimeout(function () { try { cpFrom.focus({ preventScroll: true }); } catch (err) { cpFrom.focus(); } }, 320);
      return;
    }
    if (act === 'fp-chip') { applyFreeChip(parseInt(t.getAttribute('data-node'), 10)); return; }
    if (act === 'random-puzzle') { return; }
    if (act === 'fp-start') { if (M) startFreeFromInputs(); return; }
    if (act === 'fp-random') { if (M) randomFreePair(); return; }
    if (act === 'fp-alt') {
      var fa = parseInt(t.getAttribute('data-from'), 10), fb = parseInt(t.getAttribute('data-to'), 10);
      if (M && !isNaN(fa) && !isNaN(fb) && fa !== fb) {
        var fd = bfsFrom(fb)[fa];
        if (fd >= 1) {
          FREE.from = fa; FREE.to = fb;
          var ffi = $('#fp-from'), fti = $('#fp-to');
          if (ffi) ffi.value = M.nodes[fa].name;
          if (fti) fti.value = M.nodes[fb].name;
          startFreeGame(fa, fb, fd);
        }
      }
      return;
    }
    if (!S) return;
    if (act === 'pick') {
      var n = parseInt(t.getAttribute('data-node'), 10);
      if (!isNaN(n)) pickNeighbor(n);
    } else if (act === 'undo') { undo(); }
    else if (act === 'hint') { hint(); }
    else if (act === 'giveup') { giveup(); }
    else if (act === 'restart') { restartGame(); }
    else if (act === 'show-optimal') { showOptimal(); }
    else if (act === 'next') {
      var np = nextPuzzle(S.P);
      if (np) window.location.href = BASE + 'puzzles/' + np.id + '/';
    }
    else if (act === 'free') { openFreePanel(); }
    else if (act === 'alt-goal') {
      var ast = parseInt(t.getAttribute('data-start'), 10), aen = parseInt(t.getAttribute('data-node'), 10);
      if (!isNaN(ast) && !isNaN(aen) && ast !== aen) {
        var ad = bfsFrom(aen)[ast];
        if (ad >= 1) startFreeGame(ast, aen, ad);
      }
    }
    else if (act === 'copy-result') {
      copyToClipboard(resultText()).then(function (ok) { flash(t, ok ? '복사했습니다' : '복사 실패'); });
    }
    else if (act === 'copy-link') {
      copyToClipboard(shareUrl()).then(function (ok) { flash(t, ok ? '복사했습니다' : '복사 실패'); });
    }
  });

  // ---------- init ----------
  function initGame() {
    var el = $('#game');
    if (!el) return;
    el.innerHTML = loadingHTML();
    var slowTimer = setTimeout(function () {
      var g = $('#game');
      if (!g || !g.querySelector('.game-loading')) return;
      var note = g.querySelector('#slow-note');
      if (note) note.hidden = false;
      var t = g.querySelector('#loading-text');
      if (t) t.textContent = '응답이 평소보다 늦어지고 있습니다. 잠시만 기다려 주세요…';
    }, 7000);
    function stopSlow() { clearTimeout(slowTimer); }
    loadCore().then(function (core) {
      stopSlow();
      var g = core.graph || {};
      if (!g.nodes || !g.nodes.length) { CORE = null; el.innerHTML = emptyHTML('graph'); return; }
      M = buildModel(g);
      var puzzles = core.puzzles || {};
      var params = new URLSearchParams(window.location.search);
      if ($('#fp-from')) {
        bindCustomBuilder();
        prefillCustomForm(params);
      }
      if (!puzzles.puzzles || !puzzles.puzzles.length) { CORE = null; el.innerHTML = emptyHTML('puzzles'); return; }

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
          '<p><a class="btn btn-primary" href="' + BASE + 'index.html">오늘의 퍼즐로 돌아가기</a> ' +
          '<a class="btn" href="' + BASE + 'custom/index.html">직접 경로에서 다시 고르기</a></p></div>';
        return;
      }

      if (PAGE === 'custom') {
        el.innerHTML = '<div class="cp-placeholder"><h2>여기에 퍼즐이 열립니다</h2>' +
          '<p>위에서 출발 브랜드와 도착 브랜드를 고르고 <strong>경로 확인하고 한 판 풀기</strong>를 누르면 최단 경로 퍼즐이 이 자리에 열립니다.</p></div>';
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
        if (!M.nodes[p.start] || !M.nodes[p.end]) {
          el.innerHTML = errorHTML('이 퍼즐의 단어를 이번 주 데이터에서 찾지 못했습니다. 다시 불러와 주세요.');
          return;
        }
        if (PAGE !== 'puzzle') setHero('puzzle', p);
        startGame(p, 'puzzle');
        return;
      }

      var first = firstPuzzle(puzzles);
      if (!M.nodes[first.start] || !M.nodes[first.end]) {
        el.innerHTML = errorHTML('이 퍼즐의 단어를 이번 주 데이터에서 찾지 못했습니다. 다시 불러와 주세요.');
        return;
      }
      setHero('daily', first);
      startGame(first, 'daily');
    }).catch(function (err) {
      stopSlow();
      el.innerHTML = errorHTML(fetchErrorText(err));
    });
  }

  function markTodayCard(puzzles) {
    var d = firstPuzzle(puzzles);
    var dp = dailyPuzzle(puzzles);
    $$('.puzzle-card').forEach(function (a) {
      var pid = a.getAttribute('data-pid');
      a.classList.toggle('is-today', !!d && pid === d.id);
      a.classList.toggle('is-daily', !!dp && pid === dp.id);
    });
  }

  // ---------- v10: random puzzle (replay for anyone, not only a brand owner) ----------
  function wireRandomPuzzle() {
    var btns = $$('[data-action="random-puzzle"]');
    if (!btns.length) return;
    var listPromise = null;
    function getList() {
      if (CORE && CORE.puzzles && CORE.puzzles.puzzles) return Promise.resolve(CORE.puzzles.puzzles);
      if (!listPromise) {
        listPromise = fetchJSON(BASE + 'data/puzzles.json', 15000).then(function (d) {
          return (d && d.puzzles) || [];
        }, function () { return []; });
      }
      return listPromise;
    }
    btns.forEach(function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault();
        getList().then(function (list) {
          if (!list.length) { window.location.href = BASE + 'puzzles/index.html'; return; }
          var pool = list.filter(function (p) { return p.id !== PAGE_PUZZLE; });
          var pick = pool[Math.floor(Math.random() * pool.length)] || list[0];
          window.location.href = BASE + 'puzzles/' + pick.id + '/';
        });
      });
    });
  }

  function init() {
    var dt = $('#today-date');
    if (dt && PAGE === 'home') dt.textContent = todayLabel();
    wireRandomPuzzle();
    var hasGame = !!$('#game');
    if (!hasGame) return;
    initTutorial();
    loadCore().then(function (core) {
      markTodayCard(core.puzzles);
      updateDailyBar(core.puzzles);
    }, function () {});
    initGame();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

})();
