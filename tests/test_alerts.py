"""Tests for price alerts."""

import asyncio
import sqlite3
from contextlib import closing
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram.error import Forbidden, TimedOut

from src.bot import alert_handlers, broadcast, handlers
from src.database import backup, operations
from src.scraper.sp2kp import PriceRecord
from src.services import alerts, analytics

CABAI, BAWANG, GROSIR = 1, 2, 3_000_016


@pytest.fixture
def chat(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(operations, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(broadcast, "BROADCAST_SEND_DELAY", 0)
    monkeypatch.setattr(handlers.rate_limiter, "max_requests", 1000)
    for module in (alerts, analytics):
        monkeypatch.setattr(module, "today_local", lambda: date(2026, 12, 26))
    operations.init_db()
    operations.upsert_user_region(1, "3509")
    save(65000)
    update = MagicMock()
    update.effective_chat.id = 1
    update.message.reply_text = AsyncMock()
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    return update, MagicMock(args=[], bot=AsyncMock())


def save(harga, tanggal="2026-12-21", cid=CABAI, kode="3509"):
    name = {CABAI: "Cabai Rawit Merah", BAWANG: "Cabai Merah Besar"}.get(cid)
    jenis = "eceran" if name else "grosir"
    name = name or "Cabai Rawit Merah"
    operations.save_prices([PriceRecord(cid, name, "kg", kode, tanggal, harga, jenis)])


def tap(chat, data):
    update, context = chat
    update.callback_query.data = data
    asyncio.run(alert_handlers.alarm_callback(update, context))
    call = update.callback_query.edit_message_text.call_args
    markup = call.kwargs.get("reply_markup")
    rows = markup.inline_keyboard if markup else []
    return call.args[0], [button.callback_data for row in rows for button in row]


def type_command(chat, text):
    update, context = chat
    context.args = text.split()
    asyncio.run(alert_handlers.alarm_command(update, context))
    return update.message.reply_text.call_args.args[0]


def run_alerts(bot=None):
    return asyncio.run(broadcast.send_alerts(bot or AsyncMock()))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("cabai rawit merah di atas 70.000", ("eceran", "cabai rawit merah", "atas")),
        ("Cabai Rawit Merah > 70000", ("eceran", "cabai rawit merah", "atas")),
        ("cabai rawit merah>=70000", ("eceran", "cabai rawit merah", "atas")),
        ("grosir bawang merah turun Rp 70.000", ("grosir", "bawang merah", "bawah")),
        (
            "produsen beras kualitas bawah i di bawah 70000",
            ("produsen", "beras kualitas bawah i", "bawah"),
        ),
    ],
)
def test_parse_alert_text(text, expected):
    assert alerts.parse_alert_text(text) == (*expected, 70000)


@pytest.mark.parametrize(
    "text",
    ["", "cabai", "cabai 70000", "cabai di atas", "cabai atas -5", "atas 5"]
    + ["cabai atas 0", "grosir di atas 70000"],
)
def test_parse_alert_text_rejects_unclear_input(text):
    assert alerts.parse_alert_text(text) is None


def test_suggested_limits_are_on_the_right_side():
    for harga in (100, 1050, 15700, 65000, 150000):
        for arah, _, limit in alerts.suggest_limits(harga):
            assert limit > harga if arah == "atas" else 0 < limit < harga


def test_alert_fires_once_until_price_crosses_back(chat):
    assert "Alarm disimpan" in type_command(chat, "cabai rawit merah di atas 70000")
    assert run_alerts() == 0

    save(70000, "2026-12-22")  # exactly the limit counts
    bot = AsyncMock()
    assert run_alerts(bot) == 1
    text = bot.send_message.call_args.kwargs["text"]
    assert "Rp 70.000/kg (data 22-12-2026)" in text and "SP2KP" in text
    save(75000, "2026-12-23")
    assert run_alerts() == 0

    save(69000, "2026-12-24")
    assert run_alerts() == 0
    save(71000, "2026-12-25")
    assert run_alerts() == 1


def test_already_reached_limit_waits_for_next_crossing(chat):
    text = type_command(chat, "cabai rawit merah di bawah 70000")
    assert "sudah memenuhi batas" in text
    assert run_alerts() == 0
    save(72000, "2026-12-22")
    assert run_alerts() == 0
    save(69000, "2026-12-23")
    assert run_alerts() == 1


