"""トップページの見せ方（shinkan/front.py）。"""
import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from shinkan import front
from shinkan.build import ROOT, Builder, book_row
from shinkan.model import Book

TODAY = date(2026, 12, 31)
TOC = "はじめに\n第1章\n第1章 猫はなぜ箱に入るのか\n第2章 ねむる場所のひみつ\n第3章 しっぽで話すということ\n" \
      "第4章 やまだ流のごはん\n第5章 雨の日のすごし方\n第6章 となりの犬とのつきあい\n猫の手帖ができるまで\nあとがき"


def book(n: int = 1, **kw) -> Book:
    raw = {"isbn": f"978{n:010d}", "title": f"本その{n}", "publisher": f"出版社{n}", "pubdate": "20261230",
           "cover": f"https://cover.openbd.jp/978{n:010d}.jpg", "toc": "", "authors": []}
    raw.update(kw)
    return Book.from_raw(raw)


@pytest.mark.parametrize("title,publisher", [
    ("岩手県の教職教養過去問 '28年度版", "協同出版"),
    ("群馬県の養護教諭参考書 '28年度版", "協同出版"),
    ("東京都の英語科 : 参考書 5", "協同出版"),
    ("みんなが欲しかった!簿記の教科書日商1級商業簿記会計学. 1", "TAC株式会社出版事業部"),
    ("日商簿記２級とおるテキスト商業簿記【第４版】", "ネットスクール出版"),
    ("2027年版 電験2種模範解答集", "電気書院"),
    ("第1種放射線取扱主任者試験問題集 2027年版", "通商産業研究社"),
    ("ユーキャンの調理師速習レッスン. 2027年版", "自由国民社"),
])
def test_試験の本(title, publisher):
    assert front.is_exam(book(title=title, publisher=publisher))


@pytest.mark.parametrize("title,publisher", [
    ("こわい問題集 = SCARY PROBLEMS DRILL", "スターツ出版"),
    ("親子でつかむ「やってよかった」中学受験", "晶文社"),
    ("全国のあいつぐ差別事件　2026年度版", "解放出版社"),
    ("政府機関等の対策基準策定のためのガイドライン（令和7年度版）", "信山社出版"),
    ("メディカル・キュイジーヌ 日常の食卓から中医学・薬膳の試験対策まで", "虹有社"),
    ("半導体の世紀 その誕生からAI時代まで", "電気書院"),
    ("個人事業の経理と節税 : フリーランス自営業者. '27年版", "成美堂出版"),
    ("ニッポンの大地震 地学でわかる予測と対策", "筑摩書房"),
    ("サクッとわかる貿易実務【第６版】", "ネットスクール出版"),
])
def test_普通の本は巻き込まない(title, publisher):
    assert not front.is_exam(book(title=title, publisher=publisher))


def test_並べ方は表紙が先で同じ出版社は2冊まで():
    books = [book(1, cover=""), book(2, publisher="A"), book(3, publisher="A"), book(4, publisher="A"), book(5, publisher="B")]
    assert [int(b.isbn[3:]) for b in front.arrange(books, 10)] == [2, 3, 5, 4, 1]
    # 1 社しか残っていなければ、続けて並べずに短くする
    assert len(front.arrange([book(n, publisher="A") for n in range(1, 6)], 10)) == 2


def test_上の欄に出した本は後回しにするが表紙なしよりは先():
    a, b, c = book(1), book(2), book(3, cover="")
    shown = {a.isbn}
    assert front.arrange([a, b, c], 3, shown) == [b, a, c]
    assert shown == {a.isbn, b.isbn, c.isbn}


def test_ランキングは3票以上が5冊そろってから():
    votes = [(book(n), 3) for n in range(4)]
    assert not front.ranking_ready(votes + [(book(9), 2)])
    assert front.ranking_ready(votes + [(book(9), 3)])


def test_目次の行は答えと決まり文句を除く():
    lines = front.quiz_lines(book(title="猫の手帖", authors=[{"name": "山田 やまだ", "role": "著"}], toc=TOC))
    assert lines == ["第1章 猫はなぜ箱に入るのか", "第2章 ねむる場所のひみつ", "第3章 しっぽで話すということ",
                     "第5章 雨の日のすごし方", "第6章 となりの犬とのつきあい"]
    assert front.quiz_lines(book(toc="短い目次です\n二行目の目次です")) == []


def quiz_books(count: int) -> list[Book]:
    return [book(n, toc=TOC) for n in range(1, count + 1)]


def test_今日の目次は決めた日を変えず30日は同じ本を出さない():
    books = quiz_books(40)
    days: dict = {}
    for i in range(60):
        before = dict(days)
        days = front.plan_quiz(days, books[i % 3:], TODAY + timedelta(days=i))   # 日ごとに中身が少し変わっても
        assert all(days[d] == v for d, v in before.items() if d in days)
    order = [days[d]["isbn"] for d in sorted(days)]
    assert all(order[i] not in order[max(0, i - 30):i] for i in range(len(order)))
    assert front.plan_quiz({}, books, TODAY) == front.plan_quiz({}, books[::-1], TODAY)


