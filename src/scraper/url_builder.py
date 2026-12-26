"""URL builder for Siskaperbapo requests."""

from __future__ import annotations

from datetime import date
from typing import Optional
from urllib.parse import urlencode

from config.settings import SISKAPERBAPO_BASE_URL
from src.utils.clock import today_local


def build_url(kode_daerah: str, tanggal: Optional[date] = None) -> str:
    """Build Siskaperbapo table URL for a region and date."""
    selected_date = tanggal or today_local()
    query = urlencode(
        {
            "kabkota": kode_daerah,
            "tanggal": selected_date.strftime("%Y-%m-%d"),
        }
    )
    return f"{SISKAPERBAPO_BASE_URL}?{query}"
