"""Telegram handlers for /favorit."""

from __future__ import annotations

import asyncio

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config.constants import MESSAGES, PRICE_TYPE_LABELS
from config.regions import REGIONS
from src.bot.handlers import MENU_EXPIRED, edit_message, rate_limiter, user_region
from src.bot.keyboards import (
    PRICE_TYPES,
    build_favorite_choice_keyboard,
    build_favorite_keyboard,
)
from src.database.operations import get_commodities, get_favorites, toggle_favorite
from src.services.analytics import region_changes
from src.services.digest import MAX_FAVORITES, build_digest, load_region_prices
from src.utils.formatters import format_digest_message, format_no_bi_data


def _overview(chat_id: int, kode: str) -> tuple[str, InlineKeyboardMarkup]:
    """Show the prices of the favourites, or explain what they are for."""
    favorites = get_favorites(chat_id)
    if not favorites:
        text = (
            "⭐ Belum ada favorit.\n\n"
            "Pilih barang yang Anda jual. Kiriman harian akan berisi barang itu "
            "dan yang paling bergerak saja."
        )
    else:
        sections = build_digest(load_region_prices(kode), favorites, movers=False)
        text = format_digest_message(kode, sections, movers=False)
        text += f"\n\n{len(favorites)} dari maksimal {MAX_FAVORITES}. Ubah favorit:"
    return text, build_favorite_keyboard()


def _choices(
    chat_id: int, kode: str, jenis: str, note: str = ""
) -> tuple[str, InlineKeyboardMarkup]:
    """List the region's commodities, plus favourites chosen in another region."""
    favorites = get_favorites(chat_id)
    items = {c.commodity_id: c.komoditas for c in region_changes(kode, 1, jenis)}
    if items:
        text = (
            f"⭐ {PRICE_TYPE_LABELS[jenis]} {REGIONS[kode]}: tekan untuk memilih\n"
            f"{len(favorites)} dari maksimal {MAX_FAVORITES} dipilih"
        )
    elif jenis == "eceran":
        text = MESSAGES["no_data"].format(daerah=REGIONS[kode])
    else:
        text = format_no_bi_data(kode, jenis)
    items |= {item["id"]: item["nama"] for item in favorites if item["jenis"] == jenis}
    markup = build_favorite_choice_keyboard(
        items, {item["id"] for item in favorites}, jenis
    )
    return (f"{note}\n\n{text}" if note else text), markup


async def favorit_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /favorit: show favourite prices and buttons to change them."""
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
    text, markup = await asyncio.to_thread(_overview, chat_id, kode)
    await update.message.reply_text(text, reply_markup=markup)


async def favorit_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle every /favorit button."""
    query = update.callback_query
    if not query or not update.effective_chat:
        return
    await query.answer()
    chat_id = update.effective_chat.id
    kode = user_region(chat_id)

    match (query.data or "").split(":")[1:]:
        case ["lihat"] if kode:
            text, markup = await asyncio.to_thread(_overview, chat_id, kode)
        case ["pilih", jenis] if kode and jenis in PRICE_TYPES:
            text, markup = await asyncio.to_thread(_choices, chat_id, kode, jenis)
        case ["ubah", jenis, commodity_id] if (
            kode
            and jenis in PRICE_TYPES
            and commodity_id in {str(item["id"]) for item in get_commodities(jenis)}
        ):
            status = toggle_favorite(chat_id, int(commodity_id), MAX_FAVORITES)
            note = ""
            if status == "penuh":
                note = f"❌ Sudah {MAX_FAVORITES} favorit. Lepas salah satu dulu."
            text, markup = await asyncio.to_thread(_choices, chat_id, kode, jenis, note)
        case _:
            await query.edit_message_text(MENU_EXPIRED)
            return
    await edit_message(query, text, markup)
