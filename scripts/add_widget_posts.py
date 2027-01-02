#!/usr/bin/env python3
"""Add posts that the gateway feed lacks, as dated links read from Telegram's own post widget."""

from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from itertools import count
from pathlib import Path

NUMBERS_BEFORE_NEWEST = 20
MISSING_IN_A_ROW = 20
ATTEMPTS = 3
MOSCOW = timezone(timedelta(hours=3))
MONTHS = (
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
)
DATE_RE = re.compile(r'<time datetime="([^"]+)"')


def download(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in count(1):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.read().decode("utf-8")
        except OSError:
            if attempt == ATTEMPTS:
                raise
            time.sleep(10 * attempt)


def post_date(page: str, post: str) -> datetime | None:
    if "tgme_widget_message_error" in page:
        return None
    date = DATE_RE.search(page)
    if f'data-post="{post}"' not in page or not date:
        raise ValueError(f"The widget page of {post} has changed")
    return datetime.fromisoformat(date[1]).astimezone(MOSCOW)


def link_item(post: str, date: datetime) -> ET.Element:
    link = f"https://t.me/{post}"
    item = ET.Element("item")
    ET.SubElement(item, "title").text = (
        f"Пост от {date.day} {MONTHS[date.month - 1]}, открыть в Telegram"
    )
    ET.SubElement(item, "description").text = f'<a href="{link}">Текста здесь нет, он в Telegram</a>'
    ET.SubElement(item, "pubDate").text = format_datetime(date)
    ET.SubElement(item, "link").text = link
    ET.SubElement(item, "guid").text = link
    return item


def add_missing_posts(feed: ET.Element, channel: str, fetch: Callable[[str], str]) -> int:
    parent = feed.find("channel")
    link_re = re.compile(rf"https://t\.me/{re.escape(channel)}/(\d+)")
    places = {
        int(link[1]): item
        for item in parent.findall("item")
        if (link := link_re.fullmatch(item.findtext("link", "")))
    }
    newest = max(places)
    found: dict[int, ET.Element] = {}
    missing = 0

    for number in count(max(1, newest - NUMBERS_BEFORE_NEWEST)):
        if number in places:
            continue
        post = f"{channel}/{number}"
        date = post_date(fetch(f"https://t.me/{post}?embed=1&mode=tme"), post)
        if date:
            found[number] = link_item(post, date)
            missing = 0
        elif number > newest:
            missing += 1
            if missing == MISSING_IN_A_ROW:
                break

    for number, item in found.items():
        older = [place for place in places if place < number]
        index = list(parent).index(places[max(older)]) if older else len(parent)
        parent.insert(index, item)
        places[number] = item
    return len(found)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feed", type=Path)
    parser.add_argument("--channel", required=True)
    args = parser.parse_args()

    tree = ET.parse(args.feed)
    ET.register_namespace("atom", "http://www.w3.org/2005/Atom")
    ET.register_namespace("media", "https://www.rssboard.org/media-rss")
    added = add_missing_posts(tree.getroot(), args.channel.lstrip("@"), download)
    ET.indent(tree)
    tree.write(args.feed, encoding="utf-8", xml_declaration=True)
    print(f"Added {added} post(s) from the widget to {args.channel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