def test_今日の目次は合う本が無ければ出さない():
    exam = book(1, title="過去問", toc=TOC)
    assert front.plan_quiz({}, [book(2), book(3, cover="", toc=TOC), exam], TODAY) == {}


NEWYEAR = {"new_year_day": "2027-01-01", "until": "2027-01-07", "limit": 3, "greeting_before": "よいお年を",
           "greeting_after": "あけまして", "books": [{"isbn": "9780000000003", "comment": "<好き>"}, {"isbn": "9780000000004"}]}


def test_年末年始の特集():
    books = [book(1, pubdate="20270101"), book(2, pubdate="202701"),            # 2 は日にちが未定
             book(3, pubdate="20270120"), book(4, pubdate="20270115", cover=""), book(5, pubdate="20270201"),
             book(6, pubdate="20270110", title="過去問")]
    ny = front.newyear(NEWYEAR, books, TODAY)
    assert [(n, [int(b.isbn[3:]) for b in rows]) for n, rows in ny["groups"]] == [("元日に出る本", [1]), ("1月に出る本", [3])]
    assert ny["comments"] == {"9780000000003": "<好き>"}
    assert front.newyear(NEWYEAR, books, date(2027, 1, 7)) and front.newyear(NEWYEAR, books, date(2027, 1, 8)) is None
    assert front.newyear({}, books, TODAY) is None


def test_設定ファイルのひと言は書かなければ出ない():
    conf = json.loads((ROOT / "config" / "newyear.json").read_text(encoding="utf-8"))
    assert all(set(r) == {"isbn", "title", "comment"} for r in conf["books"])


def share(url: str) -> dict:
    assert url.startswith("https://x.com/intent/post?")
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def test_Xの投稿画面():
    q = share(front.share_book(book(title="A&B #1", pubdate="20270115"), "https://e.com/b/1/", TODAY))
    assert q == {"text": "『A&B #1』\n2027年1月15日発売予定\n", "url": "https://e.com/b/1/"}
    assert "2027年1月発売予定" in share(front.share_book(book(pubdate="202701"), "u", TODAY))["text"]   # 仮の 1 日は書かない
    assert len(share(front.share_book(book(title="長" * 300), "u", TODAY))["text"]) < 125


def build(tmp_path: Path, books: list[dict], today: date = TODAY, wanted=None, newyear=NEWYEAR) -> Path:
    data = tmp_path / "books"
    data.mkdir(exist_ok=True)
    for raw in books:
        (data / f"{raw['isbn']}.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "dist"
    Builder(out, "https://example.com", today=today, data_dir=data, article_dir=tmp_path, root=ROOT,
            wanted=wanted or [], quiz_path=tmp_path / "quiz.json", newyear_conf=newyear).build()
    return out


def raw(n: int, **kw) -> dict:
    return {"isbn": f"978{n:010d}", "title": f"題名{n}", "publisher": f"出版社{n}", "pubdate": "20261230",
            "cover": f"https://cover.openbd.jp/978{n:010d}.jpg", "toc": "", "authors": [], **kw}


def test_トップに全部つながる(tmp_path: Path):
    books = [raw(n, toc=TOC) for n in range(1, 6)] + [raw(6, title="税理士試験過去問"), raw(7, pubdate="20270120")]
    conf = {**NEWYEAR, "books": [{"isbn": "9780000000007", "comment": "<好き>"}]}
    out = build(tmp_path, books, wanted=[(b["isbn"], 3) for b in books[:5]], newyear=conf)
    top = (out / "index.html").read_text(encoding="utf-8")
    quiz = top[top.index('id="toc-quiz"'):top.index('class="newyear"')]
    assert quiz.count("この目次、どんな本？</h2>") == 3 and 'data-from="2027-01-02"' in quiz
    assert quiz.count("昨日の答え") == 2                     # 初日には昨日が無い
    shared = [front.share_quiz(TODAY, front.quiz_lines(Book.from_raw(books[0])), "https://example.com/")]
    assert "題名" not in share(shared[0])["text"] and "猫はなぜ箱に入るのか" in share(shared[0])["text"]
    assert "よいお年を" in top and "&lt;好き&gt;" in top       # ひと言は文字のまま出す
    assert "みんなが読みたい本ランキング" in top and "sidebar" in top
    exam = top.index("<h2>試験・資格の本</h2>")
    assert "税理士試験過去問" not in top[:exam] and "税理士試験過去問" in top[exam:]
    for path in ("exam/index.html", "new/index.html", "search.json", "b/9780000000006/index.html"):
        assert "税理士試験過去問" in (out / path).read_text(encoding="utf-8")
    page = (out / "b/9780000000001/index.html").read_text(encoding="utf-8")
    assert "X で紹介する" in page and 'name="twitter:card" content="summary"' in page
    assert 'property="og:title" content="題名1' in page
    assert book_row(Book.from_raw(books[5]))["k"] == 1 and "k" not in book_row(Book.from_raw(books[0]))


def test_1月8日には特集が無い(tmp_path: Path):
    top = (build(tmp_path, [raw(7, pubdate="20270120")], today=date(2027, 1, 8)) / "index.html").read_text(encoding="utf-8")
    assert 'class="newyear"' not in top and 'id="toc-quiz"' not in top
