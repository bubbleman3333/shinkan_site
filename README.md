# 新刊ウォッチ

発売したばかりの本とこれから出る本を、openBD の公開 API から毎日取り込み、静的サイトとして
GitHub Pages に置き、Cloudflare Workers（site_stats/proxy）から配信する。**運用費ゼロ**（API はキー不要、GitHub Actions と Pages は無料枠）。

- 公開先: https://shinkan-watch.rakunowa.workers.dev/
- 対象は**発売日が「直近 90 日 〜 これから 60 日」**の本。期間から外れた本は一覧から消えるが、
  ページは残す（リンク切れを作らないため）。
- 内容紹介・目次・書影は出版社が openBD に登録した公式データをそのまま出す（出典を明示）。
  解説記事は不要だが、`data/articles/<ISBN13>.md` を置けば差し込める。

## 仕組み

```
openBD API ──fetch──▶ data/books/<ISBN13>.json ──┐
            └─ data/coverage.txt.gz（前回の全 ISBN）├─build──▶ dist/ ──▶ GitHub Pages
data/articles/<ISBN13>.md（任意のメモ）───────────┘
```

- `shinkan/openbd.py` 取り込み。**初回**は収録 ISBN 全件（約 194 万件）を 1 万件ずつ詳細取得して
  発売日でふるいにかける（約 194 リクエスト・15 分ほど。`data/state.json` に進捗を残すので途中で
  落ちても再開できる）。**2 回目以降**は coverage の差分（増えた ISBN）と、手元にある発売日が
  新しい本だけを取り直す。
- `shinkan/model.py` 生データ → `Book`。ISBN13→ISBN10 の変換、Cコードの読み方（内容分類・
  対象読者・発行形態の表）、発売日の解釈と範囲判定。
- `shinkan/links.py` `config/affiliate.json` のテンプレートから購入リンクを作る。
- `shinkan/calendar.py` 発売日をカレンダーに入れる Google の URL と `.ics`。発売日が年月までの本
  （`Book.pubdate_exact` が False。`pubdate` は仮の 1 日）には出さない。「今日発売」にも入れない。
- `shinkan/articles.py` 任意のメモの読み込みと、簡単な Markdown → HTML。
- `shinkan/build.py` Jinja2 で `dist/` を書き出す。
- `shinkan/front.py` トップの見せ方（並べ方・試験の本の見分け・今日の目次・年末年始の特集・X の投稿画面）。
- `.github/workflows/daily.yml` 毎朝 6 時（JST）に fetch → 今日の目次を決める → データをコミット → build → Pages に配信。

### メモリについて

coverage（31 MB・約 194 万件）も 1 万件分の詳細（13 MB）も、**全件をメモリに載せない**。
coverage は gzip のファイルに流し込んで行単位で読み、詳細は 1 バッチ処理したらすぐ捨てる。

## 生成されるページ

