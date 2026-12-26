"""Telegram handlers for /hitung."""

from __future__ import annotations

import asyncio

from telegram import Update
from telegram.ext import ContextTypes

from config.constants import MESSAGES
from src.bot.handlers import MENU_EXPIRED, edit_message, rate_limiter, user_region
from src.bot.keyboards import build_calculator_keyboard
from src.database.operations import get_commodity
from src.services.calculator import decode, parse_calculation
from src.services.preferences import load_preferences
from src.utils.formatters import format_calculation_message, format_calculator_usage


async def hitung_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /hitung: calculate profit from typed numbers."""
    if not update.message or not update.effective_chat:
        return
    chat_id = update.effective_chat.id
    if rate_limiter.is_limited(str(chat_id)):
        await update.message.reply_text(MESSAGES["rate_limit"])
        return

    prefs = await asyncio.to_thread(load_preferences, chat_id, user_region(chat_id))
    if not context.args:
        await update.message.reply_text(format_calculator_usage(prefs))
        return
    try:
        calc = parse_calculation(" ".join(context.args), prefs.ongkos, prefs.susut)
    except ValueError as exc:
        usage = format_calculator_usage(prefs)
        await update.message.reply_text(f"❌ {exc}\n\n{usage}")
        return
    await update.message.reply_text(
        format_calculation_message(calc, None),
        reply_markup=build_calculator_keyboard(calc),
    )


async def hitung_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Open the calculator from /peluang, or change a number in it."""
    query = update.callback_query
    if not query or not update.effective_chat:
        return
    await query.answer()

    action, _, data = (query.data or "").partition(":")
    calc = decode(data)
    if not calc:
        await query.edit_message_text(MENU_EXPIRED)
        return
    commodity = await asyncio.to_thread(get_commodity, calc.commodity_id)
    text = format_calculation_message(calc, commodity)
    markup = build_calculator_keyboard(calc)
    if action == "hb":  # keep the /peluang list
        await context.bot.send_message(
            chat_id=update.effective_chat.id, text=text, reply_markup=markup
        )
    else:
        await edit_message(query, text, markup)
