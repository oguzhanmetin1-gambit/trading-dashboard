import math

import pandas as pd
import streamlit as st
import yfinance as yf

DEFAULT_WATCHLIST = "EBS.VI, OMV.VI, VER.VI, VOE.VI, AAPL, MSFT, NVDA"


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


# --- UI ---
st.set_page_config(page_title="Aktien-Dashboard", page_icon="📈", layout="wide")


@st.cache_data(ttl=900, show_spinner=False)
def load(ticker):
    return yf.Ticker(ticker).history(period="2y", auto_adjust=True)


@st.cache_data(ttl=900, show_spinner=False)
def news(ticker):
    try:
        items = yf.Ticker(ticker).news or []
    except Exception:
        return []
    out = []
    for it in items[:6]:
        c = it.get("content", it)
        title = c.get("title")
        url = (c.get("canonicalUrl") or {}).get("url") or c.get("link")
        if title and url:
            out.append((title, url, str(c.get("pubDate", ""))[:10]))
    return out


st.title("📈 Aktien-Dashboard")
st.caption("Kursdaten von Yahoo Finance (ca. 15 Min. verzögert). Hinweise sind "
           "technische Signale, keine Anlageberatung.")

wl = st.text_input("Watchlist (Yahoo-Kürzel, Wiener Börse: .VI)",
                   st.query_params.get("t", DEFAULT_WATCHLIST))
st.query_params["t"] = wl
tickers = [t.strip().upper() for t in wl.split(",") if t.strip()]

if st.button("🔄 Aktualisieren"):
    st.cache_data.clear()
    st.rerun()

rows, data = [], {}
for t in tickers:
    try:
        a = analyze(load(t))
    except Exception:
        a = None
    if a is None:
        rows.append({"": "⚪", "Titel": t, "Hinweis": "Keine Daten gefunden"})
        continue
    data[t] = a
    icon, text = signal(a)
    rows.append({
        "": icon, "Titel": t, "Kurs": round(a["price"], 2),
        "Tag %": round(a["day"], 2), "RSI": round(a["rsi"], 0),
        "vs. SMA50 %": round((a["price"] / a["s50"] - 1) * 100, 1),
        "vs. SMA200 %": round((a["price"] / a["s200"] - 1) * 100, 1) if a["s200"] else None,
        "Hinweis": text,
    })
st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
st.caption("🟢 möglicher Einstieg · 🟡 beobachten · 🔴 abwarten · RSI <30 überverkauft, >70 überkauft")

if data:
    sel = st.selectbox("Detailansicht", list(data))
    a = data[sel]
    st.line_chart(pd.DataFrame({"Kurs": a["close"], "SMA50": a["sma50"],
                                "SMA200": a["sma200"]}).tail(252))
    st.caption("RSI (14)")
    st.line_chart(a["rsi_series"].tail(252))

    st.subheader("Positionsgröße")
    c1, c2, c3 = st.columns(3)
    cap = c1.number_input("Budget", 100.0, 1_000_000.0, 1000.0, 100.0)
    risk = c2.number_input("Risiko pro Trade %", 0.1, 10.0, 1.0, 0.1)
    stop = c3.number_input("Stop-Loss % unter Kurs", 1.0, 50.0, 8.0, 0.5)
    shares = min(math.floor(cap * risk / 100 / (a["price"] * stop / 100)),
                 math.floor(cap / a["price"]))
    st.write(f"**{max(shares, 0)} Stück** bei Kurs {a['price']:.2f} → Stop bei "
             f"{a['price'] * (1 - stop / 100):.2f}. Maximaler Verlust ca. "
             f"{max(shares, 0) * a['price'] * stop / 100:.2f}.")

    st.subheader(f"Nachrichten {sel}")
    items = news(sel)
    if not items:
        st.write("Keine Nachrichten gefunden.")
    for title, url, date in items:
        st.markdown(f"- [{title}]({url}) {date}")
