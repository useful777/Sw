#!/usr/bin/env python3
"""रिझल्ट (Earnings) तारखा आणणारी स्क्रिप्ट. फक्त महत्त्वाच्या स्टॉक्ससाठी (सिग्नल, हायजवळ, hunt.txt, extra_symbols.txt).
Yahoo ची तारीख कधी कधी अंदाजे किंवा रिकामी असते, म्हणून हा फक्त इशारा आहे. NSE वर खात्री कर.
निकाल: site/data/events.json  {"HCLTECH": "2027-01-14"}
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import alerts

OUT = os.path.join("site", "data", "events.json")
CACHE = "events_cache.json"
MAX_SYMS = 80
BUDGET = 150  # सेकंद


def upcoming(sym):
    import yfinance as yf
    t = yf.Ticker(sym + ".NS")
    today = date.today()
    cands = []
    try:
        cal = t.calendar
        v = cal.get("Earnings Date") if isinstance(cal, dict) else None
        if v:
            cands += [x if isinstance(x, date) else x.date() for x in (v if isinstance(v, (list, tuple)) else [v])]
    except Exception:
        pass
    if not cands:
        try:
            df = t.get_earnings_dates(limit=8)
            cands += [i.date() for i in df.index]
        except Exception:
            pass
    fut = sorted(d for d in cands if d >= today)
    return fut[0].isoformat() if fut else None


def pick(results):
    chosen = []
    for x in sorted(results, key=lambda x: -(x["sig"]["score"] if x["sig"] else -1)):
        if x["sig"] or alerts.near_door(x, 2.0):
            chosen.append(x["sym"])
    for s in alerts.read_list("hunt.txt") + alerts.read_list("extra_symbols.txt"):
        if s not in chosen:
            chosen.append(s)
    return chosen[:MAX_SYMS]


def main():
    results, _ = alerts.analyze_all()
    syms = pick(results)
    cache = {}
    if os.path.exists(CACHE):
        try:
            cache = json.load(open(CACHE, encoding="utf-8"))
        except Exception:
            cache = {}
    today = date.today()
    todo = [s for s in syms if not cache.get(s) or (today - date.fromisoformat(cache[s]["f"])).days >= 3]
    print("रिझल्ट तारखा: तपासायचे", len(todo), "स्टॉक्स, कॅशमध्ये", len(syms) - len(todo))
    t0 = time.time()

    def work(s):
        if time.time() - t0 > BUDGET:
            return s, None, False
        try:
            return s, upcoming(s), True
        except Exception:
            return s, None, True

    with ThreadPoolExecutor(4) as ex:
        for s, d, ok in ex.map(work, todo):
            if ok:
                cache[s] = {"f": today.isoformat(), "d": d}
    out = {}
    lim = today + timedelta(days=45)
    for s in syms:
        c = cache.get(s)
        if c and c.get("d") and today <= date.fromisoformat(c["d"]) <= lim:
            out[s] = c["d"]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    print("रिझल्ट तारखा लिहिल्या:", len(out))


if __name__ == "__main__":
    main()
