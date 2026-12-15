#!/usr/bin/env python3
"""Independent Payam Noor Eitaa deadline monitor (stdlib only).

Fetches public Eitaa channel pages, detects new posts, and sends a Telegram
alert for posts that look like short-window academic deadlines.
State lives in state.json and is committed back by GitHub Actions.
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CHANNELS = {
    "damavandpnu": "دانشگاه پیام نور مرکز دماوند",
    "upnanews1": "یوپنا (دانشگاه پیام نور)",
}

# Critical academic-window phrases (normalized: Arabic ي/ك -> Persian ی/ک, ZWNJ removed)
KEYWORDS = [
    "ثبت نام", "ثبتنام", "انتخاب واحد", "حذف و اضافه", "حذف واضافه",
    "محل آزمون", "محل ازمون", "کارت ورود", "ورود به جلسه",
    "برنامه امتحان", "برنامه امتحانی", "تاریخ امتحان", "امتحانات پایان ترم",
    "مهلت", "آخرین مهلت", "تمدید شد", "تمدید گردید",
    "شهریه", "پرداخت شهریه", "واریز شهریه",
    "تقویم آموزشی", "تقویم دانشگاهی", "شروع ترم", "آغاز ترم",
    "مرخصی تحصیلی", "انتخاب رشته", "پذیرش بدون آزمون",
    "فرم درخواست", "گواهی اشتغال", "دانشجوی مهمان", "مهمان شدن",
    "تغییر رشته", "حذف ترم", "حذف درس",
]

STATE_PATH = Path(__file__).with_name("state.json")
UA = {"User-Agent": "Mozilla/5.0 (compatible; pnu-eitaa-monitor/1.0)"}


def normalize(text: str) -> str:
    text = text.replace("ي", "ی").replace("ك", "ک").replace("‌", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def strip_tags(fragment: str) -> str:
    fragment = re.sub(r"(?is)<(script|style).*?</\1>", " ", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>", "\n", fragment)
    fragment = re.sub(r"(?s)<[^>]+>", " ", fragment)
    return normalize(html.unescape(fragment))


def parse_posts(channel: str, page: str):
    """Return {post_id: text} using /s/<channel>/<id> anchors as boundaries."""
    pattern = re.compile(rf"/s/{re.escape(channel)}/(\d+)")
    matches = list(pattern.finditer(page))
    posts = {}
    for i, m in enumerate(matches):
        pid = int(m.group(1))
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(page)
        text = strip_tags(page[start:end])
        # Keep the longest version if an id appears twice (media + text blocks)
        if pid not in posts or len(text) > len(posts[pid]):
            posts[pid] = text[:1500]
    return posts


def is_critical(text: str) -> list:
    norm = normalize(text)
    return [k for k in KEYWORDS if normalize(k) in norm]


def send_telegram(message: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("TELEGRAM secrets not set; alert printed only:\n" + message)
        return False
    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": message[:4000],
        "disable_web_page_preview": "true",
    }).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    with urllib.request.urlopen(req, timeout=30) as resp:
        ok = json.loads(resp.read().decode()).get("ok", False)
    print("telegram send ok:", ok)
    return ok


def main() -> int:
    state = {"channels": {}, "last_run": None}
    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    first_run = not state.get("channels")
    alerts = []
    seeded = []

    for channel, title in CHANNELS.items():
        try:
            page = fetch(f"https://eitaa.com/{channel}")
        except Exception as exc:  # keep going; next run retries
            print(f"{channel}: fetch failed: {exc}", file=sys.stderr)
            continue
        posts = parse_posts(channel, page)
        if not posts:
            print(f"{channel}: no posts parsed", file=sys.stderr)
            continue
        # A channel seen for the first time is only seeded, never alerted,
        # so a channel that failed on the very first run cannot flood later.
        channel_first_run = channel not in state["channels"]
        if channel_first_run:
            seeded.append(channel)
        last_seen = state["channels"].get(channel, 0)
        new_ids = sorted(pid for pid in posts if pid > last_seen)
        print(f"{channel}: {len(posts)} posts on page, last_seen={last_seen}, new={new_ids}")
        if not channel_first_run:
            for pid in new_ids:
                hits = is_critical(posts[pid])
                if hits:
                    alerts.append(
                        f"🚨 مهلت/اطلاعیه مهم دانشگاه\n"
                        f"کانال: {title}\n"
                        f"کلمات کلیدی: {'، '.join(hits[:5])}\n\n"
                        f"{posts[pid][:900]}\n\n"
                        f"https://eitaa.com/{channel}/{pid}"
                    )
        # Never move the watermark backwards (truncated/odd page).
        state["channels"][channel] = max(last_seen, max(posts))

    # Send before persisting state: if Telegram delivery fails, the state
    # file is left untouched so the next run retries the same alerts
    # instead of silently losing a deadline.
    messages = []
    if os.environ.get("SEND_TEST", "").strip() == "1":
        messages.append(
            "✅ تست مانیتور مستقل کانال‌های ایتای دانشگاه پیام نور موفق بود.\n"
            "از این به بعد اطلاعیه‌های ثبت‌نام، انتخاب واحد، محل آزمون، کارت ورود و مهلت‌های کوتاه همین‌جا هشدار داده می‌شوند.")
    if first_run:
        messages.append(
            "✅ مانیتور مستقل کانال‌های ایتای دانشگاه پیام نور فعال شد.\n"
            "از این به بعد اطلاعیه‌های ثبت‌نام، انتخاب واحد، محل آزمون، کارت ورود و مهلت‌های کوتاه همین‌جا هشدار داده می‌شوند.")
    messages.extend(alerts)
    telegram_configured = bool(
        os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        and os.environ.get("TELEGRAM_CHAT_ID", "").strip())
    for message in messages:
        try:
            ok = send_telegram(message)
        except Exception as exc:
            print(f"telegram send failed: {exc}", file=sys.stderr)
            ok = False
        if telegram_configured and not ok:
            print("state not saved; alerts will retry next run", file=sys.stderr)
            return 1

    state["last_run"] = datetime.now(timezone.utc).isoformat()
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"alerts sent/printed: {len(alerts)}; seeded channels: {seeded}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
