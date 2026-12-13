"""購入リンクを config/affiliate.json のテンプレートから組み立てる。

テンプレートに使える差し込み:
  {isbn13}  13 桁の ISBN
  {isbn10}  10 桁の ISBN（978 始まりのみ。作れないときはその店を飛ばす）
  {title}   書名（URL エンコード済み）

Amazon は `amazon_tag` があれば `?tag=` を足す。楽天は `rakuten_affiliate_url`
（`{url}` を含むテンプレート）か `rakuten_affiliate_id` があれば、そのリンクで包む。
環境変数 `AMAZON_ASSOCIATE_TAG` `RAKUTEN_AFFILIATE_ID` があれば設定ファイルより優先する（apply_env）。
どちらも空なら素の URL が出るだけで、設定しなくてもサイトは成り立つ。
"""
from __future__ import annotations

import os
from urllib.parse import quote

from .model import isbn13_to_isbn10

DEFAULT_STORES = [
    {"name": "Amazon", "url": "https://www.amazon.co.jp/dp/{isbn10}", "kind": "amazon"},
    {"name": "楽天ブックス", "url": "https://books.rakuten.co.jp/search?sitem={isbn13}", "kind": "rakuten"},
    {"name": "honto", "url": "https://honto.jp/netstore/search.html?k={isbn13}", "kind": ""},
    {"name": "紀伊國屋書店", "url": "https://www.kinokuniya.co.jp/disp/CSfDispListPage_001.jsp?qs=true&ptk=01&q={isbn13}", "kind": ""},
]


RAKUTEN_WRAPPER = "https://hb.afl.rakuten.co.jp/hgc/%s/?pc={url}"


def apply_env(aff: dict, env=os.environ) -> dict:
    """環境変数のアフィリエイト ID を設定に重ねる。空文字は「未設定」とみなす（Actions は未設定の変数を空で渡す）。"""
    aff = dict(aff)
    amazon = (env.get("AMAZON_ASSOCIATE_TAG") or "").strip()
    rakuten = (env.get("RAKUTEN_AFFILIATE_ID") or "").strip()
    if amazon:
        aff["amazon_tag"] = amazon
    if rakuten:
        aff["rakuten_affiliate_id"] = rakuten
        aff["rakuten_affiliate_url"] = ""   # 設定ファイルのテンプレートより環境変数を優先
    return aff


def rakuten_wrapper(aff: dict) -> str:
    if aff.get("rakuten_affiliate_url"):
        return aff["rakuten_affiliate_url"]
    rid = (aff.get("rakuten_affiliate_id") or "").strip()
    return RAKUTEN_WRAPPER % quote(rid, safe=".") if rid else ""


def buy_links(isbn13: str, title: str, aff: dict) -> list[dict]:
    """[{'name': 'Amazon', 'url': '...'}, ...] を返す。"""
    stores = aff.get("stores") or DEFAULT_STORES
    isbn10 = isbn13_to_isbn10(isbn13)
    out: list[dict] = []
    for store in stores:
        template = store.get("url") or ""
        if "{isbn10}" in template and not isbn10:
            continue  # 979 始まりなど ISBN10 に直せない本は Amazon の /dp/ が作れない
        url = template.format(isbn13=isbn13, isbn10=isbn10 or "", title=quote(title or ""))
        kind = store.get("kind") or ""
        if kind == "amazon" and aff.get("amazon_tag"):
            url += ("&" if "?" in url else "?") + "tag=" + quote(aff["amazon_tag"])
        wrapper = rakuten_wrapper(aff) if kind == "rakuten" else ""
        if wrapper:
            url = wrapper.replace("{url}", quote(url, safe=""))
        out.append({"name": store.get("name") or "購入", "url": url})
    return out
