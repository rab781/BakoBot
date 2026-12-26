"""Collect prices for every region of Java into the database."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

import requests

from config.bi_regions import BI_REGIONS
from config.regions import REGIONS
from config.settings import COLLECTION_DELAY
from src.database.operations import get_collected_dates, save_prices
from src.scraper.http_client import ScrapingError
from src.scraper.pihps import fetch_bi_prices
from src.scraper.sp2kp import fetch_prices
from src.utils.clock import today_local
from src.utils.logger import logger

RECENT_WORKDAYS = 4
MAX_CONSECUTIVE_FAILURES = 5
FAILURE_PAUSE = 60  # seconds; request limits are counted per minute
_lock = threading.Lock()


@dataclass
class CollectionResult:
    """Outcome of one collection run."""

    source: str = "SP2KP"
    saved: int = 0
    failed: dict[str, str] = field(default_factory=dict)
    aborted: bool = False
    skipped: bool = False


def recent_workdays(count: int, today: date | None = None) -> list[date]:
    """Return the newest weekdays, newest first. The source is empty on weekends."""
    day = today or today_local()
    days: list[date] = []
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    return days


def _pairs(days: list[date]) -> list[tuple[date, date]]:
    """Group days in twos, because one request returns two days."""
    return [
        (days[i], days[i + 1] if i + 1 < len(days) else days[i] - timedelta(days=1))
        for i in range(0, len(days), 2)
    ]


def collect_region(kode_daerah: str, days: list[date]) -> int:
    """Fetch and store one region. Raises on source failure."""
    saved = 0
    for pair in _pairs(days):
        saved += save_prices(fetch_prices(kode_daerah, *pair))
    return saved


def _run(
    source: str,
    items: list[str],
    collect: Callable[[str], int],
    on_progress: Callable[[int, int], None] | None,
) -> CollectionResult:
    """Collect items one by one, retrying failed ones once."""
    result = CollectionResult(source=source)
    if not _lock.acquire(blocking=False):
        logger.warning("Collection skipped; another run is still active")
        result.skipped = True
        return result

    try:
        pending = items
        for _ in range(2):
            result.failed = {}
            in_a_row = 0
            for done, item in enumerate(pending, 1):
                try:
                    result.saved += collect(item)
                    in_a_row = 0
                except (requests.RequestException, ScrapingError) as exc:
                    logger.warning("%s failed for %s: %s", source, item, exc)
                    result.failed[item] = str(exc)
                    in_a_row += 1
                    if in_a_row >= MAX_CONSECUTIVE_FAILURES:
                        # The source itself is down: do not hammer it.
                        result.aborted = True
                        return result
                    time.sleep(FAILURE_PAUSE)
                if on_progress:
                    on_progress(done, len(pending))
            pending = list(result.failed)
            if not pending:
                break
        return result
    finally:
        _lock.release()
        logger.info(
            "%s finished: saved=%s failed=%s aborted=%s",
            source,
            result.saved,
            len(result.failed),
            result.aborted,
        )


def collect_all(
    days: list[date],
    *,
    only_missing: bool = False,
    on_progress: Callable[[int, int], None] | None = None,
) -> CollectionResult:
    """
    Collect retail prices of all regions.

    With only_missing, days already stored are skipped, so an interrupted backfill
    continues where it stopped.
    """

    def collect(kode: str) -> int:
        wanted = days
        if only_missing:
            stored = get_collected_dates(kode)
            wanted = [day for day in days if day.isoformat() not in stored]
        if not wanted:
            return 0
        saved = collect_region(kode, wanted)
        time.sleep(COLLECTION_DELAY)
        return saved

    return _run("SP2KP", list(REGIONS), collect, on_progress)


def collect_bi(
    days: list[date],
    *,
    on_progress: Callable[[int, int], None] | None = None,
) -> CollectionResult:
    """Collect wholesale and producer prices, one request per region and type."""
    received = 0

    def collect(item: str) -> int:
        nonlocal received
        jenis, kode = item.split(":")
        records = fetch_bi_prices(jenis, kode, min(days), max(days))
        received += len(records)
        time.sleep(COLLECTION_DELAY)
        return save_prices(records)

    items = [f"{jenis}:{kode}" for jenis in BI_REGIONS for kode in BI_REGIONS[jenis]]
    result = _run("PIHPS BI", items, collect, on_progress)
    if not received and not result.failed and not result.skipped:
        # A single empty region is normal, but never all of them.
        result.failed = dict.fromkeys(items, "Semua daerah kosong")
    return result
