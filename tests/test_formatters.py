"""Tests for Telegram message formatters."""

from src.services.analytics import PriceChange
from src.utils.formatters import (
    format_change,
    format_comparison_message,
    format_harga_message,
    get_emoji_for_commodity,
    split_long_message,
)


def test_get_emoji_for_commodity_matches_keyword() -> None:
    assert get_emoji_for_commodity("Beras Premium") == "🌾"
    assert get_emoji_for_commodity("Cabai Rawit") == "🌶️"


def _change(harga: int, lama: int | None, tanggal: str = "2026-12-23") -> PriceChange:
    return PriceChange(
        52,
        "Beras Medium",
        "kg",
        "3578",
        tanggal,
        harga,
        "2026-12-22" if lama else None,
        lama,
    )


def test_format_change() -> None:
    assert format_change(_change(62000, 58000)) == "🔺 +4.000 (6,9%)"
    assert format_change(_change(38000, 39500)) == "🔻 −1.500 (3,8%)"
    assert format_change(_change(15900, 15900)) == "➖ tetap"
    assert format_change(_change(15900, None)) == "belum ada pembanding"


def test_format_harga_message_shows_region_date_and_source() -> None:
    message = format_harga_message("3578", [_change(15000, 14000)])

    assert "Kota Surabaya, data 23-12-2026" in message
    assert "Rp 15.000/kg" in message
    assert "Dibanding data 22-12-2026" in message
    assert "SP2KP" in message


def test_format_comparison_flags_outlier() -> None:
    rows = [
        PriceChange(1, "Cabai", "kg", kode, "2026-12-23", harga)
        for kode, harga in (("3513", 43000), ("3509", 65000), ("3209", 100000))
    ]
    message = format_comparison_message(rows, "35")

    assert "Kab. Cirebon: Rp 100.000 ⚠️ perlu dicek" in message
    assert "Termurah di Jawa Timur: Kab. Probolinggo, Rp 43.000" in message


def test_split_long_message_splits_by_limit() -> None:
    message = "baris\n" * 100
    chunks = split_long_message(message, max_length=50)

    assert len(chunks) > 1
    assert all(len(chunk) <= 50 for chunk in chunks)
