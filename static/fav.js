// お気に入り。本の情報（search.json と同じ形の 1 行）を端末の localStorage にだけ残す。
// サーバーには何も送らない（登録不要・ほかの人には見えない）。
//  - 本のページ: <button class="fav-btn" data-fav='{...}'> を押すと入れる／外す
//  - /favorites/: <div id="favorites" data-data="../search.json" data-base="../b/"> に一覧を描く
// 見出しの「お気に入り」リンクには、入っている冊数を <span class="fav-count"> で添える。
(function () {
  var KEY = 'shinkan-favorites';
  var MAX = 500;  // 端末の容量を食いすぎないように

  function load() {
    try { var v = JSON.parse(localStorage.getItem(KEY) || '[]'); return Array.isArray(v) ? v : []; }
    catch (e) { return []; }
  }
  function save(list) {
    try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, MAX))); return true; }
    catch (e) { return false; }  // プライベートモードなど
  }
  function has(list, isbn) { return list.some(function (r) { return r.i === isbn; }); }
  function remove(isbn) { var l = load().filter(function (r) { return r.i !== isbn; }); save(l); return l; }

  function showCount(list) {
    Array.prototype.forEach.call(document.querySelectorAll('.fav-count'), function (el) {
      el.textContent = list.length ? String(list.length) : '';
      el.hidden = !list.length;
    });
  }

  // ---- 本のページのボタン ----
  Array.prototype.forEach.call(document.querySelectorAll('.fav-btn'), function (btn) {
    var row;
    try { row = JSON.parse(btn.dataset.fav); } catch (e) { return; }
    function draw() {
      var on = has(load(), row.i);
      btn.classList.toggle('on', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.textContent = on ? '★ お気に入りに入っています' : '☆ お気に入りに入れる';
    }
    btn.hidden = false;
    btn.addEventListener('click', function () {
      var list = load();
      if (has(list, row.i)) list = remove(row.i);
      else {
        row.added = new Date().toISOString().slice(0, 10);
        list.unshift(row);
        if (!save(list)) { btn.textContent = 'このブラウザでは保存できません'; return; }
      }
      draw();
      showCount(load());
    });
    draw();
  });
  showCount(load());

  // ---- 本のカード（お気に入り・since.js・radar.js・today.js・search.js で共用） ----
  // 今日は端末の時計の地域によらず日本時間で決める（発売日が日本の日付なので）
  var TODAY = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  function daysUntil(d) { return d ? Math.round((Date.parse(d) - Date.parse(TODAY)) / 86400000) : null; }
  function label(r) {
    var n = daysUntil(r.d);
    if (n === null) return ['released', '発売日不明'];
    if (n > 7) return ['upcoming', 'あと' + n + '日で発売'];
    if (n > 0) return ['soon', 'あと' + n + '日で発売'];
    if (n === 0) return ['soon', '本日発売'];
    if (n >= -7) return ['released', '今週の新刊'];
    return ['released', '発売中'];
  }
  // r は search.json の 1 行、base は本のページの頭（.../b/）、extra はカードの最後に足す HTML
  function card(r, base, extra) {
    var st = label(r);
    var thumb = r.c ? '<img src="https://cover.openbd.jp/' + esc(r.i) + '.jpg" alt="" loading="lazy" width="64">'
                    : '<span class="noimg">書影なし</span>';
    var bits = ['<span class="badge ' + st[0] + '">' + st[1] + '</span>',
                '<span>' + esc(r.d ? r.d.replace(/-/g, '/') : '発売日未定') + '</span>',
                '<span>' + esc(r.p) + '</span>'];
    if (r.g) bits.push('<span>' + esc(r.g) + '</span>');
    if (r.y) bits.push('<span>' + Number(r.y).toLocaleString() + '円</span>');
    return '<li class="card"' + (r.s ? ' data-s="' + esc(r.s) + '"' : '') + '><div class="thumb">' + thumb + '</div><div class="body">' +
      '<a class="card-title" href="' + base + esc(r.i) + '/">' + esc(r.t) + '</a>' +
      '<div class="card-meta">' + bits.join('') + '</div>' +
      (r.a && r.a.length ? '<p class="card-catch">' + esc(r.a.join('・')) + '</p>' : '') +
      (extra || '') + '</div></li>';
  }
  // 検索・照合のときの表記ゆれ（全角半角・大文字小文字・空白・中黒・読点）をならす
  function norm(s) { return String(s == null ? '' : s).normalize('NFKC').toLowerCase().replace(/[ \t\u3000・,、]/g, ''); }
  // search.json を読む。1 ページの中で何か所から呼んでも 1 回しか取りに行かない
  var loading = {};
  function rows(url) {
    return loading[url] || (loading[url] = fetch(url).then(function (r) { if (!r.ok) throw r.status; return r.json(); }));
  }
  // トップに出す本を選ぶ（shinkan/front.py の arrange と同じ決まり）。試験・資格の本を外し、
  // 表紙のある本を先に、同じ出版社は 2 冊までしか続けない。もとの順は保つ
  function pick(rows, max) {
    var ok = rows.filter(function (r) { return !r.k; });
    var rest = ok.filter(function (r) { return r.c; }).concat(ok.filter(function (r) { return !r.c; }));
    var out = [];
    while (rest.length && out.length < max) {
      var n = out.length, stop = n > 1 && out[n - 1].p === out[n - 2].p ? out[n - 1].p : null, i = 0;
      while (i < rest.length && rest[i].p === stop) i++;
      if (i === rest.length) break;
      out.push(rest.splice(i, 1)[0]);
    }
    return out;
  }
  window.ShinkanCard = { card: card, pick: pick, daysUntil: daysUntil, esc: esc, norm: norm, rows: rows, today: TODAY };

  // ---- お気に入りの一覧 ----
  var box = document.getElementById('favorites');
  if (!box) return;
  var BASE = box.dataset.base || '../b/';
  function favCard(r) {
    return card(r, BASE, '<button type="button" class="fav-remove" data-isbn="' + esc(r.i) + '">お気に入りから外す</button>');
  }
  function render() {
    var list = load();
    var soon = list.filter(function (r) { var n = daysUntil(r.d); return n !== null && n > 0; })
      .sort(function (a, b) { return a.d < b.d ? -1 : 1; });
    var out = list.filter(function (r) { return soon.indexOf(r) < 0; })
      .sort(function (a, b) { return (a.d || '') > (b.d || '') ? -1 : 1; });
    if (!list.length) {
      box.innerHTML = '<p class="fav-empty">まだお気に入りはありません。本のページの「☆ お気に入りに入れる」を押すと、ここに並びます。</p>';
      return;
    }
    var html = '';
    if (soon.length) html += '<h2>これから発売（' + soon.length + ' 冊）</h2><ul class="cards">' + soon.map(favCard).join('') + '</ul>';
    if (out.length) html += '<h2>発売済み（' + out.length + ' 冊）</h2><ul class="cards">' + out.map(favCard).join('') + '</ul>';
    box.innerHTML = html;
    showCount(list);
  }
  box.addEventListener('click', function (e) {
    var b = e.target.closest('.fav-remove');
    if (!b) return;
    remove(b.dataset.isbn);
    render();
  });
  render();

  // 発売日が延びることがあるので、最新のデータがあれば上書きする（無くても保存した内容で出す）
  if (box.dataset.data) {
    rows(box.dataset.data).then(function (rows) {
      var by = {};
      rows.forEach(function (r) { by[r.i] = r; });
      var changed = false;
      var list = load().map(function (r) {
        var n = by[r.i];
        if (!n || (n.d === r.d && n.t === r.t && n.y === r.y)) return r;
        changed = true;
        n.added = r.added;
        return n;
      });
      if (changed) { save(list); render(); }
    }).catch(function () { /* 保存した内容のまま */ });
  }
})();
