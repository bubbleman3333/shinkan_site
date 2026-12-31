"""ビルドが一式のファイルを出すこと。実データではなく、ここで作る数冊分で確かめる。"""
import json
import sys
from datetime import date
from pathlib import Path

import pytest

from shinkan.articles import md_to_html, text_to_html
from shinkan.build import ROOT, Builder, fetch_want_ranking, load_config
from shinkan.links import apply_env, buy_links

TODAY = date(2026, 9, 21)

BOOKS = [
    # 発売済み・Cコードあり・書影あり・内容紹介あり
    {"isbn": "9784873119038", "title": "Real World HTTP", "subtitle": "歴史とコードに学ぶインターネットとウェブ技術",
     "series": "", "volume": "", "authors": [{"name": "渋川 よしき", "role": "著"}],
     "author_line": "渋川よしき", "publisher": "オライリー・ジャパン", "pubdate": "20260918",
     "cover": "https://cover.openbd.jp/9784873119038.jpg", "ccode": "3055",
     "description": "HTTP の歴史をたどりながら、コードを書いて動かして理解する。\n第 2 版では HTTP/3 も扱う。",
     "toc": "1章 HTTP/1.0 の世界\n2章 HTTP/1.1 のシンタックス", "price": 3600, "pages": 500,
     "_meta": {"first_seen": "20260918", "fetched_at": "20260921"}},
    # これから発売・同じ出版社
    {"isbn": "9784101010014", "title": "こころ", "subtitle": "", "series": "新潮文庫", "volume": "",
     "authors": [{"name": "夏目 漱石", "role": "著"}], "author_line": "夏目漱石",
     "publisher": "新潮社", "pubdate": "20261101", "cover": "", "ccode": "0193",
     "description": "", "toc": "", "price": 490, "pages": 320,
     "_meta": {"first_seen": "20260901", "fetched_at": "20260921"}},
    # Cコードなし・著者 2 冊目
    {"isbn": "9784003101018", "title": "坊っちゃん", "subtitle": "", "series": "", "volume": "",
     "authors": [{"name": "夏目 漱石", "role": "著"}], "author_line": "夏目漱石",
     "publisher": "岩波書店", "pubdate": "202609", "cover": "", "ccode": "",
     "description": "", "toc": "", "price": 0, "pages": 0,
     "_meta": {"first_seen": "20260901", "fetched_at": "20260921"}},
    # 窓の外（ページは作るが一覧には出さない）
    {"isbn": "9784088820545", "title": "むかしの本", "subtitle": "", "series": "", "volume": "",
     "authors": [], "author_line": "", "publisher": "集英社", "pubdate": "20200101",
     "cover": "", "ccode": "0979", "description": "", "toc": "", "price": 500, "pages": 200,
     "_meta": {"first_seen": "20200101", "fetched_at": "20260921"}},
]


