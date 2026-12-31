// 前回から増えた本。「前回いつ来たか」を端末の localStorage（shinkan-visits）にだけ残し、
// それより後にサイトに載った本（search.json の s・カードの data-s）に印を付ける。サーバーには何も送らない。
//  - どのページでも: 一覧のカード（<li class="card" data-s="YYYY-MM-DD">）に「前回から追加」を付ける
//  - トップ: <section id="since-box"> に件数と最初の数冊を出す
//  - /since/: <div id="since-all"> に全部を出す
// 「前回」= 今日より前の日に最後に見た時刻。同じ日に何ページ見ても前回は動かないので、
// 朝見て夜また来ても、昨日までとの差がそのまま見える。初めて来た人には何も出さない。
// 本の取り込みは毎朝 6〜7 時台（日本時間）なので、s の日は「その日の朝 8 時に載った」とみなして比べる。
(function () {
  var KEY = 'shinkan-visits';
  var BOX_MAX = 8;   // トップに出す冊数

  function jstDay(ms) { return new Date(ms + 9 * 3600e3).toISOString().slice(0, 10); }
  function load() {
    try { var v = JSON.parse(localStorage.getItem(KEY) || 'null'); return v && typeof v === 'object' ? v : {}; }
    catch (e) { return {}; }
  }
  var now = Date.now();
  var st = load();
  if (st.last && jstDay(st.last) !== jstDay(now)) st.prev = st.last;
  st.last = now;
  try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) { /* プライベートモードなど */ }
  var prev = st.prev;
  if (!prev) return;

  function isNew(s) { return !!s && Date.parse(s + 'T08:00:00+09:00') > prev; }
  function prevLabel() {
    var p = jstDay(prev);
    if (p === jstDay(now - 86400e3)) return '昨日';
    var d = new Date(prev + 9 * 3600e3);
    return (d.getUTCMonth() + 1) + '/' + d.getUTCDate();
  }

  // ---- 一覧のカードに印 ----
  function mark(root) {
    Array.prototype.forEach.call(root.querySelectorAll('.card[data-s]'), function (li) {
      if (!isNew(li.dataset.s) || li.querySelector('.badge.new')) return;
      var meta = li.querySelector('.card-meta');
      if (meta) meta.insertAdjacentHTML('afterbegin', '<span class="badge new" title="前回（' + prevLabel() + '）見たあとに載った本">前回から追加</span>');
    });
  }
  mark(document);

  var box = document.getElementById('since-box');
  var all = document.getElementById('since-all');
  var host = box || all;
  if (!host || !host.dataset.data) return;
  var C = window.ShinkanCard;
  if (!C) return;
  var BASE = host.dataset.base || '../b/';

  // 発売済みは新しい順、これから発売は近い順
  function split(rows) {
    var soon = rows.filter(function (r) { var n = C.daysUntil(r.d); return n !== null && n > 0; })
      .sort(function (a, b) { return a.d < b.d ? -1 : 1; });
    var out = rows.filter(function (r) { return soon.indexOf(r) < 0; })
      .sort(function (a, b) { return (a.d || '') > (b.d || '') ? -1 : 1; });
    return [out, soon];
  }
  function cards(rows) { return '<ul class="cards">' + rows.map(function (r) { return C.card(r, BASE); }).join('') + '</ul>'; }

  C.rows(host.dataset.data).then(function (rows) {
    var fresh = rows.filter(function (r) { return isNew(r.s); });
    var parts = split(fresh);
    if (box) {
      if (!fresh.length) {
        box.innerHTML = '<p class="since-head">前回（' + prevLabel() + '）から新しく載った本は、まだありません。毎朝 7 時ごろに増えます。</p>';
      } else {
        // 発売済みを先に、足りなければこれから発売で埋める
        var pick = C.pick(parts[0].concat(parts[1]), BOX_MAX);
        box.innerHTML = '<h2>前回（' + prevLabel() + '）から新しく載った本 <strong>' + fresh.length + '</strong> 冊</h2>' +
          (pick.length ? cards(pick) : '') +
          '<a class="more" href="' + (box.dataset.page || 'since/') + '">前回から増えた本をすべて見る（' + fresh.length + ' 冊）</a>';
      }
      box.hidden = false;
    } else {
      all.innerHTML = fresh.length
        ? '<p class="lead">前回（' + prevLabel() + '）見たあとに新しく載った本が <strong>' + fresh.length + '</strong> 冊あります。</p>' +
          (parts[0].length ? '<h2>発売済み（' + parts[0].length + ' 冊）</h2>' + cards(parts[0]) : '') +
          (parts[1].length ? '<h2>これから発売（' + parts[1].length + ' 冊）</h2>' + cards(parts[1]) : '')
        : '<p class="fav-empty">前回（' + prevLabel() + '）から新しく載った本は、まだありません。本は毎朝 7 時ごろに増えます。</p>';
    }
  }).catch(function () { /* 読めなければ何も出さない */ });
})();
