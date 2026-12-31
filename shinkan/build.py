"""data/ から dist/ に静的サイトを書き出す。"""
from __future__ import annotations

import json
import shutil
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .articles import ARTICLE_DIR, article_for, md_to_html, text_to_html, toc_to_html
from . import calendar as cal
from . import front
from .links import apply_env, buy_links, rakuten_wrapper
from .model import (AUDIENCES, FORM_SLUGS, FORMS, GENRE_GROUPS, GENRES, JST, Book,
                    genre_name, genre_slug, today_jst)
from .openbd import FUTURE_DAYS, PAST_DAYS

ROOT = Path(__file__).resolve().parent.parent
PER_PAGE = 48
MIN_AUTHOR_BOOKS = 2   # これ未満しか無い著者はページを作らない（1 冊だけのページが増えすぎるため）
MONTHS_KEPT = 8


def load_books(data_dir: Path) -> list[Book]:
    out = []
    for path in sorted(data_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if raw.get("title") and raw.get("isbn"):
            out.append(Book.from_raw(raw))
    return out


def load_config(root: Path = ROOT) -> tuple[dict, dict]:
    site = json.loads((root / "config" / "site.json").read_text(encoding="utf-8"))
    aff = json.loads((root / "config" / "affiliate.json").read_text(encoding="utf-8"))
    return site, apply_env(aff)


def load_newyear(root: Path = ROOT) -> dict:
    """年末年始の特集の設定。ファイルを消せば特集ごと消える。書き間違えたときは、黙って消さずに生成を止める。"""
    path = root / "config" / "newyear.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def fetch_want_ranking(api: str, limit: int = 100, timeout: float = 15, log=print) -> list[tuple[str, int]]:
    """みんなの投稿 API（minna_api）から「読みたい」票の多い ISBN を取る。

    ビルドの途中でネットに出る唯一の場所。**失敗しても生成は止めない**
    （ランキングが空になるだけ。API を止めてもサイトは壊れない）。
    戻り値は [(ISBN13, 票数), ...] の多い順。
    """
    if not api:
        return []
    try:
        import requests

        r = requests.get(f"{api.rstrip('/')}/v1/top",
                         params={"site": "shinkan", "kind": "want", "limit": limit}, timeout=timeout)
        r.raise_for_status()
        rows = r.json()
        if not isinstance(rows, list):
            return []
        out = []
        for row in rows:
            key = str((row or {}).get("key") or "")
            count = int((row or {}).get("count") or 0)
            if key and count > 0:
                out.append((key, count))
        return out
    except Exception as e:  # noqa: BLE001 - API が落ちていてもビルドは通す
        log(f"「読みたい」ランキングを取れなかったので空にした: {e}")
        return []


def fmt_date(d: date | None) -> str:
    if not d:
        return "発売日未定"
    return f"{d.year}年{d.month}月{d.day}日"


def fmt_md(d: date | None) -> str:
    return f"{d.month}/{d.day}" if d else "未定"


def yen(n: int | None) -> str:
    return f"{int(n):,}円" if n else "価格未定"


class Builder:
    def __init__(self, out_dir: Path, site_url: str, today: date | None = None, data_dir: Path | None = None,
                 article_dir: Path = ARTICLE_DIR, root: Path = ROOT,
                 wanted: list[tuple[str, int]] | None = None,
                 quiz_path: Path | None = None, newyear_conf: dict | None = None):
        self.out = out_dir
        self.site_url = site_url.rstrip("/")
        self.today = today or today_jst()
        self.data_dir = data_dir or root / "data" / "books"
        self.article_dir = article_dir
        self.root = root
        self.site, self.aff = load_config(root)
        self.quiz_path = quiz_path or root / "data" / "quiz.json"
        self.newyear_conf = newyear_conf if newyear_conf is not None else load_newyear(root)
        # 「読みたい」ランキングの元データ。渡されなければ API から取る（テストは渡して通信しない）
        self.wanted_raw = wanted if wanted is not None else fetch_want_ranking(self.site.get("ugc_api", ""))
        self.env = Environment(loader=FileSystemLoader(root / "templates"),
                               autoescape=select_autoescape(["html", "xml"]))
        self.env.filters["yen"] = yen
        self.env.filters["date"] = fmt_date
        self.env.filters["md"] = fmt_md
        self.env.filters["share"] = lambda b: front.share_book(b, self.url(b.path), self.today)
        self.env.globals.update(url=self.url, site=self.site, ads=self.aff, today=self.today,
                                amazon_on=bool(self.aff.get("amazon_tag")),
                                affiliate_on=bool(self.aff.get("amazon_tag") or rakuten_wrapper(self.aff)),
                                genre_name=genre_name, genre_slug=genre_slug,
                                AUDIENCES=AUDIENCES, FORMS=FORMS)
        self.sitemap: list[tuple[str, date | None]] = []

    # ---- 部品 ----
    def url(self, path: str = "") -> str:
        return f"{self.site_url}/{path.lstrip('/')}"

    def write(self, path: str, text: str) -> None:
        target = self.out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="")   # .ics の改行（CRLF）を変えない

    def render(self, template: str, path: str, *, noindex: bool = False, lastmod: date | None = None, **ctx) -> None:
        canonical = self.url(path.replace("index.html", ""))
        html = self.env.get_template(template).render(canonical=canonical, noindex=noindex, **ctx)
        self.write(path, html)
        if not noindex:
            self.sitemap.append((canonical, lastmod))

    def paginate(self, base: str, items: list[Book], *, title: str, description: str,
                 noindex: bool = False, template: str = "list.html", **ctx) -> None:
        pages = max(1, (len(items) + PER_PAGE - 1) // PER_PAGE)
        for i in range(pages):
            chunk = items[i * PER_PAGE:(i + 1) * PER_PAGE]
            path = f"{base}index.html" if i == 0 else f"{base}page/{i + 1}/index.html"
            self.render(template, path, noindex=noindex,
                        title=title if i == 0 else f"{title}（{i + 1}ページ目）",
                        description=description, items=chunk, page=i + 1, pages=pages, base=base,
                        count=len(items), **ctx)

    def live_books(self, books: list[Book]) -> list[Book]:
        """窓（直近 PAST_DAYS 日〜これから FUTURE_DAYS 日）に入る本。"""
        start = self.today - timedelta(days=PAST_DAYS)
        end = self.today + timedelta(days=FUTURE_DAYS)
        return [b for b in books if b.pubdate and start <= b.pubdate <= end]

    # ---- 本体 ----
    def build(self) -> int:
        if self.out.exists():
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True)
        shutil.copytree(self.root / "static", self.out / "static")
        books = load_books(self.data_dir)
        today = self.today

        # 窓に入る本だけを一覧に出す。
        # 窓から外れた本のページは残す（リンク切れを作らないため）が、一覧と sitemap からは消える。
        live = self.live_books(books)
        live_set = {b.isbn for b in live}
        dropped = [b for b in books if b.isbn not in live_set]

        by_pub_desc = sorted(live, key=lambda b: (b.pubdate or date.min), reverse=True)
        released = [b for b in by_pub_desc if b.pubdate <= today]
        upcoming = sorted([b for b in live if b.pubdate > today], key=lambda b: b.pubdate)

        # 今週（月〜日）と来週
        monday = today - timedelta(days=today.weekday())
        this_week = sorted([b for b in live if monday <= b.pubdate < monday + timedelta(days=7)],
                           key=lambda b: b.pubdate, reverse=True)
        next_week = sorted([b for b in live if monday + timedelta(days=7) <= b.pubdate < monday + timedelta(days=14)],
                           key=lambda b: b.pubdate)

        by_genre: dict[str, list[Book]] = defaultdict(list)
        by_form: dict[str, list[Book]] = defaultdict(list)
        by_publisher: dict[str, list[Book]] = defaultdict(list)
        by_author: dict[str, list[Book]] = defaultdict(list)
        by_month: dict[str, list[Book]] = defaultdict(list)
        for b in live:
            if b.genre_code in GENRES:
                by_genre[b.genre_code].append(b)
            if b.form_code in FORMS:
                by_form[b.form_code].append(b)
            by_publisher[b.publisher].append(b)
            for name in b.authors:
                by_author[name].append(b)
            key = b.month_key()
            if key:
                by_month[key].append(b)

        def newest(lst: list[Book]) -> list[Book]:
            return sorted(lst, key=lambda b: (b.pubdate or date.min), reverse=True)

        genre_index = sorted(((c, GENRES[c][0], GENRES[c][1], len(v)) for c, v in by_genre.items()),
                             key=lambda t: -t[3])
        form_index = sorted(((c, FORMS[c], FORM_SLUGS[c], len(v)) for c, v in by_form.items()), key=lambda t: -t[3])
        pub_index = sorted(((p, v[0].publisher_slug, len(v)) for p, v in by_publisher.items()),
                           key=lambda t: (-t[2], t[0]))
        author_index = sorted(((a, v[0].author_slug(a), len(v)) for a, v in by_author.items() if len(v) >= MIN_AUTHOR_BOOKS),
                              key=lambda t: (-t[2], t[0]))
        months = sorted(by_month.keys(), reverse=True)[:MONTHS_KEPT]

        group_index = []
        for name, codes in GENRE_GROUPS:
            rows = [(c, GENRES[c][0], GENRES[c][1], len(by_genre.get(c, []))) for c in codes if by_genre.get(c)]
            if rows:
                group_index.append((name, sorted(rows, key=lambda t: -t[3])))

        # 「読みたい」ランキング。手元にある本だけを、票の多い順に並べる
        # （票が入っていても発売から時間が経って一覧から外れた本は出さない）
        by_isbn = {b.isbn: b for b in live}
        wanted = [(by_isbn[k], n) for k, n in self.wanted_raw if k in by_isbn]

        # まだ発売されていない本だけの「注目ランキング」。同じ票数なら発売が近い順
        wanted_soon = sorted([(b, n) for b, n in wanted if b.pubdate > today], key=lambda t: (-t[1], t[0].pubdate))
        # 今日発売の本。発売日が年月までの本（仮に 1 日としてある）は入れない
        today_books = [b for b in live if b.pubdate == today and b.pubdate_exact]
        today_books.sort(key=lambda b: (not b.cover, not b.description, b.isbn))

        # トップと横の欄。試験・資格の本は別枠にし、表紙のある本を先に、同じ出版社が続かないように並べる
        exams = [b for b in by_pub_desc if front.is_exam(b)]
        exam_set = {b.isbn for b in exams}

        def top(lst: list[Book], limit: int, shown: set[str] | None = None) -> list[Book]:
            return front.arrange([b for b in lst if b.isbn not in exam_set], limit, shown)

        shown: set[str] = set()
        ranking = front.ranking_ready(wanted)   # 票がたまるまでは、トップと横の欄にランキングを出さない
        quiz_days = front.plan_quiz(front.load_quiz(self.quiz_path), live, today)
        quiz = front.quiz_blocks(quiz_days, {b.isbn: b for b in books}, today)
        for q in quiz:
            q["share"] = front.share_quiz(q["day"], q["lines"], self.url())

        self.env.globals.update(
            genre_index=genre_index, form_index=form_index, group_index=group_index,
            pub_index=pub_index[:40], month_index=[(m, len(by_month[m])) for m in months],
            author_pages={a for a, _, _ in author_index}, publisher_pages=set(by_publisher),
            sidebar_soon=top(upcoming, 6), sidebar_new=top(released, 6), sidebar_wanted=wanted[:5] if ranking else [],
            stats=dict(total=len(live), released=len(released), upcoming=len(upcoming),
                       this_week=len(this_week), next_week=len(next_week),
                       publishers=len(by_publisher), authors=len(by_author), archived=len(dropped),
                       updated=max((b.fetched_at for b in books if b.fetched_at), default=today)))

        # ---- 本ごとのページ ----
        for b in books:
            same = [r for r in newest(by_genre.get(b.genre_code, [])) if r.isbn != b.isbn][:8]
            taken = {r.isbn for r in same} | {b.isbn}
            if len(same) < 8:
                same += [r for r in newest(by_publisher.get(b.publisher, []))
                         if r.isbn not in taken][:8 - len(same)]
            art = article_for(b.isbn, self.article_dir)
            page_url = self.url(b.path)
            calendar = None
            if cal.can_add(b, today):
                self.write(f"{b.path}{b.isbn}.ics", cal.ics(b, page_url, today))
                calendar = {"google": cal.google_url(b, page_url), "ics": self.url(f"{b.path}{b.isbn}.ics")}
            self.render("book.html", f"{b.path}index.html", b=b, art=art, same=same,
                        desc_html=text_to_html(b.description), toc_html=toc_to_html(b.toc),
                        links=buy_links(b.isbn, b.full_title, self.aff), fav_row=book_row(b), calendar=calendar,
                        noindex=b.isbn not in live_set, lastmod=b.fetched_at)

        # ---- 一覧 ----
        self.render("index.html", "index.html", this_week=top(this_week, 12, shown), next_week=top(next_week, 12, shown),
                    upcoming=top(upcoming, 12, shown), released=top(released, 12, shown),
                    wanted=wanted[:10] if ranking else [], wanted_soon=wanted_soon[:10] if ranking else [],
                    today_books=top(today_books, 8), today_count=len(today_books),
                    exams=front.arrange(exams, 6), exam_count=len(exams), quiz=quiz,
                    newyear=front.newyear(self.newyear_conf, live, today),
                    covers=top([b for b in by_pub_desc if b.cover], 18))
        if self.site.get("ugc_api"):
            self.render("wanted.html", "wanted/index.html", title="みんなが読みたい本ランキング",
                        description="本のページの「読みたい」ボタンで集まった票を集計したランキングです。1 人 1 日 1 票、毎朝の生成時に取り込んでいます。",
                        items=wanted, soon=wanted_soon)
        self.paginate("new/", by_pub_desc, title="新刊一覧（発売日順）",
                      description=f"直近{PAST_DAYS}日に発売された本とこれから{FUTURE_DAYS}日以内に発売される本を、発売日の新しい順に並べています。")
        self.paginate("this-week/", this_week, title="今週の新刊",
                      description=f"{monday.month}月{monday.day}日からの 1 週間に発売された本のまとめです。毎朝自動で更新しています。")
        self.paginate("next-week/", next_week, title="来週発売の本",
                      description="来週発売される本の一覧です。予約や取り置きの参考にどうぞ。")
        self.paginate("upcoming/", upcoming, title="発売予定の本",
                      description=f"これから{FUTURE_DAYS}日以内に発売予定の本を、発売日が近い順に並べています。")
        self.paginate("exam/", exams, title="試験・資格の本",
                      description="教員採用試験・資格試験・入試などの過去問、問題集、受験参考書をまとめています。発売日の新しい順です。")
        for code, name, slug, _ in genre_index:
            self.paginate(f"g/{slug}/", newest(by_genre[code]), title=f"{name}の新刊",
                          description=f"Cコードの内容分類が「{name}」の新刊・発売予定の本の一覧です。",
                          kind="genre", key=name)
        for code, name, slug, _ in form_index:
            self.paginate(f"form/{slug}/", newest(by_form[code]), title=f"{name}の新刊",
                          description=f"{name}として登録されている新刊・発売予定の本の一覧です。",
                          kind="form", key=name)
        for name, slug, _ in pub_index:
            self.paginate(f"p/{slug}/", newest(by_publisher[name]), title=f"{name}の新刊",
                          description=f"{name}が刊行した直近の本と、これから発売される本の一覧です。",
                          kind="publisher", key=name)
        for name, slug, _ in author_index:
            self.paginate(f"a/{slug}/", newest(by_author[name]), title=f"{name}の新刊",
                          description=f"{name}が関わった直近の本と、これから発売される本の一覧です。",
                          kind="author", key=name)
        for m in months:
            y, mo = m.split("-")
            self.paginate(f"monthly/{m}/", newest(by_month[m]), title=f"{y}年{int(mo)}月の新刊まとめ",
                          description=f"{y}年{int(mo)}月に発売された（発売される）本 {len(by_month[m])} 冊のまとめです。")

        self.render("genres.html", "g/index.html", title="ジャンル別の新刊",
                    description="Cコード（日本図書コード）の内容分類ごとに新刊を並べています。")
        self.render("table.html", "form/index.html", title="形態別の新刊（文庫・新書・コミックなど）",
                    description="文庫・新書・コミック・絵本など、本の形態ごとの新刊一覧です。",
                    rows=[(n, f"form/{s}/", c) for _, n, s, c in form_index], head="形態")
        self.render("table.html", "p/index.html", title="出版社別の新刊",
                    description="出版社ごとの新刊・発売予定の冊数です。多い順に並べています。",
                    rows=[(n, f"p/{s}/", c) for n, s, c in pub_index], head="出版社")
        self.render("table.html", "a/index.html", title="著者別の新刊",
                    description=f"直近の新刊を{MIN_AUTHOR_BOOKS}冊以上出している著者の一覧です。",
                    rows=[(n, f"a/{s}/", c) for n, s, c in author_index], head="著者")
        self.render("table.html", "monthly/index.html", title="月別の新刊まとめ",
                    description="発売月ごとの新刊まとめです。",
                    rows=[(f"{m[:4]}年{int(m[5:])}月", f"monthly/{m}/", len(by_month[m])) for m in months],
                    head="発売月")
        self.render("search.html", "search/index.html", title="新刊を探す",
                    description="書名・著者・出版社・内容紹介・目次・ジャンル・発売日から、いま出たばかりの本とこれから出る本を絞り込めます。")

        # ---- 固定ページ ----
        for name in ("about", "privacy"):
            text = (self.root / "content" / f"{name}.md").read_text(encoding="utf-8")
            title = text.splitlines()[0].lstrip("# ").strip()
            body = md_to_html("\n".join(text.splitlines()[1:])).replace('href="/', f'href="{self.url()}')
            self.render("page.html", f"{name}/index.html", title=title, description=title, body=body)
        # お気に入り。中身は端末（localStorage）にあるので、ページは空の器だけ
        self.render("favorites.html", "favorites/index.html", noindex=True, title="お気に入り",
                    description="お気に入りに入れた本の一覧です。発売日が近い順に並びます。")
        # マイ新刊レーダー。登録した名前は端末にしか無いので、これも器だけ（static/radar.js が描く）
        self.render("radar.html", "radar/index.html", noindex=True, title="マイ新刊レーダー",
                    description="好きな著者・出版社・気になるキーワードを登録しておくと、一致する新刊と発売予定の本が並びます。")
        # 前回から増えた本。前回いつ来たかは端末にしか無いので、これも器だけ（static/since.js が描く）
        self.render("since.html", "since/index.html", noindex=True, title="前回から増えた本",
                    description="前回このサイトを見たあとに新しく載った本の一覧です。")
        if self.site.get("feedback_api"):
            # ご意見箱。中身の薄いページなので検索には出さない
            self.render("feedback.html", "feedback/index.html", noindex=True, title="ご意見・ご要望",
                        description=f"{self.site['name']}へのご意見・ご要望をお寄せください。")
        self.write("404.html", self.env.get_template("404.html").render(canonical=self.url("404.html"), noindex=True))

        # ---- 機械向け ----
        self.write("search.json", self.search_json(live))
        self.write("search-text.json", self.search_text_json(live))
        self.write_sitemap()
        self.write_feed(by_pub_desc[:40])
        self.write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {self.url('sitemap.xml')}\n")
        self.write(".nojekyll", "")
        return len(books)

    def search_json(self, books: list[Book]) -> str:
        rows = [book_row(b) for b in books]
        return json.dumps(rows, ensure_ascii=False, separators=(",", ":"))

    def search_text_json(self, books: list[Book]) -> str:
        """{ISBN: [内容紹介, 目次]}。大きい（圧縮して 1 MB ほど）ので search.json と分け、
        検索ページでキーワードを入れたときだけ読む。"""
        rows = {b.isbn: [" ".join(b.description.split()), " ".join(b.toc.split())]
                for b in books if b.description or b.toc}
        return json.dumps(rows, ensure_ascii=False, separators=(",", ":"))

    def write_sitemap(self) -> None:
        rows = []
        for loc, lastmod in self.sitemap:
            lm = f"<lastmod>{lastmod.strftime('%Y-%m-%d')}</lastmod>" if lastmod else ""
            rows.append(f"<url><loc>{escape(loc)}</loc>{lm}</url>")
        self.write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                   + "\n".join(rows) + "\n</urlset>\n")

    def write_feed(self, books: list[Book]) -> None:
        entries = []
        for b in books:
            pub = datetime.combine(b.pubdate or self.today, datetime.min.time(), JST)
            link = escape(self.url(b.path))
            entries.append(f"<item><title>{escape(b.full_title)}</title><link>{link}</link><guid>{link}</guid>"
                           f"<pubDate>{pub.strftime('%a, %d %b %Y %H:%M:%S %z')}</pubDate>"
                           f"<description>{escape(b.summary_text(200))}</description></item>")
        self.write("feed.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
                   f"<title>{escape(self.site['name'])}</title><link>{escape(self.url())}</link>"
                   f"<description>{escape(self.site['description'])}</description>\n"
                   + "\n".join(entries) + "\n</channel></rss>\n")


def book_row(b: Book) -> dict:
    """search.json の 1 行。お気に入り（static/fav.js）も同じ形で端末に残す。
    s はサイトに初めて載った日（「前回から増えた本」static/since.js が使う）。
    次の 4 つは、ある本にだけ付ける（ファイルを太らせないため）:
    x = 5 人目からの著者 / e = シリーズ名 / m = 1 なら発売日が年月まで（d は仮の 1 日）
    / k = 1 なら試験・資格の本（トップの一覧から外す）"""
    row = {"i": b.isbn, "t": b.full_title, "a": b.authors[:4], "p": b.publisher,
            "d": b.pubdate.strftime("%Y-%m-%d") if b.pubdate else "",
            "g": b.genre, "f": b.form, "c": 1 if b.cover else 0, "y": b.price,
            "s": b.first_seen.strftime("%Y-%m-%d") if b.first_seen else ""}
    if len(b.authors) > 4:
        row["x"] = b.authors[4:]
    if b.series and b.series not in b.full_title:
        row["e"] = b.series
    if b.pubdate and not b.pubdate_exact:
        row["m"] = 1
    if front.is_exam(b):
        row["k"] = 1
    return row
