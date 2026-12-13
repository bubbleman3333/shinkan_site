// マイ新刊レーダー。好きな著者・出版社・キーワードを端末の localStorage（shinkan-radar）にだけ残し、
// search.json と照らし合わせて一致した本を出す。照合もブラウザの中で行い、サーバーには何も送らない。
//  - トップ: <section id="radar-box"> に、1 つ以上登録している人にだけ一致した本を出す
//  - /radar/: <div id="radar-page"> で登録・削除と、一致した本の全件
// 保存の形は [{k: 'a' | 'p' | 'w', v: '入力した文字'}, ...]（著者・出版社・キーワード）。
(function () {
  var KEY = 'shinkan-radar';
  var MAX = 50;
  var BOX_MAX = 8;   // トップに出す冊数
  var KINDS = { a: '著者', p: '出版社', w: 'キーワード' };
  var C = window.ShinkanCard;
  if (!C) return;
  var esc = C.esc, norm = C.norm;

  function load() {
    try {
      var v = JSON.parse(localStorage.getItem(KEY) || '[]');
      return Array.isArray(v) ? v.filter(function (x) { return x && KINDS[x.k] && typeof x.v === 'string' && norm(x.v); }) : [];
    } catch (e) { return []; }
  }
  function save(list) {
    try { localStorage.setItem(KEY, JSON.stringify(list)); return true; }
    catch (e) { return false; }  // プライベートモードなど
  }

  function has(text, word) { return norm(text).indexOf(word) >= 0; }
  function matches(r, item) {
    var authors = (r.a || []).concat(r.x || []);
    if (item.k === 'a') { var a = norm(item.v); return authors.some(function (n) { return has(n, a); }); }
    if (item.k === 'p') return has(r.p, norm(item.v));
    // キーワードは空白で区切ると「すべて含む」
    var all = norm([r.t, r.e || '', r.p, r.g || ''].concat(authors).join('\n'));
    return item.v.split(/\s+/).map(norm).filter(Boolean).every(function (w) { return all.indexOf(w) >= 0; });
  }
  // 一致した本。[これから発売（近い順）, 発売済み（新しい順）]。row と当たった登録を組にして返す
  function find(rows, items) {
    var soon = [], out = [];
    rows.forEach(function (r) {
      var hit = items.filter(function (it) { return matches(r, it); });
      if (!hit.length) return;
      (C.daysUntil(r.d) > 0 ? soon : out).push({ r: r, hit: hit });
    });
    soon.sort(function (a, b) { return a.r.d < b.r.d ? -1 : a.r.d > b.r.d ? 1 : 0; });
    out.sort(function (a, b) { return a.r.d > b.r.d ? -1 : a.r.d < b.r.d ? 1 : 0; });
    return [soon, out];
  }
  function cards(list, base) {
    return '<ul class="cards">' + list.map(function (x) {
      return C.card(x.r, base, '<p class="hit-line">' + x.hit.map(function (h) {
        return '<span class="hit">' + KINDS[h.k] + '「' + esc(h.v) + '」</span>';
      }).join('') + '</p>');
    }).join('') + '</ul>';
  }

  // ---- トップの枠 ----
  var box = document.getElementById('radar-box');
  if (box) {
    var mine = load();
    if (mine.length) C.rows(box.dataset.data).then(function (rows) {
      var parts = find(rows, mine), soon = parts[0], out = parts[1], n = soon.length + out.length;
      var page = esc(box.dataset.page);
      // これから発売を優先しつつ、出たばかりの本も半分までは必ず見せる
      var s = soon.slice(0, Math.max(BOX_MAX / 2, BOX_MAX - out.length));
      var o = out.slice(0, BOX_MAX - s.length);
      box.innerHTML = '<h2>あなたのレーダーにヒットした新刊・発売予定' + (n ? ' <strong>' + n + '</strong> 冊' : '') + '</h2>' +
        (n ? (s.length ? '<h3>これから発売</h3>' + cards(s, box.dataset.base) : '') +
             (o.length ? '<h3>発売済み</h3>' + cards(o, box.dataset.base) : '')
           : '<p class="lead">登録した ' + mine.length + ' 件に一致する本は、いま掲載中の本の中にはありません。毎朝の更新で見つかるとここに出ます。</p>') +
        '<a class="more" href="' + page + '">' + (n > s.length + o.length ? 'ヒットした ' + n + ' 冊をすべて見る・' : '') + 'レーダーの登録を変える</a>';
      box.hidden = false;
    }).catch(function () { /* 読めなければ何も出さない */ });
  }

  // ---- 登録のページ ----
  var page = document.getElementById('radar-page');
  if (!page) return;
  page.hidden = false;
  var form = document.getElementById('radar-form');
  var listEl = document.getElementById('radar-list');
  var msg = document.getElementById('radar-msg');
  var results = document.getElementById('radar-results');
  var rows = null, failed = false;
  var HINT = { a: '例: 村上春樹', p: '例: 筑摩書房', w: '例: 生成AI' };

  function draw() {
    var items = load();
    listEl.innerHTML = items.map(function (it, i) {
      return '<li><span class="kind">' + KINDS[it.k] + '</span>' + esc(it.v) +
        '<button type="button" data-i="' + i + '" aria-label="' + KINDS[it.k] + '「' + esc(it.v) + '」を削除">×</button></li>';
    }).join('');
    if (!items.length) {
      results.innerHTML = '<p class="fav-empty">まだ何も登録していません。上の欄から追加すると、一致する本がすぐにここへ並びます。</p>';
      return;
    }
    if (failed) { results.innerHTML = '<p class="fav-empty">本のデータを読み込めませんでした。時間をおいて開き直してください。</p>'; return; }
    if (!rows) { results.innerHTML = '<p class="lead">読み込み中…</p>'; return; }
    var parts = find(rows, items);
    results.innerHTML =
      (parts[0].length ? '<h2>これから発売（' + parts[0].length + ' 冊）</h2>' + cards(parts[0], page.dataset.base) : '') +
      (parts[1].length ? '<h2>発売済み（' + parts[1].length + ' 冊）</h2>' + cards(parts[1], page.dataset.base) : '') ||
      '<p class="fav-empty">一致する本は、いま掲載中の本の中にはありません。毎朝の更新で見つかると、トップページにも出ます。</p>';
  }
  form.k.addEventListener('change', function () { form.v.placeholder = HINT[form.k.value]; });
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var it = { k: form.k.value, v: form.v.value.trim() }, items = load();
    msg.textContent = '';
    if (!norm(it.v)) { msg.textContent = '文字を入れてください。'; return; }
    if (items.some(function (x) { return x.k === it.k && norm(x.v) === norm(it.v); })) { msg.textContent = 'もう登録してあります。'; return; }
    if (items.length >= MAX) { msg.textContent = '登録できるのは ' + MAX + ' 件までです。'; return; }
    if (!save(items.concat([it]))) { msg.textContent = 'このブラウザでは保存できません。'; return; }
    form.v.value = '';
    form.v.focus();
    draw();
  });
  listEl.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-i]');
    if (!b) return;
    var items = load();
    items.splice(Number(b.dataset.i), 1);
    save(items);
    msg.textContent = '';
    draw();
  });
  draw();
  C.rows(page.dataset.data).then(function (r) { rows = r; draw(); }).catch(function () { failed = true; draw(); });
})();
