"""Regression tests for scheduler, database, chart and command behaviour."""

import asyncio
import sqlite3
import time
from contextlib import closing
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram.error import BadRequest, Forbidden

import main
from config.settings import parse_broadcast_times
from src.bot import broadcast, handlers
from src.database import backup, operations
from src.utils import visualizer


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(operations, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path / "backups")
    operations.init_db()
    return path


@pytest.fixture
def telegram(monkeypatch):
    monkeypatch.setattr(handlers.rate_limiter, "max_requests", 1000)
    loading = AsyncMock()
    update = MagicMock()
    update.effective_user.id = update.effective_chat.id = 1
    update.message.reply_text = AsyncMock(return_value=loading)
    update.message.reply_photo = AsyncMock()
    context = MagicMock()
    context.bot = AsyncMock()
    return update, context, loading


def test_parse_broadcast_times():
    assert parse_broadcast_times("11:00, 08:30,08:30") == [(8, 30), (11, 0)]
    for invalid in ("", "8", "25:00", "08:60", "08:00 11:00"):
        with pytest.raises(ValueError):
            parse_broadcast_times(invalid)


def test_post_init_schedules_every_broadcast_time(monkeypatch):
    scheduler = MagicMock()
    monkeypatch.setattr(main, "AsyncIOScheduler", lambda **_: scheduler)
    monkeypatch.setattr(main, "BROADCAST_TIME", "08:00, 11:00")
    app = MagicMock()
    app.bot = AsyncMock()

    asyncio.run(main.post_init(app))

    ids = [call.kwargs["id"] for call in scheduler.add_job.call_args_list]
    assert ids == ["daily_broadcast_0800", "daily_broadcast_1100", "daily_backup"]


def test_backup_includes_rows_still_in_wal(db):
    # An open reader keeps SQLite from checkpointing the WAL into the main file.
    with closing(sqlite3.connect(db)) as reader:
        reader.execute("SELECT * FROM users").fetchall()
        operations.upsert_user_region(1, "jemberkab")
        path = backup.backup_database()
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT chat_id FROM users").fetchall() == [(1,)]


def test_latest_prices_keeps_newest_row_per_region(db):
    for price in (15000, 14500):
        operations.save_price_history("2026-01-01", "jemberkab", "Beras Premium", price)
    rows = operations.get_latest_prices_for_commodity("beras")
    assert [row["harga_int"] for row in rows] == [14500]


def test_chart_keeps_kab_and_kota_apart(monkeypatch):
    figures = []

    class SpyFigure(visualizer.Figure):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            figures.append(self)

    monkeypatch.setattr(visualizer, "Figure", SpyFigure)
    png = visualizer.generate_price_chart(
        "Beras",
        [
            {"kode_daerah": "malangkab", "harga_int": 15000},
            {"kode_daerah": "malangkota", "harga_int": 14000},
        ],
    )

    assert png.startswith(b"\x89PNG")
    ax = figures[0].axes[0]
    labels = [label.get_text() for label in ax.get_yticklabels()]
    assert labels == ["Kota Malang", "Kab. Malang"]
    assert [bar.get_width() for bar in ax.patches] == [14000, 15000]
    assert ax.get_title() == "Peta Harga Lintas Daerah\nBERAS"


def test_termurah_lists_choices_when_ambiguous(db, telegram):
    update, context, loading = telegram
    for name in ("Beras Premium", "Beras Medium"):
        operations.save_price_history("2026-01-01", "jemberkab", name, 15000)

    context.args = ["beras"]
    asyncio.run(handlers.termurah_command(update, context))
    text = loading.edit_text.call_args.args[0]
    assert "/termurah beras medium\n/termurah beras premium" in text
    update.message.reply_photo.assert_not_called()

    context.args = ["Beras", "Premium"]
    asyncio.run(handlers.termurah_command(update, context))
    caption = update.message.reply_photo.call_args.kwargs["caption"]
    assert "<b>BERAS PREMIUM</b>" in caption
    assert "1 daerah" in caption


def test_termurah_reports_errors_and_escapes_input(db, telegram, monkeypatch):
    update, context, loading = telegram
    context.args = ["<b>*_"]
    asyncio.run(handlers.termurah_command(update, context))
    assert "&lt;B&gt;*_" in loading.edit_text.call_args.args[0]

    monkeypatch.setattr(
        handlers, "get_latest_prices_for_commodity", MagicMock(side_effect=OSError)
    )
    asyncio.run(handlers.termurah_command(update, context))
    loading.edit_text.assert_called_with(handlers.MESSAGES["error"])


def test_cek_does_not_block_event_loop(db, telegram, monkeypatch):
    update, context, _ = telegram
    operations.upsert_user_region(1, "jemberkab")
    monkeypatch.setattr(handlers, "scrape_harga", lambda _: time.sleep(0.5) or [])

    async def run() -> float:
        task = asyncio.create_task(handlers.cek_command(update, context))
        start = time.monotonic()
        await asyncio.sleep(0.01)
        elapsed = time.monotonic() - start
        await task
        return elapsed

    assert asyncio.run(run()) < 0.3


@pytest.mark.parametrize(
    ("error", "subscribed"),
    [
        (Forbidden("blocked"), 0),
        (BadRequest("Chat not found"), 0),
        (BadRequest("Message is too long"), 1),
    ],
)
def test_send_failure_unsubscribes_only_dead_chats(db, error, subscribed):
    operations.upsert_user_region(1, "jemberkab")
    bot = AsyncMock()
    bot.send_message.side_effect = error
    assert asyncio.run(broadcast.send_price_message(bot, 1, "x")) is False
    assert operations.get_user_by_chat_id(1)["is_subscribed"] == subscribed
