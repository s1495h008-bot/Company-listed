#!/usr/bin/env python3
"""
Fetch monthly revenue from the TWSE/TPEx OpenAPIs.

A company that cannot be fetched keeps its last good figures (fetch_failed=true)
instead of being overwritten. Every month is archived in data/history/.
"""

import json
import os
import sys
import time
import urllib.parse
import requests
from datetime import datetime, timezone, timedelta

TW_TZ         = timezone(timedelta(hours=8))
BASE           = os.path.dirname(__file__)
COMPANIES_FILE = os.path.join(BASE, "..", "companies.json")
OUTPUT_FILE    = os.path.join(BASE, "..", "data", "revenue.json")

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

HISTORY_DIR    = os.path.join(BASE, "..", "data", "history")

# (url, route order). TWSE blocks GitHub's servers, so it goes through the
# Cloudflare Worker first; TPEx blocks the Worker, so it goes direct first.
SOURCES = [
    ("https://openapi.twse.com.tw/v1/opendata/t187ap05_L", ("cloudflare", None)),       # 上市
    ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O", (None, "cloudflare")),    # 上櫃
    ("https://www.tpex.org.tw/openapi/v1/t187ap05_R", (None, "cloudflare")),            # 興櫃
]


def _proxy_url(target: str, proxy: str | None) -> str:
    if proxy is None:
        return target
    enc = urllib.parse.quote(target, safe="")
    if proxy == "cloudflare":
        return f"https://silent-bonus-fc0a.s1495h008.workers.dev/?url={enc}"
    return target


def safe_num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    if not s or s in ("-", "--", "N/A", "—", "na", "NA", "─"):
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def pct_change(cur, base):
    if cur is None or base is None or base == 0:
        return None
    return round((cur - base) / abs(base) * 100, 2)


def parse_ym(ym_raw: str) -> str | None:
    """Convert ROC year-month like '11505' to '2026-05'."""
    ym_raw = str(ym_raw).strip()
    if len(ym_raw) >= 5:
        try:
            roc_year = int(ym_raw[:3])
            month = int(ym_raw[3:5])
            return f"{roc_year + 1911}-{month:02d}"
        except ValueError:
            pass
    return None


