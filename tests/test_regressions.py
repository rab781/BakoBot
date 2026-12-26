"""Regression tests for scheduler, database, chart and command behaviour."""

import asyncio
import sqlite3
from contextlib import closing
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram.error import BadRequest, Forbidden

import main
from config.settings import parse_times
from src.bot import broadcast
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


def test_parse_times():
    assert parse_times("11:00, 08:30,08:30") == [(8, 30), (11, 0)]
    for invalid in ("", "8", "25:00", "08:60", "08:00 11:00"):
        with pytest.raises(ValueError):
            parse_times(invalid)


@pytest.mark.parametrize("stored", [True, False])
def test_post_init_schedules_jobs(monkeypatch, stored):
    scheduler = MagicMock()
    monkeypatch.setattr(main, "AsyncIOScheduler", lambda **_: scheduler)
    monkeypatch.setattr(main, "BROADCAST_TIME", "08:00, 11:00")
    monkeypatch.setattr(main, "COLLECTION_TIME", "07:30")
    monkeypatch.setattr(main, "has_prices", lambda: stored)
    monkeypatch.setattr(main, "refresh_web_data", AsyncMock())
    app = MagicMock()
    app.bot = AsyncMock()

    asyncio.run(main.post_init(app))

    ids = {call.kwargs["id"] for call in scheduler.add_job.call_args_list}
    expected = {"collection_0730", "broadcast_0800", "broadcast_1100", "daily_backup"}
    assert ids == (expected if stored else expected | {"first_collection"})


def test_backup_includes_rows_still_in_wal(db):
    # An open reader keeps SQLite from checkpointing the WAL into the main file.
    with closing(sqlite3.connect(db)) as reader:
        reader.execute("SELECT * FROM users").fetchall()
        operations.upsert_user_region(1, "3509")
        path = backup.backup_database()
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT chat_id FROM users").fetchall() == [(1,)]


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
            {"kode_daerah": "3507", "harga": 15000},
            {"kode_daerah": "3573", "harga": 14000},
        ],
    )

    assert png.startswith(b"\x89PNG")
    ax = figures[0].axes[0]
    labels = [label.get_text() for label in ax.get_yticklabels()]
    assert labels == ["Kota Malang", "Kab. Malang"]
    assert [bar.get_width() for bar in ax.patches] == [14000, 15000]
    assert ax.get_title() == "Peta Harga Lintas Daerah\nBERAS"


@pytest.mark.parametrize(
    ("error", "subscribed"),
    [
        (Forbidden("blocked"), 0),
        (BadRequest("Chat not found"), 0),
        (BadRequest("Message is too long"), 1),
    ],
)
def test_send_failure_unsubscribes_only_dead_chats(db, error, subscribed):
    operations.upsert_user_region(1, "3509")
    bot = AsyncMock()
    bot.send_message.side_effect = error
    assert asyncio.run(broadcast.send_price_message(bot, 1, "x")) is False
    assert operations.get_user_by_chat_id(1)["is_subscribed"] == subscribed
