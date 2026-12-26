"""Tests for /naikturun."""

import asyncio
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.bot import handlers
from src.database import backup, operations
from src.scraper.sp2kp import PriceRecord
from src.services import analytics


@pytest.fixture
def chat(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(operations, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(handlers.rate_limiter, "max_requests", 1000)
    monkeypatch.setattr(analytics, "today_local", lambda: date(2026, 12, 26))
    operations.init_db()
    operations.upsert_user_region(1, "3509")
    update = MagicMock()
    update.effective_chat.id = 1
    update.message.reply_text = AsyncMock()
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    return update, MagicMock(bot=AsyncMock())


def save(cid, prices, jenis="eceran"):
    operations.save_prices(
        [
            PriceRecord(cid, f"Barang {cid:02}", "kg", "3509", day, harga, jenis)
            for day, harga in prices.items()
        ]
    )


def command(chat):
    asyncio.run(handlers.naikturun_command(*chat))
    return chat[0].message.reply_text.call_args


def tap(chat, data):
    chat[0].callback_query.data = data
    asyncio.run(handlers.cek_callback(*chat))
    return chat[0].callback_query.edit_message_text.call_args


def test_shows_five_largest_of_each_by_percent(chat):
    for cid in range(1, 8):  # up 1%..7%, down 1%..7%
        save(cid, {"2026-12-23": 10000, "2026-12-24": 10000 + cid * 100})
        save(cid + 10, {"2026-12-23": 10000, "2026-12-24": 10000 - cid * 100})
    # A large amount but a small percentage must not win.
    save(30, {"2026-12-23": 200000, "2026-12-24": 201000})
    save(31, {"2026-12-23": 5000, "2026-12-24": 5000})
    save(32, {"2026-12-24": 5000})

    text = command(chat).args[0]
    up, down = text.split("Paling turun:")
    assert [n for n in range(1, 33) if f"Barang {n:02}" in up] == [3, 4, 5, 6, 7]
    assert [n for n in range(1, 33) if f"Barang {n:02}" in down] == [13, 14, 15, 16, 17]
    assert up.index("Barang 07") < up.index("Barang 03")
    assert "Data 24-12-2026 dibanding 23-12-2026" in text
    assert "1 dari 17 komoditas tetap, 1 belum ada pembanding" in text
    assert "SP2KP" in text


def test_period_and_price_type_buttons(chat):
    save(1, {"2026-11-24": 5000, "2026-12-17": 8000, "2026-12-23": 9000})
    save(1, {"2026-12-24": 10000})
    markup = command(chat).kwargs["reply_markup"]
    data = [button.callback_data for row in markup.inline_keyboard for button in row]
    assert data[:3] == ["nt:1:eceran", "nt:7:eceran", "nt:30:eceran"]
    assert "(11,1%)" in command(chat).args[0]
    assert "(25,0%)" in tap(chat, data[1]).args[0]
    assert "(100,0%)" in tap(chat, data[2]).args[0]
    assert "belum tersedia" in tap(chat, "nt:1:produsen").args[0]
    assert "kedaluwarsa" in tap(chat, "nt:5:eceran").args[0]
    assert "Harga eceran" in tap(chat, "cek:1").args[0]  # old /cek button


def test_mentions_dates_that_differ(chat):
    save(1, {"2026-12-23": 9000, "2026-12-24": 10000})
    save(2, {"2026-12-10": 9000, "2026-12-15": 12000})
    text = command(chat).args[0]
    assert "(data 15-12-2026 dibanding 10-12-2026)" in text
    assert text.count("(data ") == 1


def test_says_so_when_nothing_moved_or_nothing_to_compare(chat):
    save(1, {"2026-12-24": 10000})
    assert "belum ada pembanding" in command(chat).args[0]
    save(1, {"2026-12-23": 10000})
    text = command(chat).args[0]
    assert "Tidak ada harga yang berubah" in text and "Paling" not in text
    save(1, {"2026-12-23": 9000})
    assert "Paling turun: tidak ada" in command(chat).args[0]


def test_needs_a_region(chat):
    chat[0].effective_chat.id = 2
    assert "/daerah" in command(chat).args[0]
