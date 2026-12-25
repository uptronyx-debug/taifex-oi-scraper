"""
補抓：看期交所 OpenAPI 最新是哪一個交易日，那天缺哪一份就補哪一份。
OpenAPI 公布得比網頁晚時，盤後輪詢可能等不到；晚上和隔天清晨再跑這支就會補齊。
只在這次執行中期交所網頁被擋，或那天的資料真的有缺時才會動作；資料都有就幾秒結束。
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import taifex_api  # noqa: E402
from check_today import has_date  # noqa: E402

JOBS = [
    ("txo_oi.csv", ["scraper.py", "--date", "{d}"]),
    ("txo_strike_oi.csv", ["scraper_by_strike.py", "{d}"]),
    ("fut_oi.csv", ["scraper_futures.py", "--date", "{d}"]),
    ("tx_month_oi.csv", ["scraper_tx_months.py", "--date", "{d}"]),
    ("txo_skew.csv", ["scraper_skew.py", "--date", "{iso}"]),
]


def main():
    d = taifex_api.latest_date()
    iso, bad = d.replace("/", "-"), []
    miss = [(n, c) for n, c in JOBS if not has_date(n, d)]
    if not miss:
        print(f"{d} 期交所資料都已有，不用補抓")
    for name, cmd in miss:
        r = subprocess.run([sys.executable] + [c.format(d=d, iso=iso) for c in cmd], cwd=ROOT)
        if r.returncode:
            bad.append(name)
    subprocess.run([sys.executable, "scraper_tx_night.py", "--date", d], cwd=ROOT)
    if bad:
        sys.exit("補抓失敗：" + "、".join(bad))


if __name__ == "__main__":
    main()
