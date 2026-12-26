"""Telegram inline keyboard helpers."""

from __future__ import annotations

from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from config.regions import PROVINCES, REGIONS
from src.services.preferences import Preferences

PRICE_TYPES = {"eceran": "Eceran", "grosir": "Grosir", "produsen": "Produsen"}
MODE_LABELS = {"bi": "Produsen → grosir", "eceran": "Eceran → eceran"}
ONGKOS_CHOICES = (500, 1000, 2000, 3000, 5000)
SUSUT_CHOICES = (0, 2, 5, 10, 15)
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


def build_cek_keyboard(active: int, jenis: str = "eceran") -> InlineKeyboardMarkup:
    """Build comparison period and price type buttons for /cek."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"✓ {label}" if days == active else label,
                    callback_data=f"cek:{days}:{jenis}",
                )
                for days, label in PERIODS.items()
            ],
            [
                InlineKeyboardButton(
                    f"✓ {label}" if kind == jenis else label,
                    callback_data=f"cek:{active}:{kind}",
                )
                for kind, label in PRICE_TYPES.items()
            ],
        ]
    )


def build_type_keyboard(jenis: str) -> InlineKeyboardMarkup:
    """Offer the other price types below a /termurah comparison."""
    return InlineKeyboardMarkup([_type_row(jenis)])


def _type_row(jenis: str) -> list[InlineKeyboardButton]:
    return [
        InlineKeyboardButton(f"Lihat {label.lower()}", callback_data=f"jns:{kind}")
        for kind, label in PRICE_TYPES.items()
        if kind != jenis
    ]


def build_commodity_keyboard(
    commodities: list[dict[str, Any]], jenis: str = "eceran"
) -> InlineKeyboardMarkup:
    """Build commodity buttons for /termurah."""
    rows = _grid(
        [
            InlineKeyboardButton(item["nama"], callback_data=f"kom:{item['id']}")
            for item in commodities
        ]
    )
    return InlineKeyboardMarkup([*rows, _type_row(jenis)])


def _choice(label: str, chosen: bool, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(f"✓ {label}" if chosen else label, callback_data=data)


def build_opportunity_keyboard(mode: str) -> InlineKeyboardMarkup:
    """Build price basis and settings buttons for /peluang."""
    return InlineKeyboardMarkup(
        [
            [
                _choice(label, key == mode, f"pel:{key}")
                for key, label in MODE_LABELS.items()
            ],
            [
                InlineKeyboardButton(
                    "⚙️ Atur ongkos, susut, jangkauan", callback_data="atur:menu"
                )
            ],
        ]
    )


def build_settings_keyboard(prefs: Preferences) -> InlineKeyboardMarkup:
    """Build broker settings: costs, shrinkage and provinces."""
    provinces = [
        _choice(name, code in prefs.provinsi, f"atur:p:{code}")
        for code, name in PROVINCES.items()
    ]
    return InlineKeyboardMarkup(
        [
            [
                _choice(
                    f"{value:,}".replace(",", "."),
                    value == prefs.ongkos,
                    f"atur:o:{value}",
                )
                for value in ONGKOS_CHOICES
            ],
            [
                _choice(f"{value}%", value == prefs.susut, f"atur:s:{value}")
                for value in SUSUT_CHOICES
            ],
            *_grid(provinces),
            [InlineKeyboardButton("🔄 Lihat peluang", callback_data="pel:bi")],
        ]
    )