def build_site(tmp_path: Path, wanted: list | None = None) -> Path:
    """テスト用の数冊でサイトを作る。`wanted` を渡すので API へは通信しない。"""
    data = tmp_path / "books"
    data.mkdir(exist_ok=True)
    for raw in BOOKS:
        (data / f"{raw['isbn']}.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    articles = tmp_path / "articles"
    articles.mkdir(exist_ok=True)
    (articles / "9784873119038.md").write_text("# 訳者のメモ\n\n**第 2 版**です。\n\n- ひとつ\n- ふたつ\n", encoding="utf-8")
    out = tmp_path / "dist"
    n = Builder(out, "https://example.com/shinkan", today=TODAY, data_dir=data,
                article_dir=articles, root=ROOT, wanted=wanted or [],
                quiz_path=tmp_path / "quiz.json", newyear_conf={}).build()
    assert n == len(BOOKS)
    return out


@pytest.fixture
def site(tmp_path: Path) -> Path:
    return build_site(tmp_path)


def read(out: Path, path: str) -> str:
    return (out / path).read_text(encoding="utf-8")


def test_一式のファイルが出る(site: Path):
    for path in ["index.html", "404.html", "robots.txt", "sitemap.xml", "feed.xml", "search.json",
                 ".nojekyll", "static/style.css", "static/favicon.svg", "static/og.png",
                 "about/index.html", "privacy/index.html", "search/index.html",
                 "new/index.html", "this-week/index.html", "next-week/index.html", "upcoming/index.html",
                 "g/index.html", "form/index.html", "p/index.html", "a/index.html", "monthly/index.html",
                 "b/9784873119038/index.html", "b/9784101010014/index.html", "b/9784088820545/index.html",
                 "monthly/2026-09/index.html", "monthly/2026-11/index.html"]:
        assert (site / path).exists(), path


def test_ジャンルと形態と出版社と著者のページが出る(site: Path):
    assert (site / "g/electronics/index.html").exists()        # C3055 → 55 電子通信
    assert (site / "g/japanese-novel/index.html").exists()     # C0193 → 93 日本の小説・物語
    assert (site / "form/tankobon/index.html").exists()
    assert (site / "form/bunko/index.html").exists()           # C0193 の 2 桁目 = 1 文庫
    # 著者ページは 2 冊以上ある人だけ（夏目漱石は 2 冊、渋川よしきは 1 冊）
    from shinkan.model import slugify
    assert (site / f"a/{slugify('夏目 漱石')}/index.html").exists()
    assert not (site / f"a/{slugify('渋川 よしき')}/index.html").exists()


def test_本のページの中身(site: Path):
    html = read(site, "b/9784873119038/index.html")
    assert "Real World HTTP" in html
    assert "オライリー・ジャパン" in html
    assert "2026年9月18日" in html
    assert "https://www.amazon.co.jp/dp/4873119030" in html         # 購入リンク（ISBN10）
    assert "books.rakuten.co.jp" in html and "honto.jp" in html and "kinokuniya" in html
    assert "HTTP の歴史をたどりながら" in html                        # 内容紹介
    assert "出典: openBD / オライリー・ジャパン" in html              # 出典表示
    assert "1章 HTTP/1.0 の世界" in html                             # 目次
    assert "訳者のメモ" in html and "<strong>第 2 版</strong>" in html  # data/articles の差し込み
    assert '"@type":"Book"' in html and '"isbn":"9784873119038"' in html
    assert '"@type":"BreadcrumbList"' in html
    assert '<link rel="canonical" href="https://example.com/shinkan/b/9784873119038/">' in html
    assert 'property="og:image" content="https://cover.openbd.jp/9784873119038.jpg"' in html


def test_書影が無い本はogpが既定の画像になる(site: Path):
    html = read(site, "b/9784101010014/index.html")
    assert 'property="og:image" content="https://example.com/shinkan/static/og.png"' in html
    assert "書影はありません" in html


def test_窓から外れた本はページを残すが一覧と_sitemap_から消える(site: Path):
    html = read(site, "b/9784088820545/index.html")
    assert 'name="robots" content="noindex,follow"' in html
    assert "/b/9784088820545/" not in read(site, "sitemap.xml")
    assert "むかしの本" not in read(site, "new/index.html")
    assert "むかしの本" not in read(site, "search.json")
    # 窓の中の本はちゃんと sitemap に載る
    assert "/b/9784873119038/" in read(site, "sitemap.xml")


def test_今週と来週の振り分け(site: Path):
    # 2026-09-21 は月曜。9/18 は先週、11/1 は先なので「今週の新刊」は 0 冊になる
    assert "該当する本は今のところありません" in read(site, "this-week/index.html")
    assert "全 0 冊" in read(site, "next-week/index.html")
    assert "Real World HTTP" in read(site, "new/index.html")
    assert "こころ" in read(site, "upcoming/index.html")


def test_search_json(site: Path):
    rows = json.loads(read(site, "search.json"))
    by_isbn = {r["i"]: r for r in rows}
    assert len(rows) == 3   # 窓の外の 1 冊は入らない
    assert by_isbn["9784873119038"]["t"] == "Real World HTTP 歴史とコードに学ぶインターネットとウェブ技術"
    assert by_isbn["9784873119038"]["g"] == "電子通信"
    assert by_isbn["9784873119038"]["c"] == 1
    assert by_isbn["9784101010014"]["a"] == ["夏目 漱石"]


def test_sitemap_と_feed_と_robots(site: Path):
    assert "<loc>https://example.com/shinkan/</loc>" in read(site, "sitemap.xml")
    assert "Sitemap: https://example.com/shinkan/sitemap.xml" in read(site, "robots.txt")
    feed = read(site, "feed.xml")
    assert "<title>新刊ウォッチ</title>" in feed and "Real World HTTP" in feed


def test_トップに構造化データと統計が出る(site: Path):
    html = read(site, "index.html")
    assert '"@type":"WebSite"' in html and '"SearchAction"' in html
    assert "新刊ウォッチ" in html


# ---- みんなの「読みたい」とレビュー ----

def test_本のページに読みたいとレビューの欄が出る(site: Path):
    html = read(site, "b/9784873119038/index.html")
    assert '<section id="ugc"' in html
    assert 'data-site="shinkan"' in html
    assert 'data-key="9784873119038"' in html
    assert 'data-api="https://minna-api.rakunowa.workers.dev"' in html
    assert 'src="https://example.com/shinkan/static/ugc.js"' in html
    assert (site / "static/ugc.js").exists()


def test_ugc_api_が空なら機能ごと出さない(tmp_path: Path, monkeypatch):
    site_conf, aff = load_config(ROOT)
    site_conf = dict(site_conf, ugc_api="")
    monkeypatch.setattr("shinkan.build.load_config", lambda root=ROOT: (site_conf, aff))
    out = build_site(tmp_path, wanted=[("9784873119038", 7)])
    html = read(out, "b/9784873119038/index.html")
    assert "ugc" not in html
    assert not (out / "wanted/index.html").exists()
    assert "読みたい" not in read(out, "index.html")


def test_読みたいランキングのページ(tmp_path: Path):
    out = build_site(tmp_path, wanted=[("9784101010014", 12), ("9784873119038", 3),
                                       ("9784088820545", 99),   # 窓の外の本は出さない
                                       ("9780000000000", 50)])  # 手元に無い ISBN は飛ばす
    page = read(out, "wanted/index.html")
    assert "みんなが読みたい本ランキング" in page
    assert "12 人が読みたい" in page and "3 人が読みたい" in page
    assert "むかしの本" not in page and "99 人が読みたい" not in page
    # 票の多い順に並ぶ（構造化データの中は \u エスケープされるので本文だけを見る）
    body = page[page.index('<ul class="cards">'):]
    assert body.index("こころ") < body.index("Real World HTTP")
    # 3 票以上の本が 5 冊そろうまで、トップと横の欄には出さない（test_front.py）
    top = read(out, "index.html")
    assert "みんなが読みたい本" not in top and "12 人が読みたい" not in top
    assert "/wanted/" in read(out, "sitemap.xml")


def test_票がまだ無くてもランキングページは壊れない(site: Path):
    page = read(site, "wanted/index.html")
    assert "まだ票が入っていません" in page
    assert "みんなが読みたい本ランキング" not in read(site, "index.html")


def test_fetch_want_ranking_は失敗しても空を返す(monkeypatch):
    assert fetch_want_ranking("") == []

    def boom(*a, **kw):
        raise OSError("つながらない")

    monkeypatch.setattr("requests.get", boom)
    assert fetch_want_ranking("https://example.com", log=lambda *a: None) == []


def test_fetch_want_ranking(monkeypatch):
    calls = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return [{"key": "9784101010014", "count": 12}, {"key": "9784873119038", "count": 3},
                    {"key": "", "count": 9}, {"key": "9784000000000", "count": 0}]

    def fake_get(url, params=None, timeout=None):
        calls["url"] = url
        calls["params"] = params
        return FakeResponse()

    monkeypatch.setattr("requests.get", fake_get)
    rows = fetch_want_ranking("https://minna-api.example/")
    assert calls["url"] == "https://minna-api.example/v1/top"
    assert calls["params"] == {"site": "shinkan", "kind": "want", "limit": 100}
    # key が空のものと 0 票は落とす
    assert rows == [("9784101010014", 12), ("9784873119038", 3)]


# ---- 小さな Markdown 変換 ----

def test_md_to_html():
    html = md_to_html("# 見出し\n\n段落 **強い**\n\n- 一\n- 二\n")
    assert "<h2>見出し</h2>" in html
    assert "<strong>強い</strong>" in html
    assert "<ul><li>一</li>" in html.replace("\n", "")


def test_text_to_html_はタグをエスケープする():
    assert text_to_html("<script>x</script>") == "<p>&lt;script&gt;x&lt;/script&gt;</p>"


def test_ご意見箱のページとリンクが出る(site: Path):
    page = read(site, "feedback/index.html")
    assert 'id="feedback"' in page and 'data-site="shinkan"' in page
    assert 'data-api="https://minna-api.rakunowa.workers.dev"' in page
    assert 'data-root="https://example.com/shinkan/"' in page
    assert 'content="noindex' in page                                   # 検索には出さない
    assert "feedback/" not in read(site, "sitemap.xml")
    book = read(site, "b/9784873119038/index.html")
    # 上のメニュー・フッター・サイドバーから、見ていたページを添えて開く
    assert book.count('href="https://example.com/shinkan/feedback/?from=/b/9784873119038/"') == 3
    assert "feedback/?from=" not in page                                # 自分へのリンクは出さない


def test_お気に入りのボタンと一覧のページが出る(site: Path):
    import html as htmllib
    import json
    import re
    page = read(site, "favorites/index.html")
    assert 'id="favorites"' in page and 'content="noindex' in page    # 中身は端末にあるので検索には出さない
    assert 'data-data="https://example.com/shinkan/search.json"' in page
    assert "favorites/" not in read(site, "sitemap.xml")
    book = read(site, "b/9784873119038/index.html")
    assert 'href="https://example.com/shinkan/favorites/"' in book       # 上のメニュー
    assert "static/fav.js" in book
    # ボタンには search.json と同じ形の 1 行を、属性として壊れない形で持たせる
    m = re.search(r'class="fav-btn" data-fav="([^"]*)"', book)
    row = json.loads(htmllib.unescape(m.group(1)))
    assert row["i"] == "9784873119038" and set(row) == {"i", "t", "a", "p", "d", "g", "f", "c", "y", "s"}


def test_前回から増えた本の器と印の材料が出る(site: Path):
    rows = json.loads(read(site, "search.json"))
    # s はサイトに初めて載った日。取り込みの記録（_meta.first_seen）が無い本は空
    assert all("s" in r for r in rows)
    assert all(r["s"] == "" or len(r["s"]) == 10 for r in rows)
    page = read(site, "since/index.html")
    assert 'id="since-all"' in page and 'content="noindex' in page
    assert "since/" not in read(site, "sitemap.xml")
    top = read(site, "index.html")
    assert 'id="since-box"' in top and 'data-page="https://example.com/shinkan/since/"' in top
    assert "static/since.js" in top
    # 一覧のカードは、載った日がわかる本だけ data-s を持つ
    with_s = [r for r in rows if r["s"]]
    assert with_s
    for r in with_s:
        assert f'data-s="{r["s"]}"' in read(site, "new/index.html")


# ---- 購入リンクのアフィリエイト ----

def test_アフィリエイトIDは環境変数から付き_未設定なら素のURLのまま():
    isbn = "9784873119038"
    plain = {l["name"]: l["url"] for l in buy_links(isbn, "x", apply_env({}, {}))}
    assert plain["Amazon"] == "https://www.amazon.co.jp/dp/4873119030"
    assert plain["楽天ブックス"] == f"https://books.rakuten.co.jp/search?sitem={isbn}"
    # GitHub Actions は未設定の変数を空文字で渡す
    empty = apply_env({}, {"AMAZON_ASSOCIATE_TAG": "", "RAKUTEN_AFFILIATE_ID": " "})
    assert {l["name"]: l["url"] for l in buy_links(isbn, "x", empty)} == plain
    env = apply_env({"amazon_tag": "old-22"}, {"AMAZON_ASSOCIATE_TAG": "new-22", "RAKUTEN_AFFILIATE_ID": "1a.2b.3c.4d"})
    on = {l["name"]: l["url"] for l in buy_links(isbn, "x", env)}
    assert on["Amazon"] == plain["Amazon"] + "?tag=new-22"
    assert on["楽天ブックス"] == ("https://hb.afl.rakuten.co.jp/hgc/1a.2b.3c.4d/?pc="
                              "https%3A%2F%2Fbooks.rakuten.co.jp%2Fsearch%3Fsitem%3D9784873119038")
    assert on["honto"] == plain["honto"]


def test_広告の表示はIDを設定したときだけ出る(tmp_path: Path, monkeypatch):
    for key in ("AMAZON_ASSOCIATE_TAG", "RAKUTEN_AFFILIATE_ID"):
        monkeypatch.delenv(key, raising=False)
    assert "【広告】" not in read(build_site(tmp_path), "b/9784873119038/index.html")
    monkeypatch.setenv("AMAZON_ASSOCIATE_TAG", "test-22")
    html = read(build_site(tmp_path), "b/9784873119038/index.html")
    assert "【広告】" in html and "適格販売により収入" in html and "?tag=test-22" in html


# ---- 固定ページ・レーダー・今日発売・カレンダー・検索 ----

def test_プライバシーポリシーのサイト内リンクがHTMLになる(site: Path):
    html = read(site, "privacy/index.html")
    assert '<a href="https://example.com/shinkan/feedback/">ご意見・ご要望</a>' in html
    assert "](/" not in html and "GitHub Pages" not in html and "Cloudflare Workers" in html


def test_レーダーの器(site: Path):
    page = read(site, "radar/index.html")
    assert 'id="radar-page"' in page and 'content="noindex' in page
    assert "radar/" not in read(site, "sitemap.xml")
    top = read(site, "index.html")
    assert 'id="radar-box"' in top and "static/radar.js" in top


def today_section(html: str) -> str:
    return html[html.index('id="today-box"'):html.index("<template>")]


def test_今日発売の本(tmp_path: Path, monkeypatch):
    assert "本日発売の掲載本はありません" in today_section(read(build_site(tmp_path), "index.html"))
    monkeypatch.setattr(sys.modules[__name__], "TODAY", date(2026, 9, 18))
    sec = today_section(read(build_site(tmp_path), "index.html"))
    assert "Real World HTTP" in sec and "ありません" not in sec
    # 9 月 1 日: 「202609」としか登録されていない本は、1 日発売とは言えないので出さない
    monkeypatch.setattr(sys.modules[__name__], "TODAY", date(2026, 9, 1))
    sec = today_section(read(build_site(tmp_path), "index.html"))
    assert "坊っちゃん" not in sec and "本日発売の掲載本はありません" in sec


def test_カレンダーはこれから発売で日にちが決まっている本だけ(site: Path):
    html = read(site, "b/9784101010014/index.html")
    assert "発売日にカレンダーへ追加" in html
    assert "dates=20261101%2F20261102" in html and "calendar.google.com" in html
    raw = (site / "b/9784101010014/9784101010014.ics").read_bytes()
    assert b"\r\r\n" not in raw and raw.count(b"\n") == raw.count(b"\r\n")
    assert all(len(line) <= 75 for line in raw.split(b"\r\n"))
    text = raw.decode("utf-8").replace("\r\n ", "")
    assert "DTSTART;VALUE=DATE:20261101" in text and "DTEND;VALUE=DATE:20261102" in text
    assert "SUMMARY:【発売日】こころ" in text and "https://example.com/shinkan/b/9784101010014/" in text
    for isbn in ("9784873119038", "9784003101018"):   # 発売済み・年月まで
        assert "発売日にカレンダーへ追加" not in read(site, f"b/{isbn}/index.html")
        assert not (site / f"b/{isbn}/{isbn}.ics").exists()


def test_発売前の注目ランキング(tmp_path: Path):
    out = build_site(tmp_path, wanted=[("9784873119038", 9), ("9784101010014", 2)])
    page = read(out, "wanted/index.html")
    soon = page[page.index("発売前の注目ランキング</h2>"):page.index("すべての本のランキング")]
    assert "こころ" in soon and "Real World HTTP" not in soon
    assert "発売前の注目ランキング" not in read(out, "index.html")   # 票がそろうまでトップには出さない
    # 票が発売済みの本にしか無いとき
    out = build_site(tmp_path, wanted=[("9784873119038", 9)])
    assert "発売前の本には、まだ票が入っていません" in read(out, "wanted/index.html")
    assert "発売前の注目ランキング" not in read(out, "index.html")


def test_内容紹介と目次は別のファイルに出る(site: Path):
    texts = json.loads(read(site, "search-text.json"))
    assert set(texts) == {"9784873119038"}   # どちらも無い本と、窓の外の本は入らない
    desc, toc = texts["9784873119038"]
    assert "HTTP/3" in desc and "シンタックス" in toc
    assert "シンタックス" not in read(site, "search.json")
    rows = {r["i"]: r for r in json.loads(read(site, "search.json"))}
    assert rows["9784101010014"]["e"] == "新潮文庫"
    assert rows["9784003101018"]["m"] == 1 and "m" not in rows["9784101010014"]
