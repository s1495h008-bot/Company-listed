#!/usr/bin/env python3
"""Search Google News for "<company> <N>月營收" for the core companies.

Saves headline, source, date and link only to data/news.json.
A failed search keeps the headlines found earlier for the same month.
"""
import json, os, re, sys, time, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import requests

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
OUT = os.path.join(DATA, "news.json")
TW = timezone(timedelta(hours=8))
MAX_ITEMS = 5


def load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def parse(xml, name, month, start):
    """Keep revenue headlines that name the company, published after the month ended."""
    items, seen = [], set()
    for it in ET.fromstring(xml).iter("item"):
        source = (it.findtext("source") or "").strip()
        title = (it.findtext("title") or "").strip()
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].strip()
        link = (it.findtext("link") or "").strip()
        try:
            when = parsedate_to_datetime(it.findtext("pubDate")).astimezone(TW)
        except (TypeError, ValueError):
            continue
        key = re.sub(r"\W", "", title)
        if name not in title or not link.startswith("https://") or key in seen:
            continue
        if not start <= when < start + timedelta(days=31):
            continue
        if "營收" not in title and "自行車" not in title:
            continue
        seen.add(key)
        rank = 0 if re.search(rf"(?<!\d){month}月", title) else 1
        items.append((rank, -when.timestamp(), {"title": title, "source": source,
                                                "date": when.strftime("%Y-%m-%d"), "url": link}))
    return [i[2] for i in sorted(items, key=lambda x: x[:2])[:MAX_ITEMS]]


def main():
    d = load(os.path.join(DATA, "revenue.json"), None)
    if not d:
        sys.exit("revenue.json missing")
    ym = d["report_month"]
    y, m = map(int, ym.split("-"))
    start = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=TW)
    old = load(OUT, {})
    news = dict(old.get("items", {})) if old.get("month") == ym else {}
    for c in d["companies"]:
        if not c.get("core"):
            continue
        q = urllib.parse.quote(f"{c['name_zh']} 自行車 {m}月營收")
        url = f"https://news.google.com/rss/search?q={q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            found = parse(r.content, c["name_zh"], m, start)
            print(f"  {c['name_zh']}: {len(found)} 則")
            if found:
                news[c["code"]] = found
        except Exception as exc:
            print(f"::warning::{c['name_zh']} 新聞搜尋失敗: {exc}")
        time.sleep(1)
    new = {"month": ym, "items": news}
    if new != old:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(new, f, ensure_ascii=False, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
