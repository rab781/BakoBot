"""Tests for broker settings and /peluang."""

import asyncio
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from telegram.error import BadRequest

from src.bot import handlers
from src.bot.keyboards import build_settings_keyboard
from src.database import backup, operations
from src.scraper.sp2kp import PriceRecord
from src.services import opportunity, preferences
from src.utils.formatters import format_opportunity_message

JATIM = {"35"}


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(operations, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(opportunity, "today_local", lambda: date(2026, 12, 26))
    operations.init_db()
    return path


@pytest.fixture
def chat(db, monkeypatch):
    monkeypatch.setattr(handlers.rate_limiter, "max_requests", 1000)
    operations.upsert_user_region(1, "3509")
    update = MagicMock()
    update.effective_chat.id = 1
    update.message.reply_text = AsyncMock()
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    return update, MagicMock(args=[], bot=AsyncMock())


def save(jenis, prices, tanggal="2026-12-23", nama="Cabai Rawit Merah", cid=16):
    offset = {"eceran": 0, "grosir": 3_000_000, "produsen": 4_000_000}[jenis]
    operations.save_prices(
        [
            PriceRecord(offset + cid, nama, "kg", kode, tanggal, harga, jenis)
            for kode, harga in prices.items()
        ]
    )


def find(provinsi=JATIM, ongkos=1500, susut=5, mode="bi"):
    return opportunity.find_opportunities(mode, set(provinsi), ongkos, susut)


def test_net_profit_matches_design_example():
    untung, persen = opportunity.net_profit(42000, 50000, 1500, 5)
    assert untung == pytest.approx(4000)
    assert persen == pytest.approx(9.195, abs=0.001)


def test_buys_cheapest_producer_and_sells_highest_wholesale(db):
    save("produsen", {"3509": 42000, "3526": 45000})
    save("grosir", {"3578": 50000, "3571": 47000})
    save("eceran", {"3501": 10000, "3502": 90000})  # must not be mixed in
    (item,) = find().peluang
    assert (item.beli.kode_daerah, item.beli.harga) == ("3509", 42000)
    assert (item.jual.kode_daerah, item.jual.harga) == ("3578", 50000)
    assert round(item.untung) == 4000


def test_only_uses_provinces_within_reach(db):
    save("produsen", {"3509": 42000, "3204": 30000})
    save("grosir", {"3578": 50000, "3273": 55000})
    assert find().peluang[0].beli.kode_daerah == "3509"
    assert find({"32", "35"}).peluang[0].beli.kode_daerah == "3204"
    assert find({"31"}).dibandingkan == 0


def test_uses_newest_price_of_each_region(db):
    # Real case: BI repeated a producer price for a month, then it doubled.
    for day in ("2026-11-25", "2026-12-10", "2026-12-24"):
        save("produsen", {"3505": 20000}, day)
    save("produsen", {"3505": 45000}, "2026-12-25")
    save("grosir", {"3572": 67500}, "2026-12-24")
    (item,) = find().peluang
    assert (item.beli.harga, item.beli.tanggal) == (45000, "2026-12-25")
    assert not item.lama


def test_ignores_prices_more_than_a_week_apart(db):
    save("produsen", {"3509": 42000}, "2026-12-14")
    save("grosir", {"3578": 50000}, "2026-12-23")
    assert find().dibandingkan == 0


def test_prefers_and_ranks_recently_changed_prices(db):
    for day in ("2026-11-25", "2026-12-23"):
        save("produsen", {"3509": 30000}, day)
        save("produsen", {"3509": 10000}, day, nama="Bawang Merah", cid=11)
    save("produsen", {"3526": 40000}, "2026-12-23")
    save("grosir", {"3578": 50000})
    save("grosir", {"3578": 40000}, nama="Bawang Merah", cid=11)
    first, second = find().peluang
    assert (first.beli.kode_daerah, first.lama) == ("3526", False)
    assert (second.komoditas, second.lama) == ("Bawang Merah", True)
    assert second.beli.sejak == "2026-11-25"
    prefs = preferences.Preferences(1500, 5.0, frozenset(JATIM), False)
    text = format_opportunity_message("bi", find(), prefs)
    assert "tetap sejak 25-11-2026" in text and "Tanyakan harga terbaru" in text


def test_outliers_are_reported_but_not_ranked(db):
    save("produsen", {"3509": 42000, "3526": 43000, "3510": 5000})
    save("grosir", {"3578": 50000})
    result = find()
    assert result.peluang[0].beli.harga == 42000
    assert [quote.kode_daerah for quote in result.janggal] == ["3510"]


def test_ranks_at_most_five_by_percentage(db):
    for number in range(1, 8):
        save("produsen", {"3509": 10000}, nama=f"Barang {number}", cid=number)
        save(
            "grosir",
            {"3578": 12000 + number * 100},
            nama=f"Barang {number}",
            cid=number,
        )
    result = find(ongkos=0, susut=0)
    names = [item.komoditas for item in result.peluang]
    assert names == [f"Barang {number}" for number in (7, 6, 5, 4, 3)]
    assert result.dibandingkan == 7


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1500", 1500), ("1.500", 1500), ("Rp 1.500", 1500), ("0", 0)]
    + [(bad, None) for bad in ("", "-5", "1,5", "abc", "9999999", "1.50", "²")],
)
def test_parse_ongkos(text, expected):
    assert preferences.parse_ongkos(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("5", 5), ("7,5", 7.5), ("7.5%", 7.5), ("0", 0)]
    + [(bad, None) for bad in ("", "-1", "100", "95", "nan", "5 6")],
)
def test_parse_susut(text, expected):
    assert preferences.parse_susut(text) == expected


