"""Telegram command and callback handlers."""

from __future__ import annotations

import asyncio

import requests
from telegram import Update
from telegram.constants import ChatAction
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from config.constants import MESSAGES, PRICE_TYPE_LABELS
from config.regions import LEGACY_REGION_CODES, PROVINCES, REGIONS
from config.settings import (
    USER_COMMAND_RATE_LIMIT,
    USER_COMMAND_RATE_PERIOD,
    WEB_URL,
)
from src.bot.admin import notify_admin
from src.bot.keyboards import (
    PERIODS,
    PRICE_TYPES,
    build_commodity_keyboard,
    build_cek_keyboard,
    build_province_keyboard,
    build_region_keyboard,
    build_type_keyboard,
)
from src.database.operations import (
    get_commodities,
    get_user_by_chat_id,
    set_subscription_status,
    upsert_user_region,
)
from src.scraper.http_client import ScrapingError
from src.services.analytics import PriceChange, compare_regions, region_changes
from src.services.collector import RECENT_WORKDAYS, collect_region, recent_workdays
from src.utils.formatters import (
    format_comparison_message,
    format_harga_message,
    format_no_bi_data,
)
from src.utils.logger import logger
from src.utils.rate_limiter import RateLimiter
from src.utils.visualizer import generate_price_chart

MENU_EXPIRED = "⌛ Menu ini sudah kedaluwarsa. Kirim /cek atau /daerah lagi."

rate_limiter = RateLimiter(
    max_requests=USER_COMMAND_RATE_LIMIT, period_seconds=USER_COMMAND_RATE_PERIOD
)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command and show region selection."""
    if update.effective_user:
        logger.info("User %s started the bot", update.effective_user.id)

    if update.message:
        await update.message.reply_text(MESSAGES["welcome"])
        await update.message.reply_text(
            "📍 Pilih provinsi Anda:",
            reply_markup=build_province_keyboard(),
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    if update.message:
        web = f"\n\n🗺️ Peta harga: {WEB_URL}" if WEB_URL else ""
        await update.message.reply_text(MESSAGES["help"] + web)


async def daerah_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /daerah command and show region selection."""
    if update.message:
        await update.message.reply_text(
            "📍 Pilih provinsi:",
            reply_markup=build_province_keyboard(),
        )


async def province_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the regions of a province, or the province list again."""
    query = update.callback_query
    if not query:
        return
    await query.answer()

    kode = (query.data or "").removeprefix("prov:")
    if kode in PROVINCES:
        await query.edit_message_text(
            f"📍 {PROVINCES[kode]}: pilih kabupaten/kota",
            reply_markup=build_region_keyboard(kode),
        )
    else:
        await query.edit_message_text(
            "📍 Pilih provinsi:", reply_markup=build_province_keyboard()
        )


async def region_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Save selected region from inline keyboard callback."""
    query = update.callback_query
    if not query:
        return
    await query.answer()

    kode = (query.data or "").removeprefix("region:")
    kode = LEGACY_REGION_CODES.get(kode, kode)  # buttons in old messages
    if kode not in REGIONS:
        await query.edit_message_text(
            "❌ Daerah tidak valid. Silakan coba lagi dengan /daerah."
        )
        return

    user = update.effective_user
    chat_id = update.effective_chat.id if update.effective_chat else query.from_user.id
    upsert_user_region(
        chat_id=chat_id,
        kode_daerah=kode,
        username=user.username if user else None,
        full_name=user.full_name if user else None,
    )
    await query.edit_message_text(
        f"✅ Daerah berhasil disimpan: {REGIONS[kode]}\n\n"
        "Gunakan /cek untuk melihat harga."
    )


async def _load_changes(kode_daerah: str, period_days: int) -> list[PriceChange]:
    """Read stored prices, fetching this region now if none are stored yet."""
    changes = await asyncio.to_thread(region_changes, kode_daerah, period_days)
    if not changes:
        days = recent_workdays(RECENT_WORKDAYS)
        await asyncio.to_thread(collect_region, kode_daerah, days)
        changes = await asyncio.to_thread(region_changes, kode_daerah, period_days)
    return changes


async def cek_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /cek command and send the latest prices of the user's region."""
    if not update.message or not update.effective_chat:
        return

    chat_id = update.effective_chat.id
    if rate_limiter.is_limited(str(chat_id)):
        await update.message.reply_text(MESSAGES["rate_limit"])
        return

    user = get_user_by_chat_id(chat_id)
    kode = str(user["kode_daerah"]) if user else ""
    if kode not in REGIONS:
        await update.message.reply_text(MESSAGES["no_region"])
        return

    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    try:
        changes = await _load_changes(kode, 1)
    except (requests.RequestException, ScrapingError):
        logger.exception("On-demand collection failed for %s", kode)
        await update.message.reply_text(
            MESSAGES["source_failed"].format(daerah=REGIONS[kode])
        )
        return

    if not changes:
        await update.message.reply_text(
            MESSAGES["no_data"].format(daerah=REGIONS[kode])
        )
        return
    await update.message.reply_text(
        format_harga_message(kode, changes), reply_markup=build_cek_keyboard(1)
    )


