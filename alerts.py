#!/usr/bin/env python3
"""Nifty Swing Pro - टेलिग्राम अलर्ट (GitHub Actions वर fetch_data.py नंतर चालते).

1) नवा A ग्रेड सिग्नल आला की मेसेज
2) hunt.txt मधला (शिकारी यादी) स्टॉक ब्रेकआउट करताना किंवा हायच्या दारात (0.5% आत) आला की मेसेज
एकच अलर्ट दिवसातून एकदाच जातो. TELEGRAM_TOKEN आणि TELEGRAM_CHAT_ID नसतील तर काहीच पाठवत नाही.
ॲपमधल्या signals.js चीच गणितं इथे वापरली आहेत, म्हणून ग्रेड दोन्हीकडे सारखा येतो.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
PRICES = os.path.join("site", "data", "prices.json")
STATE = "alerts_state.json"
TN = {"W": "1W", "M": "1M", "Q": "3M", "H": "6M", "Y": "1Y"}
PT = {"W": 1, "M": 2, "Q": 2, "H": 2, "Y": 3}
S = {"near": 2.0, "volX": 1.5, "fresh": 5, "body": 60.0}


def week_key(d):
    dt = date.fromisoformat(d)
    return (dt - timedelta(days=dt.weekday())).isoformat()


def month_key(d):
    return d[:7]


def prev_group(c, keyf):
    n = len(c)
    lk = keyf(c[-1]["d"])
    i = n - 1
    while i >= 0 and keyf(c[i]["d"]) == lk:
        i -= 1
    if i < 0:
        return None
    pk = keyf(c[i]["d"])
    g = []
    while i >= 0 and keyf(c[i]["d"]) == pk:
        g.insert(0, c[i])
        i -= 1
    return g


def tier(level, last, near):
    if level is None:
        return None
    st = "no"
    if last["c"] > level:
        st = "close"
    elif last["h"] > level:
        st = "wick"
    elif last["c"] >= level * (1 - near / 100):
        st = "near"
    return {"level": level, "st": st, "dist": (last["c"] / level - 1) * 100}


def win_high(c, N, K):
    end = len(c) - K
    start = max(0, end - N)
    if end - start < N * 0.8:
        return None
    return max(x["h"] for x in c[start:end])


def pivots(H, L, C):
    P = (H + L + C) / 3
    return {
        "P": P, "R1": 2 * P - L, "S1": 2 * P - H, "R2": P + (H - L), "S2": P - (H - L),
        "R3": 2 * P + (H - 2 * L), "S3": 2 * P - (2 * H - L), "R4": 3 * P + (H - 3 * L),
        "S4": 3 * P - (3 * H - L), "R5": 4 * P + (H - 4 * L),
    }


def strong(o, h, l, c):
    return h > l and c > o and (c - o) / (h - l) * 100 >= S["body"]


def load_prices(path=PRICES):
    j = json.load(open(path, encoding="utf-8"))
    dates = j["dates"]
    out = {}
    for sym, s in j["stocks"].items():
        k = s.get("k", 0)
        rows = []
        for i in range(len(s["c"])):
            c, h, l = s["c"][i], s["h"][i], s["l"][i]
            if c is None or h is None or l is None or k + i >= len(dates):
                continue
            o = s["o"][i] if s["o"][i] is not None else c
            rows.append({"d": dates[k + i], "o": o, "h": h, "l": l, "c": c, "v": s["v"][i] or 0})
        if len(rows) >= 25:
            out[sym] = {"rows": rows, "n": s.get("n", "")}
    idx = j.get("idx", {})
    nifty = idx.get("NIFTY", {}).get("c") or []
    idx_dates = dates[-90:]
    return out, nifty, idx_dates, j.get("updated")


def nifty_on(nifty, idx_dates, d):
    v = None
    for i in range(min(len(idx_dates), len(nifty))):
        if idx_dates[i] > d:
            break
        if nifty[i] is not None:
            v = nifty[i]
    return v


def analyze(sym, c, nifty, idx_dates):
    n = len(c)
    if n < 25:
        return None
    last, prev = c[-1], c[-2]
    pw, pm = prev_group(c, week_key), prev_group(c, month_key)
    mx = lambda g: max(x["h"] for x in g) if g else None
    T = {"W": tier(mx(pw), last, S["near"]), "M": tier(mx(pm), last, S["near"])}
    for k, N in (("Q", 63), ("H", 126), ("Y", 250)):
        T[k] = tier(win_high(c, N, S["fresh"]), last, S["near"])
    vr = None
    if n > 21:
        a = sum(x["v"] for x in c[n - 21:n - 1]) / 20
        if a > 0 and last["v"] > 0:
            vr = last["v"] / a
    ma = lambda k: sum(x["c"] for x in c[n - k:]) / k if n >= k else None
    lw = [x for x in c if week_key(x["d"]) == week_key(last["d"])]
    W = {"o": lw[0]["o"], "h": max(x["h"] for x in lw), "l": min(x["l"] for x in lw), "c": last["c"]}
    piv = None
    above = None
    if pm:
        H_ = max(x["h"] for x in pm)
        L_ = min(x["l"] for x in pm)
        piv = pivots(H_, L_, pm[-1]["c"])
        lv = sorted(piv.items(), key=lambda e: e[1])
        above = next((e for e in lv if e[1] > last["c"]), None)
    quiet = None
    if n >= 65:
        rg = lambda i: (c[i]["h"] - c[i]["l"]) / c[i]["c"]
        a = sum(rg(i) for i in range(n - 11, n - 1)) / 10
        b = sum(rg(i) for i in range(n - 61, n - 11)) / 50
        quiet = a / b if b > 0 else None
    rs = None
    if n >= 62:
        a0 = nifty_on(nifty, idx_dates, c[n - 61]["d"])
        a1 = nifty_on(nifty, idx_dates, c[n - 1]["d"])
        if a0 and a1:
            rs = (c[n - 1]["c"] / c[n - 61]["c"] - a1 / a0) * 100
    x = {
        "sym": sym, "last": last, "chg": (last["c"] / prev["c"] - 1) * 100, "T": T, "vr": vr,
        "ma20": ma(20), "ma50": ma(50), "strongDay": strong(last["o"], last["h"], last["l"], last["c"]),
        "strongWeek": strong(W["o"], W["h"], W["l"], W["c"]), "piv": piv, "above": above,
        "quiet": quiet, "rs": rs,
    }
    x["sig"] = signal_of(x)
    return x


def signal_of(x):
    T, last = x["T"], x["last"]
    sc = 0
    why = []
    brk = None
    for k in ("W", "M", "Q", "H", "Y"):
        t = T[k]
        if t and t["st"] == "close":
            sc += PT[k]
            why.append(TN[k] + " हाय")
            if brk is None or t["level"] > brk[1]:
                brk = (k, t["level"])
    if brk is None:
        return None
    if x["vr"] is not None and x["vr"] >= S["volX"]:
        sc += 2
        why.append("व्हॉल्यूम %.1fx" % x["vr"])
    if x["ma20"] is not None and last["c"] > x["ma20"]:
        sc += 1
    if x["ma50"] is not None and last["c"] > x["ma50"]:
        sc += 1
        why.append("MA50 वर")
    if x["strongDay"]:
        sc += 1
        why.append("स्ट्राँग ग्रीन कॅन्डल")
    if x["strongWeek"]:
        sc += 1
        why.append("वीकली स्ट्राँग")
    if x["piv"] and last["c"] > x["piv"]["R1"]:
        sc += 1
        why.append("मंथली R1 वर")
    if x["quiet"] is not None and x["quiet"] < 0.75:
        sc += 2
        why.append("शांतता नंतर स्फोट")
    if x["rs"] is not None and x["rs"] >= 5:
        sc += 1
        why.append("Nifty पेक्षा +%d%%" % round(x["rs"]))
    ext = (last["c"] / brk[1] - 1) * 100
    if ext > 6:
        sc -= 2
    sl = min(last["l"], brk[1]) * 0.995
    if (last["c"] - sl) / last["c"] > 0.08:
        sl = last["c"] * 0.92
    risk = last["c"] - sl
    lv = sorted(v for v in (x["piv"] or {}).values() if v > last["c"] * 1.01)
    tgt = next((v for v in lv if (v - last["c"]) / risk >= 2), last["c"] + 2 * risk)
    return {
        "score": sc, "grade": "A" if sc >= 13 else "B" if sc >= 9 else "C", "entry": last["c"],
        "sl": sl, "tgt": tgt, "rr": (tgt - last["c"]) / risk, "why": why, "brk": brk[0],
    }


def analyze_all(path=PRICES):
    stocks, nifty, idx_dates, updated = load_prices(path)
    res = []
    for sym, d in stocks.items():
        x = analyze(sym, d["rows"], nifty, idx_dates)
        if x:
            x["name"] = d["n"]
            res.append(x)
    return res, updated


def read_list(path):
    out = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            s = line.split("#")[0].strip().upper().replace(".NS", "")
            if s:
                out.append(s)
    return out


def near_door(x, pct=0.5):
    """हाय अजून तुटला नाही, पण सगळ्यात जवळचा हाय 0.5% च्या आत."""
    last = x["last"]["c"]
    best = None
    for k in ("W", "M", "Q", "H", "Y"):
        t = x["T"][k]
        if t and t["st"] != "close" and t["level"] > last and (best is None or t["level"] < best[1]):
            best = (k, t["level"])
    if best and (best[1] / last - 1) * 100 <= pct:
        return best
    return None


def build_messages(results, hunt, sent):
    msgs = []
    by = {x["sym"]: x for x in results}
    A = sorted([x for x in results if x["sig"] and x["sig"]["grade"] == "A"], key=lambda x: -x["sig"]["score"])
    for x in A[:6]:
        key = "A:" + x["sym"]
        if key in sent:
            continue
        g = x["sig"]
        msgs.append((key, "🟢 A सिग्नल: %s (स्कोअर %d)\nएंट्री %.2f · SL %.2f · टार्गेट %.2f (R:R 1:%.1f)\nकारण: %s" % (
            x["sym"], g["score"], g["entry"], g["sl"], g["tgt"], g["rr"], " · ".join(g["why"]))))
    for sym in hunt:
        x = by.get(sym)
        if not x:
            continue
        if x["sig"]:
            key = "H:" + sym
            if key not in sent:
                g = x["sig"]
                msgs.append((key, "🎯 शिकारी: %s ने ब्रेकआउट केला (ग्रेड %s)\nएंट्री %.2f · SL %.2f · टार्गेट %.2f" % (sym, g["grade"], g["entry"], g["sl"], g["tgt"])))
        else:
            nd = near_door(x)
            key = "D:" + sym
            if nd and key not in sent:
                msgs.append((key, "👀 शिकारी: %s %s हायच्या दारात (हाय %.2f, भाव %.2f)" % (sym, TN[nd[0]], nd[1], x["last"]["c"])))
    return msgs


def market_open(now):
    m = now.hour * 60 + now.minute
    return now.weekday() < 5 and 555 <= m <= 935


def send(token, chat, text):
    data = urllib.parse.urlencode({"chat_id": chat, "text": text + "\n\nफक्त अभ्यासासाठी, गुंतवणूक सल्ला नाही."}).encode()
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % token, data=data)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def main():
    now = datetime.now(IST)
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    dry = os.environ.get("DRY_RUN") == "1"
    if not dry and not (token and chat):
        print("टेलिग्राम की नाही, अलर्ट वगळले")
        return
    if not dry and not market_open(now) and os.environ.get("FORCE") != "1":
        print("मार्केट बंद, अलर्ट वगळले")
        return
    results, _ = analyze_all()
    hunt = read_list("hunt.txt")
    state = {"date": "", "sent": []}
    if os.path.exists(STATE):
        try:
            state = json.load(open(STATE, encoding="utf-8"))
        except Exception:
            pass
    today = now.date().isoformat()
    if state.get("date") != today:
        state = {"date": today, "sent": []}
    msgs = build_messages(results, hunt, set(state["sent"]))
    print("नवे अलर्ट:", len(msgs))
    for key, text in msgs:
        if dry:
            print("---\n" + text)
        else:
            try:
                send(token, chat, text)
                state["sent"].append(key)
            except Exception as e:  # noqa: BLE001
                print("पाठवता आलं नाही:", key, e)
    json.dump(state, open(STATE, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()
