"""SQLite database operations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.regions import LEGACY_REGION_CODES
from config.settings import DATABASE_FULL_PATH
from src.database.backup import backup_database
from src.scraper.sp2kp import PriceRecord
from src.utils.logger import logger


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a connection; commit on success, roll back on error, always close."""
    Path(DATABASE_FULL_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_FULL_PATH, timeout=30)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        with conn:
            yield conn
    finally:
        conn.close()


SCHEMA_VERSION = 5


def init_db() -> None:
    """Create tables, backing up and migrating older databases first."""
    if Path(DATABASE_FULL_PATH).exists():
        with get_connection() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version < SCHEMA_VERSION:
            backup_database()

    with get_connection() as conn:
        # Explicit transaction: a failed migration must leave nothing behind.
        conn.execute("BEGIN")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                kode_daerah TEXT,
                is_subscribed INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_subscribed ON users(is_subscribed)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_kode_daerah ON users(kode_daerah)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS commodities (
                id INTEGER PRIMARY KEY,
                nama TEXT NOT NULL,
                satuan TEXT NOT NULL,
                jenis TEXT NOT NULL DEFAULT 'eceran'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS prices (
                commodity_id INTEGER NOT NULL,
                tanggal TEXT NOT NULL,
                kode_daerah TEXT NOT NULL,
                harga INTEGER NOT NULL CHECK (harga > 0),
                updated_at TEXT NOT NULL,
                PRIMARY KEY (commodity_id, tanggal, kode_daerah)
            ) WITHOUT ROWID
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_prices_daerah "
            "ON prices(kode_daerah, tanggal)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS broadcast_state (
                chat_id INTEGER PRIMARY KEY,
                sidik TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_settings (
                chat_id INTEGER PRIMARY KEY,
                ongkos INTEGER,
                susut_persen REAL,
                provinsi TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                commodity_id INTEGER NOT NULL,
                kode_daerah TEXT NOT NULL,
                arah TEXT NOT NULL CHECK (arah IN ('atas', 'bawah')),
                batas INTEGER NOT NULL CHECK (batas > 0),
                sudah_terkirim INTEGER NOT NULL DEFAULT 0,
                UNIQUE (chat_id, commodity_id, kode_daerah, arah, batas)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_favorites (
                chat_id INTEGER NOT NULL,
                commodity_id INTEGER NOT NULL,
                PRIMARY KEY (chat_id, commodity_id)
            ) WITHOUT ROWID
            """
        )
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        columns = conn.execute("PRAGMA table_info(commodities)").fetchall()
        if "jenis" not in {column["name"] for column in columns}:
            conn.execute(
                "ALTER TABLE commodities "
                "ADD COLUMN jenis TEXT NOT NULL DEFAULT 'eceran'"
            )
        if version < SCHEMA_VERSION:
            # Users stored Siskaperbapo codes. price_history is left untouched.
            conn.executemany(
                "UPDATE users SET kode_daerah = ? WHERE kode_daerah = ?",
                [(new, old) for old, new in LEGACY_REGION_CODES.items()],
            )
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    logger.info("Database initialized at %s", DATABASE_FULL_PATH)


def upsert_user_region(
    chat_id: int,
    kode_daerah: str,
    username: str | None = None,
    full_name: str | None = None,
) -> None:
    """Create or update user region preference."""
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (
                chat_id, username, full_name, kode_daerah,
                is_subscribed, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name,
                kode_daerah = excluded.kode_daerah,
                is_subscribed = 1,
                updated_at = excluded.updated_at
            """,
            (chat_id, username, full_name, kode_daerah, now, now),
        )
    logger.info(
        "Saved region for chat_id=%s kode_daerah=%s",
        chat_id,
        kode_daerah,
    )


def get_user_by_chat_id(chat_id: int) -> dict[str, Any] | None:
    """Get user by Telegram chat ID."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
    return dict(row) if row else None


def set_subscription_status(chat_id: int, is_subscribed: bool) -> None:
    """Update subscription status for a user."""
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET is_subscribed = ?, updated_at = ? WHERE chat_id = ?",
            (1 if is_subscribed else 0, now, chat_id),
        )
    logger.info(
        "Updated subscription chat_id=%s subscribed=%s",
        chat_id,
        is_subscribed,
    )


def get_all_subscribed_users() -> list[dict[str, Any]]:
    """Get all users subscribed to daily broadcast."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM users
            WHERE is_subscribed = 1
              AND kode_daerah IS NOT NULL
              AND kode_daerah != ''
            """
        ).fetchall()
    return [dict(row) for row in rows]


def save_prices(records: list[PriceRecord]) -> int:
    """Insert or update prices, returning how many are new or changed."""
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.executemany(
            """
            INSERT INTO commodities (id, nama, satuan, jenis) VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                nama = excluded.nama, satuan = excluded.satuan,
                jenis = excluded.jenis
            """,
            {(r.commodity_id, r.komoditas, r.satuan, r.jenis) for r in records},
        )
        before = conn.total_changes
        conn.executemany(
            """
            INSERT INTO prices (commodity_id, tanggal, kode_daerah, harga, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(commodity_id, tanggal, kode_daerah) DO UPDATE SET
                harga = excluded.harga, updated_at = excluded.updated_at
            WHERE harga != excluded.harga
            """,
            [(r.commodity_id, r.tanggal, r.kode_daerah, r.harga, now) for r in records],
        )
        return conn.total_changes - before


def get_collected_dates(kode_daerah: str) -> set[str]:
    """Return dates that already have retail prices for a region."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT p.tanggal FROM prices p "
            "JOIN commodities c ON c.id = p.commodity_id "
            "WHERE p.kode_daerah = ? AND c.jenis = 'eceran'",
            (kode_daerah,),
        ).fetchall()
    return {row["tanggal"] for row in rows}


def has_prices() -> bool:
    """Tell whether any price has been collected."""
    with get_connection() as conn:
        return conn.execute("SELECT 1 FROM prices LIMIT 1").fetchone() is not None


def get_region_prices(
    kode_daerah: str, since: str, jenis: str = "eceran"
) -> list[dict[str, Any]]:
    """Get prices of one type in a region since a date, newest first."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT p.commodity_id, c.nama AS komoditas, c.satuan, c.jenis,
                   p.kode_daerah, p.tanggal, p.harga
            FROM prices p JOIN commodities c ON c.id = p.commodity_id
            WHERE p.kode_daerah = ? AND p.tanggal >= ? AND c.jenis = ?
            ORDER BY p.tanggal DESC
            """,
            (kode_daerah, since, jenis),
        ).fetchall()
    return [dict(row) for row in rows]