| パス | 内容 |
| --- | --- |
| `/` | トップ。今週の新刊・来週発売・発売予定・最近出た本・ジャンル入口。「今日発売の本」は生成時に書き、日付が変わってから朝の生成までは `static/today.js` が日本時間の今日の分に描き直す |
| `/b/<ISBN13>/` | 本 1 冊のページ（書影・著者・出版社・発売日・内容紹介・目次・Cコード・購入リンク・同ジャンルの新刊）。これから発売の本には `/b/<ISBN13>/<ISBN13>.ics` も置く |
| `/this-week/` `/next-week/` `/upcoming/` `/new/` | 今週の新刊・来週発売・発売予定・新刊一覧（48 冊ずつページ送り） |
| `/exam/` | 試験・資格の本（過去問・問題集・受験参考書）。トップの一覧からは外し、ここにまとめる。ほかの一覧と検索にはこれまでどおり出る |
| `/g/<slug>/` `/g/` | ジャンル別（Cコードの 3〜4 桁目＝内容分類） |
| `/form/<slug>/` `/form/` | 形態別（Cコードの 2 桁目＝文庫・新書・コミック・絵本など） |
| `/p/<slug>/` `/p/` | 出版社別 |
| `/a/<slug>/` `/a/` | 著者別（2 冊以上ある人だけ） |
| `/monthly/<年-月>/` `/monthly/` | 月ごとの新刊まとめ |
| `/wanted/` | みんなが読みたい本ランキング。上に「発売前の本だけ」、下に全部（`ugc_api` を設定したときだけ） |
| `/search/` | 書名・著者・出版社・ジャンル・形態・発売で絞り込む（`static/search.js` が `search.json` を読む）。内容紹介・目次は大きいので `search-text.json` に分け、キーワードを入れたときだけ読む。当たった場所を「目次に一致」のように出す |
| `/radar/` | マイ新刊レーダー（noindex）。著者・出版社・キーワードを localStorage（`shinkan-radar`）にだけ残し、`static/radar.js` が search.json と照らし合わせる。1 つでも登録があると、トップの上にも一致した本が出る |
| `/favorites/` | お気に入り（noindex）。本のページの「☆ お気に入りに入れる」で、search.json と同じ形の 1 行をブラウザの localStorage（`shinkan-favorites`）にだけ残す。サーバーには送らない。一覧は `static/fav.js` が描き、開いたときに search.json で発売日などを新しくする |
| `/since/` | 前回から増えた本（noindex）。「前回」＝今日より前の日に最後に見た時刻を localStorage（`shinkan-visits`）にだけ残し、それより後に載った本（search.json の `s`＝`_meta.first_seen`）を `static/since.js` が出す。トップには件数と数冊の枠、一覧のカード（`data-s`）には「前回から追加」の印。初めての人には何も出さない |
| `/feedback/` | ご意見箱（`config/site.json` の `feedback_api` を設定したときだけ。noindex）。上のメニュー・フッター・右の欄から `?from=<見ていたページ>` 付きで開く。送った内容は公開せず、ダッシュボード（site_stats）で読む。`static/feedback.js` は両サイトで同じ中身 |
| `/feed.xml` `/sitemap.xml` `/robots.txt` `/404.html` `/about/` `/privacy/` | RSS・サイトマップ・固定ページ |

SEO 向けに、全ページに canonical・OGP（書影があれば `og:image` は書影）・構造化データ
（WebSite/SearchAction、Book、BreadcrumbList、CollectionPage/ItemList）を出す。
期間から外れた本のページは noindex。

## コマンド（`.venv` を使う）

```powershell
.\.venv\Scripts\python -u -m shinkan fetch          # openBD から取り込む（初回は 15 分ほど）
.\.venv\Scripts\python -m shinkan build --site-url http://127.0.0.1:8000   # ローカル確認用に生成
.\.venv\Scripts\python -m http.server 8000 -d dist  # ブラウザで http://127.0.0.1:8000/
.\.venv\Scripts\python -m shinkan stats             # 手元のデータの様子を見る
.\.venv\Scripts\python -m shinkan pending --limit 30  # メモがまだ無い本
.\.venv\Scripts\python -m pytest -q
```

初回取り込みは時間がかかるので、別プロセスにしてログを見るとよい。

```powershell
Start-Process .\.venv\Scripts\python.exe -ArgumentList "-u","-m","shinkan","fetch" `
  -WindowStyle Hidden -RedirectStandardOutput fetch.log -RedirectStandardError fetch.err.log
