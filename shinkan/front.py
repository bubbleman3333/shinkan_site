"""トップページの見せ方。並べ方・試験の本の見分け・日替わりの「今日の目次」・年末年始の特集・X の投稿画面。

どれも data/books の中身だけから決める（外部サービスは使わない）。
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

from .model import Book

MAX_RUN = 2             # 同じ出版社の本を続けて並べる上限
RANK_MIN_VOTES = 3      # ランキングを出す条件: この票数以上の本が
RANK_MIN_BOOKS = 5      # この冊数そろうこと


def norm(text: str) -> str:
    """比べるための形。全角半角・大文字小文字・空白・記号の違いをならす。"""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text or "").lower())


# ---------------------------------------------------------------- 試験・資格の本

# 試験対策の本が中心の出版社。ここの本は、書名の弱い手がかり（年度版・合格・2級 など）でも試験の本とみなす。
# 一般書も多く出す出版社（自由国民社・成美堂出版・電気書院など）は入れず、書名だけで判定する。
_EXAM_PUBLISHER = re.compile(
    r"協同出版|^TAC|大原出版|ネットスクール|辰已法律研究所|早稲田経営出版|声の教育社|教英出版|ガクジュツ|東京アカデミー|KNS出版")
_EXAM_WEAK = re.compile(
    r"教諭|年度版|年度用|年対策|参考書|試験|検定|受験|合格|過去問|問題集|\d級|簿記|テキスト")
# どの出版社でも試験の本とみなす書名。「年度版」「受験」「試験」だけでは、白書・統計・読み物を巻き込むので入れない
_EXAM_TITLE = re.compile(
    r"過去問|模範解答集|採用試験|国家試験|能力試験|教員試験|予想問題|予想模試|入試問題|公務員問題|施工管理技士"
    r"|速習レッスン|公式テキスト|管理責任者.*テキスト|試験.{0,6}合格"
    r"|教諭.*(参考書|試験|年度版)"
    r"|(英検|仏検|独検|漢検|TOEIC|TOEFL|IELTS).*(対策|ドリル|単|問題|攻略|合格)")
# 「こわい問題集」のような読み物があるので、「問題集」は試験らしい語がもう 1 つあるときだけ
_EXAM_WORKBOOK = re.compile(r"試験|検定|\d級|受験|入試|対策|攻略|年度?版")


def is_exam(b: Book) -> bool:
    """教員採用試験・資格試験などの過去問・問題集・受験参考書か。"""
    title = unicodedata.normalize("NFKC", f"{b.full_title} {b.series}")
    if _EXAM_TITLE.search(title) or ("問題集" in title and _EXAM_WORKBOOK.search(title)):
        return True
    publisher = unicodedata.normalize("NFKC", b.publisher)
    return bool(_EXAM_PUBLISHER.search(publisher) and _EXAM_WEAK.search(title))


# ---------------------------------------------------------------- 並べ方

def arrange(books: list[Book], limit: int, shown: set[str] | None = None) -> list[Book]:
    """トップに並べる本を選ぶ。もとの順（発売日順）を保ったまま、表紙のある本を先に出し、
    同じ出版社の本は MAX_RUN 冊までしか続けない。

    `shown` を渡すと、上の欄に出した本は表紙のある本の中で後回しにする（同じ本ばかり並ぶのを防ぐ）。
    選んだ本は `shown` に足す。
    """
    seen = shown if shown is not None else set()
    rest = sorted(books, key=lambda b: (not b.cover, b.isbn in seen))   # sorted は安定なので発売日順は崩れない
    out: list[Book] = []
    while rest and len(out) < limit:
        tail = [b.publisher for b in out[-MAX_RUN:]]
        blocked = tail[0] if len(tail) == MAX_RUN and len(set(tail)) == 1 else None
        i = next((i for i, b in enumerate(rest) if b.publisher != blocked), None)
        if i is None:
            break       # 残りが全部同じ出版社。続けて並べるより短くする
        out.append(rest.pop(i))
    if shown is not None:
        shown.update(b.isbn for b in out)
    return out


def ranking_ready(wanted: list[tuple[Book, int]]) -> bool:
    return sum(1 for _, n in wanted if n >= RANK_MIN_VOTES) >= RANK_MIN_BOOKS


# ---------------------------------------------------------------- 今日の目次

QUIZ_MIN_TOC = 8        # 目次がこの行数以上ある本から選ぶ
QUIZ_LINES = (3, 5)     # 見せる行数
QUIZ_REST_DAYS = 30     # この日数のあいだは同じ本を出さない
QUIZ_AHEAD = 2          # 何日先まで決めておくか（日付が変わってから朝の生成までの分と、生成が 1 日止まったときの分）
QUIZ_KEEP_DAYS = 60     # 記録を残す日数

# 章の番号だけを表す頭（第1章 / 第Ⅰ部 / 1. / Chapter 3 / ■ など）
_HEAD = re.compile(
    r"^(?:[\s■□●○◆◇▼▲★☆・•*※\-―—]+"
    r"|第\s*[0-9一二三四五六七八九十百IVXivx]+\s*[章部節編話回講幕巻]"
    r"|(?:chapter|part|section|lesson|step|column|コラム|序章|終章|補章|序|付録|特別付録)\s*[0-9IVXivx]*(?![0-9a-zA-Z])"
    r"|[\[［【(（<〈]?\s*[0-9]+(?:[-.．][0-9]+)*\s*[\]］】)）>〉.．:：、]?(?=\s|\D)"
    r"|[:：.．、|｜/])+\s*", re.I)
_BORING = re.compile(
    r"^(?:は[じし]めに|おわりに|終わりに|始めに|まえがき|あとがき|前書き|後書き|巻頭言|刊行に(?:あたって|寄せて)|刊行の辞|目次|もくじ|索引|"
    r"参考文献|参考資料|引用文献|主要参考文献|文献|初出一覧|初出|謝辞|凡例|年表|年譜|略年譜|注|註|解説|解題|訳者あとがき|訳者解説|"
    r"文庫版あとがき|文庫版まえがき|新書版あとがき|プロローグ|エピローグ|序文|序論|結論|結び|むすび|むすびに|推薦のことば|"
    r"著者紹介|著者略歴|執筆者紹介|編者紹介|奥付|本書の|この本[にの])"
    # 行のどこかにあれば、本の中身ではなく体裁の行
    r"|はじめに|あとがき|はしがき|まえがき|もくじ|目次|刊行?に(?:あたって|[寄よ]せて)|プロフィール|会員募集|ブックガイド|練習問題|出典|リスト$|一覧$")


def _spoilers(b: Book) -> list[str]:
    """目次の行に入っていたら答えがわかってしまう言葉（書名・著者名とその一部）。"""
    words = [b.title, b.subtitle, b.series]
    for t in (b.title, b.subtitle, b.series):
        words += [w for w in re.split(r"[\s　:：・／/「」『』〈〉《》（）()\[\]［］【】〜～―—\-,、。.!！?？&＆]+", t) if len(norm(w)) >= 3]
    for name in b.authors + re.split(r"[\s　,、／/・]+", b.author_line):
        words += [name, *[p for p in re.split(r"[\s　,、・=＝]+", name) if len(norm(p)) >= 2]]
    return sorted({n for n in map(norm, words) if len(n) >= 2})


def quiz_lines(b: Book) -> list[str]:
    """見せてよい目次の行を 3〜5 行。足りなければ空。行の文はもとの目次のまま変えない
    （openBD の利用規約で、データの改変が禁じられている）。"""
    raw = [" ".join(s.split()) for s in b.toc.split("\n") if s.strip()]
    if len(raw) < QUIZ_MIN_TOC:
        return []
    spoilers = _spoilers(b)
    whole = norm(b.full_title)
    good: list[str] = []
    for s in raw:
        body = _HEAD.sub("", unicodedata.normalize("NFKC", s))
        n = norm(body)
        # 短すぎる行、長すぎる行、かなの無い行（人名・地名だけのことが多い）は、見せても手がかりにならない
        if not 6 <= len(n) or len(s) > 60 or not re.search(r"[ぁ-んァ-ヶ]", body):
            continue
        if _BORING.search(body) or "http" in s.lower():
            continue
        full = norm(s)
        if any(w in full for w in spoilers) or n in whole or s in good:
            continue
        good.append(s)
    low, high = QUIZ_LINES
    if len(good) < low:
        return []
    if len(good) <= high:
        return good
    # 本の全体から間をあけて選ぶ（最初と最後の行は必ず入る）
    return [good[round(i * (len(good) - 1) / (high - 1))] for i in range(high)]


def load_quiz(path: Path) -> dict[str, dict]:
    """{日付: {"isbn": …, "lines": […]}}。無い・壊れているときは空。"""
    try:
        days = json.loads(path.read_text(encoding="utf-8")).get("days")
        return days if isinstance(days, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def save_quiz(path: Path, days: dict[str, dict]) -> None:
    path.write_text(json.dumps({"days": dict(sorted(days.items()))}, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")


def plan_quiz(days: dict[str, dict], live: list[Book], today: date) -> dict[str, dict]:
    """今日から QUIZ_AHEAD 日先までの「今日の目次」を決める。すでに決めてある日は変えない
    （同じ日に何度生成しても、データが変わっても、同じ本が出る）。合う本が無い日は入れない。"""
    out = {d: v for d, v in days.items() if d >= (today - timedelta(days=QUIZ_KEEP_DAYS)).isoformat()}
    pool: list[tuple[Book, list[str]]] | None = None
    for ahead in range(QUIZ_AHEAD + 1):
        day = today + timedelta(days=ahead)
        key = day.isoformat()
        if key in out:
            continue
        if pool is None:
            pool = [(b, lines) for b in live if b.cover and not is_exam(b) and (lines := quiz_lines(b))]
        near = {v.get("isbn") for d, v in out.items()
                if abs((date.fromisoformat(d) - day).days) <= QUIZ_REST_DAYS}
        choices = [(b, lines) for b, lines in pool if b.isbn not in near]
        if choices:
            # 日付と ISBN から決める。くじ引きのように散らばり、何度やっても同じになる
            b, lines = min(choices, key=lambda t: hashlib.sha256(f"{key}:{t[0].isbn}".encode()).hexdigest())
            out[key] = {"isbn": b.isbn, "lines": lines}
    return out


def quiz_blocks(days: dict[str, dict], by_isbn: dict[str, Book], today: date) -> list[dict]:
    """トップに埋め込む形。今日の分と、日付が変わったあとに static/day.js が切り替える先の分。"""
    out = []
    for ahead in range(QUIZ_AHEAD + 1):
        day = today + timedelta(days=ahead)
        now = days.get(day.isoformat())
        if not now or now["isbn"] not in by_isbn:
            continue
        before = days.get((day - timedelta(days=1)).isoformat())
        out.append({"day": day, "book": by_isbn[now["isbn"]], "lines": now["lines"],
                    "yesterday": by_isbn.get(before["isbn"]) if before else None})
    return out


# ---------------------------------------------------------------- 年末年始の特集

def newyear(conf: dict, live: list[Book], today: date) -> dict | None:
    """config/newyear.json の特集。期間が終わったら None（自動で消える）。

    日にちまで決まっている本だけを使う（発売日が年月までの本は仮に 1 日としてあるので、
    入れると元日発売だと誤って書いてしまう）。
    """
    try:
        first = date.fromisoformat(conf["new_year_day"])
        until = date.fromisoformat(conf["until"])
    except (KeyError, TypeError, ValueError):
        return None
    if today > until:
        return None
    limit = int(conf.get("limit") or 10)
    ok = sorted([b for b in live if b.month_key() == first.strftime("%Y-%m")
                 and b.pubdate_exact and b.cover and not is_exam(b)], key=lambda b: b.pubdate)
    by_isbn = {b.isbn: b for b in ok}
    listed = {str(r.get("isbn")): (r.get("comment") or "").strip() for r in conf.get("books") or []}
    picked = [by_isbn[i] for i in listed if i in by_isbn][:limit]
    # 設定の本が足りない（発売延期など）ときは、元日の本 → まだ出ていない出版社・ジャンルの本の順に足す
    rest = [b for b in ok if b not in picked]
    while rest and len(picked) < limit:
        pubs, genres = {b.publisher for b in picked}, {b.genre for b in picked}
        b = min(rest, key=lambda b: (b.pubdate != first, b.publisher in pubs, b.genre in genres, not b.description, b.pubdate))
        rest.remove(b)
        picked.append(b)
    if not picked:
        return None
    picked = arrange(sorted(picked, key=lambda b: b.pubdate), limit)
    return {"until": until, "eve": first - timedelta(days=1), "first": first,
            "before": conf.get("greeting_before") or "", "after": conf.get("greeting_after") or "",
            "comments": {i: c for i, c in listed.items() if c},
            "groups": [(name, rows) for name, rows in [
                (f"元日に{'出た' if today > first else '出る'}本", [b for b in picked if b.pubdate == first]),
                (f"{first.month}月に出る本", [b for b in picked if b.pubdate != first])] if rows]}


# ---------------------------------------------------------------- X で紹介

def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _x_url(text: str, url: str) -> str:
    return f"https://x.com/intent/post?text={quote(text, safe='')}&url={quote(url, safe='')}"


def share_book(b: Book, url: str, today: date) -> str:
    """書名・発売日・URL の入った X の投稿画面。X は全角 140 字までなので長い書名は切る。"""
    when = ""
    if b.pubdate:
        day = f"{b.pubdate.day}日" if b.pubdate_exact else ""   # 年月までの本に仮の「1日」を書かない
        when = f"\n{b.pubdate.year}年{b.pubdate.month}月{day}発売{'予定' if b.pubdate > today else ''}"
    return _x_url(f"『{_cut(b.full_title, 90)}』{when}\n", url)


def share_quiz(day: date, lines: list[str], url: str) -> str:
    """「今日の目次」の投稿画面。答え（書名・著者）は書かない。"""
    body = "\n".join(f"・{_cut(s, 28)}" for s in lines[:3])
    return _x_url(f"この目次、どんな本？（{day.month}月{day.day}日の「今日の目次」）\n{body}\n", url)
