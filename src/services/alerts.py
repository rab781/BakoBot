"""Price alerts: tell a user once when a price reaches their limit."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import timedelta
from typing import Any

from src.database.operations import (
    add_alert,
    get_alerts,
    get_latest_price,
    mark_alerts,
)
from src.services.preferences import parse_rupiah
from src.utils.clock import today_local

MAX_ALERTS = 10
LOOKBACK_DAYS = 14
STEPS = (5, 10, 20)
PRICE_TYPES = ("eceran", "grosir", "produsen")
_TEXT = re.compile(r"(.+)\s*(atas|bawah|naik|turun|>=?|<=?)\s*(\S.*)", re.IGNORECASE)


def _since() -> str:
    return (today_local() - timedelta(days=LOOKBACK_DAYS)).isoformat()


def is_met(arah: str, harga: int, batas: int) -> bool:
    """Tell whether a price has reached the limit."""
    return harga >= batas if arah == "atas" else harga <= batas


def latest_price(commodity_id: int, kode_daerah: str) -> dict[str, Any] | None:
    """Return the newest price from the last two weeks."""
    return get_latest_price(commodity_id, kode_daerah, _since())


def list_alerts(chat_id: int) -> list[dict[str, Any]]:
    """Return a user's alerts with the current prices."""
    return get_alerts(_since(), chat_id)


def suggest_limits(harga: int) -> list[tuple[str, int, int]]:
    """Return (direction, percent, rounded limit) choices around a price."""
    step = 500 if harga >= 20000 else 100
    choices = []
    for arah, sign in (("atas", 1), ("bawah", -1)):
        for percent in STEPS:
            limit = round(harga * (1 + sign * percent / 100) / step) * step
            if limit > 0 and limit != harga:
                choices.append((arah, percent, limit))
    return choices


def parse_alert_text(text: str) -> tuple[str, str, str, int] | None:
    """Parse "[grosir] cabai rawit merah di atas 70.000" into its parts."""
    match = _TEXT.fullmatch(text.strip())
    if not match:
        return None
    batas = parse_rupiah(match[3].strip())
    first, _, rest = match[1].strip().partition(" ")
    jenis = first.lower() if first.lower() in PRICE_TYPES else "eceran"
    name = rest if first.lower() in PRICE_TYPES else match[1]
    name = re.sub(r"(^|\s+)di$", "", name.strip().lower())
    if not batas or not name:
        return None
    arah = "atas" if match[2].lower() in ("atas", "naik", ">", ">=") else "bawah"
    return jenis, name, arah, batas


def create_alert(
    chat_id: int, commodity_id: int, kode_daerah: str, arah: str, batas: int
) -> tuple[str, dict[str, Any] | None]:
    """
    Store an alert and return (status, current price).

    Status is "baru", "terpenuhi" (stored, but the limit is already reached, so it
    waits for the price to cross again), "ada", "penuh" or "kosong" (no price).
    """
    price = latest_price(commodity_id, kode_daerah)
    if not price:
        return "kosong", None
    met = is_met(arah, price["harga"], batas)
    status = add_alert(chat_id, commodity_id, kode_daerah, arah, batas, met, MAX_ALERTS)
    return ("terpenuhi" if met and status == "baru" else status), price


def due_alerts() -> dict[int, list[dict[str, Any]]]:
    """
    Return alerts to send now, per chat.

    Alerts whose price moved back across the limit are armed again here.
    """
    due: dict[int, list[dict[str, Any]]] = defaultdict(list)
    rearm = []
    for alert in get_alerts(_since()):
        if alert["harga"] is None:
            continue
        met = is_met(alert["arah"], alert["harga"], alert["batas"])
        if met and not alert["sudah_terkirim"]:
            due[alert["chat_id"]].append(alert)
        elif not met and alert["sudah_terkirim"]:
            rearm.append(alert["id"])
    mark_alerts(rearm, False)
    return dict(due)
