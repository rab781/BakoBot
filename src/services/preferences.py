"""Broker settings: cost, shrinkage and the provinces within reach."""

from __future__ import annotations

import re
from dataclasses import dataclass

from config.regions import PROVINCES
from src.database.operations import get_user_settings

DEFAULT_ONGKOS = 3000
DEFAULT_SUSUT = 5.0
MAX_ONGKOS = 1_000_000
MAX_SUSUT = 90


@dataclass(frozen=True)
class Preferences:
    """Settings used by /peluang. biaya_contoh is True until the user sets costs."""

    ongkos: int
    susut: float
    provinsi: frozenset[str]
    biaya_contoh: bool


def load_preferences(chat_id: int, kode_daerah: str) -> Preferences:
    """Read settings, falling back to example costs and the user's own province."""
    row = get_user_settings(chat_id) or {}
    ongkos, susut = row.get("ongkos"), row.get("susut_persen")
    provinsi = frozenset((row.get("provinsi") or "").split(",")) & PROVINCES.keys()
    return Preferences(
        ongkos=DEFAULT_ONGKOS if ongkos is None else ongkos,
        susut=DEFAULT_SUSUT if susut is None else susut,
        provinsi=frozenset(provinsi or {kode_daerah[:2]}),
        biaya_contoh=ongkos is None or susut is None,
    )


def parse_rupiah(text: str) -> int | None:
    """Parse an amount such as "1500", "1.500" or "Rp 1.500"."""
    match = re.fullmatch(r"(?:rp)?\s*(\d{1,3}(?:\.\d{3})+|\d{1,7})", text.lower())
    if not match:
        return None
    value = int(match[1].replace(".", ""))
    return value if value <= MAX_ONGKOS else None


def parse_susut(text: str) -> float | None:
    """Parse a percentage such as "5", "7,5" or "7.5%"."""
    match = re.fullmatch(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%?", text)
    if not match:
        return None
    value = float(match[1].replace(",", "."))
    return value if value <= MAX_SUSUT else None
