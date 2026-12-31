// 日付で変わる枠（トップの「今日の目次」と年末年始の特集）。日本時間の今日に合わせて出し分ける。
// <section data-days> の中で、data-from〜data-to（YYYY-MM-DD、両端を含む）に今日が入る要素だけを見せる。
// 生成は毎朝 6 時すぎなので、日付が変わってから朝までは、ここで切り替える。
(function () {
  var C = window.ShinkanCard;
  if (!C) return;
  function on(el) { return (!el.dataset.from || el.dataset.from <= C.today) && (!el.dataset.to || C.today <= el.dataset.to); }
  Array.prototype.forEach.call(document.querySelectorAll('[data-days]'), function (box) {
    var any = false;
    Array.prototype.forEach.call(box.querySelectorAll('[data-from],[data-to]'), function (el) {
      el.hidden = !on(el);
      if (!el.hidden) any = true;
    });
    box.hidden = !any || !on(box);   // 今日の分が無ければ枠ごと出さない
  });
})();
