#!/usr/bin/env python3
"""Build data/revenue_report.xlsx (NT$ million) from data/revenue.json and data/history/."""
import json, os, glob
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HEAD = ["Code", "Company", "Company (ZH)", "Month", "Revenue (NT$ million)", "YoY", "MoM",
        "YTD (NT$ million)", "YTD YoY", "Note"]
WIDTH = [8, 12, 13, 10, 22, 10, 10, 20, 10, 30]


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def mil(v): return None if v is None else v / 1000
def pct(v): return None if v is None else v / 100


def row(c, report_month):
    if c.get("error"):
        return [c["code"], c["name_en"], c["name_zh"]] + [None] * 6 + ["No data"]
    note = ""
    if c["report_month"] < report_month:
        note = "Not updated to latest month"
    if c.get("fetch_failed"):
        note = "Fetch failed, last saved figures"
    return [c["code"], c["name_en"], c["name_zh"], c["report_month"], mil(c["revenue_month"]),
            pct(c["revenue_month_yoy"]), pct(c["revenue_month_mom"]), mil(c["revenue_ytd"]),
            pct(c["revenue_ytd_yoy"]), note]


def sheet(ws, rows):
    ws.append(HEAD)
    for r in rows:
        ws.append(r)
    for i, w in enumerate(WIDTH, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        c = ws.cell(1, i)
        c.font = Font(name="Arial", bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1A1A2E")
        c.alignment = Alignment(horizontal="right" if 5 <= i <= 9 else "left")
    for r in ws.iter_rows(min_row=2):
        for c in r:
            c.font = Font(name="Arial")
            if c.column in (5, 8):
                c.number_format = "#,##0.0"
            elif c.column in (6, 7, 9):
                c.number_format = "+0.0%;[Red]-0.0%;0.0%"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def main():
    d = load(os.path.join(ROOT, "data", "revenue.json"))
    m = d["report_month"]
    wb = Workbook()
    wb.active.title = "Core 5"
    sheet(wb.active, [row(c, m) for c in d["companies"] if c.get("core")])
    sheet(wb.create_sheet("All"), [row(c, m) for c in d["companies"]])
    hist = []
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "history", "*.json")), reverse=True):
        h = load(p)
        by = {c["code"]: c for c in h["companies"]}
        hist += [row(by[c["code"]], h["month"]) for c in d["companies"] if c["code"] in by]
    sheet(wb.create_sheet("History"), hist)
    wb.save(os.path.join(ROOT, "data", "revenue_report.xlsx"))


if __name__ == "__main__":
    main()
