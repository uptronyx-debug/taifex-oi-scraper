#!/usr/bin/env python3
"""盤後產生當天的分享預覽圖與分享頁。

  s/YYYYMMDD.jpg   1200×630 預覽圖（結算推估、情緒刻度、加權指數）
  s/YYYYMMDD.html  分享頁：只放預覽資訊（LINE、FB 貼上會顯示當天的圖），開啟後轉到首頁對應分頁

資料要齊才做：選擇權三大法人、各履約價、加權指數、情緒刻度、價位梯都是同一天。
數字直接取自網頁本身的計算（用無頭瀏覽器開 index.html 讀出），與網站顯示一致。

用法：
  python share_card.py --check   只檢查要不要產生（輸出 need=1／need=0，給 GitHub Actions 用）
  python share_card.py           產生（當天已有就略過）
  python share_card.py --force   重新產生
"""
import argparse
import html
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "s")
SITE = "https://options.uptronyx.com"
KEEP_IMG_DAYS = 120   # 超過的舊圖刪除，分享頁改用網站預設圖


def data(p):
    return os.path.join(ROOT, "data", p)


def last_csv_date(name):
    with open(data(name), "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 4096))
        lines = [x for x in f.read().decode("utf-8", "ignore").splitlines() if x.strip()]
    return lines[-1].split(",")[0].replace("/", "-")


def ready_date():
    """各來源最後日期；全部一致才回傳該日期"""
    d = {
        "選擇權三大法人": last_csv_date("txo_oi.csv"),
        "各履約價": last_csv_date("txo_strike_recent.csv"),
        "加權指數": last_csv_date("taiex.csv"),
        "情緒刻度": json.load(open(data("txo_skew.json"), encoding="utf-8"))["rows"][-1]["d"],
        "價位梯": json.load(open(data("price_ladder.json"), encoding="utf-8"))["D"],
    }
    return (list(d.values())[0] if len(set(d.values())) == 1 else None), d


def serve():
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=ROOT, **k)

        def log_message(self, *a):
            pass

    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def page_html(key, title, desc, img):
    e = html.escape
    url = f"{SITE}/s/{key}"
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}｜期權玩家</title>
<meta name="robots" content="noindex">
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{SITE}/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="期權玩家">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{img}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<script>
  var t = new URLSearchParams(location.search).get("t");
  var ok = ["settle", "sentiment", "options", "futures", "margin"];
  location.replace("/?ref=share#" + (ok.indexOf(t) >= 0 ? t : "settle"));
</script>
<noscript><meta http-equiv="refresh" content="0; url=/?ref=share#settle"></noscript>
</head>
<body style="font-family:sans-serif;background:#F3EEE3;color:#1C1A17;padding:24px">
<p><a href="/?ref=share#settle">前往期權玩家</a></p>
</body>
</html>
"""


def describe(x):
    S, T = x.get("settle") or {}, x.get("taiex") or {}
    n0 = lambda v: f"{round(v):,}"
    parts = []
    if S.get("tgt"):
        parts.append(f"推估結算點位 {n0(S['tgt'])}，區間 {n0(S['lo'])}–{n0(S['hi'])}")
    elif S.get("agree") is not None:
        parts.append(f"法人同向 {S['agree']} / 4")
    if T.get("c"):
        chg = T.get("chg")
        parts.append(f"加權指數 {n0(T['c'])}" + (f"（{'+' if chg > 0 else ''}{n0(chg)}）" if chg is not None else ""))
    return "；".join(parts) + "。台指選擇權籌碼與情緒刻度，每日盤後更新。"


def prune():
    """舊圖刪除，對應分享頁改用網站預設圖（分享頁本身保留，舊連結仍可開）"""
    cut = (datetime.now() - timedelta(days=KEEP_IMG_DAYS)).strftime("%Y%m%d")
    for f in sorted(os.listdir(OUT)):
        m = re.fullmatch(r"(\d{8})\.jpg", f)
        if m and m.group(1) < cut:
            os.remove(os.path.join(OUT, f))
            hp = os.path.join(OUT, m.group(1) + ".html")
            if os.path.exists(hp):
                s = open(hp, encoding="utf-8").read()
                s = re.sub(r'(property="og:image" content=")[^"]+', r"\1" + SITE + "/og.png?v=3", s)
                open(hp, "w", encoding="utf-8").write(s)
            print("刪除舊圖", f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    day, src = ready_date()
    key = day.replace("-", "") if day else None
    exists = bool(key) and os.path.exists(os.path.join(OUT, key + ".jpg"))
    if a.check:
        need = bool(day) and (a.force or not exists)
        print("need=" + ("1" if need else "0"))
        print(("資料齊全 " + day if day else "資料日期不一致：" + json.dumps(src, ensure_ascii=False)) + ("，已有預覽圖" if exists else ""), file=sys.stderr)
        return
    if not day:
        print("資料日期不一致，略過：", json.dumps(src, ensure_ascii=False))
        return
    if exists and not a.force:
        print("已有", key)
        return

    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    httpd = serve()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None, args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1280, "height": 900})
        # 不要讓產圖的瀏覽器算進瀏覽人次與流量統計
        ctx.route(re.compile(r"api\.uptronyx\.com|abacus\.jasoncameron\.dev"), lambda r: r.abort())
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        # 首頁改版預覽期間，分享用的計算只在 preview.html
        page = "index.html" if "function shareData" in open(os.path.join(ROOT, "index.html"), encoding="utf-8").read() else "preview.html"
        pg.goto(f"{base}/{page}#settle")
        try:
            pg.wait_for_function("window.SHARE_SETTLE && typeof SKEW_DATA !== 'undefined' && SKEW_DATA && PL_DATA", timeout=90000)
        except Exception:
            sys.exit("網頁沒有算出分享資料：" + "；".join(errs[:5]))
        time.sleep(1)
        x = pg.evaluate("shareData()")
        title = pg.evaluate("shareTitle(shareData())")
        got = (x.get("settle") or {}).get("d", "").replace("/", "-")
        if got != day:
            sys.exit(f"網頁算出的日期 {got} 與資料日期 {day} 不同，停止")
        card = b.new_page(viewport={"width": 1200, "height": 630})
        card.goto(f"{base}/tools/share_card.html#" + urllib.parse.quote(json.dumps(x, ensure_ascii=False)))
        card.wait_for_function("window.CARD_READY === true", timeout=60000)
        time.sleep(0.5)
        card.screenshot(path=os.path.join(OUT, key + ".jpg"), type="jpeg", quality=88)
        b.close()
    httpd.shutdown()

    img = f"{SITE}/s/{key}.jpg"
    with open(os.path.join(OUT, key + ".html"), "w", encoding="utf-8") as f:
        f.write(page_html(key, title, describe(x), img))
    prune()
    print("完成", key, title)


if __name__ == "__main__":
    main()
