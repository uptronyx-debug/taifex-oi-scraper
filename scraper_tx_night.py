"""
TAIFEX 期貨每日交易行情：臺股期貨（TX）盤後交易時段（夜盤 15:00～次日 05:00）的開高低收，給「價位梯」畫夜盤高低
來源：https://www.taifex.com.tw/cht/3/futDailyMarketReport（MarketCode=1）
期交所以「交易量歸屬日期」查詢：D 日 15:00 開始的夜盤，要用 D 的下一個交易日查。
輸出：data/tx_night.csv  date（夜盤開始那天＝前一個日盤）, query, contract, open, high, low, close

用法：
    python scraper_tx_night.py                 # 用今天（台北）查，取得前一個交易日的夜盤（清晨跑）
    python scraper_tx_night.py --date 2026/12/10
"""

import argparse
import csv
import io
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scraper_tx_months as txm  # noqa: E402
import taifex_api  # noqa: E402

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
CSV_PATH = os.path.join(DATA_DIR, "tx_night.csv")
CSV_HEADER = ["date", "query", "contract", "open", "high", "low", "close"]


def _post(date_str, retries=4):
    import time
    import requests
    last = None
    for i in range(retries):
        try:
            r = requests.post(txm.URL, data={"queryDate": date_str, "MarketCode": "1", "commodity_id": "TX"},
                              headers=txm.HEADERS, timeout=30)
            taifex_api.check_blocked(r)
            r.raise_for_status()
            if "</html>" not in r.text.lower():
                raise requests.exceptions.ChunkedEncodingError("回應不完整")
            return r
        except requests.exceptions.RequestException as e:
            last = e
            wait = 5 * 2 ** i
            print(f"  ⚠️ 第 {i + 1} 次抓取失敗（{e!r}），{wait} 秒後重試")
            time.sleep(wait)
    raise last


def fetch_api(query):
    """網頁被擋時改用官方 OpenAPI：query 當天的「盤後」＝前一個交易日 15:00 開始的夜盤"""
    rows = []
    for r in taifex_api.rows_on(taifex_api.FUT, query):
        m = r["ContractMonth(Week)"]
        if r["Contract"] != "TX" or r["TradingSession"] != "盤後" or not re.fullmatch(r"\d{6}", m):
            continue
        v = [taifex_api.num(r[k]) for k in ("Open", "High", "Low", "Last")]
        if all(v):
            rows.append([taifex_api.prev_trading(query), query, m] + v)
    return min(rows, key=lambda x: x[2]) if rows else None


def fetch(query):
    if not taifex_api.www_blocked():
        try:
            return fetch_www(query)
        except taifex_api.Blocked:
            pass
    return fetch_api(query)


def fetch_www(query):
    r = _post(query)
    m = re.search(r"日期\s*[:：]?\s*(\d{4}/\d{1,2}/\d{1,2})", r.text)
    shown = m.group(1) if m else None
    if shown != query:
        print(f"  {query}：頁面日期為 {shown}，不是交易日或尚未公布，略過")
        return None
    text = r.text.replace("&nbsp;", " ")      # 頁面寫「2026/12/08&nbsp;&nbsp;15:00~次日05:00」
    s = re.search(r"(\d{4}/\d{1,2}/\d{1,2})\s*15:00\s*[~～-]\s*次日\s*0?5:00", text)
    if not s:
        print(f"  {query}：頁面不是盤後交易時段行情表，略過")
        return None
    y, mo, d = s.group(1).split("/")
    session = f"{int(y)}/{int(mo):02d}/{int(d):02d}"
    table = None
    for t in pd.read_html(io.StringIO(r.text)):
        cols = [txm._flat(c) for c in t.columns]
        if any("最高" in c for c in cols) and any("到期" in c for c in cols):
            t = t.copy()
            t.columns = cols
            table = t
            break
    if table is None:
        print(f"  ⚠️ {query}：找不到行情表")
        return None
    col = lambda key: next(c for c in table.columns if key in c)
    c_contract, c_month = next(c for c in table.columns if c.startswith("契約")), col("到期")
    c_o, c_h, c_l, c_c = col("開盤"), col("最高"), col("最低"), col("最後成交")
    rows = []
    for _, row in table.iterrows():
        if str(row[c_contract]).strip() != "TX":
            continue
        mv = row[c_month]
        month = str(int(mv)) if isinstance(mv, float) and mv == mv and mv.is_integer() else re.sub(r"\s+", "", str(mv))
        if not re.fullmatch(r"\d{6}", month):   # 只要月契約
            continue
        v = [txm._num(row[k]) for k in (c_o, c_h, c_l, c_c)]
        if all(v):
            rows.append([session, query, month] + v)
    if not rows:
        print(f"  ⚠️ {query}：沒有夜盤成交資料（可能尚未公布）")
        return None
    return min(rows, key=lambda x: x[2])      # 最近月份


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    a = ap.parse_args()
    query = a.date or datetime.now(timezone(timedelta(hours=8))).strftime("%Y/%m/%d")
    have = []
    if os.path.exists(CSV_PATH):
        with open(CSV_PATH, encoding="utf-8") as f:
            have = list(csv.reader(f))[1:]
    if any(r[1] == query for r in have):
        print(f"{query} 的夜盤已存在，略過")
        return
    row = fetch(query)
    if not row:
        return
    have = [r for r in have if r[0] != row[0]] + [[str(x) for x in row]]
    have.sort(key=lambda r: r[0])
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CSV_HEADER)
        w.writerows(have)
    print(f"  已寫入 {row[0]} 夜盤（{row[2]}）高 {row[4]}、低 {row[5]}")


if __name__ == "__main__":
    main()