```

やり直したいときは `data/coverage.txt.gz` と `data/state.json` を消す（`data/books/` は残してよい）。

## トップの見せ方（`shinkan/front.py`）

- **並べ方**: 発売日順のまま、表紙のある本を先に出し、同じ出版社は続けて 2 冊まで。上の欄に出した本は
  後回しにする。`static/fav.js` の `pick` が同じ決まりをブラウザ側（今日発売・前回から増えた本）で使う。
- **試験・資格の本**: 書名の語と出版社で判定する（`is_exam`）。`python -m shinkan exams` で判定した本の一覧が出る。
- **ランキング**: 3 票以上の本が 5 冊そろうと、トップと横の欄に自動で出る（`RANK_MIN_VOTES` `RANK_MIN_BOOKS`）。
  `/wanted/` のページと投票はいつでも使える。
- **今日の目次**: `python -m shinkan quiz` があさっての分まで選び、`data/quiz.json` に残す（毎朝 Actions が実行）。
  一度決めた日は変えない。30 日は同じ本を出さない。日付が変わったら `static/day.js` が次の日の分に切り替える。
- **年末年始の特集**: `config/newyear.json`。`books` の `comment` に書いた文が「運営者のひと言」として出る
  （空なら何も出ない）。`until` を過ぎると自動で消える。発売日が年月までしか決まっていない本は出さない。

## 期間や件数を変える

`shinkan/openbd.py` の先頭。

| 定数 | 既定 | 意味 |
| --- | --- | --- |
| `PAST_DAYS` | 90 | 発売日がこれだけ前までの本を載せる |
| `FUTURE_DAYS` | 60 | 発売日がこれだけ先までの本を載せる |
| `REFRESH_FROM_DAYS` | 14 | 毎日の更新で、発売日がこれだけ前より新しい本は取り直す（あとから書影・内容紹介が付くことがあるため） |
| `BATCH` | 10000 | 1 リクエストで問い合わせる ISBN 数（API の上限） |

## 購入リンク・広告

`config/affiliate.json`。すべて空のままでも動く（素の書店リンクが出る）。

| キー | 意味 |
| --- | --- |
| `amazon_tag` | Amazon アソシエイトの ID。入れると `?tag=` が付く。環境変数 `AMAZON_ASSOCIATE_TAG` が優先 |
| `rakuten_affiliate_id` | 楽天アフィリエイト ID。環境変数 `RAKUTEN_AFFILIATE_ID` が優先 |
| `rakuten_affiliate_url` | 楽天アフィリエイトのリンク。`{url}` に楽天ブックスの URL が入る |
| `stores` | 購入リンクのテンプレート。`{isbn13}` `{isbn10}` `{title}` が使える |
| `sidebar` `book_top` `book_bottom` `list_bottom` `head` | 広告タグの HTML をそのまま貼る枠 |

公開サイトの ID は GitHub の Settings → Secrets and variables → Actions → **Variables** に
`AMAZON_ASSOCIATE_TAG` `RAKUTEN_AFFILIATE_ID` の名前で置く（`daily.yml` が生成時に渡す）。
どちらかを設定すると、購入リンクの下に「【広告】アフィリエイトリンクを含みます」が自動で出る。

既定は Amazon（`/dp/<ISBN10>`）・楽天ブックス・honto・紀伊國屋書店の 4 つ。
ISBN10 に直せない本（979 で始まるもの）では Amazon のリンクを出さない。

## みんなの「読みたい」とレビュー

`config/site.json` の `ugc_api` に [minna_api](https://github.com/bubbleman3333)（Cloudflare Workers + D1）の
URL を入れると、ユーザー参加の機能が出る。**空にすると機能ごと消える**（ボタンもレビュー欄もランキングも出ない）。

| 場所 | 中身 | API |
| --- | --- | --- |
| 本のページ | 「読みたい」ボタン（1 人 1 日 1 票）。押すと件数を表示 | `POST /v1/votes`（`kind=want`） |
| 本のページ | 一言レビュー（おすすめ度 1〜5・任意の名前）と通報ボタン | `GET`/`POST /v1/posts`（`kind=review`）、`POST /v1/reports` |
| `/wanted/`（条件がそろえばトップと横の欄も） | みんなが読みたい本ランキング | `GET /v1/top?site=shinkan&kind=want`（**ビルド時**に取る） |

- 本のページ側は `static/ugc.js` が全部やる。**API に届かなければ何も描かない**ので、
  API を止めても静的サイトとしては壊れない。
- ランキングだけはビルド時に取りに行く。取れなければ空のまま生成が続く
  （`shinkan/build.py` の `fetch_want_ranking`）。票が入っている ISBN のうち、
  手元にあって期間内の本だけを並べる。
- 荒らし対策（回数制限・NG ワード・通報 3 件で自動非表示）は API 側にある。

## メモを足す

`data/articles/README.md` の形式で `data/articles/<ISBN13>.md` を置く。push すれば Actions が
生成して公開する。

## データについて

openBD には出版社が登録した詳しいレコード（書影・内容紹介・Cコードあり）と、
国立国会図書館由来の最小限のレコード（書名・著者・出版社・発売年月だけ）が混ざっている。
そのため書影や Cコードが無い本が半分以上ある。ジャンル別のページはCコードがある本だけが対象。

## 設定

`config/site.json`。`site_url` は Pages の URL（ビルド時に `--site-url` で上書きできる）。
