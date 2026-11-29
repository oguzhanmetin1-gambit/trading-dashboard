import pandas as pd


def de(x, d=2):
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def rsi(close, n=14):
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def analyze(df):
    c = df["Close"].dropna()
    if len(c) < 60:
        return None
    sma50 = c.rolling(50).mean()
    sma200 = c.rolling(200).mean()
    r = rsi(c)
    p = float(c.iloc[-1])
    return {
        "close": c, "sma50": sma50, "sma200": sma200, "rsi_series": r,
        "price": p,
        "day": (p / float(c.iloc[-2]) - 1) * 100,
        "rsi": float(r.iloc[-1]),
        "s50": float(sma50.iloc[-1]),
        "s200": float(sma200.iloc[-1]) if pd.notna(sma200.iloc[-1]) else None,
    }


def signal(a):
    p, s50, s200, r = a["price"], a["s50"], a["s200"], a["rsi"]
    if s200 is None:
        return "🟡", "Zu wenig Historie für den 200-Tage-Trend"
    uptrend = p > s200 and s50 > s200
    near50 = abs(p / s50 - 1) <= 0.03
    if r >= 70:
        return "🔴", "Überkauft – nicht hinterherlaufen, abwarten"
    if r <= 30:
        if uptrend:
            return "🟢", "Überverkauft im Aufwärtstrend – Einstieg beobachten"
        return "🟡", "Überverkauft, aber Trend schwach – Vorsicht"
    if uptrend and near50 and 40 <= r <= 60:
        return "🟢", "Rücksetzer im Aufwärtstrend – möglicher Einstieg"
    if uptrend:
        return "🟡", "Aufwärtstrend, aber kein klarer Einstieg"
    return "🔴", "Abwärtstrend – abwarten"


def signal_series(close):
    """Das Signal für jeden einzelnen Tag, mit exakt denselben Regeln wie signal()."""
    sma50, sma200, r = close.rolling(50).mean(), close.rolling(200).mean(), rsi(close)
    out = []
    for p, s50, s200, rv in zip(close, sma50, sma200, r):
        if pd.isna(s50) or pd.isna(rv):
            out.append("⚪")
            continue
        a = {"price": float(p), "s50": float(s50), "rsi": float(rv),
             "s200": None if pd.isna(s200) else float(s200)}
        out.append(signal(a)[0])
    return pd.Series(out, index=close.index)


def backtest(df, horizons=(20, 60), cooldown=10):
    """Wie wären grüne Signale in der Vergangenheit ausgegangen?

    Einstieg: Eröffnungskurs am Tag nach dem Signal. Ein Signal zählt nur, wenn die
    Ampel neu auf Grün springt, danach gibt es eine Sperre von `cooldown` Handelstagen.
    Vergleich: Einstieg an jedem beliebigen Tag mit gleicher Haltedauer.
    """
    d = df.dropna(subset=["Close"])
    close = d["Close"]
    opens = d["Open"] if "Open" in d else close
    green = (signal_series(close) == "🟢").tolist()
    entries, last = [], -10**9
    for i in range(1, len(d) - 1):
        if green[i] and not green[i - 1] and i - last > cooldown:
            entries.append(i)
            last = i
    result = {}
    for h in horizons:
        rets, dips = [], []
        for i in entries:
            s, e = i + 1, i + 1 + h
            if e >= len(d):
                continue
            entry = float(opens.iloc[s])
            rets.append(float(close.iloc[e]) / entry - 1)
            dips.append(float(close.iloc[s:e + 1].min()) / entry - 1)
        base = (close.shift(-(1 + h)) / opens.shift(-1) - 1).iloc[200:].dropna()
        n = len(rets)
        r = pd.Series(rets, dtype=float)
        result[h] = {
            "n": n,
            "hit": float((r > 0).mean()) if n else None,
            "avg": float(r.mean()) if n else None,
            "median": float(r.median()) if n else None,
            "dip": float(pd.Series(dips).mean()) if n else None,
            "base_avg": float(base.mean()) if len(base) else None,
            "base_hit": float((base > 0).mean()) if len(base) else None,
        }
    return {"years": len(d) / 252, "stats": result}
