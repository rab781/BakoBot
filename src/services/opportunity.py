"""Find commodities worth buying in one region and selling in another."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from src.database.operations import get_type_prices
from src.services.analytics import is_outlier
from src.utils.clock import today_local

LOOKBACK_DAYS = 14
HISTORY_DAYS = 45
MAX_GAP_DAYS = 7
STALE_DAYS = 14
MIN_REFERENCE = 5
MAX_RESULTS = 5
# Buying and selling price type. Both sides always come from the same source.
MODES = {"bi": ("produsen", "grosir"), "eceran": ("eceran", "eceran")}


@dataclass(frozen=True)
class Quote:
    """Newest price in one region, and since when it has been the same."""

    komoditas: str
    kode_daerah: str
    harga: int
    tanggal: str
    sejak: str
    commodity_id: int = 0

    @property
    def lama(self) -> bool:
        """Tell whether the price has not moved for over two weeks."""
        age = date.fromisoformat(self.tanggal) - date.fromisoformat(self.sejak)
        return age.days > STALE_DAYS


@dataclass(frozen=True)
class Opportunity:
    """Best pair of regions for one commodity."""

    komoditas: str
    satuan: str
    beli: Quote
    jual: Quote
    untung: float
    persen: float

    @property
    def lama(self) -> bool:
        """Tell whether either price may be out of date."""
        return self.beli.lama or self.jual.lama


@dataclass
class OpportunityResult:
    """Ranked opportunities, and prices left out because they look wrong."""

    peluang: list[Opportunity] = field(default_factory=list)
    janggal: list[Quote] = field(default_factory=list)
    dibandingkan: int = 0


def net_profit(
    beli: int, jual: int, ongkos: int, susut_persen: float
) -> tuple[float, float]:
    """Return net profit per unit bought, in rupiah and in percent of capital."""
    modal = beli + ongkos
    untung = jual * (1 - susut_persen / 100) - modal
    return untung, untung / modal * 100


def _latest_quotes(jenis: str) -> dict[tuple[str, str], list[Quote]]:
    """Return each region's newest price per (name, unit), and its age."""
    since = today_local() - timedelta(days=HISTORY_DAYS)
    history: dict[tuple[str, str, str], list] = {}
    ids: dict[tuple[str, str], int] = {}
    for row in get_type_prices(jenis, since.isoformat()):
        key = (row["komoditas"], row["satuan"], row["kode_daerah"])
        ids[key[:2]] = row["commodity_id"]
        history.setdefault(key, []).append((row["tanggal"], row["harga"]))

    quotes: dict[tuple[str, str], list[Quote]] = {}
    for (komoditas, satuan, kode), rows in history.items():
        rows.sort(reverse=True)
        tanggal, harga = rows[0]
        sejak = tanggal
        for day, older in rows:
            if older != harga:
                break
            sejak = day
        quotes.setdefault((komoditas, satuan), []).append(
            Quote(komoditas, kode, harga, tanggal, sejak, ids[komoditas, satuan])
        )
    return quotes


def _split_outliers(
    quotes: list[Quote], provinsi: set[str]
) -> tuple[list[Quote], list[Quote]]:
    """Return usable and odd-looking quotes within reach, fresh ones if possible."""
    fresh = [quote for quote in quotes if not quote.lama]
    # Outdated prices would make correct new ones look odd after a big move.
    reference = fresh if len(fresh) >= MIN_REFERENCE else quotes
    prices = [quote.harga for quote in reference]
    normal: list[Quote] = []
    odd: list[Quote] = []
    for group in (fresh, quotes):
        nearby = [quote for quote in group if quote.kode_daerah[:2] in provinsi]
        odd = [quote for quote in nearby if is_outlier(quote.harga, prices)]
        normal = [quote for quote in nearby if quote not in odd]
        if normal:
            break
    return normal, odd


def find_opportunities(
    mode: str, provinsi: set[str], ongkos: int, susut_persen: float
) -> OpportunityResult:
    """
    Rank the best pair per commodity within the given provinces.

    Sources repeat an old price until it is surveyed again (BI producer prices for
    about a month), so an equal date does not mean equally fresh. Recently changed
    prices are therefore preferred and ranked first.
    """
    jenis_beli, jenis_jual = MODES[mode]
    buying = _latest_quotes(jenis_beli)
    selling = buying if jenis_jual == jenis_beli else _latest_quotes(jenis_jual)
    oldest_allowed = (today_local() - timedelta(days=LOOKBACK_DAYS)).isoformat()

    result = OpportunityResult()
    for key in buying.keys() & selling.keys():
        newest = max(quote.tanggal for quote in buying[key] + selling[key])
        limit = date.fromisoformat(newest) - timedelta(days=MAX_GAP_DAYS)
        earliest = max(limit.isoformat(), oldest_allowed)
        sides = []
        for quotes in (buying[key], selling[key]):
            current = [quote for quote in quotes if quote.tanggal >= earliest]
            normal, odd = _split_outliers(current, provinsi)
            sides.append(normal)
            result.janggal += [quote for quote in odd if quote not in result.janggal]
        if not all(sides):
            continue

        result.dibandingkan += 1
        beli = min(sides[0], key=lambda quote: (quote.harga, quote.kode_daerah))
        jual = min(sides[1], key=lambda quote: (-quote.harga, quote.kode_daerah))
        untung, persen = net_profit(beli.harga, jual.harga, ongkos, susut_persen)
        if untung > 0:
            result.peluang.append(
                Opportunity(key[0], key[1], beli, jual, untung, persen)
            )

    result.peluang.sort(key=lambda item: (item.lama, -item.persen, item.komoditas))
    del result.peluang[MAX_RESULTS:]
    result.janggal.sort(key=lambda quote: (quote.komoditas, quote.kode_daerah))
    return result
