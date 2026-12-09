"""
從完整的 data/txo_strike_oi.csv 產生網頁用的兩個小檔（完整檔照常保存、不改動）：

  data/txo_strike_recent.csv  最近 RECENT_DAYS 個交易日的各履約價未平倉（欄位同完整檔）
                              → 履約價分佈、當週撐壓只用到最近兩天
  data/txo_expiries.csv       每個到期日第一次出現的資料日期（expiry,first_date）
                              → 結算推估的回測需要歷次到期日與資料起點

由 scraper_by_strike.py 寫入資料後自動呼叫；也可單獨執行：python strike_lite.py
"""

import csv
import os

DATA_DIR = "data"
FULL = os.path.join(DATA_DIR, "txo_strike_oi.csv")
RECENT = os.path.join(DATA_DIR, "txo_strike_recent.csv")
EXPIRIES = os.path.join(DATA_DIR, "txo_expiries.csv")
RECENT_DAYS = 10


def _write_if_changed(path, header, rows):
    """內容沒變就不重寫，避免產生無意義的 commit。"""
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
    new = open(tmp, encoding="utf-8").read()
    if old == new:
        os.remove(tmp)
        return False
    os.replace(tmp, path)
    return True


def build():
    if not os.path.exists(FULL):
        return
    with open(FULL, encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        rows = [r for r in reader if r]
    if not header or not rows:
        return
    i_date, i_exp = header.index("date"), header.index("expiry")
    dates = sorted({r[i_date] for r in rows})
    keep = set(dates[-RECENT_DAYS:])
    recent = [r for r in rows if r[i_date] in keep]
    first = {}
    for r in rows:
        e, d = r[i_exp], r[i_date]
        if e and (e not in first or d < first[e]):
            first[e] = d
    exp_rows = [[e, first[e]] for e in sorted(first)]
    a = _write_if_changed(RECENT, header, recent)
    b = _write_if_changed(EXPIRIES, ["expiry", "first_date"], exp_rows)
    print(f"  網頁用小檔：近 {len(keep)} 日 {len(recent)} 筆{'（更新）' if a else ''}、到期日 {len(exp_rows)} 個{'（更新）' if b else ''}")


if __name__ == "__main__":
    build()
