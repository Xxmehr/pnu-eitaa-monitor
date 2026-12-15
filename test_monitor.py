#!/usr/bin/env python3
"""Synthetic-fixture tests for monitor.py (no network). Run: python3 test_monitor.py"""
import monitor

FIXTURE = """
<html><body>
<div class="post"><a href="https://eitaa.com/s/damavandpnu/10640">link</a>
<p>جشنواره فرهنگی دانشجویان برگزار می‌شود.</p></div>
<div class="post"><a href="https://eitaa.com/s/damavandpnu/10641">link</a>
<p>اطلاعیه مهم: ثبت‌نام و انتخاب واحد نیمسال دوم از ۱۵ بهمن آغاز می‌شود؛
مهلت انتخاب محل آزمون تا ۲۰ بهمن است. کارت ورود به جلسه را دریافت کنید.</p></div>
<div class="post"><a href="https://eitaa.com/s/damavandpnu/10642">link</a>
<p>کارگاه روان‌شناسی سه‌شنبه برگزار می‌شود.</p></div>
</body></html>
"""


def main():
    posts = monitor.parse_posts("damavandpnu", FIXTURE)
    assert sorted(posts) == [10640, 10641, 10642], posts
    assert "انتخاب واحد" in posts[10641], posts[10641]

    hits = monitor.is_critical(posts[10641])
    for expected in ("انتخاب واحد", "محل آزمون", "کارت ورود", "مهلت"):
        assert expected in hits, (expected, hits)

    # ZWNJ and Arabic-letter variants must still match.
    assert monitor.is_critical("ثبت‌نام ترم جدید شروع شد")
    assert monitor.is_critical("ثبتنام و انتخاب واحد")
    assert monitor.is_critical("مهلت پرداخت شهريه")  # Arabic ي

    # Non-deadline posts must not alert.
    assert monitor.is_critical(posts[10642]) == []
    assert monitor.is_critical("تبریک روز دانشجو") == []

    # Wrong channel anchors are ignored.
    assert monitor.parse_posts("upnanews1", FIXTURE) == {}

    print("ALL TESTS PASSED:", len(posts), "posts parsed; critical hits:", hits)


if __name__ == "__main__":
    main()
