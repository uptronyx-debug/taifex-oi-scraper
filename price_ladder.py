"""
價位梯（明日參考，盤後版）：移植自私人看盤 mview.py 的 prob_table() 與 ladder()，算法相同。
夜盤高低：期交所夜盤日資料（data/tx_night.csv，隔天清晨才有），扣「大台當天結算價 − 加權收盤」換成加權點數；
         月結算當天夜盤換月，不換算（同私人看盤）。私人看盤用 13:29 的大台價算價差，這裡只有日資料，用結算價近似。

價位來源：月線、季線、年線、近 20 日最高／最低、預期波動上下緣（收盤 ×（1 ± 14 天價平 IV ÷ √252））、
         最近到期合約的 Call／Put 未平倉大量區（最大量，以及價外且 ≥1,500 口）。
         相距 0.3% 以內併成一條；只列收盤 ±5% 以內，上下各最多 5 條。
機率：z ＝ ln(隔天價 ÷ 今天收盤) ÷（今天 14 天價平 IV ÷ √252），
     統計歷史上隔天最高／最低「碰到」、隔天收盤「站上／跌破」k 倍距離的比例，再依各價位的距離內插。

輸入：data/taiex.csv（收盤，算均線）、data/taiex_ohlc.csv（開高低收）、data/txo_skew.json（atm）、
     data/txo_strike_oi.csv（各履約價未平倉）
輸出：data/price_ladder.json（內容沒變就不重寫）
"""

import csv
import json
import math
import os

DATA = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
OUT = os.path.join(DATA, "price_ladder.json")

K_GRID = [i * 0.25 for i in range(17)]          # k＝0～4，間隔 0.25
MERGE = 0.003                                    # 相距 0.3% 以內的價位併成一條
RANGE = 0.05                                     # 只列收盤 ±5% 以內
PER_SIDE = 5                                     # 上下各最多 5 條
OI_MIN = 1500                                    # 未平倉大量區門檻（口）
PRIO = {"ma": 0, "hl": 1, "night": 2, "em": 3, "oi": 4}


def _read_csv(name):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load():
    """tx：[(ISO 日期, 開, 高, 低, 收)]，依日期排序；只有收盤的日子高低為 None（均線仍可用）"""
    close = {r["date"].replace("/", "-"): float(r["taiex"]) for r in _read_csv("taiex.csv") if r.get("taiex")}
    ohlc = {r["date"].replace("/", "-"): [float(r[k]) for k in ("open", "high", "low", "close")] for r in _read_csv("taiex_ohlc.csv")}
    days = sorted(set(close) | set(ohlc))
    tx = []
    for d in days:
        if d in ohlc:
            o, h, l, c = ohlc[d]
            tx.append((d, o, h, l, c))
        else:
            tx.append((d, None, None, None, close[d]))
    with open(os.path.join(DATA, "txo_skew.json"), encoding="utf-8") as f:
        sk = {r["d"]: r for r in json.load(f)["rows"]}
    return tx, sk


def prob_table(tx, sk):
    zs = []
    for i in range(len(tx) - 1):
        d, c = tx[i][0], tx[i][4]
        r = sk.get(d)
        n = tx[i + 1]
        if not r or not r.get("atm") or not (n[2] and n[3] and n[4]):
            continue
        s = r["atm"] / 100 / math.sqrt(252)
        zs.append((d, math.log(n[2] / c) / s, math.log(n[3] / c) / s, math.log(n[4] / c) / s))
    m = len(zs)
    if not m:
        return None
    return {"k": K_GRID, "n": m, "since": zs[0][0], "until": tx[-1][0],
            "up_touch": [sum(z[1] >= k for z in zs) / m for k in K_GRID],
            "up_close": [sum(z[3] >= k for z in zs) / m for k in K_GRID],
            "dn_touch": [sum(z[2] <= -k for z in zs) / m for k in K_GRID],
            "dn_close": [sum(z[3] <= -k for z in zs) / m for k in K_GRID]}


def _interp(arr, k):
    if k <= 0:
        return arr[0]
    i = int(k / 0.25)
    if i >= len(arr) - 1:
        return arr[-1]
    f = k / 0.25 - i
    return arr[i] + (arr[i + 1] - arr[i]) * f


def chain_of(D):
    """D 當天（含）以前最新一天的各履約價未平倉，只取到期日晚於該日的最近合約"""
    rows = _read_csv("txo_strike_oi.csv")
    ds = sorted({r["date"] for r in rows if r["date"].replace("/", "-") <= D})
    if not ds:
        return [], None, None
    O = ds[-1]
    oiso = O.replace("/", "-")
    day = [r for r in rows if r["date"] == O]
    exp_iso = lambda e: f"{e[:4]}-{e[4:6]}-{e[6:8]}"
    exps = sorted({exp_iso(r["expiry"]) for r in day if r["expiry"] and exp_iso(r["expiry"]) > oiso})
    if not exps:
        return [], None, oiso
    near = exps[0]
    chain = [(float(r["strike"]), "C" if r["option_type"] == "call" else "P", int(float(r["open_interest"] or 0)))
             for r in day if exp_iso(r["expiry"]) == near and r["open_interest"]]
    return chain, near, oiso


def _oi_levels(chain, C):
    out = []
    for cp in ("C", "P"):
        side = [x for x in chain if x[1] == cp and x[2]]
        if not side:
            continue
        mx = max(side, key=lambda x: x[2])
        for k, _, oi in side:
            otm = k > C if cp == "C" else k < C
            if (k, oi) == (mx[0], mx[2]) or (otm and oi >= OI_MIN and abs(k / C - 1) <= RANGE):
                out.append({"px": k, "kind": "oi", "cp": cp, "oi": oi, "max": (k, oi) == (mx[0], mx[2])})
    return out


