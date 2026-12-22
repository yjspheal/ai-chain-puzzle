/* AI 꼬리물기 — client game
   Loads data/graph.json + data/puzzles.json, lazily loads data/evidence.json on result. */
(function () {
  'use strict';

  var SITE = 'https://yjspheal.github.io/ai-chain-puzzle/';
  var GENRANK = 'https://www.genrank.com/ko-kr';

  var BASE = document.body.getAttribute('data-base') || '';
  var PAGE = document.body.getAttribute('data-page') || 'home';
  var PAGE_PUZZLE = document.body.getAttribute('data-puzzle') || '';

  var STORE_KEY = 'acp.v1.records';
  var TUT_KEY = 'acp.v1.tutorial';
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
  function monthDayLabel() {
    var d = kstNow();
    return (d.getUTCMonth() + 1) + '/' + d.getUTCDate();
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
      fetchJSON(BASE + 'data/puzzles.json')
    ]).then(function (arr) {
      CORE = { graph: arr[0], puzzles: arr[1] };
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
    return { nodes: nodes, adj: adj, kind: kind, cats: graph.cats, questions: graph.questions, models: graph.models };
  }
  function edgeKind(a, b) { return M.kind[a < b ? a + '-' + b : b + '-' + a] || 0; }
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
      if (sub) sub.textContent = 'AI 6곳이 같은 답변에서 함께 부른 이름을 따라, 시작 단어에서 도착 단어까지 이어 보세요.';
    } else if (mode === 'puzzle' && P) {
      if (eb) eb.textContent = '퍼즐 ' + P.id + ' / 최단 ' + P.steps + '단계';
      if (dt) dt.textContent = '';
      if (t) t.textContent = P.start_name + ' → ' + P.end_name;
      if (sub) sub.textContent = catName(P.start_cat) + ' 분야의 ' + P.start_name + '에서 ' + catName(P.end_cat) + ' 분야의 ' + P.end_name + '까지, 이번 주 AI 6곳의 답변을 따라 최단 ' + P.steps + '단계로 잇는 퍼즐입니다.';
    } else if (mode === 'free' && P) {
      if (eb) eb.textContent = '자유 모드';
      if (dt) dt.textContent = '직접 고른 두 단어';
      if (t) t.textContent = P.start_name + '에서 ' + P.end_name + '까지';
      if (sub) sub.textContent = '임의로 고른 두 단어를 이어 보는 자유 모드입니다. 최단 ' + P.steps + '단계입니다.';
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

  function endpointsHTML(P) {
    var mode = P.free ? '자유 모드' : (P.id === (CORE && dailyPuzzle(CORE.puzzles) || {}).id ? '오늘의 퍼즐' : '퍼즐 ' + P.id);
    return '<div class="endpoints">' +
      '<div class="endpoint start"><span class="ep-label">출발</span><strong class="ep-name">' + esc(P.start_name) + '</strong><span class="ep-cat">' + esc(catName(P.start_cat)) + '</span></div>' +
      '<div class="ep-arrow" aria-hidden="true">→</div>' +
      '<div class="endpoint end"><span class="ep-label">도착</span><strong class="ep-name">' + esc(P.end_name) + '</strong><span class="ep-cat">' + esc(catName(P.end_cat)) + '</span></div>' +
      '<div class="ep-meta"><span class="ep-steps">최단 ' + P.steps + '단계</span><span class="ep-mode">' + esc(mode) + '</span></div>' +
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
    out.push('<span class="pchip is-end">도착 / ' + esc(P.end_name) + '</span>');
    return '<div class="pathbar" aria-label="지금까지 이은 경로">' + out.join('') + '</div>';
  }

  function playingHTML() {
    var P = S.P, path = S.path;
    var cur = path[path.length - 1];
    var cn = M.nodes[cur];
    var end = P.end;

    // neighbors: not yet visited, target first, then mentions, then name
    var inPath = {};
    path.forEach(function (x) { inPath[x] = true; });
    var visited = M.adj[cur].filter(function (n) { return inPath[n] && n !== cur; });
    var cands = M.adj[cur].filter(function (n) { return !inPath[n]; });
    cands.sort(function (a, b) {
      var ta = a === end ? 0 : 1, tb = b === end ? 0 : 1;
      if (ta !== tb) return ta - tb;
      if (M.nodes[b].mentions !== M.nodes[a].mentions) return M.nodes[b].mentions - M.nodes[a].mentions;
      return M.nodes[a].name.localeCompare(M.nodes[b].name, 'ko');
    });
    var items = cands.map(function (n) {
      var nd = M.nodes[n];
      var isT = n === end;
      return '<button type="button" class="neighbor' + (isT ? ' is-target' : '') + '" data-action="pick" data-node="' + n + '" data-name="' + esc(nd.name) + '">' +
        '<span class="nb-name">' + esc(nd.name) + '</span>' +
        '<span class="nb-cat">' + (isT ? '도착' : esc(catName(nd.cat))) + '</span></button>';
    });
    var visitedHTML = visited.map(function (n) {
      return '<button type="button" class="neighbor" disabled><span class="nb-name">' + esc(M.nodes[n].name) + '</span><span class="nb-cat">지나온 단어</span></button>';
    }).join('');

    var hint = '';
    if (S.hint) {
      hint = '<div class="hint-box" role="status"><strong>힌트</strong> / 다음 단어는 <strong>' + esc(S.hint.first) + '</strong>로 시작하고 <strong>' + esc(S.hint.cat) + '</strong> 분야입니다. 지금 위치에서 도착까지 최단 ' + S.hint.remain + '단계입니다.</div>';
    }

    var canUndo = path.length > 1;
    return endpointsHTML(P) + pathbarHTML(P, path) +
      '<div class="board">' +
      '<div class="board-head">' +
      '<div class="board-now"><span class="board-label">지금</span><strong>' + esc(cn.name) + '</strong>' +
      '<span class="board-cat">' + esc(catName(cn.cat)) + (cn.rank ? ' / 이 분야 ' + cn.rank + '위' : '') + ' / AI 답변 ' + cn.mentions + '개에서 언급</span></div>' +
      '<div class="board-actions">' +
      '<button type="button" class="btn btn-quiet btn-sm" data-action="undo"' + (canUndo ? '' : ' disabled') + '>한 칸 되돌리기</button>' +
      '<button type="button" class="btn btn-sm" data-action="hint"' + (S.hintUsed ? ' disabled' : '') + '>' + (S.hintUsed ? '힌트 사용함' : '힌트 1회') + '</button>' +
      '<button type="button" class="btn btn-quiet btn-sm" data-action="giveup">포기하고 정답 보기</button>' +
      '</div></div>' +
      hint +
      '<p class="board-guide">아래 중 하나를 누르면 한 단계 이동합니다 (같은 AI 답변 또는 같은 출처로 이어진 이름).</p>' +
      '<div class="tools">' +
      '<label class="search"><span class="search-label">이웃 찾기</span><input type="search" id="nb-search" placeholder="이름으로 빨리 찾기" autocomplete="off" aria-label="이웃 이름으로 찾기"></label>' +
      '<span class="tools-count" id="tools-count">연결된 이웃 ' + (cands.length + visited.length) + '개</span>' +
      '</div>' +
      '<div class="neighbors" id="neighbors">' +
      (items.length ? items.join('') : '<div class="neighbors-empty">지나가지 않은 이웃이 없습니다. 한 칸 되돌아가 다른 단어를 골라 보세요.</div>') +
      visitedHTML +
      '</div>' +
      '</div>';
  }

  function evBlockHTML(ev, a, b) {
    var A = (ev && ev[0]) || [], B = (ev && ev[1]) || [];
    var out = [];
    A.forEach(function (r) {
      var q = r[0], mi = r[1], si = r[2];
      var qn = M.questions[q] || ['', ''];
      var mn = (M.models[mi] || [])[1] || '';
      out.push('<div class="ev ev-a"><span class="ev-tag">같은 AI 답변</span>' +
        '<a class="ev-q" href="' + qUrl(qn) + '" target="_blank" rel="noopener">' + esc(qn[1]) + '</a>' +
        '<span class="ev-model">' + esc(mn) + '</span>' +
        (si >= 0 && EVID.snippets[si] ? '<blockquote>' + esc(EVID.snippets[si]) + '</blockquote>' : '') +
        '</div>');
    });
    B.forEach(function (r) {
      var q1 = r[0], m1 = r[1], q2 = r[2], m2 = r[3], ui = r[4];
      var u = (EVID.urls[ui] || ['', '', '']);
      var qn1 = M.questions[q1] || ['', ''], qn2 = M.questions[q2] || ['', ''];
      var mn1 = (M.models[m1] || [])[1] || '', mn2 = (M.models[m2] || [])[1] || '';
      out.push('<div class="ev ev-b"><span class="ev-tag">같은 출처를 함께 인용</span>' +
        '<a class="ev-url" href="' + esc(u[0]) + '" target="_blank" rel="noopener nofollow">' + esc(u[1] || u[2]) + '</a>' +
        '<p><a href="' + qUrl(qn1) + '" target="_blank" rel="noopener">' + esc(qn1[1]) + '</a> (' + esc(mn1) + ') 답변과 ' +
        '<a href="' + qUrl(qn2) + '" target="_blank" rel="noopener">' + esc(qn2[1]) + '</a> (' + esc(mn2) + ') 답변이 이 출처를 함께 인용했습니다.</p></div>');
    });
    if (!out.length) out.push('<div class="ev">근거 기록을 찾지 못했습니다.</div>');
    return out.join('');
  }

  function stepsHTML(path) {
    var out = [];
    for (var i = 0; i < path.length - 1; i++) {
      var a = path[i], b = path[i + 1];
      var na = M.nodes[a], nb = M.nodes[b];
      var k = a < b ? a + '-' + b : b + '-' + a;
      var ev = EVID && EVID.e ? EVID.e[k] : null;
      out.push('<div class="step-card">' +
        '<div class="step-head"><span class="step-no">' + (i + 1) + '단계</span>' +
        '<span class="step-pair">' + esc(na.name) + '<span class="arrow">→</span>' + esc(nb.name) + '</span></div>' +
        (EVID ? evBlockHTML(ev, a, b) : '<div class="ev">연결 근거를 불러오는 중입니다…</div>') +
        '<div class="step-links"><a href="' + eUrl(na) + '" target="_blank" rel="noopener">GenRank: ' + esc(na.name) + '</a> / <a href="' + eUrl(nb) + '" target="_blank" rel="noopener">GenRank: ' + esc(nb.name) + '</a></div>' +
        '</div>');
    }
    return '<div class="steps">' + out.join('') + '</div>';
  }

  function shareUrl() {
    var P = S.P;
    if (P.free) {
      return SITE + '?from=' + encodeURIComponent(P.start_slug) + '&to=' + encodeURIComponent(P.end_slug);
    }
    return SITE + 'puzzles/' + P.id + '/';
  }
  function resultText() {
    var P = S.P;
    var usePath = S.status === 'won' ? S.path : (P.path || S.path);
    var names = usePath.map(function (i) { return M.nodes[i].name; }).join(' → ');
    var steps = usePath.length - 1;
    var head = P.free ? '자유 모드' : monthDayLabel();
    return 'AI 꼬리물기 ' + head + ' / ' + P.start_name + ' → ' + P.end_name + ' / ' + steps + '단계 (최단 ' + P.steps + '단계)\n' + names + '\n' + shareUrl();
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
      title = steps === optimal ? '최단 경로와 같은 ' + steps + '단계로 이었습니다' : steps + '단계로 이었습니다';
    } else {
      kicker = '정답 경로';
      title = P.start_name + '에서 ' + P.end_name + '까지 최단 ' + optimal + '단계';
    }
    var badge = '';
    if (won) {
      badge = steps === optimal ? '<span class="result-badge">최단 경로와 같은 ' + steps + '단계</span>'
        : '<span class="result-badge">최단 경로는 ' + optimal + '단계였습니다</span>';
    }
    var head = '<div class="result-head"><div>' +
      '<p class="result-kicker">' + esc(kicker) + '</p>' +
      '<h2 class="result-title">' + esc(title) + '</h2>' +
      '<p class="result-meta">' + (won ? '내가 이은 경로: ' + esc(path.map(function (i) { return M.nodes[i].name; }).join(' → ')) : '데이터가 보장하는 최단 경로: ' + esc((P.path_names || []).join(' → '))) + '</p>' +
      badge +
      '</div>' +
      '<div class="result-share">' +
      '<button type="button" class="btn btn-sm" data-action="copy-result">결과 복사</button>' +
      '<button type="button" class="btn btn-sm" data-action="copy-link">링크 복사</button>' +
      '</div></div>';

    var evNote = EVID_ERROR ? '<p class="result-note">연결 근거를 불러오지 못했습니다. <button type="button" class="btn btn-sm" data-action="retry-evidence">근거 다시 불러오기</button></p>' : '';
    var mainSteps = won ? stepsHTML(path) : stepsHTML(P.path || path);

    var alt = '';
    if (won && P.path && P.path.join(',') !== path.join(',')) {
      alt = '<details class="alt-path"><summary>데이터가 보장하는 최단 경로 보기 (' + optimal + '단계)</summary>' +
        '<p class="result-meta">' + esc(P.path_names.join(' → ')) + '</p>' + stepsHTML(P.path) + '</details>';
    }

    var actions = '<div class="result-actions">' +
      '<button type="button" class="btn btn-primary" data-action="next">' + (P.free ? '오늘의 퍼즐 풀기' : '다음 퍼즐 풀기') + '</button>' +
      '<button type="button" class="btn" data-action="free">임의의 두 단어 이어 보기</button>' +
      '<button type="button" class="btn btn-quiet" data-action="restart">다시 도전</button>' +
      '<a class="btn btn-quiet" href="' + BASE + 'puzzles/index.html">퍼즐 목록</a>' +
      '</div>';

    return endpointsHTML(P) + '<div class="result">' + head + evNote + mainSteps + alt +
      '<div class="copy-text" id="copy-text">' + esc(resultText()) + '</div>' + actions + '</div>';
  }

  function renderGame() {
    var el = $('#game');
    if (!el) return;
    if (S.status === 'playing') el.innerHTML = playingHTML();
    else el.innerHTML = resultHTML();
    updateHeroStats();
  }

  // ---------- actions ----------
  function pickNeighbor(n) {
    if (S.status !== 'playing') return;
    if (S.path.indexOf(n) !== -1) return;
    S.path.push(n);
    if (n === S.P.end) {
      S.status = 'won';
      saveWin(S.P, S.path.length - 1);
      loadEvidenceAndRender();
      return;
    }
    renderGame();
  }
  function undo() {
    if (S.status !== 'playing' || S.path.length <= 1) return;
    S.path.pop();
    renderGame();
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
    S.hint = { first: nxt.name.charAt(0), cat: catName(nxt.cat), remain: remain };
    renderGame();
  }
  function giveup() {
    if (S.status !== 'playing') return;
    S.status = 'gaveup';
    loadEvidenceAndRender();
  }
  function loadEvidenceAndRender() {
    renderGame(); // draws result immediately with "근거를 불러오는 중"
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
      '<div class="fp-field"><label for="fp-to">도착 단어</label><input id="fp-to" type="text" autocomplete="off" placeholder="예: 로보락"><div class="fp-suggest" id="fp-to-list" hidden></div></div>' +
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
    if (d === 1) { if (msg) msg.textContent = '두 단어가 바로 이어집니다(1단계). 시작과 도착을 다르게 골라 보세요.'; return; }
    if (d > 6) { if (msg) msg.textContent = '두 단어가 ' + d + '단계로 멀어 조금 어렵습니다. 다른 단어를 골라 보세요.'; return; }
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

  // ---------- first-visit tutorial ----------
  var TUT = { lastFocus: null };
  function tutorialSeen() {
    try { return localStorage.getItem(TUT_KEY) === '1'; } catch (e) { return false; }
  }
  function markTutorialSeen() {
    try { localStorage.setItem(TUT_KEY, '1'); } catch (e) { /* storage may be unavailable */ }
  }
  function koParticle(word, withBatchim, withoutBatchim) {
    var s = String(word || '');
    if (!s) return withoutBatchim;
    var c = s.charCodeAt(s.length - 1);
    if (c >= 0xAC00 && c <= 0xD7A3) return ((c - 0xAC00) % 28) ? withBatchim : withoutBatchim;
    return withoutBatchim;
  }
  function openTutorial(isFirst) {
    var ov = $('#tutorial');
    if (!ov) return;
    $$('.tut-opt', ov).forEach(function (b) { b.disabled = false; b.classList.remove('is-correct', 'is-wrong'); });
    var res = $('#tut-result', ov); if (res) res.hidden = true;
    var wr = $('#tut-wrong', ov); if (wr) { wr.hidden = true; wr.textContent = ''; }
    var skip = $('[data-tut="skip"]', ov);
    if (skip) skip.textContent = isFirst ? '건너뛰기' : '닫기';
    TUT.lastFocus = document.activeElement;
    ov.hidden = false;
    document.body.classList.add('tut-active');
    var card = $('.tut-card', ov);
    if (card) { try { card.focus({ preventScroll: true }); } catch (e) {} }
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
  function tutChoose(btn) {
    var ov = $('#tutorial');
    if (!ov || btn.disabled) return;
    var wr = $('#tut-wrong', ov);
    if (btn.getAttribute('data-correct') === '1') {
      btn.classList.add('is-correct');
      $$('.tut-opt', ov).forEach(function (b) { if (b !== btn) b.disabled = true; });
      if (wr) { wr.hidden = true; wr.textContent = ''; }
      var res = $('#tut-result', ov);
      if (res) res.hidden = false;
    } else {
      btn.classList.add('is-wrong');
      btn.disabled = true;
      if (wr) {
        var start = ov.getAttribute('data-start') || '';
        wr.textContent = '이 단어는 ' + start + koParticle(start, '과', '와') + ' 이어지지 않습니다. 다른 단어를 눌러 보세요.';
        wr.hidden = false;
      }
    }
  }
  function initTutorial() {
    var ov = $('#tutorial');
    if (!ov) return;
    ov.addEventListener('click', function (e) {
      var opt = e.target.closest ? e.target.closest('[data-tut-opt]') : null;
      if (opt) { tutChoose(opt); return; }
      var btn = e.target.closest ? e.target.closest('[data-tut]') : null;
      if (btn) { closeTutorial(true); return; }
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
    else if (act === 'restart') {
      S.path = [S.P.start]; S.status = 'playing'; S.hintUsed = false; S.hint = null;
      renderGame();
    }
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
      var q = norm(e.target.value);
      var shown = 0, total = 0;
      $$('#neighbors .neighbor[data-node]').forEach(function (b) {
        total++;
        var hit = !q || norm(b.getAttribute('data-name')).indexOf(q) !== -1;
        b.hidden = !hit;
        if (hit) shown++;
      });
      var c = $('#tools-count');
      if (c) c.textContent = q ? (shown + '개 / 전체 ' + total + '개') : ('연결된 이웃 ' + total + '개');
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
    // update date texts
    var dt = $('#today-date');
    if (dt && PAGE === 'home') dt.textContent = todayLabel();
    var hasGame = !!$('#game');
    if (!hasGame) return;
    initTutorial();
    // pre-mark today card once core loads
    loadCore().then(function (core) { markTodayCard(core.puzzles); }, function () {});
    initGame();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

})();