async def cek_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Change the comparison period or price type of a /cek message."""
    query = update.callback_query
    if not query or not update.effective_chat:
        return
    await query.answer()

    # Buttons sent by earlier versions have no price type.
    period, _, jenis = (query.data or "").removeprefix("cek:").partition(":")
    jenis = jenis or "eceran"
    user = get_user_by_chat_id(update.effective_chat.id)
    kode = str(user["kode_daerah"]) if user else ""
    if (
        period not in {str(days) for days in PERIODS}
        or jenis not in PRICE_TYPES
        or kode not in REGIONS
    ):
        await query.edit_message_text(MENU_EXPIRED)
        return

    changes = await asyncio.to_thread(region_changes, kode, int(period), jenis)
    if changes:
        text = format_harga_message(kode, changes)
    elif jenis == "eceran":
        text = MESSAGES["no_data"].format(daerah=REGIONS[kode])
    else:
        text = format_no_bi_data(kode, jenis)
    try:
        await query.edit_message_text(
            text, reply_markup=build_cek_keyboard(int(period), jenis)
        )
    except BadRequest as exc:
        # Tapping the active button changes nothing, which Telegram rejects.
        if "not modified" not in str(exc).lower():
            raise


async def termurah_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /termurah: compare one commodity across Java."""
    if not update.message or not update.effective_chat:
        return
    if rate_limiter.is_limited(str(update.effective_chat.id)):
        await update.message.reply_text(MESSAGES["rate_limit"])
        return

    commodities = await asyncio.to_thread(get_commodities)
    if not commodities:
        await update.message.reply_text(
            "⏳ Harga se-Jawa sedang dikumpulkan. Coba lagi beberapa menit lagi."
        )
        return

    keyword = " ".join(context.args or []).strip().lower()
    matches = [item for item in commodities if keyword in item["nama"].lower()]
    exact = [item for item in matches if item["nama"].lower() == keyword]
    if len(exact or matches) == 1:
        await _send_comparison(update, context, (exact or matches)[0]["id"])
        return

    text = "🔎 Pilih komoditas:"
    if not matches:
        text = "❌ Komoditas itu tidak ada di data. Pilih salah satu:"
    await update.message.reply_text(
        text, reply_markup=build_commodity_keyboard(matches or commodities)
    )


async def price_type_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """List the commodities of another price type for /termurah."""
    query = update.callback_query
    if not query or not update.effective_chat:
        return
    await query.answer()

    jenis = (query.data or "").removeprefix("jns:")
    if jenis not in PRICE_TYPES:
        await query.edit_message_text(MENU_EXPIRED)
        return
    commodities = await asyncio.to_thread(get_commodities, jenis)
    label = PRICE_TYPE_LABELS[jenis]
    text = f"🔎 {label}: pilih komoditas"
    if not commodities:
        text = f"⏳ {label} belum terkumpul. Coba lagi nanti."
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text=text,
        reply_markup=build_commodity_keyboard(commodities, jenis),
    )


async def commodity_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Send the comparison for a commodity button."""
    query = update.callback_query
    if not query or not update.effective_chat:
        return
    if rate_limiter.is_limited(str(update.effective_chat.id)):
        await query.answer(MESSAGES["rate_limit"], show_alert=True)
        return
    await query.answer()

    commodity_id = (query.data or "").removeprefix("kom:")
    if not (commodity_id.isascii() and commodity_id.isdigit()):
        await query.edit_message_text(MENU_EXPIRED)
        return
    await _send_comparison(update, context, int(commodity_id))


async def _send_comparison(
    update: Update, context: ContextTypes.DEFAULT_TYPE, commodity_id: int
) -> None:
    """Send the Java-wide summary, with a chart of the user's province."""
    if not update.effective_chat:
        return
    chat_id = update.effective_chat.id
    rows = await asyncio.to_thread(compare_regions, commodity_id)
    if not rows:
        await context.bot.send_message(
            chat_id=chat_id, text="❌ Belum ada harga terbaru untuk komoditas itu."
        )
        return

    user = get_user_by_chat_id(chat_id)
    kode = str(user["kode_daerah"]) if user else ""
    province = kode[:2] if kode in REGIONS else "35"
    await context.bot.send_message(
        chat_id=chat_id,
        text=format_comparison_message(rows, province),
        reply_markup=build_type_keyboard(rows[0].jenis),
    )

    local = [
        {"kode_daerah": row.kode_daerah, "harga": row.harga}
        for row in rows
        if row.kode_daerah.startswith(province)
    ]
    if len(local) < 2:
        return
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.UPLOAD_PHOTO)
    label = PRICE_TYPE_LABELS[rows[0].jenis]
    title = f"{label} {rows[0].komoditas}, {PROVINCES[province]}"
    chart = await asyncio.to_thread(generate_price_chart, title, local)
    if chart:
        await context.bot.send_photo(chat_id=chat_id, photo=chart, caption=title)


async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /stop command."""
    if not update.message or not update.effective_chat:
        return

    set_subscription_status(update.effective_chat.id, False)
    await update.message.reply_text(
        "✅ Anda berhenti berlangganan update otomatis.\n"
        "Gunakan /start kapan saja untuk berlangganan kembali."
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log uncaught errors from Telegram handlers."""
    logger.exception(
        "Unhandled Telegram error. update=%s error=%s", update, context.error
    )
    if context.bot:
        await notify_admin(context.bot, f"⚠️ ERROR pada bot:\n{context.error}")
