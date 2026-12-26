"""Formatting helpers for Telegram messages."""

from __future__ import annotations

from datetime import date
from statistics import median

from config.constants import (
    DATA_SOURCES,
    DEFAULT_COMMODITY_EMOJI,
    KOMODITAS_EMOJI_MAP,
    PRICE_TYPE_LABELS,
    SAFE_TELEGRAM_MESSAGE_LIMIT,
)
from config.bi_regions import BI_REGIONS
from config.regions import PROVINCES, REGIONS
from config.settings import WEB_URL
from src.services.analytics import PriceChange, is_outlier


def get_emoji_for_commodity(name: str) -> str:
    """Return matching emoji for a commodity name."""
    lowered = name.lower()
    for keyword, emoji in KOMODITAS_EMOJI_MAP.items():
        if keyword in lowered:
            return emoji
    return DEFAULT_COMMODITY_EMOJI


def format_rupiah(value: int) -> str:
    """Format an integer as rupiah."""
    return f"Rp {value:,}".replace(",", ".")


def format_date(iso_date: str) -> str:
    """Format an ISO date as DD-MM-YYYY."""
    return date.fromisoformat(iso_date).strftime("%d-%m-%Y")


def format_change(change: PriceChange) -> str:
    """Describe a price change, never presenting missing data as 0%."""
    if change.persen is None or change.selisih is None:
        return "belum ada pembanding"
    if change.selisih == 0:
        return "➖ tetap"
    icon = "🔺 +" if change.selisih > 0 else "🔻 −"
    amount = f"{abs(change.selisih):,}".replace(",", ".")
    percent = f"{abs(change.persen):.1f}".replace(".", ",")
    return f"{icon}{amount} ({percent}%)"


def format_harga_message(kode_daerah: str, changes: list[PriceChange]) -> str:
    """Format the latest prices of a region."""
    newest = max(change.tanggal for change in changes)
    jenis = changes[0].jenis
    label = PRICE_TYPE_LABELS[jenis]
    lines = [f"💰 {label} {REGIONS[kode_daerah]}, data {format_date(newest)}", ""]
    for change in changes:
        stale = ""
        if change.tanggal != newest:
            stale = f" ({format_date(change.tanggal)})"
        lines.append(
            f"{get_emoji_for_commodity(change.komoditas)} {change.komoditas}{stale}\n"
            f"      {format_rupiah(change.harga)}/{change.satuan}  "
            f"{format_change(change)}"
        )

    compared = {c.tanggal_lama for c in changes if c.tanggal_lama}
    lines.append("")
    if compared:
        lines.append(f"Dibanding data {format_date(max(compared))}")
    lines.append(f"Sumber: {DATA_SOURCES[jenis]}. Harga pantauan, bukan harga tawar.")
    return "\n".join(lines)


def format_no_bi_data(kode_daerah: str, jenis: str) -> str:
    """Explain a missing BI price and name the covered regions nearby."""
    label = PRICE_TYPE_LABELS[jenis]
    province = kode_daerah[:2]
    if kode_daerah in BI_REGIONS[jenis]:
        return f"⏳ {label} {REGIONS[kode_daerah]} belum tersedia dalam 30 hari ini."
    nearby = [REGIONS[kode] for kode in BI_REGIONS[jenis] if kode[:2] == province]
    lines = [
        f"❌ Bank Indonesia tidak memantau {label.lower()} {REGIONS[kode_daerah]}."
    ]
    if nearby:
        lines += ["", f"Yang ada di {PROVINCES[province]}: {', '.join(nearby)}."]
    lines += ["", "Bandingkan antar daerah lewat /termurah."]
    return "\n".join(lines)


def format_comparison_message(rows: list[PriceChange], kode_provinsi: str) -> str:
    """Summarise the cheapest and most expensive regions of a commodity."""
    prices = [row.harga for row in rows]

    def lines(items: list[PriceChange]) -> list[str]:
        return [
            f"• {REGIONS[row.kode_daerah]}: {format_rupiah(row.harga)}"
            + (" ⚠️ perlu dicek" if is_outlier(row.harga, prices) else "")
            for row in items
        ]

    middle = format_rupiah(int(median(prices)))
    count = min(5, len(rows) // 2) or 1
    province = [row for row in rows if row.kode_daerah.startswith(kode_provinsi)]
    parts = [
        f"📊 {PRICE_TYPE_LABELS[rows[0].jenis]} {rows[0].komoditas} "
        f"per {rows[0].satuan}, "
        f"data {format_date(rows[0].tanggal)}",
        f"{len(rows)} daerah di Jawa, harga tengah {middle}",
        "",
        "Termurah:",
        *lines(rows[:count]),
        "",
        "Termahal:",
        *lines(rows[::-1][:count]),
    ]
    if province:
        parts += [
            "",
            f"Termurah di {PROVINCES[kode_provinsi]}: "
            f"{REGIONS[province[0].kode_daerah]}, {format_rupiah(province[0].harga)}",
        ]
    parts += ["", f"Sumber: {DATA_SOURCES[rows[0].jenis]}"]
    if WEB_URL:
        parts.append(f"Peta dan daftar lengkap: {WEB_URL}")
    return "\n".join(parts)


def split_long_message(
    message: str,
    max_length: int = SAFE_TELEGRAM_MESSAGE_LIMIT,
) -> list[str]:
    """Split long Telegram messages safely by line."""
    if len(message) <= max_length:
        return [message]

    chunks: list[str] = []
    current_lines: list[str] = []
    current_length = 0

    for line in message.splitlines():
        additional_length = len(line) + 1
        if current_lines and current_length + additional_length > max_length:
            chunks.append("\n".join(current_lines))
            current_lines = [line]
            current_length = additional_length
        else:
            current_lines.append(line)
            current_length += additional_length

    if current_lines:
        chunks.append("\n".join(current_lines))

    return chunks
