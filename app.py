import html
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf
from plotly.subplots import make_subplots

from signals import analyze, backtest, de, signal

_wl = Path(__file__).with_name("watchlist.txt")
DEFAULT_WATCHLIST = (_wl.read_text().strip() if _wl.exists()
                     else "EBS.VI, OMV.VI, VER.VI, VOE.VI, AAPL, MSFT, NVDA")


# --- UI ---
st.set_page_config(page_title="Meine Aktien", page_icon="📈", layout="wide")

INK, MUTED, GRID = "#14213D", "#5B6577", "#E3E7EC"
GREEN, AMBER, RED, COBALT = "#1F8A5B", "#C98A1B", "#C2453D", "#2F5BEA"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;700;800&display=swap');
html, body, .stApp, .stMarkdown, input, button, label, p {font-family:'Manrope',-apple-system,'Segoe UI',sans-serif;}
.stApp{background:#F2F4F7;color:#14213D;}
header[data-testid="stHeader"]{background:transparent;}
footer,#MainMenu{visibility:hidden;}
.block-container{max-width:1080px;padding:2rem 1rem 4rem;}
h1.ttl{font-size:2rem;font-weight:800;letter-spacing:-0.02em;margin:0 0 .3rem;padding:0;color:#14213D;}
p.sum{font-size:1.05rem;font-weight:500;margin:0 0 .2rem;color:#14213D;}
p.sub{font-size:.85rem;color:#5B6577;margin:0 0 1.2rem;}
h2.sec{font-size:1.15rem;font-weight:800;margin:1.6rem 0 .6rem;padding:0;color:#14213D;}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px;margin-bottom:1.5rem;}
.card{background:#fff;border:1px solid #DDE2E8;border-left:5px solid #9AA4B2;border-radius:12px;padding:14px 16px;}
.card.g{border-left-color:#1F8A5B}.card.y{border-left-color:#C98A1B}.card.r{border-left-color:#C2453D}
.top{display:flex;justify-content:space-between;align-items:center;gap:8px}
.tk{font-weight:800;font-size:1rem;letter-spacing:.01em}
.pill{font-size:.78rem;font-weight:700;padding:3px 10px;border-radius:999px;white-space:nowrap}
.pill.g{background:#DDF1E7;color:#145C3F}.pill.y{background:#F8ECD0;color:#7A520A}
.pill.r{background:#F6DDDA;color:#8B2D27}.pill.n{background:#E8EBEF;color:#46505F}
.mid{display:flex;justify-content:space-between;align-items:flex-end;margin:10px 0 12px}
.px{font-size:1.65rem;font-weight:800;font-variant-numeric:tabular-nums;line-height:1.1}
.chg{font-size:.9rem;font-weight:700;font-variant-numeric:tabular-nums}
.chg.up{color:#1F8A5B}.chg.dn{color:#C2453D}
.sp{width:120px;height:36px}
table.bt{width:100%;border-collapse:collapse;font-size:.9rem;background:#fff;border:1px solid #DDE2E8;border-radius:12px}
table.bt th{text-align:right;font-weight:800;padding:10px 12px;border-bottom:1px solid #DDE2E8}
table.bt th:first-child,table.bt td:first-child{text-align:left}
table.bt td{text-align:right;padding:8px 12px;border-bottom:1px solid #EEF1F4;font-variant-numeric:tabular-nums}
table.bt tr.cmp td{color:#5B6577}
p.vd{font-size:.9rem;line-height:1.45;margin:.5rem 0 0}
.px small{font-size:.8rem;font-weight:700;color:#5B6577;margin-left:5px}
.rsi{display:flex;align-items:center;gap:10px}
.bar{position:relative;flex:1;height:8px;border-radius:4px;background:linear-gradient(90deg,#CFEBDD 0 30%,#E6EAF0 30% 70%,#F3D3CF 70% 100%)}
.bar i{position:absolute;top:-3px;width:4px;height:14px;border-radius:2px;background:#14213D;transform:translateX(-50%)}
.lbl{font-size:.8rem;font-weight:700;color:#46505F;font-variant-numeric:tabular-nums;min-width:52px;text-align:right}
.hint{font-size:.86rem;line-height:1.4;color:#46505F;margin-top:10px}
a.nw{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-bottom:1px solid #DDE2E8;color:#14213D;text-decoration:none;font-weight:500}
a.nw:hover span{color:#2F5BEA;text-decoration:underline}
a.nw small{color:#5B6577;white-space:nowrap}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

PILL = {"🟢": ("g", "Einstieg prüfen"), "🟡": ("y", "Beobachten"),
        "🔴": ("r", "Abwarten"), "⚪": ("n", "Keine Daten")}
RANK = {"🟢": 0, "🟡": 1, "🔴": 2, "⚪": 3}


@st.cache_data(ttl=900, show_spinner=False)
def load(ticker):
    tk = yf.Ticker(ticker)
    df = tk.history(period="2y", auto_adjust=True)
    try:
        cur = (tk.history_metadata or {}).get("currency", "") or ""
    except Exception:
        cur = ""
    return df, cur


@st.cache_data(ttl=3600, show_spinner=False)
def load_long(ticker):
    return yf.Ticker(ticker).history(period="10y", auto_adjust=True)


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
        if title and url and str(url).startswith("https://"):
            out.append((title, str(url), str(c.get("pubDate", ""))[:10]))
    return out


def spark(close, w=120, h=36):
    s = close.tail(60).tolist()
    lo, hi = min(s), max(s)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * w / (len(s) - 1):.1f},{h - 3 - (v - lo) / span * (h - 6):.1f}"
                   for i, v in enumerate(s))
    col = GREEN if s[-1] >= s[0] else RED
    return (f'<svg class="sp" viewBox="0 0 {w} {h}" aria-hidden="true">'
            f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def card(t, a):
    t = html.escape(t)
    if a is None:
        return (f'<div class="card n"><div class="top"><span class="tk">{t}</span>'
                f'<span class="pill n">Keine Daten</span></div>'
                f'<div class="hint">Kürzel nicht gefunden. Wiener Börse: Endung .VI</div></div>')
    icon, text = signal(a)
    cls, label = PILL[icon]
    up = a["day"] >= 0
    pos = min(max(a["rsi"], 0), 100)
    return (f'<div class="card {cls}"><div class="top"><span class="tk">{t}</span>'
            f'<span class="pill {cls}">{label}</span></div>'
            f'<div class="mid"><div><div class="px">{de(a["price"])}<small>{html.escape(a.get("cur", ""))}</small></div>'
            f'<div class="chg {"up" if up else "dn"}">{"+" if up else ""}{de(a["day"])} %</div></div>'
            f'{spark(a["close"])}</div>'
            f'<div class="rsi"><div class="bar"><i style="left:{pos:.0f}%"></i></div>'
            f'<span class="lbl">RSI {a["rsi"]:.0f}</span></div>'
            f'<div class="hint">{html.escape(text)}</div></div>')


def chart(a):
    d = pd.DataFrame({"Kurs": a["close"], "SMA 50": a["sma50"], "SMA 200": a["sma200"],
                      "RSI": a["rsi_series"]}).tail(252)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28],
                        vertical_spacing=0.05)
    for name, col, wd in (("Kurs", INK, 2.2), ("SMA 50", COBALT, 1.4), ("SMA 200", AMBER, 1.4)):
        fig.add_trace(go.Scatter(x=d.index, y=d[name], name=name, mode="lines",
                                 line=dict(color=col, width=wd)), row=1, col=1)
    fig.add_trace(go.Scatter(x=d.index, y=d["RSI"], name="RSI", mode="lines",
                             line=dict(color=INK, width=1.6), showlegend=False), row=2, col=1)
    fig.add_hrect(y0=0, y1=30, fillcolor="#CFEBDD", opacity=0.6, line_width=0, row=2, col=1)
    fig.add_hrect(y0=70, y1=100, fillcolor="#F3D3CF", opacity=0.6, line_width=0, row=2, col=1)
    fig.update_yaxes(range=[0, 100], tickvals=[30, 70], row=2, col=1)
    fig.update_xaxes(fixedrange=True, showgrid=False)
    fig.update_yaxes(fixedrange=True, gridcolor=GRID)
    fig.update_layout(height=430, margin=dict(l=4, r=4, t=8, b=4), dragmode=False,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      hovermode="x unified", font=dict(family="Manrope, sans-serif", color=INK),
                      legend=dict(orientation="h", y=1.07, x=0))
    return fig


# --- Daten laden ---
with st.expander("Watchlist ändern"):
    wl = st.text_input("Yahoo-Kürzel, durch Komma getrennt (Wiener Börse: .VI)",
                       st.query_params.get("t", DEFAULT_WATCHLIST))
    st.query_params["t"] = wl
tickers = list(dict.fromkeys(t.strip().upper() for t in wl.split(",") if t.strip()))

data = {}
for t in tickers:
    try:
        df, cur = load(t)
        data[t] = analyze(df)
        if data[t]:
            data[t]["cur"] = cur
    except Exception:
        data[t] = None

order = sorted(tickers, key=lambda t: (RANK[signal(data[t])[0]] if data[t] else 3, t))
counts = {"🟢": 0, "🟡": 0, "🔴": 0}
for t in tickers:
    if data[t]:
        counts[signal(data[t])[0]] += 1
now = datetime.now(ZoneInfo("Europe/Vienna")).strftime("%H:%M")

st.markdown('<h1 class="ttl">Meine Aktien</h1>', unsafe_allow_html=True)
st.markdown(f'<p class="sum">{counts["🟢"]} Einstieg prüfen, {counts["🟡"]} beobachten, '
            f'{counts["🔴"]} abwarten</p>'
            f'<p class="sub">Stand {now} Uhr. Kurse von Yahoo Finance, ca. 15 Minuten verzögert. '
            f'Technische Signale, keine Anlageberatung.</p>', unsafe_allow_html=True)
if st.button("Aktualisieren"):
    st.cache_data.clear()
    st.rerun()

st.markdown('<div class="grid">' + "".join(card(t, data[t]) for t in order) + '</div>',
            unsafe_allow_html=True)

valid = [t for t in order if data[t]]
if valid:
    st.markdown('<h2 class="sec">Im Detail</h2>', unsafe_allow_html=True)
    sel = st.selectbox("Titel", valid, label_visibility="collapsed")
    a = data[sel]
    st.plotly_chart(chart(a), width="stretch", config={"displayModeBar": False})

    st.markdown('<h2 class="sec">Backtest</h2>', unsafe_allow_html=True)
    if st.toggle("Wie gut waren grüne Signale bei dieser Aktie früher?"):
        try:
            bt = backtest(load_long(sel))
        except Exception:
            bt = None
        if not bt:
            st.write("Für diesen Titel liegen nicht genug Daten vor.")
        else:
            def pc(x, sign=False):
                return "–" if x is None else f"{'+' if sign and x >= 0 else ''}{de(x * 100, 1)} %"
            S = bt["stats"]
            cols = {20: "1 Monat", 60: "3 Monate"}
            rows = [("Signale", lambda x: str(x["n"])),
                    ("Trefferquote", lambda x: pc(x["hit"])),
                    ("Ø Ergebnis", lambda x: pc(x["avg"], True)),
                    ("Median", lambda x: pc(x["median"], True)),
                    ("Ø größter Rücksetzer", lambda x: pc(x["dip"], True))]
            cmp_rows = [("Vergleich: Ø jeder Tag", lambda x: pc(x["base_avg"], True)),
                        ("Vergleich: Trefferquote", lambda x: pc(x["base_hit"]))]
            tbl = "<table class='bt'><tr><th></th>" + "".join(f"<th>{c}</th>" for c in cols.values()) + "</tr>"
            for name, f in rows:
                tbl += f"<tr><td>{name}</td>" + "".join(f"<td>{f(S[h])}</td>" for h in cols) + "</tr>"
            for name, f in cmp_rows:
                tbl += f"<tr class='cmp'><td>{name}</td>" + "".join(f"<td>{f(S[h])}</td>" for h in cols) + "</tr>"
            st.markdown(tbl + "</table>", unsafe_allow_html=True)
            for h in cols:
                label = {20: "1 Monat", 60: "3 Monaten"}[h]
                x = S[h]
                if x["n"] < 10:
                    v = f"Nach {label}: nur {x['n']} Signale, das reicht nicht für eine belastbare Aussage."
                else:
                    edge = x["avg"] - x["base_avg"]
                    if edge > 0.01 and x["hit"] >= x["base_hit"]:
                        v = (f"Nach {label}: im Schnitt {de(edge * 100, 1)} Prozentpunkte besser "
                             f"als ein zufälliger Einstieg.")
                    elif edge < -0.01:
                        v = (f"Nach {label}: im Schnitt {de(-edge * 100, 1)} Prozentpunkte schlechter "
                             f"als ein zufälliger Einstieg.")
                    else:
                        v = f"Nach {label}: kein klarer Unterschied zu einem zufälligen Einstieg."
                st.markdown(f'<p class="vd">{html.escape(v)}</p>', unsafe_allow_html=True)
            st.caption(f"Grundlage: etwa {bt['years']:.0f} Jahre Kursdaten. Einstieg zum Eröffnungskurs "
                       "am Tag nach dem Signal, Gebühren und Steuern nicht eingerechnet. "
                       "Die Vergangenheit ist keine Garantie für die Zukunft.")

    with st.expander("Positionsgröße berechnen"):
        c1, c2, c3 = st.columns(3)
        cur = a.get("cur", "")
        cap = c1.number_input(f"Budget in {cur}" if cur else "Budget", 100.0, 1_000_000.0, 1000.0, 100.0)
        risk = c2.number_input("Risiko pro Trade in %", 0.1, 10.0, 1.0, 0.1)
        stop = c3.number_input("Stop-Loss in % unter Kurs", 1.0, 50.0, 8.0, 0.5)
        if cur:
            st.caption(f"Ohne Umrechnung: Budget und Kurs gelten in {cur}, der Währung dieser Aktie.")
        shares = max(min(math.floor(cap * risk / 100 / (a["price"] * stop / 100)),
                         math.floor(cap / a["price"])), 0)
        st.write(f"**{shares} Stück** bei Kurs {de(a['price'])}. Stop bei "
                 f"{de(a['price'] * (1 - stop / 100))}, maximaler Verlust ca. "
                 f"{de(shares * a['price'] * stop / 100)}.")

    st.markdown(f'<h2 class="sec">Nachrichten {html.escape(sel)}</h2>', unsafe_allow_html=True)
    items = news(sel)
    if items:
        st.markdown("".join(
            f'<a class="nw" href="{html.escape(u)}" target="_blank" rel="noopener">'
            f'<span>{html.escape(ti)}</span><small>{html.escape(d)}</small></a>'
            for ti, u, d in items), unsafe_allow_html=True)
    else:
        st.write("Keine Nachrichten gefunden.")
