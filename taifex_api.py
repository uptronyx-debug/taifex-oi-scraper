"""
期交所資料來源的共用層：網頁查詢被擋（HTTP 403）時，改用期交所官方 OpenAPI。

2026/12/25 起期交所網頁（www.taifex.com.tw）對 GitHub 主機回 403；官方給程式用的 OpenAPI 正常。
OpenAPI 只提供「最新一個交易日」，不能查歷史；日期不是要的那天就當作尚未公布。

各爬蟲的用法：
    if not taifex_api.www_blocked():
        try: 抓網頁
        except taifex_api.Blocked: 改用 OpenAPI
狀態檔放在暫存資料夾：同一次執行內被擋過就不再去敲網頁，也讓最後的檢查步驟知道發生什麼事。
"""

import json
import os
import re
import tempfile
import time
from datetime import date, timedelta

import requests

BASE = "https://openapi.taifex.com.tw/v1/"
FUT = "DailyMarketReportFut"
OPT = "DailyMarketReportOpt"
INST_FUT = "MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate"
INST_OPT = "MarketDataOfMajorInstitutionalTradersDetailsOfCallsAndPutsBytheDate"

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(ROOT, "data"))
STATE = os.environ.get("TAIFEX_STATE_DIR", os.path.join(tempfile.gettempdir(), "taifex_state"))
CACHE_SECONDS = 50       # 同一輪內多支爬蟲共用同一份下載


class Blocked(Exception):
    """期交所網頁拒絕連線（403），重試沒有用"""


def _flag(name):
    return os.path.join(STATE, name)


def _set(name, text=""):
    os.makedirs(STATE, exist_ok=True)
    with open(_flag(name), "w", encoding="utf-8") as f:
        f.write(text)


def _clear(name):
    if os.path.exists(_flag(name)):
        os.remove(_flag(name))


def www_blocked():
    return os.path.exists(_flag("www_blocked"))


def api_error():
    """OpenAPI 最近一次失敗的原因；正常時回傳空字串"""
    p = _flag("api_error")
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def check_blocked(resp):
    """網頁回應是 403 就記下來並丟出 Blocked"""
    if resp.status_code == 403:
        _set("www_blocked")
        print("  ⚠️ 期交所網頁拒絕連線（403），改用官方 OpenAPI")
        raise Blocked("期交所網頁拒絕連線（403）")
    return resp


def get(name):
    """下載 OpenAPI 的一份資料（list[dict]），短時間內重複呼叫用暫存檔"""
    cache = _flag(name + ".json")
    if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < CACHE_SECONDS:
        with open(cache, encoding="utf-8") as f:
            return json.load(f)
    last = None
    for i in range(3):
        try:
            r = requests.get(BASE + name, headers={"Accept": "application/json"}, timeout=60)
            r.raise_for_status()
            rows = r.json()
            if not isinstance(rows, list) or not rows or "Date" not in rows[0]:
                raise ValueError("OpenAPI 回應格式不對")
            os.makedirs(STATE, exist_ok=True)
            with open(cache + ".tmp", "w", encoding="utf-8") as f:
                json.dump(rows, f, ensure_ascii=False)
            os.replace(cache + ".tmp", cache)
            _clear("api_error")
            return rows
        except (requests.exceptions.RequestException, ValueError) as e:
            last = e
            time.sleep(3 * (i + 1))
    _set("api_error", f"{name}：{last!r}")
    raise RuntimeError(f"期交所 OpenAPI 讀取失敗（{name}）：{last!r}")


def rows_on(name, date_slash):
    """指定日期的資料；OpenAPI 還停在別天就回傳 []"""
    ymd = date_slash.replace("/", "").replace("-", "")
    rows = get(name)
    hit = [r for r in rows if r["Date"] == ymd]
    if not hit:
        print(f"  {date_slash}：OpenAPI 目前是 {rows[0]['Date']} 的資料，尚未公布或非交易日，略過")
    return hit


def latest_date():
    d = max(r["Date"] for r in get(INST_OPT))
    return f"{d[:4]}/{d[4:6]}/{d[6:]}"


def num(v):
    t = str(v if v is not None else "").strip().replace(",", "")
    if t in ("", "-", "－", "NULL", "nan"):
        return 0
    try:
        return int(round(float(t)))
    except ValueError:
        return 0


# ---------- 交易日與契約到期日（OpenAPI 的選擇權行情沒有到期日欄位，自己算） ----------
_days = None


def _calendar():
    global _days
    if _days is None:
        have = set()
        p = os.path.join(DATA_DIR, "taiex.csv")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                have = {line[:10].replace("/", "-") for line in f if line[:2] == "20"}
        with open(os.path.join(ROOT, "tools", "holidays.json"), encoding="utf-8") as f:
            hol = set(json.load(f)["dates"])
        _days = (have, max(have) if have else "", hol)
    return _days


def is_trading(d):
    have, last, hol = _calendar()
    iso = d.isoformat()
    if have and min(have) <= iso <= last:
        return iso in have
    return d.weekday() < 5 and iso not in hol


def prev_trading(date_slash):
    d = date(*map(int, date_slash.split("/"))) - timedelta(days=1)
    while not is_trading(d):
        d -= timedelta(days=1)
    return d.strftime("%Y/%m/%d")


def expiry(code):
    """契約代碼 → 到期日。202701＝第三個週三、202612W5＝第五個週三、202612F4＝第四個週五；遇休市順延到下一個交易日"""
    m = re.fullmatch(r"(\d{4})(\d{2})(?:([WF])(\d))?", code)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    wd, nth = (4 if m.group(3) == "F" else 2), int(m.group(4) or 3)
    first = date(y, mo, 1)
    d = first + timedelta(days=(wd - first.weekday()) % 7 + 7 * (nth - 1))
    while not is_trading(d):
        d += timedelta(days=1)
    return d
