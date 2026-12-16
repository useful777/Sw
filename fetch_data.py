#!/usr/bin/env python3
"""Nifty Swing Pro - भाव डेटा आणणारी स्क्रिप्ट (GitHub Actions वर आपोआप चालते).

NSE ची अधिकृत यादी (Nifty 500, म्हणजे सगळे Nifty स्टॉक्स) + extra_symbols.txt मधले स्वतःचे स्टॉक्स घेते,
Yahoo Finance वरून 2 वर्षांचा रोजचा डेटा आणते आणि site/data/prices.json बनवते.
आजचा चालू दिवसाचा भाव (मार्केट चालू असताना) पण त्यात येतो.
"""
import csv
import io
import json
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

# nifty50 / nifty100 / nifty200 / nifty500 - यादी मोठी करायची असेल तर इथे बदल कर
UNIVERSE = "nifty500"
DAYS = 300      # भाव डेटा (स्कॅनरसाठी)
HDAYS = 520     # इतिहास डेटा (पॅटर्न DNA, गेम, बॅकटेस्टसाठी, सुमारे 2 वर्षं)
OUT = os.path.join("site", "data", "prices.json")
OUT_H = os.path.join("site", "data", "history.json")
FNAME = {"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"}
IST = timezone(timedelta(hours=5, minutes=30))

INDEXES = {
    "NIFTY": ("^NSEI", "Nifty 50"),
    "BANKNIFTY": ("^NSEBANK", "Bank Nifty"),
    "VIX": ("^INDIAVIX", "India VIX"),
}

