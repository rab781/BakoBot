"""Tests for /hitung."""

import asyncio
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.bot import calculator_handlers, handlers
from src.database import backup, operations
from src.scraper.sp2kp import PriceRecord
from src.services import opportunity
from src.services.calculator import Calculation, decode, parse_calculation


@pytest.fixture
def chat(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(operations, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(backup, "DATABASE_FULL_PATH", path)
    monkeypatch.setattr(handlers.rate_limiter, "max_requests", 1000)
    monkeypatch.setattr(opportunity, "today_local", lambda: date(2026, 12, 26))
    operations.init_db()
    update = MagicMock()
    update.effective_chat.id = 1
    update.message.reply_text = AsyncMock()
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    return update, MagicMock(args=[], bot=AsyncMock())


def command(chat, text=""):
    chat[1].args = text.split()
    asyncio.run(calculator_handlers.hitung_command(*chat))
    return chat[0].message.reply_text.call_args


def tap(chat, data):
    chat[0].callback_query.data = data
    asyncio.run(calculator_handlers.hitung_callback(*chat))


def buttons(call):
    rows = call.kwargs["reply_markup"].inline_keyboard
    return {button.text: button.callback_data for row in rows for button in row}


def test_matches_design_example():
    calc = Calculation(42000, 50000, 100, 1500, 5)
    assert (calc.modal, round(calc.untung), round(calc.persen, 1)) == (43500, 4000, 9.2)
    assert calc.impas == 45790


@pytest.mark.parametrize("susut", [0, 5, 7.5, 12.25, 90])
@pytest.mark.parametrize("beli", [1, 9500, 43210, 999999])
def test_break_even_is_the_lowest_price_without_loss(beli, susut):
    impas = Calculation(beli, 1, 1, 0, susut).impas
    assert Calculation(beli, impas, 1, 0, susut).untung >= -1e-6
    assert Calculation(beli, impas - 1, 1, 0, susut).untung < 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("30000 45000 100", (30000, 45000, 100, 3000, 5)),
        ("Rp30.000 Rp 45.000 1.000kg", (30000, 45000, 1000, 3000, 5)),
        ("30000 45000 100 0", (30000, 45000, 100, 0, 5)),
        ("30000 45000 100 kg 2000 7,5%", (30000, 45000, 100, 2000, 7.5)),
    ],
)
def test_parse(text, expected):
    assert parse_calculation(text, 3000, 5.0) == Calculation(*expected)


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("30000 45000", "Isi harga beli"),
        ("1 2 3 4 5 6", "Isi harga beli"),
        ("abc 45000 100", "Harga beli “abc”"),
        ("30000 -5 100", "Harga jual “-5”"),
        ("30000 45000 0", "Jumlah “0”"),
        ("30000 45000 1,5", "Jumlah “1,5”"),
        ("30000 45000 100 9999999", "Ongkos “9999999”"),
        ("30000 45000 100 0 95", "Susut “95”"),
    ],
)
def test_explains_what_is_wrong(chat, text, problem):
    reply = command(chat, text).args[0]
    assert problem in reply and "/hitung 30000 45000 100" in reply


def test_command_shows_result_and_uses_saved_costs(chat):
    assert "masih contoh" in command(chat).args[0]
    operations.update_user_settings(1, ongkos=1500, susut_persen=5)
    text = command(chat, "42000 50000 100").args[0]
    assert "Modal: Rp 4.350.000" in text
    assert "Untung bersih: Rp 400.000 (9,2% dari modal)" in text
    assert "Harga jual impas: Rp 45.790/kg" in text
    assert "/hitung 42000 50000 100 1500 5" in text


def test_loss_is_called_a_loss(chat):
    text = command(chat, "42000 40000 10 0 0").args[0]
    assert "Rugi bersih: Rp 20.000" in text and "Per kg: −Rp 2.000" in text


def test_buttons_change_prices_and_quantity(chat):
    markup = buttons(command(chat, "42000 50000 100 1500 7,5"))
    assert "✓ 100" in markup
    tap(chat, markup["Beli −500"])
    call = chat[0].callback_query.edit_message_text.call_args
    assert "Beli Rp 41.500, jual Rp 50.000" in call.args[0]
    assert "susut 7,5%" in call.args[0]
    tap(chat, buttons(call)["1.000"])
    text = chat[0].callback_query.edit_message_text.call_args.args[0]
    assert "Beli Rp 41.500" in text and "Jumlah 1.000 kg" in text


def test_price_buttons_never_reach_zero(chat):
    assert "Beli −100" not in buttons(command(chat, "100 200 10"))
    assert "Jual +500" not in buttons(command(chat, "100 1000000 10"))


def test_largest_values_fit_in_a_button():
    calc = Calculation(
        1000000, 1000000, 1000000, 1000000, 12.25, 4000016, "3509", "3578"
    )
    assert len(f"hit:{calc.encode()}".encode()) <= 64
    assert decode(calc.encode()) == calc


def test_rejects_invalid_buttons(chat):
    for data in ("hit:", "hit:x", "hit:0:9999::1:1:1:1:5", "hit:0:::0:1:1:1:5"):
        tap(chat, data)
        reply = chat[0].callback_query.edit_message_text.call_args.args[0]
        assert "kedaluwarsa" in reply


def test_opens_from_opportunity_with_its_prices(chat):
    operations.upsert_user_region(1, "3509")
    for jenis, cid, kode, harga in (
        ("produsen", 4000016, "3509", 40000),
        ("grosir", 3000016, "3578", 60000),
    ):
        name = "Cabai Rawit Merah"
        row = PriceRecord(cid, name, "kg", kode, "2026-12-23", harga, jenis)
        operations.save_prices([row])
    asyncio.run(handlers.peluang_command(*chat))
    data = buttons(chat[0].message.reply_text.call_args)["🧮 1"]
    tap(chat, data)

    chat[0].callback_query.edit_message_text.assert_not_called()
    call = chat[1].bot.send_message.call_args
    text = call.kwargs["text"]
    assert "Cabai Rawit Merah\nKab. Jember → Kota Surabaya" in text
    assert "Beli Rp 40.000, jual Rp 60.000" in text and "pantauan" in text
    tap(chat, buttons(call)["Jual −500"])
    text = chat[0].callback_query.edit_message_text.call_args.args[0]
    assert "jual Rp 59.500" in text and "Kab. Jember" in text
