"""Write the price file read by the web page. Contains no user data."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Any

import pytz

from config.settings import PUBLIC_DIR, TIMEZONE
from src.database.operations import get_prices_since
from src.utils.clock import today_local
from src.utils.logger import logger

MAX_DATES = 30
WINDOW_DAYS = 60


def _table(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Turn price rows into dates plus one price list per commodity and region."""
    dates = sorted({row["tanggal"] for row in rows})[-MAX_DATES:]
    position = {tanggal: index for index, tanggal in enumerate(dates)}
    commodities: dict[int, dict] = {}
    for row in rows:
        index = position.get(row["tanggal"])
        if index is None:
            continue
        item = commodities.setdefault(
            row["commodity_id"], {"n": row["komoditas"], "s": row["satuan"], "p": {}}
        )
        # 0 means no data, as in the source.
        prices = item["p"].setdefault(row["kode_daerah"], [0] * len(dates))
        prices[index] = row["harga"]
    return {
        "tanggal": dates,
        "komoditas": sorted(commodities.values(), key=lambda item: item["n"]),
    }


def export_web_data() -> bool:
    """Replace harga.json atomically. Returns False when there is nothing to show."""
    since = today_local() - timedelta(days=WINDOW_DAYS)
    rows = get_prices_since(since.isoformat())
    if not rows:
        return False

    by_type: dict[str, list] = {}
    for row in rows:
        by_type.setdefault(row["jenis"], []).append(row)
    payload = {
        "diperbarui": datetime.now(pytz.timezone(TIMEZONE)).isoformat("T", "minutes"),
        **_table(by_type.pop("eceran", [])),
        # Kept apart: BI has other dates and commodities than SP2KP.
        "bi": {jenis: _table(items) for jenis, items in by_type.items()},
    }
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    temporary = PUBLIC_DIR / "harga.json.tmp"
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    os.replace(temporary, PUBLIC_DIR / "harga.json")
    logger.info("Web data written: %s price(s)", len(rows))
    return True