def _merge(cand):
    cand.sort(key=lambda x: x["px"])
    groups, cur = [], []
    for x in cand:
        if cur and x["px"] > cur[0]["px"] * (1 + MERGE):
            groups.append(cur)
            cur = []
        cur.append(x)
    if cur:
        groups.append(cur)
    return groups


def _label(g, px):
    """來源說明：履約價與顯示價位相同時不重複寫履約價；多個來源用「、」分隔"""
    names = [x["name"] for x in sorted(g, key=lambda x: PRIO[x["kind"]]) if x["kind"] != "oi"]
    for cp in ("C", "P"):
        oi = sorted([x for x in g if x["kind"] == "oi" and x["cp"] == cp], key=lambda x: -x["oi"])
        if not oi:
            continue
        top = oi[0]
        strike = "" if abs(top["px"] - round(px)) < 0.5 else f" {top['px']:,.0f}"
        nm = "%s%s %s未平倉 %s 口" % ("Call" if cp == "C" else "Put", strike, "最大" if top["max"] else "", f"{top['oi']:,}")
        if len(oi) > 1:
            nm += "（附近共 %d 檔）" % len(oi)
        names.append(nm)
    return "、".join(names)


def night_of(D, C):
    """D 日盤之後的夜盤高低（換成加權點數）；還沒有資料回傳 None"""
    rows = [r for r in _read_csv("tx_night.csv") if r["date"].replace("/", "-") == D]
    if not rows:
        return None
    n = rows[-1]
    day = [r for r in _read_csv("tx_month_oi.csv") if r["date"].replace("/", "-") == D and float(r["settle"] or 0) > 0]
    same = [r for r in day if r["contract"] == n["contract"]]
    if not same:
        return {"skip": "%s 月結算，夜盤換成下個月合約，期現價差不同，不換算" % D[5:].replace("-", "/")}
    basis = float(same[0]["settle"]) - C
    hi, lo = float(n["high"]), float(n["low"])
    return {"hi": round(hi - basis), "lo": round(lo - basis), "hi_f": hi, "lo_f": lo, "basis": round(basis), "contract": n["contract"]}


def ladder(tx, sk, D, chain, tab, night=None):
    i = next(j for j, r in enumerate(tx) if r[0] == D)
    C = tx[i][4]
    atm = sk[D]["atm"]
    s1 = atm / 100 / math.sqrt(252)
    closes = [r[4] for r in tx[:i + 1]]
    cand = []
    for n, nm in ((20, "月線"), (60, "季線"), (240, "年線")):
        if len(closes) >= n:
            cand.append({"px": sum(closes[-n:]) / n, "kind": "ma", "name": nm})
    w = [r for r in tx[max(0, i - 19):i + 1] if r[2] and r[3]]
    if w:
        cand.append({"px": max(r[2] for r in w), "kind": "hl", "name": "近 20 日最高"})
        cand.append({"px": min(r[3] for r in w), "kind": "hl", "name": "近 20 日最低"})
    if night and not night.get("skip"):
        cand.append({"px": night["hi"], "kind": "night", "name": "夜盤最高"})
        cand.append({"px": night["lo"], "kind": "night", "name": "夜盤最低"})
    cand.append({"px": C * (1 + s1), "kind": "em", "name": "預期波動上緣"})
    cand.append({"px": C * (1 - s1), "kind": "em", "name": "預期波動下緣"})
    cand += _oi_levels(chain, C) if chain else []
    out = []
    for g in _merge(cand):
        best = min(g, key=lambda x: (PRIO[x["kind"]], -(x.get("oi") or 0)))
        px = best["px"]
        if abs(px / C - 1) > RANGE or abs(px - C) < 0.5:
            continue
        up = px > C
        k = abs(math.log(px / C)) / s1
        out.append({"px": round(px), "up": up, "dist": round(px - C), "pct": round((px / C - 1) * 100, 2),
                    "src": _label(g, px), "kinds": sorted({x["kind"] for x in g}, key=PRIO.get),
                    "touch": round(_interp(tab["up_touch" if up else "dn_touch"], k) * 100, 1),
                    "close": round(_interp(tab["up_close" if up else "dn_close"], k) * 100, 1)})
    ups = sorted([x for x in out if x["up"]], key=lambda x: x["px"])[:PER_SIDE]
    dns = sorted([x for x in out if not x["up"]], key=lambda x: -x["px"])[:PER_SIDE]
    return {"C": C, "atm": atm, "s1": s1, "em": round(C * s1), "levels": sorted(ups + dns, key=lambda x: -x["px"])}


def build():
    tx, sk = load()
    have = {r[0] for r in tx if r[2]}
    days = [d for d in sk if sk[d].get("atm") and d in have]
    if not days:
        print("  價位梯：資料不足（加權開高低收或情緒刻度）")
        return
    D = max(days)
    tab = prob_table(tx, sk)
    if not tab:
        print("  價位梯：歷史樣本不足")
        return
    chain, near, O = chain_of(D)
    C = next(r[4] for r in tx if r[0] == D)
    night = night_of(D, C)
    lad = ladder(tx, sk, D, chain, tab, night)
    out = {"D": D, "oi_date": O, "oi_exp": near, "night": night, **lad,
           "tab": {k: ([round(x, 4) for x in v] if isinstance(v, list) else v) for k, v in tab.items()}}
    txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else None
    if old != txt:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(txt)
        print(f"  價位梯：{D}，{len(lad['levels'])} 條（樣本 {tab['n']} 天）")


if __name__ == "__main__":
    build()