def test_peluang_command_shows_profit_estimate_and_source(chat):
    update, context = chat
    save("produsen", {"3509": 42000})
    save("grosir", {"3578": 50000})
    operations.update_user_settings(1, ongkos=1500, susut_persen=5)
    asyncio.run(handlers.peluang_command(update, context))
    text = update.message.reply_text.call_args.args[0]
    for part in (
        "Beli Kab. Jember: Rp 42.000",
        "Jual Kota Surabaya: Rp 50.000",
        "± Rp 4.000/kg (9,2% dari modal)",
        "data 23-12-2026",
        "Estimasi",
        "Bank Indonesia",
    ):
        assert part in text
    assert "contoh" not in text


def test_peluang_says_when_nothing_is_profitable(chat):
    update, context = chat
    save("produsen", {"3509": 49000})
    save("grosir", {"3578": 50000})
    asyncio.run(handlers.peluang_command(update, context))
    text = update.message.reply_text.call_args.args[0]
    assert "Tidak ada yang untung dari 1 komoditas" in text
    assert "contoh" in text  # costs were never set


def test_peluang_needs_a_region(chat):
    update, context = chat
    update.effective_chat.id = 2
    asyncio.run(handlers.peluang_command(update, context))
    assert "belum memilih daerah" in update.message.reply_text.call_args.args[0]


def test_peluang_mode_button(chat):
    update, context = chat
    save("eceran", {"3509": 42000, "3578": 60000})
    query = update.callback_query
    query.data = "pel:eceran"
    asyncio.run(handlers.peluang_callback(update, context))
    assert "SP2KP" in query.edit_message_text.call_args.args[0]
    query.edit_message_text.side_effect = BadRequest("Message is not modified")
    asyncio.run(handlers.peluang_callback(update, context))


def test_settings_buttons_and_text(chat):
    update, context = chat
    query = update.callback_query
    for data in ("atur:p:33", "atur:o:1000", "atur:s:10", "atur:o:7", "atur:p:99"):
        query.data = data
        asyncio.run(handlers.atur_callback(update, context))
    prefs = preferences.load_preferences(1, "3509")
    assert (prefs.ongkos, prefs.susut, prefs.provinsi) == (1000, 10, {"33", "35"})

    context.args = ["ongkos", "1.750"]
    asyncio.run(handlers.atur_command(update, context))
    context.args = ["susut", "0"]
    asyncio.run(handlers.atur_command(update, context))
    prefs = preferences.load_preferences(1, "3509")
    assert (prefs.ongkos, prefs.susut, prefs.biaya_contoh) == (1750, 0, False)

    context.args = ["ongkos", "murah"]
    asyncio.run(handlers.atur_command(update, context))
    assert "belum bisa dibaca" in update.message.reply_text.call_args.args[0]


def test_last_province_cannot_be_removed(chat):
    update, context = chat
    update.callback_query.data = "atur:p:35"
    asyncio.run(handlers.atur_callback(update, context))
    assert update.callback_query.answer.call_args.kwargs["show_alert"] is True
    assert preferences.load_preferences(1, "3509").provinsi == {"35"}


def test_longest_message_and_buttons_fit_telegram(db):
    prefs = preferences.Preferences(3000, 5.0, frozenset({"35"}), True)
    name = "Minyak Goreng Kemasan Bermerk 1"
    quote = opportunity.Quote(name, "3526", 100000, "2026-12-23", "2026-11-23")
    item = opportunity.Opportunity(name, "kg", quote, quote, 100000, 100)
    result = opportunity.OpportunityResult([item] * 5, [quote] * 40, 20)
    assert len(format_opportunity_message("bi", result, prefs)) < 4096
    for line in build_settings_keyboard(prefs).inline_keyboard:
        assert all(len(button.callback_data) <= 64 for button in line)


def test_new_prices_are_not_judged_by_outdated_ones(db):
    old = {f"33{number:02d}": 20000 for number in range(1, 11)}
    for day in ("2026-11-25", "2026-12-23"):
        save("produsen", old, day)
    save("produsen", dict.fromkeys(("3505", "3506", "3507", "3509", "3510"), 45000))
    save("grosir", {"3578": 67500})
    result = find()
    assert result.peluang[0].beli.harga == 45000
    assert result.janggal == []
