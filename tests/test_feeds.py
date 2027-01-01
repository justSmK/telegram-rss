import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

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
