"""Price comparisons over time and between regions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from src.database.operations import get_commodity_prices, get_region_prices
from src.utils.clock import today_local

LOOKBACK_DAYS = 30
OUTLIER_SHARE = 0.5


@dataclass(frozen=True)
class PriceChange:
    """Latest price of a commodity in a region, with an earlier price if known."""

    commodity_id: int
    komoditas: str
    satuan: str
    kode_daerah: str
    tanggal: str
    harga: int
    tanggal_lama: str | None = None
    harga_lama: int | None = None
    jenis: str = "eceran"

    @property
    def selisih(self) -> int | None:
        """Return the change in rupiah, or None without an earlier price."""
        return None if self.harga_lama is None else self.harga - self.harga_lama

    @property
    def persen(self) -> float | None:
        """Return the change in percent, or None without an earlier price."""
        if not self.harga_lama:
            return None
        return (self.harga - self.harga_lama) / self.harga_lama * 100


def region_changes(
    kode_daerah: str, period_days: int = 1, jenis: str = "eceran"
) -> list[PriceChange]:
    """
    Return the latest price per commodity in a region.

    Compared with the last data at least period_days before it, so 1 means the
    previous day that has data (Friday when the latest is Monday).
    """
    since = today_local() - timedelta(days=LOOKBACK_DAYS + period_days)
    by_commodity: dict[int, list] = {}
    for row in get_region_prices(kode_daerah, since.isoformat(), jenis):
        by_commodity.setdefault(row["commodity_id"], []).append(row)

    changes = []
    for rows in by_commodity.values():  # newest first
        latest = rows[0]
        limit = date.fromisoformat(latest["tanggal"]) - timedelta(days=period_days)
        older = next((r for r in rows if r["tanggal"] <= limit.isoformat()), None)
        changes.append(
            PriceChange(
                **latest,
                tanggal_lama=older["tanggal"] if older else None,
                harga_lama=older["harga"] if older else None,
            )
        )
    return sorted(changes, key=lambda change: change.komoditas)


def top_movers(
    changes: list[PriceChange], count: int = 5
) -> tuple[list[PriceChange], list[PriceChange]]:
    """Return the largest increases and the largest decreases in percent."""
    moved = [(change.persen, change) for change in changes if change.persen]
    rising = sorted((m for m in moved if m[0] > 0), key=lambda m: -m[0])
    falling = sorted((m for m in moved if m[0] < 0), key=lambda m: m[0])
    return [m[1] for m in rising[:count]], [m[1] for m in falling[:count]]


def compare_regions(commodity_id: int) -> list[PriceChange]:
    """Return one commodity in every region on its newest date, cheapest first."""
    since = today_local() - timedelta(days=LOOKBACK_DAYS)
    rows = get_commodity_prices(commodity_id, since.isoformat())
    return [PriceChange(**row) for row in rows]


def is_outlier(harga: int, prices: list[int]) -> bool:
    """Flag a price more than 50% away from the median."""
    middle = median(prices)
    return abs(harga - middle) > middle * OUTLIER_SHARE
