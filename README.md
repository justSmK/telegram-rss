[![Generate Telegram RSS](https://github.com/justSmK/telegram-rss/actions/workflows/rss.yml/badge.svg)](https://github.com/justSmK/telegram-rss/actions/workflows/rss.yml)
# [telegram-rss](https://justsmk.github.io/telegram-rss/)

Telegram channels → RSS (via rss-bridge).

Generated feeds are post-processed before publishing:

- `scripts/filter_feed.py` removes unwanted ad-like posts.
- `scripts/filter_feed.py` also removes Telegram placeholder-only posts whose
  title/body contain only "Please open Telegram..." boilerplate.
- `scripts/normalize_feed.py` moves a post heading into the entry title. Text is
  dropped from the content only when the title or a link preview repeats all of it.

A channel that fails to update keeps its previously published feed. When no
channel updates, the run fails and the published site stays as it is.

## @contravariance

The channel has no `t.me/s` preview, so RSS-Bridge cannot read it.
`.github/workflows/contravariance.yml` reads it every 6 hours from the public
[TelegramRSS](https://github.com/xtrime-ru/TelegramRSS) gateway `tg.i-c-a.su`
and stores the feed in the `gateway-feeds` branch. The hourly run only copies
that file. When the gateway fails, the last good feed stays published and the
run ends with a warning. After 48 hours without an answer the run fails and
GitHub sends an email.

The gateway skips some posts. `scripts/add_widget_posts.py` finds them by number
in Telegram's own post widget, which shows the date of a post but not its text,
and adds them as links. This works while the gateway is down too.

## Feed filtering

Filtering rules live in
[`config/ad_filters.toml`](config/ad_filters.toml), so new ad patterns can be
added without changing Python code.

Each `[[rules]]` entry removes a post when any matcher in that rule matches.
Supported matcher fields:

- `text_patterns`: regular expressions checked against decoded post text.
- `link_patterns`: regular expressions checked against decoded `href`/`src`
  URLs.
- `link_query_params`: exact URL query/fragment parameter names, for example
  `erid`.
- `link_query_param_value_patterns`: query parameter value matchers, for
  example `utm_medium = paid`.
- `link_domains` / `link_domain_patterns`: host allow/block style matchers.

Filtered posts are written to `_filtered.log` in the Pages artifact.
