"""Main entry point for Botbako Telegram bot."""

from __future__ import annotations

import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.database.operations import has_prices, init_db
from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
)

from config.settings import (
    BROADCAST_TIME,
    COLLECTION_TIME,
    TELEGRAM_BOT_TOKEN,
    TIMEZONE,
    parse_times,
    validate_required_settings,
)
from src.bot.alert_handlers import alarm_callback, alarm_command
from src.bot.broadcast import (
    broadcast_daily_prices,
    collect_prices,
    refresh_web_data,
)
from src.bot.calculator_handlers import hitung_callback, hitung_command
from src.bot.favorite_handlers import favorit_callback, favorit_command
from src.database.backup import backup_database
from src.bot.handlers import (
    atur_callback,
    atur_command,
    cek_callback,
    cek_command,
    naikturun_command,
    commodity_callback,
    daerah_command,
    error_handler,
    help_command,
    peluang_callback,
    peluang_command,
    price_type_callback,
    province_callback,
    region_callback,
    start_command,
    stop_command,
    termurah_command,
)
from src.utils.logger import logger


async def post_init(app: Application) -> None:
    """Setup and start background scheduler after the bot has started."""
    # Set bot commands for autocomplete and menu
    commands = [
        BotCommand("start", "Mulai menggunakan bot"),
        BotCommand("help", "Tampilkan bantuan"),
        BotCommand("cek", "Cek harga komoditas saat ini"),
        BotCommand("naikturun", "Barang yang paling naik dan turun"),
        BotCommand("favorit", "Pilih barang untuk kiriman harian"),
        BotCommand("termurah", "Bandingkan harga antar daerah"),
        BotCommand("peluang", "Cari daerah beli dan jual yang untung"),
        BotCommand("hitung", "Hitung modal, untung, dan harga impas"),
        BotCommand("atur", "Atur ongkos, susut, dan jangkauan"),
        BotCommand("alarm", "Beri tahu kalau harga mencapai batas"),
        BotCommand("daerah", "Pilih atau ganti daerah"),
        BotCommand("stop", "Berhenti menerima update otomatis"),
    ]
    await app.bot.set_my_commands(commands)

    scheduler = AsyncIOScheduler(timezone=TIMEZONE)

    for name, times, job in (
        ("collection", parse_times(COLLECTION_TIME, "COLLECTION_TIME"), collect_prices),
        ("broadcast", parse_times(BROADCAST_TIME), broadcast_daily_prices),
    ):
        for hour, minute in times:
            scheduler.add_job(
                job,
                "cron",
                hour=hour,
                minute=minute,
                args=[app.bot],
                id=f"{name}_{hour:02d}{minute:02d}",
                replace_existing=True,
                misfire_grace_time=3600,
            )

    await refresh_web_data()
    if not await asyncio.to_thread(has_prices):
        logger.info("No stored prices yet; starting first collection")
        scheduler.add_job(collect_prices, args=[app.bot], id="first_collection")

    async def run_backup():
        await asyncio.to_thread(backup_database)

    scheduler.add_job(
        run_backup,
        "cron",
        hour=0,
        minute=0,
        id="daily_backup",
        replace_existing=True,
    )

    scheduler.start()
    logger.info(
        "Scheduler started. Collection at %s, broadcast at %s, backup at 00:00",
        COLLECTION_TIME,
        BROADCAST_TIME,
    )


def build_application() -> Application:
    """Build and configure Telegram application."""
    validate_required_settings()

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("cek", cek_command))
    app.add_handler(CommandHandler("naikturun", naikturun_command))
    app.add_handler(CommandHandler("favorit", favorit_command))
    app.add_handler(CommandHandler("termurah", termurah_command))
    app.add_handler(CommandHandler("peluang", peluang_command))
    app.add_handler(CommandHandler("hitung", hitung_command))
    app.add_handler(CommandHandler("atur", atur_command))
    app.add_handler(CommandHandler("alarm", alarm_command))
    app.add_handler(CommandHandler("daerah", daerah_command))
    app.add_handler(CommandHandler("stop", stop_command))
    app.add_handler(CallbackQueryHandler(province_callback, pattern="^prov:"))
    app.add_handler(CallbackQueryHandler(region_callback, pattern="^region:"))
    app.add_handler(CallbackQueryHandler(cek_callback, pattern="^(cek|nt):"))
    app.add_handler(CallbackQueryHandler(price_type_callback, pattern="^jns:"))
    app.add_handler(CallbackQueryHandler(peluang_callback, pattern="^pel:"))
    app.add_handler(CallbackQueryHandler(hitung_callback, pattern="^(hb|hit):"))
    app.add_handler(CallbackQueryHandler(atur_callback, pattern="^atur:"))
    app.add_handler(CallbackQueryHandler(favorit_callback, pattern="^fav:"))
    app.add_handler(CallbackQueryHandler(alarm_callback, pattern="^al:"))
    app.add_handler(CallbackQueryHandler(commodity_callback, pattern="^kom:"))

    app.add_error_handler(error_handler)
    return app


def main() -> None:
    """Start the bot in polling mode."""
    logger.info("Initializing database...")
    init_db()

    logger.info("Starting Telegram bot...")
    app = build_application()

    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
