// /search/ の絞り込み。書名・著者などは search.json、内容紹介と目次は search-text.json を見る。
// search-text.json は大きいので、キーワードが入ったときに初めて読む（先に書名などの結果を出し、あとから足す）。
(function () {
  var form = document.getElementById('f');
  var C = window.ShinkanCard;
  if (!form || !C) return;
  // ページからの相対パスにしておくと、ローカル確認でも公開先でも同じオリジンで読める
  var DATA_URL = '../search.json', TEXT_URL = '../search-text.json', BASE = '../b/';
  var PAGE = 48;
  var list = document.getElementById('results');
  var countEl = document.getElementById('count');
  var moreBtn = document.getElementById('more');
  var rows = [], filtered = [], shown = 0, note = '';
  var texts = null, textState = '';   // '' → 'loading' → 'ready' / 'failed'
  var esc = C.esc, norm = C.norm;

  function loadTexts() {
    if (textState) return;
    textState = 'loading';
    fetch(TEXT_URL).then(function (r) { if (!r.ok) throw r.status; return r.json(); }).then(function (data) {
      texts = data;
      rows.forEach(function (r) {
        var t = data[r.i];
        if (t) { r.f_d = norm(t[0]); r.f_t = norm(t[1]); }
      });
      textState = 'ready';
      apply();
    }).catch(function () { textState = 'failed'; apply(); });
  }

  // 当たった場所の名前を返す。1 語でもどこにも無ければ null（語は空白区切りで、すべて含む本だけ）
  function reasons(r, words, withText) {
    var fields = [['書名', r.f_n], ['シリーズ', r.f_e], ['著者', r.f_a], ['出版社', r.f_p], ['ジャンル', r.f_g]];
    if (withText && r.f_d !== undefined) fields.push(['内容紹介', r.f_d], ['目次', r.f_t]);
    var out = [];
    for (var i = 0; i < words.length; i++) {
      var found = false;
      for (var j = 0; j < fields.length; j++) {
        if (!fields[j][1] || fields[j][1].indexOf(words[i]) < 0) continue;
        found = true;
        if (out.indexOf(fields[j][0]) < 0) out.push(fields[j][0]);
      }
      if (!found) return null;
    }
    return out;
  }
  // 内容紹介・目次の、当たった所の前後を少しだけ見せる
  function snippet(text, words) {
    text = text.normalize('NFKC');
    for (var i = 0; i < words.length; i++) {
      var re = new RegExp(Array.from(words[i]).map(function (c) { return c.replace(/[\\^$.*+?()[\]{}|\/-]/g, '\\$&'); }).join('[\\s・,、]*'), 'i');
      var m = re.exec(text);
      if (!m) continue;
      var from = Math.max(0, m.index - 24), end = m.index + m[0].length;
      return (from ? '…' : '') + esc(text.slice(from, m.index)) + '<mark>' + esc(m[0]) + '</mark>' +
        esc(text.slice(end, end + 36)) + (end + 36 < text.length ? '…' : '');
    }
    return '';
  }
  function card(x) {
    var extra = '';
    if (x.why) {
      extra = '<p class="hit-line">' + x.why.map(function (w) { return '<span class="hit">' + w + 'に一致</span>'; }).join('') + '</p>';
      [['内容紹介', 0], ['目次', 1]].forEach(function (f) {
        if (x.why.indexOf(f[0]) < 0) return;
        var s = snippet(texts[x.r.i][f[1]], x.words);
        if (s) extra += '<p class="hit-text">' + f[0] + ': ' + s + '</p>';
      });
    }
    return C.card(x.r, BASE, extra);
  }

  function apply() {
    var v = {};
    Array.prototype.forEach.call(form.elements, function (el) {
      if (el.name) v[el.name] = el.type === 'checkbox' ? (el.checked ? '' : '0') : el.value.trim();
    });
    var words = v.q.split(/\s+/).map(norm).filter(Boolean);
    var withText = v.tx !== '0';
    if (words.length && withText) loadTexts();
    note = !words.length || !withText ? '' :
      textState === 'loading' ? '。内容紹介と目次も調べています…' :
      textState === 'failed' ? '。内容紹介と目次は読み込めませんでした' : '';
    filtered = [];
    rows.forEach(function (r) {
      if (v.g && r.g !== v.g) return;
      if (v.fm && r.f !== v.fm) return;
      if (v.s) {
        var n = C.daysUntil(r.d);
        if (v.s === 'today' && (n !== 0 || r.m)) return;   // m は発売日が年月までの本（日は仮の 1 日）
        if (v.s === 'upcoming' && !(n > 0)) return;
        if (v.s === 'released' && !(n <= 0)) return;
      }
      var why = words.length ? reasons(r, words, withText) : null;
      if (words.length && !why) return;
      filtered.push({ r: r, why: why, words: words });
    });
    function by(key, dir, empty) {
      return function (a, b) { var x = a.r[key] || empty, y = b.r[key] || empty; return x === y ? 0 : (x < y ? -dir : dir); };
    }
    filtered.sort(v.sort === 'title' ? by('t', 1, '') : v.sort === 'soon' ? by('d', 1, '9999') : by('d', -1, ''));
    list.innerHTML = ''; shown = 0; showMore();
    var p = new URLSearchParams();
    Object.keys(v).forEach(function (k) { if (v[k] && !(k === 'sort' && v[k] === 'new')) p.set(k, v[k]); });
    history.replaceState(null, '', location.pathname + (p.toString() ? '?' + p.toString() : ''));
  }
  function showMore() {
    var chunk = filtered.slice(shown, shown + PAGE);
    list.insertAdjacentHTML('beforeend', chunk.map(card).join(''));
    shown += chunk.length;
    countEl.textContent = filtered.length + ' 冊が該当（' + shown + ' 冊を表示）' + note;
    moreBtn.style.display = shown < filtered.length ? '' : 'none';
  }

  moreBtn.addEventListener('click', showMore);
  C.rows(DATA_URL).then(function (data) {
    rows = data;
    rows.forEach(function (r) {
      r.f_n = norm(r.t); r.f_e = norm(r.e); r.f_p = norm(r.p); r.f_g = norm(r.g);
      r.f_a = (r.a || []).concat(r.x || []).map(norm).join('\n');
    });
    var p = new URLSearchParams(location.search);
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name || !p.has(el.name)) return;
      if (el.type === 'checkbox') el.checked = p.get(el.name) !== '0'; else el.value = p.get(el.name);
    });
    form.addEventListener('input', apply);
    apply();
  }).catch(function () { countEl.textContent = 'データを読み込めませんでした。'; });
})();