def get_commodity_prices(commodity_id: int, since: str) -> list[dict[str, Any]]:
    """
    Get a commodity in all regions on one date, cheapest first.

    Uses the newest date covering at least half of the best-covered date, so a
    collection still in progress does not hide the other regions.
    """
    with get_connection() as conn:
        rows = conn.execute(
            """
            WITH cakupan AS (
                SELECT tanggal, COUNT(*) AS jumlah FROM prices
                WHERE commodity_id = :id AND tanggal >= :since GROUP BY tanggal
            )
            SELECT p.commodity_id, c.nama AS komoditas, c.satuan, c.jenis,
                   p.kode_daerah, p.tanggal, p.harga
            FROM prices p JOIN commodities c ON c.id = p.commodity_id
            WHERE p.commodity_id = :id AND p.tanggal = (
                SELECT MAX(tanggal) FROM cakupan
                WHERE jumlah * 2 >= (SELECT MAX(jumlah) FROM cakupan)
            )
            ORDER BY p.harga, p.kode_daerah
            """,
            {"id": commodity_id, "since": since},
        ).fetchall()
    return [dict(row) for row in rows]


def get_prices_since(since: str) -> list[dict[str, Any]]:
    """Get every price since a date, for all regions."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT p.commodity_id, c.nama AS komoditas, c.satuan, c.jenis,
                   p.kode_daerah, p.tanggal, p.harga
            FROM prices p JOIN commodities c ON c.id = p.commodity_id
            WHERE p.tanggal >= ?
            """,
            (since,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_type_prices(jenis: str, since: str) -> list[dict[str, Any]]:
    """Get all prices of one type since a date, for all regions."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT p.commodity_id, c.nama AS komoditas, c.satuan, c.jenis,
                   p.kode_daerah, p.tanggal, p.harga
            FROM commodities c JOIN prices p ON p.commodity_id = c.id
            WHERE c.jenis = ? AND p.tanggal >= ?
            """,
            (jenis, since),
        ).fetchall()
    return [dict(row) for row in rows]


