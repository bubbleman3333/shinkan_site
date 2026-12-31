// 「今日発売の本」。ふだんは生成したときの中身のままで、何もしない。
// 生成は毎朝 6 時すぎなので、日付が変わってから朝までは昨日の分が残る。そのときだけ今日（日本時間）の分に描き直す。
(function () {
  var box = document.getElementById('today-box');
  var C = window.ShinkanCard;
  if (!box || !C || box.dataset.date === C.today) return;
  var body = box.querySelector('.today-body');
  var empty = box.querySelector('template').innerHTML;
  var MAX = Number(box.dataset.max);
  box.querySelector('.today-date').textContent = Number(C.today.slice(5, 7)) + '月' + Number(C.today.slice(8)) + '日';
  body.innerHTML = '<p class="lead">読み込み中…</p>';
  C.rows(box.dataset.data).then(function (rows) {
    var list = rows.filter(function (r) { return r.d === C.today && !r.m; });
    var top = C.pick(list, MAX);
    body.innerHTML = list.length
      ? (top.length ? '<ul class="cards">' + top.map(function (r) { return C.card(r, box.dataset.base); }).join('') + '</ul>' : '') +
        (list.length > top.length ? '<a class="more" href="' + C.esc(box.dataset.all) + '">今日発売の本をすべて見る（' + list.length + ' 冊）</a>' : '')
      : empty;
  }).catch(function () { box.hidden = true; });
})();
