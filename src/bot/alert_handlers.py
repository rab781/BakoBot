"""Telegram handlers for /alarm."""

from __future__ import annotations

import asyncio

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config.constants import MESSAGES
from config.regions import REGIONS
from src.bot.handlers import MENU_EXPIRED, edit_message, rate_limiter, user_region
from src.bot.keyboards import (
    PRICE_TYPES,
    build_alert_commodity_keyboard,
    build_alert_keyboard,
    build_alert_limit_keyboard,
)
from src.database.operations import delete_alert, get_commodities
from src.services.alerts import (
    create_alert,
    latest_price,
    list_alerts,
    parse_alert_text,
    suggest_limits,
)
from src.services.analytics import region_changes
from src.utils.formatters import (
    format_alert_choice,
    format_alert_list,
    format_alert_status,
    format_no_bi_data,
)

USAGE = (
    "❌ Alarmnya belum bisa dibaca. Contoh:\n"
    "/alarm cabai rawit merah di atas 70000\n"
    "/alarm grosir bawang merah di bawah 25000\n\n"
    "Atau kirim /alarm saja untuk memilih lewat tombol."
)


def _overview(chat_id: int, note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    alerts = list_alerts(chat_id)
    text = format_alert_list(alerts)
    return (f"{note}\n\n{text}" if note else text), build_alert_keyboard(alerts)


def _create(chat_id: int, commodity_id: int, kode: str, arah: str, batas: int) -> str:
    status, price = create_alert(chat_id, commodity_id, kode, arah, batas)
    return format_alert_status(status, price, kode, arah, batas)


def _create_from_text(chat_id: int, kode: str, text: str) -> str:
    """Create an alert from typed text and return the note to show."""
    parsed = parse_alert_text(text)
    if not parsed:
        return USAGE
    jenis, name, arah, batas = parsed
    commodities = get_commodities(jenis)
    matches = [item for item in commodities if name in item["nama"].lower()]
    matches = [item for item in matches if item["nama"].lower() == name] or matches
    if len(matches) == 1:
        return _create(chat_id, matches[0]["id"], kode, arah, batas)
    if not matches:
        return f"❌ Tidak ada komoditas {jenis} bernama “{name[:50]}”."
    names = "\n".join(f"• {item['nama']}" for item in matches)
    return f"❌ Ada {len(matches)} komoditas yang cocok. Tulis lebih lengkap:\n{names}"


async def alarm_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /alarm: list alerts, or create one from text."""
    if not update.message or not update.effective_chat:
        return
    chat_id = update.effective_chat.id
    if rate_limiter.is_limited(str(chat_id)):
        await update.message.reply_text(MESSAGES["rate_limit"])
        return
    kode = user_region(chat_id)
    if not kode:
        await update.message.reply_text(MESSAGES["no_region"])
        return

    note = ""
    if context.args:
        note = _create_from_text(chat_id, kode, " ".join(context.args))
        if note.startswith("❌"):
            await update.message.reply_text(note)
            return
    text, markup = _overview(chat_id, note)
    await update.message.reply_text(text, reply_markup=markup)


async def alarm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle every /alarm button."""
    query = update.callback_query
    if not query or not update.effective_chat:
        return
    await query.answer()
    chat_id = update.effective_chat.id
    kode = user_region(chat_id)

    match (query.data or "").split(":")[1:]:
        case ["daftar"]:
            text, markup = _overview(chat_id)
        case ["hapus", alert_id] if _is_number(alert_id):
            deleted = delete_alert(chat_id, int(alert_id))
            note = "✅ Alarm dihapus." if deleted else "Alarm itu sudah tidak ada."
            text, markup = _overview(chat_id, note)
        case ["baru", jenis] if jenis in PRICE_TYPES and kode:
            changes = await asyncio.to_thread(region_changes, kode, 1, jenis)
            text = f"🔔 Alarm harga {jenis} {REGIONS[kode]}: pilih komoditas"
            if not changes and jenis == "eceran":
                text = MESSAGES["no_data"].format(daerah=REGIONS[kode])
            elif not changes:
                text = format_no_bi_data(kode, jenis)
            markup = build_alert_commodity_keyboard(changes)
        case ["kom", commodity_id, region] if (
            _is_number(commodity_id) and region in REGIONS
        ):
            price = latest_price(int(commodity_id), region)
            if not price:
                text, markup = _overview(chat_id, "Belum ada harga terbaru di sana.")
            else:
                text = format_alert_choice(price)
                markup = build_alert_limit_keyboard(
                    price, suggest_limits(price["harga"])
                )
        case ["set", commodity_id, region, ("atas" | "bawah") as arah, batas] if (
            _is_number(commodity_id) and _is_number(batas) and region in REGIONS
        ):
            note = _create(chat_id, int(commodity_id), region, arah, int(batas))
            text, markup = _overview(chat_id, note)
        case _:
            await query.edit_message_text(MENU_EXPIRED)
            return
    await edit_message(query, text, markup)


def _is_number(value: str) -> bool:
    return value.isascii() and value.isdigit()
