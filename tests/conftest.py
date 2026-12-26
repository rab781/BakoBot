"""Shared test settings."""

import pytest

from src.scraper import sp2kp
from src.services import collector


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    """Skip the pauses meant for the real source."""
    monkeypatch.setattr(sp2kp, "MIN_INTERVAL", 0)
    monkeypatch.setattr(collector, "FAILURE_PAUSE", 0)
