"""Short price digest: a user's favourites plus the largest other movements."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from src.services.analytics import PriceChange, region_changes, top_movers

MAX_FAVORITES = 15
MOVERS = 3  # per direction
PRICE_TYPES = ("eceran", "grosir", "produsen")

RegionPrices = dict[str, list[PriceChange]]


@dataclass(frozen=True)
class DigestSection:
    """Prices of one price type, with the dates most of them share."""

    jenis: str
    tanggal: str
    tanggal_lama: str | None
    favorit: list[PriceChange]
    bergerak: list[PriceChange]
    kosong: list[str]


def load_region_prices(kode_daerah: str) -> RegionPrices:
    """Return the latest prices of a region for every price type."""
    return {jenis: region_changes(kode_daerah, 1, jenis) for jenis in PRICE_TYPES}


def _shown_types(favorites: list[dict[str, Any]]) -> list[str]:
    chosen = {item["jenis"] for item in favorites}
    return [jenis for jenis in PRICE_TYPES if jenis in chosen] or ["eceran"]


def build_digest(
    prices: RegionPrices, favorites: list[dict[str, Any]], movers: bool = True
) -> list[DigestSection]:
    """Build one section per price type the user follows (retail by default)."""
    sections = []
    for jenis in _shown_types(favorites):
        changes = prices[jenis]
        wanted = {
            item["id"]: item["nama"] for item in favorites if item["jenis"] == jenis
        }
        newest = max((change.tanggal for change in changes), default="")
        # A commodity without new data has not moved today.
        others = [
            change
            for change in changes
            if change.commodity_id not in wanted and change.tanggal == newest
        ]
        rising, falling = top_movers(others, MOVERS) if movers else ([], [])
        found = {change.commodity_id for change in changes}
        sections.append(
            DigestSection(
                jenis=jenis,
                tanggal=newest,
                tanggal_lama=max(
                    (c.tanggal_lama for c in changes if c.tanggal_lama), default=None
                ),
                favorit=[c for c in changes if c.commodity_id in wanted],
                bergerak=rising + falling,
                kosong=[name for cid, name in wanted.items() if cid not in found],
            )
        )
    return sections


def fingerprint(prices: RegionPrices) -> str:
    """Summarise the prices, so a later run can tell whether anything is new."""
    result = {}
    for jenis, changes in prices.items():
        # BI repeats old prices on new dates; that alone is not new data.
        values = [
            (c.commodity_id, c.harga, c.tanggal if jenis == "eceran" else "")
            for c in changes
        ]
        result[jenis] = hashlib.sha256(repr(sorted(values)).encode()).hexdigest()[:16]
    return json.dumps(result)


def has_new_data(
    previous: str | None, current: str, favorites: list[dict[str, Any]]
) -> bool:
    """
    Tell whether a price type the user follows changed since the last digest.

    Changing favourites alone does not count as new data.
    """
    try:
        old = json.loads(previous or "")
        new = json.loads(current)
        return any(old[jenis] != new[jenis] for jenis in _shown_types(favorites))
    except (ValueError, TypeError, KeyError):
        return True  # nothing sent yet, or sent by an earlier version
