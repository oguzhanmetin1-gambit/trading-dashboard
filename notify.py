"""Prüft die Watchlist und schickt eine Telegram-Nachricht, wenn ein Titel neu auf Grün springt."""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import yfinance as yf

from signals import analyze, de, signal

ROOT = Path(__file__).parent
STATE = ROOT / "state.json"


def watchlist():
    raw = (ROOT / "watchlist.txt").read_text().replace("\n", ",")
    return list(dict.fromkeys(t.strip().upper() for t in raw.split(",") if t.strip()))


def send(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        raise RuntimeError("Telegram-Zugangsdaten fehlen: Secrets TELEGRAM_BOT_TOKEN und "
                           "TELEGRAM_CHAT_ID in GitHub anlegen.")
    body = urllib.parse.urlencode({"chat_id": chat, "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body)
    with urllib.request.urlopen(req, timeout=20) as r:
        if r.status != 200:
            raise RuntimeError(f"Telegram antwortete mit Status {r.status}")


def headline(tk):
    try:
        for it in (tk.news or [])[:1]:
            c = it.get("content", it)
            if c.get("title"):
                return c["title"]
    except Exception:
        pass
    return None


def main():
    if "--test" in sys.argv:
        send("✅ Trading-Buddy: Die Verbindung funktioniert. Du bekommst eine Nachricht, "
             "sobald ein Titel deiner Watchlist neu auf Grün springt.")
        return
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    tickers = watchlist()
    failed, msgs = [], []
    for t in tickers:
        try:
            tk = yf.Ticker(t)
            a = analyze(tk.history(period="2y", auto_adjust=True))
        except Exception:
            a = None
        if a is None:
            failed.append(t)
            continue
        icon, text = signal(a)
        if icon == "🟢" and state.get(t) != "🟢":
            try:
                cur = (tk.history_metadata or {}).get("currency", "") or ""
            except Exception:
                cur = ""
            sign = "+" if a["day"] >= 0 else ""
            line = (f"🟢 {t}: Einstieg prüfen\n"
                    f"Kurs {de(a['price'])} {cur} ({sign}{de(a['day'])} %), RSI {a['rsi']:.0f}\n{text}")
            h = headline(tk)
            if h:
                line += f"\nMeldung: {h}"
            msgs.append(line)
        state[t] = icon
    if tickers and len(failed) > len(tickers) / 2:
        if not state.get("_error"):
            msgs.append("⚠️ Kursdaten konnten nicht abgerufen werden (Yahoo Finance). "
                        "Betroffen: " + ", ".join(failed))
        state["_error"] = True
    elif tickers:
        state["_error"] = False
    state = {k: v for k, v in state.items() if k in tickers or k.startswith("_")}
    if msgs:
        send("\n\n".join(msgs) + "\n\nTechnische Signale, keine Anlageberatung.")
    STATE.write_text(json.dumps(state, indent=1, ensure_ascii=False))
    print(f"{len(tickers)} Titel geprüft, {len(msgs)} Nachricht(en), {len(failed)} ohne Daten.")


if __name__ == "__main__":
    main()