def _get_json(target_url: str, routes, retries: int = 3) -> list[dict]:
    headers = {
        "User-Agent": UA,
        "Accept": "application/json, */*",
        "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    }
    last_exc = None
    for proxy in routes:
        url = _proxy_url(target_url, proxy)
        proxy_label = proxy or "direct"
        for attempt in range(retries):
            try:
                r = requests.get(url, headers=headers, timeout=30)
                r.raise_for_status()
                data = r.json()
                records = data if isinstance(data, list) else data.get("data") or data.get("contents") or []
                if isinstance(records, str):
                    records = json.loads(records)
                if not records:
                    raise ValueError("Empty list")
                print(f"  ✓ [{proxy_label}] {len(records)} records")
                return records
            except Exception as exc:
                last_exc = exc
                if attempt < retries - 1:
                    time.sleep(5)
        print(f"  ✗ [{proxy_label}] {last_exc}", file=sys.stderr)
    raise RuntimeError(f"All routes failed for {target_url}. Last: {last_exc}")


def _normalize_keys(record: dict) -> dict:
    return {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in record.items()}


FIELD_VARIANTS = {
    "month":    ["營業收入-當月營收", "營業收入_當月營收", "當月營收", "Revenue"],
    "prev_m":   ["營業收入-上月營收", "營業收入_上月營收", "上月營收", "PreviousRevenue"],
    "prev_y":   ["營業收入-去年當月營收", "營業收入_去年當月營收", "去年當月營收", "LastYearRevenue"],
    "ytd":      [
        "累計營業收入-當月累計營收",
        "累計營業收入_當月累計營收",
        "累計營業收入_當月累計",
        "累計營業收入_本年累計",
        "當月累計營收", "當月累積營收", "AccumulatedRevenue",
    ],
    "prev_ytd": [
        "累計營業收入-去年累計營收",
        "累計營業收入_去年累計營收",
        "累計營業收入_去年累計",
        "累計營業收入_去年同期",
        "去年累計營收", "去年累積營收", "LastYearAccumulatedRevenue",
    ],
}


def _pick(rec: dict, variants: list[str]):
    for k in variants:
        if k in rec:
            return rec[k]
    return None


def _parse_records(records: list[dict]) -> dict[str, dict]:
    if not records:
        return {}
    result: dict[str, dict] = {}
    for raw in records:
        rec  = _normalize_keys(raw)
        code = (rec.get("公司代號") or rec.get("CompanyID") or "").strip()
        if not code:
            continue
        ym_raw = rec.get("資料年月") or rec.get("DataYear") or ""
        ym = parse_ym(ym_raw)
        rm   = safe_num(_pick(rec, FIELD_VARIANTS["month"]))
        rpm  = safe_num(_pick(rec, FIELD_VARIANTS["prev_m"]))
        rpy  = safe_num(_pick(rec, FIELD_VARIANTS["prev_y"]))
        ryt  = safe_num(_pick(rec, FIELD_VARIANTS["ytd"]))
        rpyt = safe_num(_pick(rec, FIELD_VARIANTS["prev_ytd"]))
        result[code] = {
            "data_ym":                 ym,
            "revenue_month":           rm,
            "revenue_prev_month":      rpm,
            "revenue_prev_year_month": rpy,
            "revenue_ytd":             ryt,
            "revenue_prev_year_ytd":   rpyt,
        }
    return result


def fetch_all() -> dict[str, dict]:
    result: dict[str, dict] = {}
    for url, routes in SOURCES:
        print(f"Fetching {url}")
        try:
            for code, rec in _parse_records(_get_json(url, routes)).items():
                if rec["revenue_month"] is not None and rec["data_ym"]:
                    result.setdefault(code, rec)
        except Exception as exc:
            print(f"  ✗ {exc}", file=sys.stderr)
    return result


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def make_entry(company, rec):
    rm, rpm, rpy = rec["revenue_month"], rec["revenue_prev_month"], rec["revenue_prev_year_month"]
    ryt, rpyt = rec["revenue_ytd"], rec["revenue_prev_year_ytd"]
    return {
        **company,
        "report_month": rec["data_ym"],
        "revenue_month": rm, "revenue_prev_month": rpm, "revenue_prev_year_month": rpy,
        "revenue_ytd": ryt, "revenue_prev_year_ytd": rpyt,
        "revenue_month_yoy": pct_change(rm, rpy),
        "revenue_month_mom": pct_change(rm, rpm),
        "revenue_ytd_yoy": pct_change(ryt, rpyt),
    }


def build(companies, fetched, old):
    """Merge fresh records with the last good ones; never lose or go back a month."""
    old_by = {c["code"]: c for c in old.get("companies", []) if c.get("revenue_month") is not None}
    out = []
    for company in companies:
        code, rec, prev = company["code"], fetched.get(company["code"]), old_by.get(company["code"])
        if rec and not (prev and prev["report_month"] > rec["data_ym"]):
            out.append(make_entry(company, rec))
        elif prev:
            entry = {**prev, **company}
            entry.pop("fetch_failed", None)
            if not rec:
                entry["fetch_failed"] = True
            out.append(entry)
        else:
            out.append({**company, "error": "no_data"})
    return out


def write_history(entries):
    by_month: dict[str, list] = {}
    for e in entries:
        if not e.get("error") and not e.get("fetch_failed"):
            by_month.setdefault(e["report_month"], []).append(e)
    for ym, rows in by_month.items():
        path = os.path.join(HISTORY_DIR, f"{ym}.json")
        saved = {c["code"]: c for c in load_json(path, {}).get("companies", [])}
        saved.update({e["code"]: e for e in rows})
        save_json(path, {"month": ym, "companies": [saved[k] for k in sorted(saved)]})


def write_series():
    """data/series.json: {code: {YYYY-MM: revenue in NT$ thousand}} for the chart."""
    series: dict[str, dict] = {}
    exact: dict[str, dict] = {}
    for name in sorted(os.listdir(HISTORY_DIR)):
        if not name.endswith(".json"):
            continue
        for c in load_json(os.path.join(HISTORY_DIR, name), {}).get("companies", []):
            y, m = map(int, c["report_month"].split("-"))
            prev = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
            s = series.setdefault(c["code"], {})
            for ym, v in ((prev, c.get("revenue_prev_month")), (f"{y - 1}-{m:02d}", c.get("revenue_prev_year_month"))):
                if v is not None:
                    s[ym] = v
            exact.setdefault(c["code"], {})[c["report_month"]] = c["revenue_month"]
    for code, months in exact.items():
        for ym, v in months.items():
            series[code].setdefault(ym, v)   # later filings may restate a month; keep the restated figure
    save_json(os.path.join(BASE, "..", "data", "series.json"),
              {k: dict(sorted(v.items())) for k, v in sorted(series.items())})


def main():
    companies = load_json(COMPANIES_FILE, [])
    old = load_json(OUTPUT_FILE, {})
    fetched = fetch_all()
    if not any(c["code"] in fetched for c in companies):
        sys.exit("No company could be fetched; existing data left untouched.")

    entries = build(companies, fetched, old)
    for e in entries:
        if e.get("error") or e.get("fetch_failed"):
            print(f"::warning::{e['code']} {e['name_zh']} 抓取失敗" + ("，沿用上次資料" if e.get("fetch_failed") else "，沒有資料"))
        else:
            print(f"  {e['code']} {e['name_zh']} {e['report_month']}: {e['revenue_month']:,.0f} 仟元  YoY={e['revenue_month_yoy']}%")

    save_json(OUTPUT_FILE, {
        "updated_at": datetime.now(TW_TZ).isoformat(timespec="seconds"),
        "report_month": max(e["report_month"] for e in entries if e.get("report_month")),
        "companies": entries,
    })
    write_history(entries)
    write_series()


if __name__ == "__main__":
    main()