def get_user_settings(chat_id: int) -> dict[str, Any] | None:
    """Get broker settings; unset values are None."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM user_settings WHERE chat_id = ?", (chat_id,)
        ).fetchone()
    return dict(row) if row else None


def update_user_settings(
    chat_id: int,
    ongkos: int | None = None,
    susut_persen: float | None = None,
    provinsi: str | None = None,
) -> None:
    """Store the given broker settings and keep the others."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO user_settings (chat_id, ongkos, susut_persen, provinsi)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                ongkos = COALESCE(excluded.ongkos, ongkos),
                susut_persen = COALESCE(excluded.susut_persen, susut_persen),
                provinsi = COALESCE(excluded.provinsi, provinsi)
            """,
            (chat_id, ongkos, susut_persen, provinsi),
        )


def get_latest_price(
    commodity_id: int, kode_daerah: str, since: str
) -> dict[str, Any] | None:
    """Get the newest price of a commodity in a region since a date."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT p.commodity_id, c.nama AS komoditas, c.satuan, c.jenis,
                   p.kode_daerah, p.tanggal, p.harga
            FROM prices p JOIN commodities c ON c.id = p.commodity_id
            WHERE p.commodity_id = ? AND p.kode_daerah = ? AND p.tanggal >= ?
            ORDER BY p.tanggal DESC LIMIT 1
            """,
            (commodity_id, kode_daerah, since),
        ).fetchone()
    return dict(row) if row else None


def add_alert(
    chat_id: int,
    commodity_id: int,
    kode_daerah: str,
    arah: str,
    batas: int,
    sudah_terkirim: bool,
    maximum: int,
) -> str:
    """Store an alert. Returns "baru", "ada" (duplicate) or "penuh"."""
    values = (chat_id, commodity_id, kode_daerah, arah, batas)
    with get_connection() as conn:
        if conn.execute(
            """
            SELECT 1 FROM alerts WHERE chat_id = ? AND commodity_id = ?
            AND kode_daerah = ? AND arah = ? AND batas = ?
            """,
            values,
        ).fetchone():
            return "ada"
        cursor = conn.execute(
            """
            INSERT INTO alerts (
                chat_id, commodity_id, kode_daerah, arah, batas, sudah_terkirim
            )
            SELECT ?, ?, ?, ?, ?, ?
            WHERE (SELECT COUNT(*) FROM alerts WHERE chat_id = ?) < ?
            """,
            (*values, int(sudah_terkirim), chat_id, maximum),
        )
        return "baru" if cursor.rowcount == 1 else "penuh"


def get_alerts(since: str, chat_id: int | None = None) -> list[dict[str, Any]]:
    """Get alerts with their newest price since a date (None when missing)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT a.*, c.nama AS komoditas, c.satuan, c.jenis, p.tanggal, p.harga
            FROM alerts a
            JOIN commodities c ON c.id = a.commodity_id
            LEFT JOIN prices p ON p.commodity_id = a.commodity_id
                AND p.kode_daerah = a.kode_daerah
                AND p.tanggal = (
                    SELECT MAX(tanggal) FROM prices
                    WHERE commodity_id = a.commodity_id
                    AND kode_daerah = a.kode_daerah AND tanggal >= :since
                )
            WHERE :chat_id IS NULL OR a.chat_id = :chat_id
            ORDER BY a.id
            """,
            {"since": since, "chat_id": chat_id},
        ).fetchall()
    return [dict(row) for row in rows]


def mark_alerts(alert_ids: list[int], sudah_terkirim: bool) -> None:
    """Mark alerts as sent, or arm them again."""
    with get_connection() as conn:
        conn.executemany(
            "UPDATE alerts SET sudah_terkirim = ? WHERE id = ?",
            [(int(sudah_terkirim), alert_id) for alert_id in alert_ids],
        )


def delete_alert(chat_id: int, alert_id: int) -> bool:
    """Delete an alert, only if it belongs to this chat."""
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM alerts WHERE id = ? AND chat_id = ?", (alert_id, chat_id)
        )
        return cursor.rowcount == 1


def get_favorites(chat_id: int) -> list[dict[str, Any]]:
    """Get a user's favourite commodities by name."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT c.* FROM user_favorites f JOIN commodities c
            ON c.id = f.commodity_id WHERE f.chat_id = ? ORDER BY c.nama
            """,
            (chat_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def toggle_favorite(chat_id: int, commodity_id: int, maximum: int) -> str:
    """Add or remove a favourite. Returns "tambah", "hapus" or "penuh"."""
    with get_connection() as conn:
        removed = conn.execute(
            "DELETE FROM user_favorites WHERE chat_id = ? AND commodity_id = ?",
            (chat_id, commodity_id),
        )
        if removed.rowcount:
            return "hapus"
        added = conn.execute(
            """
            INSERT INTO user_favorites (chat_id, commodity_id) SELECT ?, ?
            WHERE (SELECT COUNT(*) FROM user_favorites WHERE chat_id = ?) < ?
            """,
            (chat_id, commodity_id, chat_id, maximum),
        )
        return "tambah" if added.rowcount else "penuh"


def get_commodities(jenis: str = "eceran") -> list[dict[str, Any]]:
    """Get known commodities of one price type by name."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM commodities WHERE jenis = ? ORDER BY nama", (jenis,)
        ).fetchall()
    return [dict(row) for row in rows]


def get_commodity(commodity_id: int) -> dict[str, Any] | None:
    """Get one commodity by id."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM commodities WHERE id = ?", (commodity_id,)
        ).fetchone()
    return dict(row) if row else None


def get_broadcast_fingerprint(chat_id: int) -> str | None:
    """Return the fingerprint of the last broadcast sent to a chat."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT sidik FROM broadcast_state WHERE chat_id = ?", (chat_id,)
        ).fetchone()
    return row["sidik"] if row else None


def set_broadcast_fingerprint(chat_id: int, sidik: str) -> None:
    """Remember the last broadcast sent to a chat."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO broadcast_state (chat_id, sidik) VALUES (?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET sidik = excluded.sidik
            """,
            (chat_id, sidik),
        )
