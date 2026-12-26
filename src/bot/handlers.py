"""Telegram command and callback handlers."""

from __future__ import annotations

import asyncio
from html import escape

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import ContextTypes

from config.constants import DAERAH_LIST, MESSAGES
from config.settings import USER_COMMAND_RATE_LIMIT, USER_COMMAND_RATE_PERIOD
from src.bot.admin import notify_admin
from src.bot.keyboards import build_region_keyboard
from src.database.operations import (
    get_user_by_chat_id,
    set_subscription_status,
    upsert_user_region,
    get_latest_prices_for_commodity,
)
from src.scraper.siskaperbapo import scrape_harga
from src.utils.formatters import format_harga_message, split_long_message
from src.utils.logger import logger
from src.utils.rate_limiter import RateLimiter
from src.utils.visualizer import generate_price_chart

MAX_COMMODITY_SUGGESTIONS = 20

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
            "📍 Silakan pilih daerah Anda:",
            reply_markup=build_region_keyboard(),
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    if update.message:
        await update.message.reply_text(MESSAGES["help"])


async def daerah_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /daerah command and show region selection."""
    if update.message:
        await update.message.reply_text(
            "📍 Pilih daerah baru Anda:",
            reply_markup=build_region_keyboard(),
        )


async def region_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Save selected region from inline keyboard callback."""
    query = update.callback_query
    if not query:
        return

    await query.answer()

    data = query.data or ""
    kode_daerah = data.replace("region:", "", 1)

    if kode_daerah not in DAERAH_LIST:
        await query.edit_message_text(
            "❌ Daerah tidak valid. Silakan coba lagi dengan /daerah."
        )
        return

    user = update.effective_user
    full_name = user.full_name if user else None
    username = user.username if user else None
    message_chat = getattr(query.message, "chat", None)
    chat_id = getattr(message_chat, "id", None) or query.from_user.id

    if chat_id is None:
        await query.edit_message_text(MESSAGES["error"])
        return

    upsert_user_region(
        chat_id=chat_id,
        kode_daerah=kode_daerah,
        username=username,
        full_name=full_name,
    )

    await query.edit_message_text(
        f"✅ Daerah berhasil disimpan: {DAERAH_LIST[kode_daerah]}\n\n"
        "Gunakan /cek untuk melihat harga komoditas saat ini."
    )


async def cek_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /cek command and send latest commodity prices."""
    if not update.message:
        return

    chat_id = update.effective_chat.id if update.effective_chat else None
    if chat_id is None:
        await update.message.reply_text(MESSAGES["error"])
        return

    if rate_limiter.is_limited(str(chat_id)):
        await update.message.reply_text(
            MESSAGES.get(
                "rate_limit", "⏱️ Terlalu banyak permintaan. Mohon tunggu sebentar."
            )
        )
        return

    user = get_user_by_chat_id(chat_id)
    if not user or not user.get("kode_daerah"):
        await update.message.reply_text(
            "❌ Anda belum memilih daerah. Gunakan /start atau /daerah terlebih dahulu."
        )
        return

    kode_daerah = str(user["kode_daerah"])

    loading_message = await update.message.reply_text(MESSAGES["loading"])

    # Show typing action while scraping
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    records = await asyncio.to_thread(scrape_harga, kode_daerah)
    message = format_harga_message(kode_daerah, records)

    try:
        await loading_message.delete()
    except Exception:
        logger.debug("Failed deleting loading message", exc_info=True)

    for chunk in split_long_message(message):
        await update.message.reply_text(chunk)


async def termurah_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /termurah command."""
    if not update.message or not update.effective_user:
        return

    user_id = update.effective_user.id
    if rate_limiter.is_limited(str(user_id)):
        await update.message.reply_text(
            MESSAGES.get(
                "rate_limit", "⏱️ Terlalu banyak permintaan. Mohon tunggu sebentar."
            )
        )
        return

    if not context.args:
        await update.message.reply_text(
            "❌ *Format salah.*\n\n"
            "Gunakan: `/termurah <nama_komoditas>`\n"
            "Contoh: `/termurah beras premium`",
            parse_mode="Markdown",
        )
        return

    komoditas = " ".join(context.args).lower()
    if len(komoditas) > 50:
        await update.message.reply_text(
            "❌ Nama komoditas terlalu panjang (maksimal 50 karakter)."
        )
        return

    loading_msg = await update.message.reply_text(
        "⏳ Sedang mencari harga lintas daerah dan menggambar grafik..."
    )

    # Show photo upload action while finding prices and generating chart
    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action=ChatAction.UPLOAD_PHOTO
    )

    try:
        data = await asyncio.to_thread(get_latest_prices_for_commodity, komoditas)

        if not data:
            await loading_msg.edit_text(
                f"❌ Data untuk komoditas <b>{escape(komoditas.upper())}</b> "
                "tidak ditemukan.\n"
                "Pastikan ejaannya benar (contoh: beras premium, cabai rawit).",
                parse_mode="HTML",
            )
            return

        # "beras" matches several commodities; one chart must compare only one.
        names = sorted({row["komoditas"] for row in data})
        exact = [name for name in names if name.lower() == komoditas]
        if len(names) > 1 and not exact:
            shown = names[:MAX_COMMODITY_SUGGESTIONS]
            choices = "\n".join(f"/termurah {name.lower()}" for name in shown)
            hidden = len(names) - len(shown)
            more = f"\n…dan {hidden} lainnya." if hidden else ""
            await loading_msg.edit_text(
                f"🔎 Ada {len(names)} komoditas yang cocok. "
                f"Kirim salah satu:\n\n{choices}{more}"
            )
            return

        selected = exact[0] if exact else names[0]
        data = [row for row in data if row["komoditas"] == selected]
        chart = await asyncio.to_thread(generate_price_chart, selected, data)

        if not chart:
            await loading_msg.edit_text("❌ Terjadi kesalahan saat me-render grafik.")
            return

        # Send photo
        await update.message.reply_photo(
            photo=chart,
            caption=f"📊 Peta Harga Lintas Daerah: <b>{escape(selected.upper())}</b>"
            f"\n\nMenampilkan {len(data)} daerah.",
            parse_mode="HTML",
        )

        await loading_msg.delete()

    except Exception:
        logger.exception("Error in termurah_command")
        await loading_msg.edit_text(MESSAGES["error"])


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
