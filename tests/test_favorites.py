"""Tests for favourites and the daily digest."""

import asyncio
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.bot import broadcast, favorite_handlers, handlers
from src.database import backup, operations
from src.scraper.sp2kp import PriceRecord
from src.services import analytics

GROSIR = 3_000_000


@pytest.fixture
def chat(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(operations, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(handlers.rate_limiter, "max_requests", 1000)
    monkeypatch.setattr(broadcast, "BROADCAST_SEND_DELAY", 0)
    monkeypatch.setattr(analytics, "today_local", lambda: date(2026, 12, 26))
    operations.init_db()
    operations.upsert_user_region(1, "3509")
    update = MagicMock()
    update.effective_chat.id = 1
    update.message.reply_text = AsyncMock()
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    return update, MagicMock(bot=AsyncMock())


def save(cid, *prices, days=("2026-12-23", "2026-12-24"), kode="3509"):
    jenis = "grosir" if cid > GROSIR else "eceran"
    operations.save_prices(
        [
            PriceRecord(cid, f"Barang {cid % GROSIR:02}", "kg", kode, day, harga, jenis)
            for day, harga in zip(days, prices)
        ]
    )


def tap(chat, data):
    chat[0].callback_query.data = data
    asyncio.run(favorite_handlers.favorit_callback(*chat))
    call = chat[0].callback_query.edit_message_text.call_args
    markup = call.kwargs.get("reply_markup")
    rows = markup.inline_keyboard if markup else []
    return call.args[0], {b.callback_data: b.text for row in rows for b in row}


def command(chat):
    asyncio.run(favorite_handlers.favorit_command(*chat))
    return chat[0].message.reply_text.call_args.args[0]


def send():
    """Run a broadcast and return the text sent, or None."""
    bot = AsyncMock()
    asyncio.run(broadcast.broadcast_daily_prices(bot))
    call = bot.send_message.call_args_list
    return call[0].kwargs["text"] if call else None


def test_choose_and_remove_with_buttons(chat):
    save(1, 10000, 11000)
    save(2, 10000, 10000)
    assert "Belum ada favorit" in command(chat)
    _, buttons = tap(chat, "fav:pilih:eceran")
    assert buttons["fav:ubah:eceran:1"] == "Barang 01"
    text, buttons = tap(chat, "fav:ubah:eceran:1")
    assert buttons["fav:ubah:eceran:1"] == "✓ Barang 01" and "1 dari maksimal" in text

    text, _ = tap(chat, "fav:lihat")
    assert "Rp 11.000/kg  🔺 +1.000 (10,0%)" in text and "Barang 02" not in text
    tap(chat, "fav:ubah:eceran:1")
    assert "Belum ada favorit" in command(chat)


def test_at_most_fifteen_favorites(chat):
    for cid in range(1, 17):
        save(cid, 10000)
        text, _ = tap(chat, f"fav:ubah:eceran:{cid}")
    assert "Sudah 15 favorit" in text
    assert len(operations.get_favorites(1)) == 15
    tap(chat, "fav:ubah:eceran:3")
    tap(chat, "fav:ubah:eceran:16")
    assert len(operations.get_favorites(1)) == 15


def test_favorites_are_per_user(chat):
    save(1, 10000)
    operations.toggle_favorite(2, 1, 15)
    assert operations.get_favorites(1) == []


def test_favorite_from_another_region_can_be_removed(chat):
    save(1, 10000, kode="3510")
    operations.toggle_favorite(1, 1, 15)
    assert "Tidak ada harga di daerah ini: Barang 01" in command(chat)
    assert "fav:ubah:eceran:1" in tap(chat, "fav:pilih:eceran")[1]


def test_rejects_unknown_buttons(chat):
    save(1, 10000)
    for data in ("fav:", "fav:pilih:x", "fav:ubah:eceran:99", "fav:ubah:grosir:1"):
        assert "kedaluwarsa" in tap(chat, data)[0]


def test_broadcast_has_favorites_and_movers_but_not_the_whole_list(chat):
    save(1, 10000, 10000)
    for cid in range(2, 12):
        save(cid, 10000, 10000 + cid * 100)
    save(12, 10000, 9000)
    save(13, 10000, 10000)
    save(14, 5000, 9000, days=("2026-12-10", "2026-12-15"))  # moved long ago
    operations.toggle_favorite(1, 1, 15)
    operations.toggle_favorite(1, 5, 15)

    text = send()
    shown = [cid for cid in range(1, 15) if f"Barang {cid:02}" in text]
    assert shown == [1, 5, 9, 10, 11, 12]
    assert text.count("⭐") == 2 and text.count("Barang 05") == 1


def test_broadcast_without_favorites_shows_movers_and_a_hint(chat):
    save(1, 10000, 12000)
    save(2, 10000, 10000)
    text = send()
    assert "Barang 01" in text and "Barang 02" not in text and "/favorit" in text


def test_changing_favorites_is_not_new_data(chat):
    save(1, 10000, 12000)
    save(GROSIR + 1, 10000, 12000)
    assert send()
    assert send() is None
    operations.toggle_favorite(1, 1, 15)
    operations.toggle_favorite(1, GROSIR + 1, 15)
    assert send() is None
    save(1, 10000, 12500)
    text = send()
    assert "Harga eceran" in text and "Harga grosir" in text and "PIHPS" in text


def test_repeated_bi_price_on_a_new_date_is_not_new_data(chat):
    save(GROSIR + 1, 10000, 12000)
    operations.toggle_favorite(1, GROSIR + 1, 15)
    assert send()
    save(GROSIR + 1, 12000, days=("2026-12-25",))
    assert send() is None
    save(1, 10000, 12000)  # retail is not followed by this user
    assert send() is None
    save(GROSIR + 1, 13000, days=("2026-12-25",))
    assert "Rp 13.000" in send()


def test_state_of_earlier_version_sends_once(chat):
    save(1, 10000)
    operations.set_broadcast_fingerprint(1, "a" * 64)
    assert send()
    assert send() is None
