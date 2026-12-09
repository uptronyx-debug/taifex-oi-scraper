"""
證交所：加權指數每日開高低收（MI_5MINS_HIST，一個月查一次），給「價位梯」算近 20 日高低與歷史碰到／站上機率
輸出：data/taiex_ohlc.csv  date, open, high, low, close

用法：
    python scraper_taiex_ohlc.py                              # 更新本月（每天盤後跑）
    python scraper_taiex_ohlc.py --backfill 2024/09/01 2026/12/09
"""

import argparse
import csv
import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scraper_margin import _get, _num  # noqa: E402

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
CSV_PATH = os.path.join(DATA_DIR, "taiex_ohlc.csv")
URLS = [
    "https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST",
    "https://www.twse.com.tw/indicesReport/MI_5MINS_HIST",
]


def ohlc_month(year, month):
    """回傳 {YYYY/MM/DD: (開, 高, 低, 收)}"""
    for url in URLS:
        try:
            j = _get(url, {"date": f"{year}{month:02d}01", "response": "json"})
        except Exception as e:  # 換下一個網址
            print(f"  {url} 失敗：{e}")
            continue
        if j.get("stat") != "OK":
            continue
        fields = [str(f) for f in j.get("fields", [])]
        col = lambda key, default: next((i for i, f in enumerate(fields) if key in f), default)
        io_, ih, il, ic = col("開盤", 1), col("最高", 2), col("最低", 3), col("收盤", 4)
        out = {}
        for row in j.get("data", []):
            roc_y, m, d = str(row[0]).strip().split("/")
            v = [_num(row[k]) for k in (io_, ih, il, ic)]
            if all(x for x in v):
                out[f"{int(roc_y) + 1911}/{int(m):02d}/{int(d):02d}"] = v
        return out
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", nargs=2)
    a = ap.parse_args()
    rows = {}
    if os.path.exists(CSV_PATH):
        with open(CSV_PATH, encoding="utf-8") as f:
            rows = {r["date"]: [r["open"], r["high"], r["low"], r["close"]] for r in csv.DictReader(f)}
    if a.backfill:
        s, e = a.backfill
    else:  # 本月 1 日～今天（月初前 5 天順便補上個月）；今天已有就不再查
        now = datetime.now(timezone(timedelta(hours=8)))
        e = now.strftime("%Y/%m/%d")
        if e in rows:
            print(f"{e} 加權指數開高低收已存在，略過")
            return
        s = ((now.replace(day=1) - timedelta(days=1)) if now.day <= 5 else now).strftime("%Y/%m/01")
    y, m = int(s[:4]), int(s[5:7])
    while (y, m) <= (int(e[:4]), int(e[5:7])):
        got = ohlc_month(y, m)
        for d, v in got.items():
            if s <= d <= e:
                rows[d] = [f"{x:.2f}" for x in v]
        print(f"{y}/{m:02d}：{len(got)} 天，累計 {len(rows)} 天")
        time.sleep(3)
        m += 1
        if m > 12:
            y, m = y + 1, 1
    if not rows:
        print("⚠️ 沒有資料")
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "open", "high", "low", "close"])
        for d in sorted(rows):
            w.writerow([d] + rows[d])


if __name__ == "__main__":
    main()
