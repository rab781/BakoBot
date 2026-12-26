"""PIHPS Bank Indonesia: wholesale and producer prices for some regions.

These are the endpoints used by the public PIHPS table; they are undocumented and
may change. One request returns a whole date range for one region. "-" or no rows at
all means no data.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from urllib.parse import urlencode

from config.bi_regions import BI_COMMODITIES, BI_REGIONS
from config.settings import PIHPS_PRICE_ENDPOINT
from src.scraper.http_client import ScrapingError, fetch_url
from src.scraper.sp2kp import PriceRecord
from src.utils.logger import logger

PRICE_TYPES = {"grosir": 3, "produsen": 4}
PROVINCE_IDS = {"36": 11, "31": 13, "32": 12, "33": 14, "34": 15, "35": 16}
# Keeps BI commodities apart from SP2KP ids, and wholesale apart from producer.
ID_OFFSET = 1_000_000


def fetch_bi_prices(
    jenis: str, kode_daerah: str, start: date, end: date
) -> list[PriceRecord]:
    """Fetch wholesale ("grosir") or producer ("produsen") prices of one region."""
    price_type = PRICE_TYPES[jenis]
    query = urlencode(
        {
            "price_type_id": price_type,
            "comcat_id": "",
            "province_id": PROVINCE_IDS[kode_daerah[:2]],
            "regency_id": BI_REGIONS[jenis][kode_daerah],
            "market_id": "",
            "tipe_laporan": 1,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
    )
    body = fetch_url(f"{PIHPS_PRICE_ENDPOINT}?{query}")
    try:
        records = []
        for row in json.loads(body)["data"]:
            if row["level"] != 2:  # level 1 is the category average
                continue
            name = row["name"].strip()
            if name not in BI_COMMODITIES:
                logger.warning("Unknown PIHPS commodity skipped: %s", name)
                continue
            for key, value in row.items():
                if "/" not in key or value in ("-", "", None):
                    continue
                day = datetime.strptime(key, "%d/%m/%Y").date()
                harga = int(value.replace(",", ""))
                if harga > 0:
                    records.append(
                        PriceRecord(
                            commodity_id=price_type * ID_OFFSET + BI_COMMODITIES[name],
                            komoditas=name,
                            satuan="kg",  # also for oil
                            kode_daerah=kode_daerah,
                            tanggal=day.isoformat(),
                            harga=harga,
                            jenis=jenis,
                        )
                    )
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ScrapingError(f"Format jawaban PIHPS BI berubah: {exc!r}") from exc
    return records
