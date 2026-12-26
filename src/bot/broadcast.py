"""Daily broadcast service."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import timedelta
from typing import Any

from telegram import Bot
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError

from config.regions import REGIONS
from config.settings import BROADCAST_SEND_DELAY
from src.bot.admin import notify_admin
from src.database.operations import (
    get_all_subscribed_users,
    set_subscription_status,
    get_broadcast_fingerprint,
    get_favorites,
    mark_alerts,
    set_broadcast_fingerprint,
)
from src.services.alerts import due_alerts
from src.services.collector import (
    RECENT_WORKDAYS,
    CollectionResult,
    collect_all,
    collect_bi,
    recent_workdays,
)
from src.services.digest import (
    build_digest,
    fingerprint,
    has_new_data,
    load_region_prices,
)
from src.services.web_export import export_web_data
from src.utils.formatters import (
    format_alert_message,
    format_digest_message,
    split_long_message,
)
from src.utils.logger import logger


def group_users_by_region(
    users: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Group subscribed users by selected region."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for user in users:
        kode_daerah = str(user.get("kode_daerah") or "")
        if kode_daerah:
            grouped[kode_daerah].append(user)
    return dict(grouped)


async def _send_chunk(bot: Bot, chat_id: int, text: str) -> None:
    """Send one message, waiting once if Telegram asks to slow down."""
    try:
        await bot.send_message(chat_id=chat_id, text=text)
    except RetryAfter as exc:
        wait = exc.retry_after
        seconds = wait.total_seconds() if isinstance(wait, timedelta) else wait
        logger.warning("Telegram rate limit; waiting %s second(s)", seconds)
        await asyncio.sleep(seconds + 1)
        await bot.send_message(chat_id=chat_id, text=text)


async def send_price_message(
    bot: Bot,
    chat_id: int,
    message: str,
) -> bool:
    """Send a possibly long price message to one chat."""
    try:
        for chunk in split_long_message(message):
            await _send_chunk(bot, chat_id, chunk)
            await asyncio.sleep(BROADCAST_SEND_DELAY)
        return True
    except (Forbidden, BadRequest) as exc:
        # BadRequest also covers problems with our own message, not just dead chats.
        if isinstance(exc, BadRequest) and "chat not found" not in str(exc).lower():
            logger.exception("Message rejected for chat_id=%s", chat_id)
            return False
        logger.warning("User chat_id=%s unavailable; unsubscribing", chat_id)
        set_subscription_status(chat_id, False)
        return False
    except TelegramError:
        logger.exception("Telegram error while sending to chat_id=%s", chat_id)
        return False


async def broadcast_daily_prices(bot: Bot) -> dict[str, int]:
    """Send stored prices to subscribers, only when they changed since last time."""
    users = await asyncio.to_thread(get_all_subscribed_users)
    grouped_users = group_users_by_region(users)
    summary = {"users": len(users), "success": 0, "failed": 0, "unchanged": 0}
    logger.info("Starting broadcast for %s user(s)", len(users))

    for kode_daerah, region_users in grouped_users.items():
        prices = await asyncio.to_thread(load_region_prices, kode_daerah)
        if not any(prices.values()):
            logger.warning("No stored prices to broadcast for %s", kode_daerah)
            summary["unchanged"] += len(region_users)
            continue

        current = fingerprint(prices)
        for user in region_users:
            chat_id = int(user["chat_id"])
            favorites = get_favorites(chat_id)
            previous = get_broadcast_fingerprint(chat_id)
            sections = build_digest(prices, favorites)
            has_prices = any(section.tanggal for section in sections)
            if not has_prices or not has_new_data(previous, current, favorites):
                summary["unchanged"] += 1
                continue
            message = format_digest_message(kode_daerah, sections)
            if await send_price_message(bot, chat_id, message):
                set_broadcast_fingerprint(chat_id, current)
                summary["success"] += 1
            else:
                summary["failed"] += 1

    logger.info("Broadcast finished: %s", summary)
    if summary["success"] or summary["failed"]:
        await notify_admin(
            bot,
            "📣 Broadcast selesai\n"
            f"Berhasil: {summary['success']}\n"
            f"Gagal: {summary['failed']}\n"
            f"Tidak ada data baru: {summary['unchanged']}",
        )
    return summary


def format_collection_failure(result: CollectionResult) -> str:
    """Tell the admin what failed and why."""
    names = []
    for item in result.failed:
        jenis, _, kode = item.rpartition(":")
        names.append(f"{REGIONS[kode]} {jenis}".strip())
    shown = ", ".join(names[:5]) + (f" (+{len(names) - 5})" if len(names) > 5 else "")
    reason = next(iter(result.failed.values()))[:300]
    status = "dihentikan, sumber bermasalah" if result.aborted else "tidak lengkap"
    return (
        f"⚠️ Pengambilan harga {result.source} {status}\n"
        f"Gagal: {len(names)} data daerah ({shown})\n"
        f"Penyebab: {reason}\n"
        "Bot tetap memakai data terakhir yang tersimpan."
    )


async def send_alerts(bot: Bot) -> int:
    """Send alerts that became true; unsent ones are tried again next time."""
    sent = 0
    for chat_id, alerts in (await asyncio.to_thread(due_alerts)).items():
        if await send_price_message(bot, chat_id, format_alert_message(alerts)):
            mark_alerts([alert["id"] for alert in alerts], True)
            sent += len(alerts)
    logger.info("Price alerts sent: %s", sent)
    return sent


async def refresh_web_data() -> None:
    """Rewrite the web data; a failure here must not stop the bot."""
    try:
        await asyncio.to_thread(export_web_data)
    except Exception:
        logger.exception("Failed to write web data")


async def collect_prices(
    bot: Bot, workdays: int = RECENT_WORKDAYS
) -> list[CollectionResult]:
    """Collect recent prices, refresh the web data and report failures."""
    days = recent_workdays(workdays)
    results = []
    for collect in (collect_all, collect_bi):
        result = await asyncio.to_thread(collect, days)
        await refresh_web_data()
        if result.failed:
            await notify_admin(bot, format_collection_failure(result))
        results.append(result)
    try:
        await send_alerts(bot)
    except Exception:
        logger.exception("Failed to process price alerts")
    return results
