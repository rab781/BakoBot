"""Telegram inline keyboard helpers."""

from __future__ import annotations

from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from config.regions import PROVINCES, REGIONS

PERIODS = {1: "Data sebelumnya", 7: "7 hari", 30: "30 hari"}


def _grid(
    buttons: list[InlineKeyboardButton], columns: int = 2
) -> list[list[InlineKeyboardButton]]:
    return [buttons[i : i + columns] for i in range(0, len(buttons), columns)]


def build_province_keyboard() -> InlineKeyboardMarkup:
    """Build the first step of region selection."""
    return InlineKeyboardMarkup(
        _grid(
            [
                InlineKeyboardButton(name, callback_data=f"prov:{code}")
                for code, name in PROVINCES.items()
            ]
        )
    )


def build_region_keyboard(kode_provinsi: str) -> InlineKeyboardMarkup:
    """Build the regency/city list of one province."""
    rows = _grid(
        [
            InlineKeyboardButton(name, callback_data=f"region:{code}")
            for code, name in REGIONS.items()
            if code.startswith(kode_provinsi)
        ]
    )
    rows.append([InlineKeyboardButton("« Ganti provinsi", callback_data="prov:")])
    return InlineKeyboardMarkup(rows)


def build_period_keyboard(active: int) -> InlineKeyboardMarkup:
    """Build comparison period buttons for /cek."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"✓ {label}" if days == active else label,
                    callback_data=f"cek:{days}",
                )
                for days, label in PERIODS.items()
            ]
        ]
    )


def build_commodity_keyboard(
    commodities: list[dict[str, Any]],
) -> InlineKeyboardMarkup:
    """Build commodity buttons for /termurah."""
    return InlineKeyboardMarkup(
        _grid(
            [
                InlineKeyboardButton(item["nama"], callback_data=f"kom:{item['id']}")
                for item in commodities
            ]
        )
    )
