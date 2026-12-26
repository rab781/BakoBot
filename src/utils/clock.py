"""Timezone-aware date helpers."""

from __future__ import annotations

from datetime import date, datetime

import pytz

from config.settings import TIMEZONE


def today_local() -> date:
    """Return today's date in the configured timezone, not the server's."""
    return datetime.now(pytz.timezone(TIMEZONE)).date()
