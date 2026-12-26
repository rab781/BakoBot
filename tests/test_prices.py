"""Tests for price collection, storage, analysis and bot commands."""

import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
import requests
from telegram.error import BadRequest, RetryAfter

from config.regions import LEGACY_REGION_CODES, PROVINCES, REGIONS
from src.bot import broadcast, handlers, keyboards
from src.database import backup, operations
from src.scraper import sp2kp
from src.scraper.http_client import ScrapingError
from src.scraper.sp2kp import PriceRecord
from src.services import analytics, collector, web_export

WED = date(2026, 12, 23)


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(operations, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(collector, "COLLECTION_DELAY", 0)
    monkeypatch.setattr(analytics, "today_local", lambda: date(2026, 12, 26))
    operations.init_db()
    return path


@pytest.fixture
def chat(monkeypatch):
    monkeypatch.setattr(handlers.rate_limiter, "max_requests", 1000)
    update = MagicMock()
    update.effective_chat.id = 1
    update.message.reply_text = AsyncMock()
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    context = MagicMock(args=[])
    context.bot = AsyncMock()
    return update, context


def record(harga, tanggal="2026-12-23", kode="3509", cid=1, nama="Cabai Rawit Merah"):
    return PriceRecord(cid, nama, "kg", kode, tanggal, harga)


def response(**overrides):
    row = {
        "variant_id": 1,
        "variant_nama": "Bawang Merah",
        "satuan_display": "kg",
        "harga": 0,
        "harga_pembanding": 34000,
    } | overrides
    return json.dumps({"status": "success", "data": [row]})


def test_region_codes():
    assert len(REGIONS) == 119
    assert {kode[:2] for kode in REGIONS} == set(PROVINCES)
    assert len(set(LEGACY_REGION_CODES.values())) == 38
    assert LEGACY_REGION_CODES["jemberkab"] == "3509"
    assert LEGACY_REGION_CODES["malangkota"] == "3573"


def test_keyboards_fit_telegram_limits():
    for kode in PROVINCES:
        rows = keyboards.build_region_keyboard(kode).inline_keyboard
        buttons = [button for row in rows for button in row]
        assert len(buttons) <= 100
        assert all(len(button.callback_data.encode()) <= 64 for button in buttons)


def test_fetch_prices_treats_zero_as_missing(monkeypatch):
    monkeypatch.setattr(sp2kp, "post_form", lambda *_: response())
    records = sp2kp.fetch_prices("3509", date(2026, 12, 24), WED)
    assert [(r.tanggal, r.harga) for r in records] == [("2026-12-23", 34000)]


@pytest.mark.parametrize(
    "body", ["<html>", '{"status":"error","data":[]}', '{"status":"success"}', "[]"]
)
def test_fetch_prices_rejects_unexpected_answers(monkeypatch, body):
    monkeypatch.setattr(sp2kp, "UNREADABLE_RETRY_DELAY", 0)
    monkeypatch.setattr(sp2kp, "post_form", lambda *_: body)
    with pytest.raises(ScrapingError):
        sp2kp.fetch_prices("3509", WED, WED - timedelta(days=1))


def test_fetch_prices_retries_unreadable_answer(monkeypatch):
    monkeypatch.setattr(sp2kp, "UNREADABLE_RETRY_DELAY", 0)
    monkeypatch.setattr(sp2kp, "post_form", MagicMock(side_effect=["", response()]))
    assert len(sp2kp.fetch_prices("3509", date(2026, 12, 24), WED)) == 1


def test_recent_workdays_skips_weekend():
    days = collector.recent_workdays(3, date(2026, 12, 27))
    assert [day.day for day in days] == [25, 24, 23]


def test_save_prices_updates_without_duplicates(db):
    assert operations.save_prices([record(65000)]) == 1
    assert operations.save_prices([record(65000)]) == 0
    assert operations.save_prices([record(64000)]) == 1
    rows = operations.get_region_prices("3509", "2026-12-01")
    assert [row["harga"] for row in rows] == [64000]


def test_migration_keeps_users_and_history(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("PRAGMA user_version = 0")
        conn.execute("INSERT INTO users VALUES (7, 'u', 'U', 'jemberkab', 1, 'x', 'x')")
        conn.execute("CREATE TABLE price_history (id INTEGER, harga_int INTEGER)")
        conn.execute("INSERT INTO price_history VALUES (1, 15000)")

    operations.init_db()
    operations.init_db()

    assert operations.get_user_by_chat_id(7)["kode_daerah"] == "3509"
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT harga_int FROM price_history").fetchall() == [
            (15000,)
        ]
    (saved,) = (db.parent / "backups").glob("*.db")
    with closing(sqlite3.connect(saved)) as conn:
        assert conn.execute("SELECT kode_daerah FROM users").fetchall() == [
            ("jemberkab",)
        ]


def test_collect_all_retries_and_continues(db, monkeypatch):
    calls = []

    def fetch(kode, day, other):
        calls.append(kode)
        if kode == "3209" or (kode == "3509" and calls.count(kode) == 1):
            raise requests.ConnectionError("putus")
        return [record(1000, kode=kode)]

    monkeypatch.setattr(collector, "fetch_prices", fetch)
    result = collector.collect_all([WED])

    assert result.saved == 118
    assert list(result.failed) == ["3209"]
    assert not result.aborted


def test_collect_all_stops_when_source_is_down(db, monkeypatch):
    fetch = MagicMock(side_effect=requests.HTTPError("403"))
    monkeypatch.setattr(collector, "fetch_prices", fetch)
    result = collector.collect_all([WED])

    assert result.aborted
    assert fetch.call_count == collector.MAX_CONSECUTIVE_FAILURES
    text = broadcast.format_collection_failure(result)
    assert "403" in text and "dihentikan" in text
    assert not collector.collect_all([]).skipped  # lock was released


def test_backfill_skips_stored_days(db, monkeypatch):
    operations.save_prices([record(1, kode=kode) for kode in REGIONS])
    fetch = MagicMock(return_value=[])
    monkeypatch.setattr(collector, "fetch_prices", fetch)
    collector.collect_all([WED], only_missing=True)
    fetch.assert_not_called()


def test_region_changes_uses_previous_data_day(db):
    operations.save_prices(
        [
            record(60000, "2026-12-21"),
            record(50000, "2026-12-18"),
            record(40000, "2026-12-11"),
        ]
    )
    (change,) = analytics.region_changes("3509")
    assert (change.harga, change.harga_lama, change.selisih) == (60000, 50000, 10000)
    assert change.persen == 20
    assert analytics.region_changes("3509", 7)[0].harga_lama == 40000
    assert analytics.region_changes("3509", 30)[0].persen is None


def test_compare_regions_ignores_partial_newest_date(db):
    operations.save_prices(
        [record(100, kode="3509"), record(90, kode="3510"), record(80, kode="3511")]
        + [record(1, "2026-12-24", "3509")]
    )
    rows = analytics.compare_regions(1)
    assert [row.kode_daerah for row in rows] == ["3511", "3510", "3509"]


def test_cek_answers_from_database(db, chat, monkeypatch):
    update, context = chat
    monkeypatch.setattr(handlers, "collect_region", MagicMock(side_effect=OSError))
    asyncio.run(handlers.cek_command(update, context))
    assert "belum memilih daerah" in update.message.reply_text.call_args.args[0]

    operations.upsert_user_region(1, "3509")
    operations.save_prices([record(65000), record(70000, "2026-12-22")])
    asyncio.run(handlers.cek_command(update, context))
    text = update.message.reply_text.call_args.args[0]
    assert "Kab. Jember" in text and "🔻 −5.000" in text


def test_cek_explains_source_failure(db, chat, monkeypatch):
    update, context = chat
    operations.upsert_user_region(1, "3509")
    monkeypatch.setattr(
        handlers, "collect_region", MagicMock(side_effect=requests.HTTPError("403"))
    )
    asyncio.run(handlers.cek_command(update, context))
    text = update.message.reply_text.call_args.args[0]
    assert "Sumber data sedang tidak bisa diakses" in text


def test_cek_period_button(db, chat):
    update, context = chat
    operations.upsert_user_region(1, "3509")
    operations.save_prices([record(65000), record(50000, "2026-12-16")])
    query = update.callback_query

    query.data = "cek:7"
    asyncio.run(handlers.cek_callback(update, context))
    assert "🔺 +15.000" in query.edit_message_text.call_args.args[0]

    query.edit_message_text.side_effect = BadRequest("Message is not modified")
    asyncio.run(handlers.cek_callback(update, context))

    query.edit_message_text.side_effect = None
    query.data = "cek:999"
    asyncio.run(handlers.cek_callback(update, context))
    assert "kedaluwarsa" in query.edit_message_text.call_args.args[0]


def test_region_selection_accepts_old_buttons(db, chat):
    update, context = chat
    update.effective_user.username = update.effective_user.full_name = "u"
    update.callback_query.data = "region:jemberkab"
    asyncio.run(handlers.region_callback(update, context))
    assert operations.get_user_by_chat_id(1)["kode_daerah"] == "3509"


def test_termurah_offers_buttons_then_sends_chart(db, chat):
    update, context = chat
    operations.save_prices(
        [
            record(65000),
            record(43000, kode="3513"),
            record(100000, kode="3209"),
            record(80000, cid=2, nama="Cabai Merah Besar"),
        ]
    )
    context.args = ["cabai"]
    asyncio.run(handlers.termurah_command(update, context))
    markup = update.message.reply_text.call_args.kwargs["reply_markup"]
    data = [button.callback_data for row in markup.inline_keyboard for button in row]
    assert data == ["kom:2", "kom:1"]

    context.args = ["Cabai", "Rawit"]
    asyncio.run(handlers.termurah_command(update, context))
    assert "Kab. Probolinggo" in context.bot.send_message.call_args.kwargs["text"]
    context.bot.send_photo.assert_called_once()

    update.callback_query.data = "kom:²"
    asyncio.run(handlers.commodity_callback(update, context))
    assert "kedaluwarsa" in update.callback_query.edit_message_text.call_args.args[0]


def test_broadcast_only_sends_new_data(db, monkeypatch):
    monkeypatch.setattr(broadcast, "BROADCAST_SEND_DELAY", 0)
    operations.upsert_user_region(1, "3509")
    operations.save_prices([record(65000)])
    bot = AsyncMock()

    first = asyncio.run(broadcast.broadcast_daily_prices(bot))
    again = asyncio.run(broadcast.broadcast_daily_prices(bot))
    operations.save_prices([record(66000)])
    changed = asyncio.run(broadcast.broadcast_daily_prices(bot))

    assert (first["success"], again["success"], changed["success"]) == (1, 0, 1)
    assert again["unchanged"] == 1


def test_broadcast_waits_for_rate_limit(db, monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(broadcast.asyncio, "sleep", sleep)
    bot = AsyncMock()
    bot.send_message.side_effect = [RetryAfter(3), None]
    assert asyncio.run(broadcast.send_price_message(bot, 1, "x")) is True
    assert sleep.call_args_list[0].args == (4,)


def test_web_export_matches_database_and_leaks_no_users(db, tmp_path, monkeypatch):
    monkeypatch.setattr(web_export, "PUBLIC_DIR", tmp_path / "public")
    monkeypatch.setattr(web_export, "today_local", lambda: date(2026, 12, 26))
    assert web_export.export_web_data() is False

    operations.upsert_user_region(987654321, "3509", "rahasia", "Nama")
    operations.save_prices([record(65000), record(70000, "2026-12-21", kode="3510")])
    assert web_export.export_web_data() is True

    text = (tmp_path / "public" / "harga.json").read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["tanggal"] == ["2026-12-21", "2026-12-23"]
    assert data["komoditas"] == [
        {
            "n": "Cabai Rawit Merah",
            "s": "kg",
            "p": {"3509": [0, 65000], "3510": [70000, 0]},
        }
    ]
    assert "987654321" not in text and "rahasia" not in text
    assert not list((tmp_path / "public").glob("*.tmp"))


def test_collection_refreshes_web_even_if_export_fails(db, monkeypatch):
    monkeypatch.setattr(broadcast, "collect_all", lambda *_: MagicMock(failed={}))
    export = MagicMock(side_effect=OSError("disk penuh"))
    monkeypatch.setattr(broadcast, "export_web_data", export)
    asyncio.run(broadcast.collect_prices(AsyncMock()))
    export.assert_called_once()
