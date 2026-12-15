# इंट्राडे (15-मिनिटांचा) डेटा: टॉप ~60 जास्त उलाढालीचे स्टॉक्स, शेवटचे ~60 दिवस
# fetch_data.py शेवटी हे चालवतो. काही चुकलं तरी जुना डेटा आणि बाकी ॲप बिघडत नाही.
import json, os, math

TOP_N = 60


def pick_symbols(payload, n=TOP_N):
    rows = []
    for sym, s in payload.get("stocks", {}).items():
        try:
            c = s["c"][-1]
            v = s["v"][-1]
            if c and v:
                rows.append((c * v, sym))
        except Exception:  # noqa: BLE001
            pass
    rows.sort(reverse=True)
    return [r[1] for r in rows[:n]]


def build_intraday(big, syms):
    """big: MultiIndex (ticker, field) DataFrame (15m) -> compact dict"""
    out = {}
    tick = set(big.columns.get_level_values(0))
    for sym in syms:
        t = sym + ".NS"
        if t not in tick:
            continue
        try:
            df = big[t][["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        except Exception:  # noqa: BLE001
            continue
        if not len(df):
            continue
        idx = df.index
        if getattr(idx, "tz", None) is not None:
            idx = idx.tz_convert("Asia/Kolkata")
        days = {}
        for ts, (o, h, l, c, v) in zip(idx, df.values.tolist()):
            if any(x != x or (isinstance(x, float) and math.isinf(x)) for x in (o, h, l, c)):
                continue
            m = ts.hour * 60 + ts.minute
            if m < 555 or m > 925:
                continue
            d = days.setdefault(ts.strftime("%Y-%m-%d"), {"m": [], "o": [], "h": [], "l": [], "c": [], "v": []})
            d["m"].append(m)
            d["o"].append(round(float(o), 2))
            d["h"].append(round(float(h), 2))
            d["l"].append(round(float(l), 2))
            d["c"].append(round(float(c), 2))
            d["v"].append(int(v) if v == v else 0)
        days = {k: v for k, v in days.items() if len(v["m"]) >= 4}
        if len(days) >= 10:
            out[sym] = {"d": days}
    return out


def main(payload, now):
    import pandas as pd
    import yfinance as yf

    syms = pick_symbols(payload)
    if len(syms) < 10:
        print("इंट्राडे: पुरेसे स्टॉक्स नाहीत, वगळलं")
        return
    tickers = [s + ".NS" for s in syms]
    frames = []
    for i in range(0, len(tickers), 30):
        chunk = tickers[i:i + 30]
        try:
            df = yf.download(chunk, period="60d", interval="15m", group_by="ticker",
                             auto_adjust=False, threads=True, progress=False)
            if df is not None and len(df):
                if not isinstance(df.columns, pd.MultiIndex):
                    df.columns = pd.MultiIndex.from_product([[chunk[0]], df.columns])
                frames.append(df)
        except Exception as e:  # noqa: BLE001
            print("इंट्राडे डाउनलोड अडचण:", e)
    if not frames:
        print("इंट्राडे: डेटा मिळाला नाही")
        return
    big = pd.concat(frames, axis=1)
    big = big.loc[~big.index.duplicated(keep="last")].sort_index()
    data = build_intraday(big, syms)
    if len(data) < 10:
        print("इंट्राडे: खूप कमी स्टॉक्स, वगळलं")
        return
    res = {"updated": now.isoformat(timespec="seconds"), "iv": 15, "syms": data}
    path = os.path.join("site", "data", "intraday.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(res, f, separators=(",", ":"))
    print("इंट्राडे लिहिलं:", len(data), "स्टॉक्स,", round(os.path.getsize(path) / 1024), "KB")
