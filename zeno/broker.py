"""Broker execution via Alpaca REST (paper or live, your keys).

Credentials come from the `broker` block in config/config.json
({"api_key_id": ..., "api_secret_key": ..., "paper": true}) or the
ALPACA_API_KEY_ID / ALPACA_API_SECRET_KEY environment variables. Without
credentials there is no execution: callers fall back to the paper simulator
and say so. Set "paper": false only when you intend live trading.
"""
from __future__ import annotations

import os

import requests

from .config import load_settings

_HEADERS_BASE = {"Content-Type": "application/json"}


def _cfg() -> dict:
    cfg = load_settings().get("broker") or {}
    return {
        "key": cfg.get("api_key_id") or os.environ.get("ALPACA_API_KEY_ID") or "",
        "secret": cfg.get("api_secret_key") or os.environ.get("ALPACA_API_SECRET_KEY") or "",
        "paper": cfg.get("paper", True),
    }


def _base(cfg: dict) -> str:
    return "https://paper-api.alpaca.markets" if cfg["paper"] else "https://api.alpaca.markets"


def broker_status() -> dict:
    cfg = _cfg()
    return {"configured": bool(cfg["key"] and cfg["secret"]),
            "paper": bool(cfg["paper"]),
            "environment": "paper" if cfg["paper"] else "live"}


def place_order(symbol: str, qty: float, side: str) -> dict:
    cfg = _cfg()
    if not (cfg["key"] and cfg["secret"]):
        return {"ok": False, "detail": "broker not configured (set broker keys in config/config.json "
                                       "or ALPACA_API_KEY_ID/ALPACA_API_SECRET_KEY)"}
    side = (side or "").lower()
    if side not in ("buy", "sell"):
        return {"ok": False, "detail": f"side must be buy or sell, got {side!r}"}
    try:
        qty = float(qty)
    except (TypeError, ValueError):
        return {"ok": False, "detail": "quantity must be a number"}
    if qty <= 0:
        return {"ok": False, "detail": "quantity must be positive"}
    headers = {**_HEADERS_BASE, "APCA-API-KEY-ID": cfg["key"],
               "APCA-API-SECRET-KEY": cfg["secret"]}
    payload = {"symbol": (symbol or "").upper(), "qty": str(qty), "side": side,
               "type": "market", "time_in_force": "day"}
    r = requests.post(f"{_base(cfg)}/v2/orders", json=payload, headers=headers, timeout=30)
    if r.status_code >= 400:
        return {"ok": False, "detail": f"broker HTTP {r.status_code}: {r.text[:250]}"}
    order = r.json()
    return {"ok": True, "environment": "paper" if cfg["paper"] else "live",
            "order_id": order.get("id"), "status": order.get("status"),
            "symbol": order.get("symbol"), "side": order.get("side"), "qty": order.get("qty")}
