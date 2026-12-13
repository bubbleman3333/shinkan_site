"""発売日をカレンダーに入れるためのリンクと .ics を作る。

終日の予定にする（発売日は日付だけで、時刻は無いため）。Google は予定作成の URL、
Apple カレンダー・Outlook などは本のページの隣に置く `.ics` を使う。
"""
from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlencode

from .model import Book


def can_add(b: Book, today: date) -> bool:
    """これから（今日を含む）発売で、日にちまで決まっている本だけ。"""
    return b.pubdate is not None and b.pubdate_exact and b.pubdate >= today


def _details(b: Book, page_url: str) -> str:
    lines = [b.author_label, b.publisher, f"ISBN {b.isbn}", page_url, "発売日は変更されることがあります。"]
    return "\n".join(s for s in lines if s)


def google_url(b: Book, page_url: str) -> str:
    # 終日の予定の終わりは「次の日」を書く決まり（.ics の DTEND も同じ）
    end = b.pubdate + timedelta(days=1)
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE",
        "text": f"【発売日】{b.full_title}",
        "dates": f"{b.pubdate:%Y%m%d}/{end:%Y%m%d}",
        "details": _details(b, page_url),
    })


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """1 行は 75 バイトまで（RFC 5545）。日本語の途中で切らないよう 1 文字ずつ数える。"""
    out, size = "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 75:
            out += "\r\n "
            size = 1
        out += ch
        size += n
    return out


def ics(b: Book, page_url: str, today: date) -> str:
    end = b.pubdate + timedelta(days=1)
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//shinkan-watch//JP", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{b.isbn}@shinkan-watch",
        f"DTSTAMP:{(b.fetched_at or today):%Y%m%d}T000000Z",
        f"DTSTART;VALUE=DATE:{b.pubdate:%Y%m%d}",
        f"DTEND;VALUE=DATE:{end:%Y%m%d}",
        f"SUMMARY:{_escape('【発売日】' + b.full_title)}",
        f"DESCRIPTION:{_escape(_details(b, page_url))}",
        f"URL:{page_url}",
        "TRANSP:TRANSPARENT",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(s) for s in lines) + "\r\n"
