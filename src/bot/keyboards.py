"""Telegram inline keyboard helpers."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from config.regions import PROVINCES, REGIONS
from src.services.analytics import PriceChange
from src.services.calculator import Calculation
from src.services.preferences import MAX_ONGKOS, Preferences

PRICE_TYPES = {"eceran": "Eceran", "grosir": "Grosir", "produsen": "Produsen"}
MODE_LABELS = {"bi": "Produsen → grosir", "eceran": "Eceran → eceran"}
ONGKOS_CHOICES = (500, 1000, 2000, 3000, 5000)
SUSUT_CHOICES = (0, 2, 5, 10, 15)
JUMLAH_CHOICES = (50, 100, 500, 1000)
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


def build_cek_keyboard(
    active: int, jenis: str = "eceran", prefix: str = "cek"
) -> InlineKeyboardMarkup:
    """Build comparison period and price type buttons for /cek and /naikturun."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"✓ {label}" if days == active else label,
                    callback_data=f"{prefix}:{days}:{jenis}",
                )
                for days, label in PERIODS.items()
            ],
            [
                InlineKeyboardButton(
                    f"✓ {label}" if kind == jenis else label,
                    callback_data=f"{prefix}:{active}:{kind}",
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


def build_opportunity_keyboard(
    mode: str, calculations: list[Calculation]
) -> InlineKeyboardMarkup:
    """Build calculator, price basis and settings buttons for /peluang."""
    calculate = [
        InlineKeyboardButton(f"🧮 {number}", callback_data=f"hb:{calc.encode()}")
        for number, calc in enumerate(calculations, 1)
    ]
    return InlineKeyboardMarkup(
        [
            *_grid(calculate, 5),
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


def build_alert_keyboard(alerts: list[dict[str, Any]]) -> InlineKeyboardMarkup:
    """Build delete buttons per alert and buttons to add one."""
    delete = [
        InlineKeyboardButton(f"🗑 {number}", callback_data=f"al:hapus:{alert['id']}")
        for number, alert in enumerate(alerts, 1)
    ]
    add = [
        InlineKeyboardButton(f"➕ {label}", callback_data=f"al:baru:{jenis}")
        for jenis, label in PRICE_TYPES.items()
    ]
    return InlineKeyboardMarkup([*_grid(delete, 5), add])


_ALERT_BACK = [InlineKeyboardButton("« Daftar alarm", callback_data="al:daftar")]


def build_alert_commodity_keyboard(changes: list[PriceChange]) -> InlineKeyboardMarkup:
    """Build commodity buttons for a new alert."""
    buttons = [
        InlineKeyboardButton(
            change.komoditas,
            callback_data=f"al:kom:{change.commodity_id}:{change.kode_daerah}",
        )
        for change in changes
    ]
    return InlineKeyboardMarkup([*_grid(buttons), _ALERT_BACK])


def build_alert_limit_keyboard(
    price: dict[str, Any], choices: list[tuple[str, int, int]]
) -> InlineKeyboardMarkup:
    """Build one button per suggested limit."""
    rows = []
    for arah, percent, limit in choices:
        sign = "🔺 naik ke" if arah == "atas" else "🔻 turun ke"
        amount = f"{limit:,}".replace(",", ".")
        data = f"al:set:{price['commodity_id']}:{price['kode_daerah']}:{arah}:{limit}"
        rows.append(
            [
                InlineKeyboardButton(
                    f"{sign} Rp {amount} (±{percent}%)", callback_data=data
                )
            ]
        )
    return InlineKeyboardMarkup([*rows, _ALERT_BACK])


def build_favorite_keyboard() -> InlineKeyboardMarkup:
    """Offer a price type to choose favourites from."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"✏️ {label}", callback_data=f"fav:pilih:{jenis}")
                for jenis, label in PRICE_TYPES.items()
            ]
        ]
    )


def build_favorite_choice_keyboard(
    items: dict[int, str], chosen: set[int], jenis: str
) -> InlineKeyboardMarkup:
    """Build one on/off button per commodity."""
    buttons = [
        _choice(name, cid in chosen, f"fav:ubah:{jenis}:{cid}")
        for cid, name in sorted(items.items(), key=lambda item: item[1])
    ]
    done = [InlineKeyboardButton("« Selesai", callback_data="fav:lihat")]
    return InlineKeyboardMarkup([*_grid(buttons), done])


def build_calculator_keyboard(calc: Calculation) -> InlineKeyboardMarkup:
    """Build buttons that nudge the prices and change the quantity."""
    rows = []
    for field in ("beli", "jual"):
        price = getattr(calc, field)
        step = 500 if price >= 20000 else 100
        row = []
        for sign, change in (("−", -step), ("+", step)):
            if 0 < price + change <= MAX_ONGKOS:
                other = replace(calc, **{field: price + change})
                label = f"{field.capitalize()} {sign}{step}"
                row.append(
                    InlineKeyboardButton(label, callback_data=f"hit:{other.encode()}")
                )
        rows.append(row)
    rows.append(
        [
            _choice(
                f"{jumlah:,}".replace(",", "."),
                jumlah == calc.jumlah,
                f"hit:{replace(calc, jumlah=jumlah).encode()}",
            )
            for jumlah in JUMLAH_CHOICES
        ]
    )
    return InlineKeyboardMarkup(rows)