@pytest.mark.parametrize("error", [TimedOut(), Forbidden("blocked")])
def test_failed_send_is_tried_again(chat, error):
    type_command(chat, "cabai rawit merah di atas 70000")
    save(71000, "2026-12-22")
    bot = AsyncMock()
    bot.send_message.side_effect = error
    assert run_alerts(bot) == 0
    assert run_alerts() == 1


def test_outdated_price_neither_fires_nor_rearms(chat, monkeypatch):
    type_command(chat, "cabai rawit merah di atas 70000")
    save(71000, "2026-12-22")
    monkeypatch.setattr(alerts, "today_local", lambda: date(2027, 1, 20))
    assert run_alerts() == 0
    assert "belum ada harga terbaru" in type_command(chat, "")


def test_alerts_keep_region_and_price_type_apart(chat):
    save(60000, cid=GROSIR)
    type_command(chat, "grosir cabai rawit merah di atas 70000")
    save(90000, "2026-12-22")  # retail
    save(90000, "2026-12-22", kode="3510")
    assert run_alerts() == 0
    save(90000, "2026-12-22", cid=GROSIR)
    assert run_alerts() == 1


def test_several_alerts_arrive_in_one_message(chat):
    save(50000, cid=BAWANG)
    type_command(chat, "cabai rawit merah di atas 70000")
    type_command(chat, "cabai merah besar di atas 60000")
    save(80000, "2026-12-22")
    save(80000, "2026-12-22", cid=BAWANG)
    bot = AsyncMock()
    assert run_alerts(bot) == 2
    bot.send_message.assert_called_once()


def test_limit_of_ten_and_duplicates(chat):
    for number in range(10):
        type_command(chat, f"cabai rawit merah di atas {70000 + number}")
    assert "sudah ada" in type_command(chat, "cabai rawit merah di atas 70000")
    assert "Hapus salah satu" in type_command(chat, "cabai rawit merah > 90000")
    assert len(alerts.list_alerts(1)) == 10


def test_buttons_create_and_delete(chat):
    _, data = tap(chat, "al:baru:eceran")
    assert data[0] == "al:kom:1:3509"
    text, data = tap(chat, data[0])
    assert "Harga sekarang Rp 65.000/kg" in text
    assert "al:set:1:3509:atas:68000" in data
    assert all(len(item.encode()) <= 64 for item in data)

    text, data = tap(chat, "al:set:1:3509:atas:68000")
    assert "Alarm disimpan" in text and "1 dari maksimal 10" in text

    update, _ = chat
    update.effective_chat.id = 2  # someone else's alert stays
    assert "sudah tidak ada" in tap(chat, data[0])[0]
    update.effective_chat.id = 1
    assert "Alarm dihapus" in tap(chat, data[0])[0]
    assert alerts.list_alerts(1) == []


def test_buttons_reject_unknown_data(chat):
    for data in ("al:", "al:x", "al:hapus:²", "al:kom:1:9999", "al:set:1:3509:x:1"):
        assert "kedaluwarsa" in tap(chat, data)[0]
    assert "belum tersedia" in tap(chat, "al:baru:grosir")[0]


def test_command_explains_problems(chat):
    assert "belum bisa dibaca" in type_command(chat, "cabai")
    save(50000, cid=BAWANG)
    assert "Ada 2 komoditas" in type_command(chat, "cabai di atas 5000")
    assert "Tidak ada komoditas" in type_command(chat, "emas di atas 5000")
    operations.upsert_user_region(1, "3510")
    assert "tidak akan berbunyi" in type_command(chat, "cabai rawit merah > 70000")


def test_collection_checks_alerts_even_when_source_fails(chat, monkeypatch):
    result = MagicMock(failed={})
    monkeypatch.setattr(broadcast, "collect_all", lambda *_: result)
    monkeypatch.setattr(broadcast, "collect_bi", lambda *_: result)
    monkeypatch.setattr(broadcast, "export_web_data", MagicMock())
    monkeypatch.setattr(broadcast, "due_alerts", MagicMock(side_effect=OSError))
    assert len(asyncio.run(broadcast.collect_prices(AsyncMock()))) == 2


def test_upgrade_from_previous_schema(chat):
    with closing(sqlite3.connect(operations.DATABASE_FULL_PATH)) as conn, conn:
        conn.execute("DROP TABLE alerts")
        conn.execute("PRAGMA user_version = 3")
    operations.init_db()
    assert alerts.list_alerts(1) == []
    assert operations.get_user_by_chat_id(1)["kode_daerah"] == "3509"
