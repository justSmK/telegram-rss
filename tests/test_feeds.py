import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import add_widget_posts
import filter_feed
import normalize_feed

LONG_TEXT = "Navigation is usually tested by hand, but there is a simpler way. " * 5
PHOTO = '<a href="https://t.me/c/1"><img src="photo.jpg"></a>'
PLACEHOLDER = (
    "Please open Telegram to view this post "
    '<a href="https://t.me/c/1">VIEW IN TELEGRAM</a>'
)


def message(body):
    return f'<div class="tgme_widget_message_text js-message_text">{body}</div>'


def preview(title):
    return f'<blockquote><a href="https://e.com/a">{title}</a><br/>Site description</blockquote>'


def entry(title, content):
    element = ET.Element("entry")
    ET.SubElement(element, "title").text = title
    ET.SubElement(element, "content").text = content
    return element


def normalized(title, content):
    element = entry(title, content)
    normalize_feed.normalize_entry(element)
    return element.findtext("title"), element.findtext("content")


class NormalizeTests(unittest.TestCase):
    def test_truncated_title_does_not_remove_the_full_text(self):
        _, content = normalized(LONG_TEXT[:40] + "...", message(LONG_TEXT) + PHOTO)
        self.assertIn(LONG_TEXT, content)

    def test_preview_title_mentioned_in_a_long_post_does_not_remove_the_post(self):
        text = LONG_TEXT + "SwiftUI Questions and Answers"
        _, content = normalized("x", message(text) + preview("SwiftUI Questions and Answers"))
        self.assertIn(text, content)

    def test_text_equal_to_the_title_is_removed_next_to_a_photo(self):
        self.assertEqual(
            normalized("Short caption", message("Short caption") + PHOTO),
            ("Short caption", PHOTO),
        )

    def test_link_in_the_heading_stays_in_the_content(self):
        heading = '<a href="https://leetcode.com/problems/1">Task one</a>'
        title, content = normalized("x", message(f"{heading}<br/><br/>Solution text"))
        self.assertEqual(title, "Task one")
        self.assertIn("https://leetcode.com/problems/1", content)


class GatewayFeedTests(unittest.TestCase):
    def test_hashtag_title_is_replaced_by_the_first_line_of_text(self):
        title, _ = normalized(
            "[Video] #metal #gpu",
            f"{PHOTO}<br/><br/>#metal #gpu<br><br><b>Ref&lt;Int&gt; physics</b><br><br>Details",
        )
        self.assertEqual(title, "Ref<Int> physics")

    def test_rss_items_survive_both_scripts(self):
        source = (
            '<rss xmlns:atom="http://www.w3.org/2005/Atom" version="2.0"><channel>'
            '<atom:link rel="self" href="https://e.com/rss"/>'
            "<item><title>Post</title><description>Text</description></item>"
            "</channel></rss>"
        )
        with tempfile.TemporaryDirectory() as folder:
            raw, filtered, result = (Path(folder) / name for name in ("raw", "filtered", "result"))
            raw.write_text(source, encoding="utf-8")
            filter_feed.filter_feed(raw, filtered, "@c", None, [])
            normalize_feed.normalize_feed(filtered, result, "@c")
            root = ET.parse(result).getroot()
        self.assertEqual(root.findtext("channel/item/title"), "Post")


def widget_page(number, date):
    return (
        f'<div class="tgme_widget_message js-widget_message" data-post="c/{number}">'
        "Please open Telegram to view this post"
        f'<time datetime="{date}" class="datetime">Dec 31</time></div>'
    )


def gateway_feed(*numbers):
    links = ["https://t.me/advertiser/99", *(f"https://t.me/c/{number}" for number in numbers)]
    items = "".join(f"<item><title>Text</title><link>{link}</link></item>" for link in links)
    return ET.fromstring(f"<rss><channel>{items}</channel></rss>")


class WidgetPostTests(unittest.TestCase):
    def test_posts_the_gateway_skipped_become_links_between_and_above_its_own(self):
        pages = {
            28: widget_page(28, "2026-07-15T14:37:48+00:00"),
            50: widget_page(50, "2026-12-31T21:30:00+00:00"),
        }
        deleted = '<div class="tgme_widget_message_error" dir="auto">Post not found</div>'
        feed = gateway_feed(30, 27)
        add_widget_posts.add_missing_posts(
            feed, "c", lambda url: pages.get(int(url.split("/")[-1].split("?")[0]), deleted)
        )
        self.assertEqual(
            [(item.findtext("link"), item.findtext("title")) for item in feed.iter("item")],
            [
                ("https://t.me/advertiser/99", "Text"),
                ("https://t.me/c/50", "Пост от 1 января, открыть в Telegram"),
                ("https://t.me/c/30", "Text"),
                ("https://t.me/c/28", "Пост от 15 июля, открыть в Telegram"),
                ("https://t.me/c/27", "Text"),
            ],
        )

    def test_unknown_page_is_an_error_and_not_a_deleted_post(self):
        with self.assertRaises(ValueError):
            add_widget_posts.add_missing_posts(gateway_feed(30), "c", lambda url: "<html></html>")


class FilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = filter_feed.load_rules(ROOT / "config" / "ad_filters.toml")

    def reasons(self, content, title="Title"):
        return filter_feed.filter_reasons(entry(title, content), self.rules)

    def test_ordinary_posts_are_kept(self):
        for text in (
            "Верните true, если вы можете выиграть игру",
            "Пока идёт розыгрыш, он действительно самая важная вещь на свете",
            "Реализуем эффект наклейки-промокода на Metal",
            "Разбор API. This media is not supported in your browser",
        ):
            with self.subTest(text):
                self.assertEqual(self.reasons(text), [])

    def test_ads_are_removed(self):
        for text, rule in (
            ("Розыгрыш завершен! Победители: 1. @user", "giveaway"),
            ("Чтобы выиграть умные очки, залетайте", "giveaway"),
            ("По промокоду swift получите скидку", "commercial_cta"),
            ("Реклама. ООО Ромашка erid: 2Vtz", "erid"),
        ):
            with self.subTest(text):
                self.assertIn(rule, self.reasons(text))

    def test_post_without_content_is_removed_whatever_its_title(self):
        self.assertEqual(
            self.reasons(PLACEHOLDER, title="@channel posted a sticker"),
            ["telegram_placeholder"],
        )


if __name__ == "__main__":
    unittest.main()
