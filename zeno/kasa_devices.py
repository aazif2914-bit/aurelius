"""Connect to one explicitly configured TP-Link smart device."""
from __future__ import annotations

import asyncio
import importlib.util
import ipaddress
import os

from .config import load_settings

_LAN = tuple(ipaddress.ip_network(part) for part in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12"))


def local_address(value) -> str:
    try:
        host = ipaddress.IPv4Address(value)
    except (ValueError, TypeError):
        raise ValueError("Enter a local IPv4 address for the device.") from None
    if not any(host in network for network in _LAN):
        raise ValueError("Use the device’s private Wi-Fi address.")
    return str(host)


def _credentials():
    settings = load_settings().get("kasa")
    settings = settings if isinstance(settings, dict) else {}
    user = os.environ.get("ZENO_KASA_USERNAME") or settings.get("username")
    password = os.environ.get("ZENO_KASA_PASSWORD") or settings.get("password")
    return {"username": user, "password": password} if user and password else {}


def installed() -> bool:
    return importlib.util.find_spec("kasa") is not None


def contact(address: str, wanted: bool | None = None) -> dict:
    address = local_address(address)
    try:
        from kasa import Discover
    except ImportError:
        return {"ok": False, "detail": "Install python-kasa in Zeno’s Python environment, or use Home Assistant."}

    async def visit():
        device = await Discover.discover_single(address, **_credentials())
        if device is None:
            return {"ok": False, "detail": "The device did not answer at this address."}
        try:
            if wanted is not None:
                if wanted:
                    await device.turn_on()
                else:
                    await device.turn_off()
            await device.update()
            actual = bool(device.is_on)
            if wanted is not None and actual != wanted:
                return {"ok": False, "detail": "The device did not confirm the requested state."}
            return {"ok": True, "name": str(device.alias or device.model), "on": actual}
        finally:
            await device.disconnect()

    async def bounded():
        return await asyncio.wait_for(visit(), timeout=12)

    try:
        return asyncio.run(bounded())
    except (TimeoutError, OSError):
        return {"ok": False, "detail": "The device did not respond. Check its address and network."}
    except Exception:
        return {"ok": False, "detail": "Could not read the device. Check compatibility and TP-Link credentials."}
