"""SP2KP (Ministry of Trade) price source.

These are the endpoints used by the public SP2KP pages; they are undocumented and
may change. Prices are one figure per regency/city. Weekends and holidays come back
as 0, which means "no data", and an unknown region also answers with zeros.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from datetime import date
from typing import Any

from config.settings import SP2KP_PRICE_ENDPOINT
from src.scraper.http_client import ScrapingError, post_form
from src.utils.logger import logger

UNREADABLE_RETRY_DELAY = 2
# The source announces a limit of 100 requests per minute; stay at 75 or fewer.
MIN_INTERVAL = 0.8
_turn_lock = threading.Lock()
_next_turn = 0.0


@dataclass(frozen=True)
class PriceRecord:
    """One commodity price in one region on one day."""

    commodity_id: int
    komoditas: str
    satuan: str
    kode_daerah: str
    tanggal: str
    harga: int
    jenis: str = "eceran"


def _wait_turn() -> None:
    """Space out requests, also between a collection and a user's /cek."""
    global _next_turn
    with _turn_lock:
        now = time.monotonic()
        turn = max(now, _next_turn)
        _next_turn = turn + MIN_INTERVAL
    time.sleep(turn - now)


def _post_json(form: dict[str, str]) -> Any:
    """Post the form; the source now and then answers 200 without valid JSON."""
    _wait_turn()
    body = post_form(SP2KP_PRICE_ENDPOINT, form)
    try:
        return json.loads(body)
    except ValueError:
        logger.warning("SP2KP sent unreadable answer, retrying: %r", body[:120])

    time.sleep(UNREADABLE_RETRY_DELAY)
    _wait_turn()
    body = post_form(SP2KP_PRICE_ENDPOINT, form)
    try:
        return json.loads(body)
    except ValueError as exc:
        raise ScrapingError(f"Jawaban SP2KP tidak terbaca: {body[:120]!r}") from exc


def fetch_prices(kode_daerah: str, day: date, other_day: date) -> list[PriceRecord]:
    """Fetch prices for two days (the endpoint always compares a pair)."""
    payload = _post_json(
        {
            "tanggal": day.isoformat(),
            "tanggal_pembanding": other_day.isoformat(),
            "kode_provinsi": kode_daerah[:2],
            "kode_kab_kota": kode_daerah,
        }
    )
    try:
        if payload["status"] != "success" or not payload["data"]:
            raise ScrapingError("SP2KP tidak mengembalikan daftar komoditas")
        records = []
        for row in payload["data"]:
            for tanggal, value in (
                (day.isoformat(), row["harga"]),
                (other_day.isoformat(), row["harga_pembanding"]),
            ):
                harga = round(value or 0)
                if harga > 0:
                    records.append(
                        PriceRecord(
                            commodity_id=int(row["variant_id"]),
                            komoditas=str(row["variant_nama"]).strip(),
                            satuan=str(row["satuan_display"]).strip(),
                            kode_daerah=kode_daerah,
                            tanggal=tanggal,
                            harga=harga,
                        )
                    )
        return records
    except (KeyError, TypeError, ValueError) as exc:
        raise ScrapingError(f"Format jawaban SP2KP berubah: {exc!r}") from exc
