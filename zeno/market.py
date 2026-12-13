"""Live market data (no key needed) + simple strategy backtests.

Crypto quotes/history come from Binance's public REST API; equities from
Stooq's free daily CSV. Backtests are simulations over fetched history —
they never place real orders (see broker.py for execution).
"""
from __future__ import annotations

import csv
import io
import re

import requests

_HEADERS = {"User-Agent": "Mozilla/5.0 (ZENO market data)"}
_TIMEOUT = 20


def _norm(symbol: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", (symbol or "").upper())


def is_crypto(symbol: str) -> bool:
    s = _norm(symbol)
    if s in ("BTC", "ETH", "SOL", "DOGE", "XRP", "ADA", "BNB"):
        return True
    return s.endswith("USDT") and len(s) > 4


def _crypto_symbol(symbol: str) -> str:
    s = _norm(symbol)
    if s.endswith("USDT"):
        return s
    if s.endswith("USD"):
        return s[:-3] + "USDT"
    return s + "USDT"


def fetch_quote(symbol: str) -> dict:
    """Latest price via Binance (crypto) or Stooq (equities)."""
    s = _norm(symbol)
    if not s:
        return {"ok": False, "detail": "symbol required"}
    if is_crypto(s):
        r = requests.get("https://api.binance.com/api/v3/ticker/price",
                         params={"symbol": _crypto_symbol(s)}, headers=_HEADERS, timeout=_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        return {"ok": True, "symbol": s, "price": float(data["price"]), "source": "binance"}
    ticker = s.lower() if "." in symbol else f"{s.lower()}.us"
    r = requests.get("https://stooq.com/q/l/", params={"s": ticker, "f": "sd2t2ohlcv", "h": "e"},
                     headers=_HEADERS, timeout=_TIMEOUT)
    r.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(r.text)))
    if not rows or not rows[0].get("Close"):
        return {"ok": False, "detail": f"no quote for {symbol} from Stooq"}
    return {"ok": True, "symbol": s, "price": float(rows[0]["Close"]), "source": "stooq"}


def fetch_history(symbol: str, limit: int = 120) -> dict:
    """Daily closes: Binance klines (crypto) or Stooq CSV (equities)."""
    s = _norm(symbol)
    if not s:
        return {"ok": False, "detail": "symbol required"}
    limit = max(10, min(500, int(limit)))
    if is_crypto(s):
        r = requests.get("https://api.binance.com/api/v3/klines",
                         params={"symbol": _crypto_symbol(s), "interval": "1d", "limit": limit},
                         headers=_HEADERS, timeout=_TIMEOUT)
        r.raise_for_status()
        closes = [float(k[4]) for k in r.json()]
        return {"ok": True, "symbol": s, "closes": closes, "source": "binance"}
    ticker = s.lower() if "." in symbol else f"{s.lower()}.us"
    r = requests.get("https://stooq.com/q/d/l/", params={"s": ticker, "i": "d"},
                     headers=_HEADERS, timeout=_TIMEOUT)
    r.raise_for_status()
    closes = []
    for row in csv.DictReader(io.StringIO(r.text)):
        try:
            closes.append(float(row["Close"]))
        except (KeyError, TypeError, ValueError):
            continue
    return {"ok": True, "symbol": s, "closes": closes[-limit:], "source": "stooq"}


def backtest(symbol: str, fast: int = 9, slow: int = 21) -> dict:
    """SMA-crossover backtest over fetched daily closes (simulation)."""
    fast, slow = max(2, int(fast)), max(3, int(slow))
    if slow <= fast:
        return {"ok": False, "detail": "slow window must exceed fast window"}
    hist = fetch_history(symbol, limit=max(200, slow * 4))
    if not hist.get("ok") or len(hist["closes"]) <= slow:
        return {"ok": False, "detail": hist.get("detail") or f"not enough history for {symbol}"}
    closes = hist["closes"]

    def sma(i, n):
        return sum(closes[i - n + 1:i + 1]) / n

    cash, qty, trades = 10000.0, 0.0, 0
    for i in range(slow, len(closes)):
        if sma(i, fast) > sma(i, slow) and qty == 0:
            qty, cash, trades = cash / closes[i], 0.0, trades + 1
        elif sma(i, fast) < sma(i, slow) and qty > 0:
            cash, qty, trades = qty * closes[i], 0.0, trades + 1
    equity = cash + qty * closes[-1]
    return {"ok": True, "symbol": hist["symbol"], "source": hist["source"],
            "bars": len(closes), "trades": trades,
            "start_equity": 10000.0, "final_equity": round(equity, 2),
            "return_pct": round((equity / 10000.0 - 1) * 100, 2),
            "note": "Simulation over fetched daily closes; past performance says nothing about future results."}
