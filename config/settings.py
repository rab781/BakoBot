"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "").strip()

DATABASE_PATH = os.getenv("DATABASE_PATH", "data/botbako.db").strip()
DATABASE_FULL_PATH = PROJECT_ROOT / DATABASE_PATH
BACKUP_DIR = PROJECT_ROOT / os.getenv("BACKUP_DIR", "backups").strip()
PUBLIC_DIR = PROJECT_ROOT / os.getenv("PUBLIC_DIR", "public").strip()
WEB_URL = os.getenv("WEB_URL", "").strip()
BACKUP_KEEP_COUNT = int(os.getenv("BACKUP_KEEP_COUNT", "7"))

SISKAPERBAPO_BASE_URL = os.getenv(
    "SISKAPERBAPO_BASE_URL",
    "https://siskaperbapo.jatimprov.go.id/harga/tabel/",
).strip()
SISKAPERBAPO_TABLE_ENDPOINT = os.getenv(
    "SISKAPERBAPO_TABLE_ENDPOINT",
    "https://siskaperbapo.jatimprov.go.id/harga/tabel.nodesign/",
).strip()
SP2KP_PRICE_ENDPOINT = os.getenv(
    "SP2KP_PRICE_ENDPOINT",
    "https://api-sp2kp.kemendag.go.id/report/api/average-price/"
    "generate-perbandingan-harga",
).strip()
PIHPS_PRICE_ENDPOINT = os.getenv(
    "PIHPS_PRICE_ENDPOINT",
    "https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetGridDataDaerah",
).strip()
COLLECTION_DELAY = float(os.getenv("COLLECTION_DELAY", "0.3"))
SCRAPING_TIMEOUT = int(os.getenv("SCRAPING_TIMEOUT", "30"))
SCRAPING_RETRY_ATTEMPTS = int(os.getenv("SCRAPING_RETRY_ATTEMPTS", "3"))


def parse_times(value: str, name: str = "BROADCAST_TIME") -> list[tuple[int, int]]:
    """Parse comma-separated HH:MM values into sorted unique (hour, minute)."""
    times: set[tuple[int, int]] = set()
    for part in filter(None, (item.strip() for item in value.split(","))):
        match = re.fullmatch(r"(\d{1,2}):(\d{2})", part)
        if not match or int(match[1]) > 23 or int(match[2]) > 59:
            raise ValueError(
                f"{name} tidak valid: {part!r}. "
                "Gunakan format HH:MM, pisahkan dengan koma."
            )
        times.add((int(match[1]), int(match[2])))
    if not times:
        raise ValueError(f"{name} harus berisi minimal satu jam (HH:MM).")
    return sorted(times)


BROADCAST_TIME = os.getenv("BROADCAST_TIME", "08:00, 11:00, 14:00, 17:00").strip()
COLLECTION_TIME = os.getenv("COLLECTION_TIME", "07:30, 13:30").strip()
BROADCAST_SEND_DELAY = float(os.getenv("BROADCAST_SEND_DELAY", "0.5"))
TIMEZONE = os.getenv("TIMEZONE", "Asia/Jakarta").strip()

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip().upper()
LOG_FILE = PROJECT_ROOT / os.getenv("LOG_FILE", "logs/bot.log").strip()

USER_COMMAND_RATE_LIMIT = int(os.getenv("USER_COMMAND_RATE_LIMIT", "5"))
USER_COMMAND_RATE_PERIOD = int(os.getenv("USER_COMMAND_RATE_PERIOD", "60"))


def validate_required_settings() -> None:
    """Validate settings needed to run the Telegram bot."""
    if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN == "your_bot_token_here":
        raise ValueError(
            "TELEGRAM_BOT_TOKEN belum diatur. Copy .env.example ke .env "
            "lalu isi token BotFather."
        )
    parse_times(BROADCAST_TIME)
    parse_times(COLLECTION_TIME, "COLLECTION_TIME")