# NSE ची यादी मिळाली नाही तर हे Nifty 50 वापरले जातात
FALLBACK = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK", "BAJAJ-AUTO",
    "BAJFINANCE", "BAJAJFINSV", "BEL", "BHARTIARTL", "CIPLA", "COALINDIA", "DRREDDY",
    "EICHERMOT", "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK", "HDFCLIFE", "HINDALCO",
    "HINDUNILVR", "ICICIBANK", "INDIGO", "INFY", "ITC", "JIOFIN", "JSWSTEEL", "KOTAKBANK",
    "LT", "M&M", "MARUTI", "MAXHEALTH", "NESTLEIND", "NTPC", "ONGC", "POWERGRID",
    "RELIANCE", "SBILIFE", "SBIN", "SHRIRAMFIN", "SUNPHARMA", "TATACONSUM", "TATASTEEL",
    "TCS", "TECHM", "TITAN", "TRENT", "ULTRACEMCO", "WIPRO",
]

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/csv,*/*",
}


def get_universe():
    urls = [
        f"https://nsearchives.nseindia.com/content/indices/ind_{UNIVERSE}list.csv",
        f"https://archives.nseindia.com/content/indices/ind_{UNIVERSE}list.csv",
        f"https://www.niftyindices.com/IndexConstituent/ind_{UNIVERSE}list.csv",
    ]
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=30)
            if r.status_code == 200 and "Symbol" in r.text[:400]:
                out = {}
                for row in csv.DictReader(io.StringIO(r.text)):
                    sym = (row.get("Symbol") or "").strip()
                    if sym:
                        out[sym] = {
                            "n": (row.get("Company Name") or "").strip(),
                            "i": (row.get("Industry") or "").strip(),
                        }
                if len(out) >= 30:
                    print(f"NSE यादी मिळाली ({len(out)} स्टॉक्स): {u}")
                    return out
        except Exception as e:  # noqa: BLE001
            print("यादी आणता आली नाही:", u, e)
    print("NSE यादी मिळाली नाही, Nifty 50 वापरत आहे")
    return {s: {"n": "", "i": ""} for s in FALLBACK}


def read_extras():
    path = "extra_symbols.txt"
    out = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            s = line.split("#")[0].strip().upper().replace(".NS", "")
            if s:
                out.append(s)
    return out


def build_payload(big, universe, now, days=DAYS, fields=("o", "h", "l", "c", "v"), with_idx=True):
    """big: MultiIndex (ticker, field) DataFrame -> compact JSON dict"""
    import pandas as pd

    tick_level = list(dict.fromkeys(big.columns.get_level_values(0)))
    closes = pd.DataFrame(
        {t: big[(t, "Close")] for t in tick_level if (t, "Close") in big.columns}
    )
    valid = closes.notna().any(axis=1)
    dates = closes.index[valid][-days:]
    date_str = [d.strftime("%Y-%m-%d") for d in dates]

    def arr(t, f, ints=False):
        if (t, f) not in big.columns:
            return None
        s = big[(t, f)].reindex(dates)
        out = []
        for v in s.tolist():
            if v is None or v != v or (isinstance(v, float) and math.isinf(v)):
                out.append(None)
            else:
                out.append(int(v) if ints else round(float(v), 2))
        return out

    stocks = {}
    for sym, info in universe.items():
        t = sym + ".NS"
        c = arr(t, "Close")
        if not c:
            continue
        first = next((i for i, v in enumerate(c) if v is not None), None)
        if first is None or sum(v is not None for v in c) < 30:
            continue
        cols = {f: arr(t, FNAME[f], ints=(f == "v")) for f in fields}
        if any(v is None for v in cols.values()):
            continue
        stocks[sym] = {"n": info.get("n", ""), "i": info.get("i", ""), "k": first}
        for f in fields:
            stocks[sym][f] = cols[f][first:]

    idx = {}
    for key, (t, name) in (INDEXES.items() if with_idx else []):
        c = arr(t, "Close")
        if c and sum(x is not None for x in c) > 5:
            idx[key] = {"n": name, "c": c[-90:]}

    return {
        "updated": now.isoformat(timespec="seconds"),
        "dates": date_str,
        "idx": idx,
        "stocks": stocks,
    }


def download(tickers):
    import pandas as pd
    import yfinance as yf

    frames = []
    step = 60
    for i in range(0, len(tickers), step):
        chunk = tickers[i:i + step]
        for attempt in range(3):
            try:
                df = yf.download(
                    chunk, period="2y", interval="1d", group_by="ticker",
                    auto_adjust=False, threads=True, progress=False,
                )
                if df is not None and len(df):
                    if not isinstance(df.columns, pd.MultiIndex):
                        df.columns = pd.MultiIndex.from_product([[chunk[0]], df.columns])
                    frames.append(df)
                    break
            except Exception as e:  # noqa: BLE001
                print("डाउनलोड अडचण:", e)
            time.sleep(5)
        print(f"{min(i + step, len(tickers))}/{len(tickers)} पूर्ण")
    if not frames:
        sys.exit("कोणताही भाव मिळाला नाही")
    big = pd.concat(frames, axis=1)
    big = big.loc[~big.index.duplicated(keep="last")].sort_index()
    return big


def main():
    universe = get_universe()
    for s in read_extras():
        universe.setdefault(s, {"n": s, "i": ""})
    tickers = [s + ".NS" for s in universe] + [v[0] for v in INDEXES.values()]
    big = download(tickers)
    now = datetime.now(IST)
    payload = build_payload(big, universe, now)
    n = len(payload["stocks"])
    print(f"एकूण {n} स्टॉक्सचा डेटा तयार")
    if n < 20:
        sys.exit("खूप कमी स्टॉक्स मिळाले, जुना डेटा तसाच ठेवत आहे")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)
    print("लिहिलं:", OUT, round(os.path.getsize(OUT) / 1024), "KB")
    hist = build_payload(big, universe, now, HDAYS, ("o", "h", "l", "c", "v"), False)
    with open(OUT_H, "w", encoding="utf-8") as f:
        json.dump(hist, f, separators=(",", ":"), ensure_ascii=False)
    print("लिहिलं:", OUT_H, round(os.path.getsize(OUT_H) / 1024), "KB")
    try:  # इंट्राडे बॉट्ससाठी 15-मिनिटांचा डेटा (नाही चालला तरी बाकी ॲप चालतं)
        import fetch_intraday
        fetch_intraday.main(payload, now)
    except Exception as e:  # noqa: BLE001
        print("इंट्राडे वगळलं:", e)


if __name__ == "__main__":
    main()
