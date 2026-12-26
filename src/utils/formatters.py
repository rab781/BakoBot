"""Formatting helpers for Telegram messages."""

from __future__ import annotations

from datetime import date
from statistics import median
from typing import Any

from config.constants import (
    DATA_SOURCES,
    DEFAULT_COMMODITY_EMOJI,
    KOMODITAS_EMOJI_MAP,
    PRICE_TYPE_LABELS,
    SAFE_TELEGRAM_MESSAGE_LIMIT,
)
from config.bi_regions import BI_REGIONS
from config.regions import PROVINCES, REGIONS
from config.settings import WEB_URL
from src.services.alerts import MAX_ALERTS
from src.services.analytics import PriceChange, is_outlier, top_movers
from src.services.calculator import Calculation
from src.services.digest import DigestSection
from src.services.opportunity import MODES, OpportunityResult
from src.services.preferences import Preferences


def get_emoji_for_commodity(name: str) -> str:
    """Return matching emoji for a commodity name."""
    lowered = name.lower()
    for keyword, emoji in KOMODITAS_EMOJI_MAP.items():
        if keyword in lowered:
            return emoji
    return DEFAULT_COMMODITY_EMOJI


def format_rupiah(value: int) -> str:
    """Format an integer as rupiah."""
    return f"Rp {value:,}".replace(",", ".")


def format_date(iso_date: str) -> str:
    """Format an ISO date as DD-MM-YYYY."""
    return date.fromisoformat(iso_date).strftime("%d-%m-%Y")


def format_change(change: PriceChange) -> str:
    """Describe a price change, never presenting missing data as 0%."""
    if change.persen is None or change.selisih is None:
        return "belum ada pembanding"
    if change.selisih == 0:
        return "➖ tetap"
    icon = "🔺 +" if change.selisih > 0 else "🔻 −"
    amount = f"{abs(change.selisih):,}".replace(",", ".")
    percent = f"{abs(change.persen):.1f}".replace(".", ",")
    return f"{icon}{amount} ({percent}%)"


def format_harga_message(kode_daerah: str, changes: list[PriceChange]) -> str:
    """Format the latest prices of a region."""
    newest = max(change.tanggal for change in changes)
    jenis = changes[0].jenis
    label = PRICE_TYPE_LABELS[jenis]
    lines = [f"💰 {label} {REGIONS[kode_daerah]}, data {format_date(newest)}", ""]
    for change in changes:
        stale = ""
        if change.tanggal != newest:
            stale = f" ({format_date(change.tanggal)})"
        lines.append(
            f"{get_emoji_for_commodity(change.komoditas)} {change.komoditas}{stale}\n"
            f"      {format_rupiah(change.harga)}/{change.satuan}  "
            f"{format_change(change)}"
        )

    compared = {c.tanggal_lama for c in changes if c.tanggal_lama}
    lines.append("")
    if compared:
        lines.append(f"Dibanding data {format_date(max(compared))}")
    lines.append(f"Sumber: {DATA_SOURCES[jenis]}. Harga pantauan, bukan harga tawar.")
    return "\n".join(lines)


def _price_lines(
    change: PriceChange, newest: str, usual: str | None, prefix: str = ""
) -> list[str]:
    """Describe one price, naming its dates when they differ from the heading."""
    emoji = get_emoji_for_commodity(change.komoditas)
    lines = [
        f"{prefix}{emoji} {change.komoditas}",
        f"      {format_rupiah(change.harga)}/{change.satuan}  {format_change(change)}",
    ]
    if change.tanggal_lama and (change.tanggal, change.tanggal_lama) != (newest, usual):
        lines.append(
            f"      (data {format_date(change.tanggal)} dibanding "
            f"{format_date(change.tanggal_lama)})"
        )
    elif change.tanggal != newest:
        lines.append(f"      (data {format_date(change.tanggal)})")
    return lines


def format_digest_message(
    kode_daerah: str, sections: list[DigestSection], movers: bool = True
) -> str:
    """Format favourites, and the other large movements when asked for."""
    lines = [f"{'🌅 Kabar harga' if movers else '⭐ Favorit'} {REGIONS[kode_daerah]}"]
    for section in sections:
        heading = PRICE_TYPE_LABELS[section.jenis]
        if section.tanggal:
            heading += f", data {format_date(section.tanggal)}"
        if section.tanggal_lama:
            heading += f" dibanding {format_date(section.tanggal_lama)}"
        lines += ["", heading]
        for change in section.favorit:
            lines += _price_lines(change, section.tanggal, section.tanggal_lama, "⭐ ")
        if section.kosong:
            lines.append(f"Tidak ada harga di daerah ini: {', '.join(section.kosong)}")
        if movers:
            has_favorites = bool(section.favorit or section.kosong)
            title = "Paling bergerak" + (" lainnya" if has_favorites else "")
            lines.append(title + (":" if section.bergerak else ": tidak ada"))
            for change in section.bergerak:
                lines += _price_lines(change, section.tanggal, section.tanggal_lama)
    sources = dict.fromkeys(DATA_SOURCES[section.jenis] for section in sections)
    lines += ["", f"Sumber: {', '.join(sources)}. Harga pantauan, bukan harga tawar."]
    if movers:
        lines.append("Semua harga: /cek. Pilih barang untuk kiriman ini: /favorit")
    return "\n".join(lines)


def format_movers_message(kode_daerah: str, changes: list[PriceChange]) -> str:
    """List the commodities that rose and fell most in a region."""
    jenis = changes[0].jenis
    newest = max(change.tanggal for change in changes)
    compared = [change for change in changes if change.tanggal_lama]
    title = f"📈 Naik turun {PRICE_TYPE_LABELS[jenis].lower()} {REGIONS[kode_daerah]}"
    source = f"Sumber: {DATA_SOURCES[jenis]}. Harga pantauan, bukan harga tawar."
    if not compared:
        return "\n".join(
            [title, "", f"Data {format_date(newest)} belum ada pembandingnya.", source]
        )

    usual = max(change.tanggal_lama or "" for change in compared)
    lines = [title, f"Data {format_date(newest)} dibanding {format_date(usual)}", ""]
    rising, falling = top_movers(changes)
    sections = [("Paling naik:", rising), ("Paling turun:", falling)]
    if not rising and not falling:
        sections = []
        lines.append("Tidak ada harga yang berubah di antara kedua tanggal itu.")
        if jenis != "eceran":
            lines.append(
                "Harga dari BI tidak berubah tiap hari. Coba periode lebih panjang."
            )
        lines.append("")
    for heading, items in sections:
        lines.append(heading if items else f"{heading} tidak ada")
        for number, item in enumerate(items, 1):
            lines += _price_lines(item, newest, usual, f"{number}. ")
        lines.append("")

    steady = sum(change.selisih == 0 for change in compared)
    summary = f"{steady} dari {len(changes)} komoditas tetap"
    if len(compared) < len(changes):
        summary += f", {len(changes) - len(compared)} belum ada pembanding"
    return "\n".join([*lines, summary + ".", source])


def format_no_bi_data(kode_daerah: str, jenis: str) -> str:
    """Explain a missing BI price and name the covered regions nearby."""
    label = PRICE_TYPE_LABELS[jenis]
    province = kode_daerah[:2]
    if kode_daerah in BI_REGIONS[jenis]:
        return f"⏳ {label} {REGIONS[kode_daerah]} belum tersedia dalam 30 hari ini."
    nearby = [REGIONS[kode] for kode in BI_REGIONS[jenis] if kode[:2] == province]
    lines = [
        f"❌ Bank Indonesia tidak memantau {label.lower()} {REGIONS[kode_daerah]}."
    ]
    if nearby:
        lines += ["", f"Yang ada di {PROVINCES[province]}: {', '.join(nearby)}."]
    lines += ["", "Bandingkan antar daerah lewat /termurah."]
    return "\n".join(lines)


def format_comparison_message(rows: list[PriceChange], kode_provinsi: str) -> str:
    """Summarise the cheapest and most expensive regions of a commodity."""
    prices = [row.harga for row in rows]

    def lines(items: list[PriceChange]) -> list[str]:
        return [
            f"• {REGIONS[row.kode_daerah]}: {format_rupiah(row.harga)}"
            + (" ⚠️ perlu dicek" if is_outlier(row.harga, prices) else "")
            for row in items
        ]

    middle = format_rupiah(int(median(prices)))
    count = min(5, len(rows) // 2) or 1
    province = [row for row in rows if row.kode_daerah.startswith(kode_provinsi)]
    parts = [
        f"📊 {PRICE_TYPE_LABELS[rows[0].jenis]} {rows[0].komoditas} "
        f"per {rows[0].satuan}, "
        f"data {format_date(rows[0].tanggal)}",
        f"{len(rows)} daerah di Jawa, harga tengah {middle}",
        "",
        "Termurah:",
        *lines(rows[:count]),
        "",
        "Termahal:",
        *lines(rows[::-1][:count]),
    ]
    if province:
        parts += [
            "",
            f"Termurah di {PROVINCES[kode_provinsi]}: "
            f"{REGIONS[province[0].kode_daerah]}, {format_rupiah(province[0].harga)}",
        ]
    parts += ["", f"Sumber: {DATA_SOURCES[rows[0].jenis]}"]
    if WEB_URL:
        parts.append(f"Peta dan daftar lengkap: {WEB_URL}")
    return "\n".join(parts)


def format_percent(value: float) -> str:
    """Format a percentage with at most one decimal, Indonesian style."""
    return f"{value:.1f}".removesuffix(".0").replace(".", ",") + "%"


def _province_names(prefs: Preferences) -> str:
    return ", ".join(name for code, name in PROVINCES.items() if code in prefs.provinsi)


def format_settings_message(prefs: Preferences) -> str:
    """Show broker settings and how to type other values."""
    example = " (masih contoh, sesuaikan)" if prefs.biaya_contoh else ""
    return "\n".join(
        [
            f"⚙️ Pengaturan /peluang{example}",
            "",
            f"Ongkos: {format_rupiah(prefs.ongkos)} per kg/liter",
            f"Susut: {format_percent(prefs.susut)}",
            f"Jangkauan: {_province_names(prefs)}",
            "",
            "Baris tombol: ongkos, susut, lalu provinsi.",
            "Angka lain: /atur ongkos 1750 atau /atur susut 7,5",
        ]
    )


def format_opportunity_message(
    mode: str, result: OpportunityResult, prefs: Preferences
) -> str:
    """List the best pairs, or say plainly that there are none."""
    buy, sell = MODES[mode]
    lines = [
        f"🔄 Peluang: beli harga {buy}, jual harga {sell}",
        f"Jangkauan: {_province_names(prefs)}",
        f"Ongkos {format_rupiah(prefs.ongkos)}, susut {format_percent(prefs.susut)}"
        + (" (contoh, ganti dengan angka Anda)" if prefs.biaya_contoh else ""),
        "",
    ]
    if not result.dibandingkan:
        lines += [
            "Belum ada data yang bisa dibandingkan di jangkauan ini.",
            "Coba tambah provinsi lewat tombol Atur.",
        ]
    elif not result.peluang:
        lines += [
            f"Tidak ada yang untung dari {result.dibandingkan} komoditas yang "
            "dibandingkan, setelah ongkos dan susut.",
        ]
    for number, item in enumerate(result.peluang, 1):
        emoji = get_emoji_for_commodity(item.komoditas)
        lines.append(f"{number}. {emoji} {item.komoditas}")
        for label, quote in (("Beli", item.beli), ("Jual", item.jual)):
            stale = f", ⚠️ tetap sejak {format_date(quote.sejak)}" if quote.lama else ""
            lines.append(
                f"      {label} {REGIONS[quote.kode_daerah]}: "
                f"{format_rupiah(quote.harga)} "
                f"(data {format_date(quote.tanggal)}{stale})"
            )
        lines += [
            f"      Untung bersih ± {format_rupiah(round(item.untung))}/{item.satuan} "
            f"({format_percent(item.persen)} dari modal)",
            "",
        ]
    if any(item.lama for item in result.peluang):
        lines += [
            "Harga bertanda ⚠️ sudah lebih dari 2 minggu tidak berubah, mungkin belum "
            "diperbarui. Tanyakan harga terbaru dulu.",
        ]
    if result.janggal:
        shown = [
            f"{quote.komoditas} {REGIONS[quote.kode_daerah]} "
            f"{format_rupiah(quote.harga)}"
            for quote in result.janggal[:3]
        ]
        more = len(result.janggal) - len(shown)
        lines += [
            "",
            "Perlu dicek, tidak ikut diperingkat: "
            + "; ".join(shown)
            + (f"; dan {more} lainnya" if more else "")
            + ".",
        ]
    if result.dibandingkan:
        lines += [
            "",
            "⚠️ Estimasi dari harga pantauan. Cek harga asli sebelum membeli.",
        ]
    if result.peluang:
        lines.append("Tombol 🧮: hitung untung peluang nomor itu, bisa diubah.")
    lines.append(f"Sumber: {DATA_SOURCES[buy]}")
    return "\n".join(lines).replace("\n\n\n", "\n\n")


def format_calculator_usage(prefs: Preferences) -> str:
    """Explain how to type a calculation."""
    example = " (masih contoh)" if prefs.biaya_contoh else ""
    return "\n".join(
        [
            "🧮 Hitung untung",
            "",
            "Ketik harga beli, harga jual, lalu jumlah:",
            "/hitung 30000 45000 100",
            "",
            f"Ongkos {format_rupiah(prefs.ongkos)} dan susut "
            f"{format_percent(prefs.susut)}{example} diambil dari /atur.",
            "Untuk angka lain, tambahkan ongkos dan susut:",
            "/hitung 30000 45000 100 2000 7,5",
        ]
    )


def _signed_rupiah(value: float) -> str:
    amount = round(value)
    return ("−" if amount < 0 else "") + format_rupiah(abs(amount))


def format_calculation_message(
    calc: Calculation, commodity: dict[str, Any] | None
) -> str:
    """Show capital, net profit and the break-even price."""
    unit = commodity["satuan"] if commodity else "kg"
    amount = f"{calc.jumlah:,}".replace(",", ".")
    lines = ["🧮 Hitung untung"]
    if commodity and calc.kode_beli and calc.kode_jual:
        lines += [
            f"{get_emoji_for_commodity(commodity['nama'])} {commodity['nama']}",
            f"{REGIONS[calc.kode_beli]} → {REGIONS[calc.kode_jual]}",
        ]
    if calc.untung > 0:
        result = "✅ Untung bersih"
    elif calc.untung < 0:
        result = "🔻 Rugi bersih"
    else:
        result = "➖ Impas"
    percent = format_percent(abs(calc.persen))
    lines += [
        "",
        f"Beli {format_rupiah(calc.beli)}, jual {format_rupiah(calc.jual)} per {unit}",
        f"Jumlah {amount} {unit}, ongkos {format_rupiah(calc.ongkos)}/{unit}, "
        f"susut {format_percent(calc.susut)}",
        "",
        f"Modal: {format_rupiah(calc.modal * calc.jumlah)}",
        f"{result}: {format_rupiah(abs(round(calc.untung * calc.jumlah)))} "
        f"({percent} dari modal)",
        f"Per {unit}: {_signed_rupiah(calc.untung)}",
        f"Harga jual impas: {format_rupiah(calc.impas)}/{unit}",
        "",
    ]
    if commodity:
        lines.append("⚠️ Harga awal dari harga pantauan. Ganti dengan harga asli.")
    susut = format_percent(calc.susut).removesuffix("%")
    lines += [
        "Tombol di bawah mengubah harga dan jumlah. Angka lain, ketik:",
        f"/hitung {calc.beli} {calc.jual} {calc.jumlah} {calc.ongkos} {susut}",
    ]
    return "\n".join(lines)


def _alert_name(alert: dict[str, Any]) -> str:
    return (
        f"{get_emoji_for_commodity(alert['komoditas'])} {alert['komoditas']} "
        f"{alert['jenis']}, {REGIONS[alert['kode_daerah']]}"
    )


def _alert_rule(arah: str, batas: int) -> str:
    if arah == "atas":
        return f"🔺 {format_rupiah(batas)} atau lebih"
    return f"🔻 {format_rupiah(batas)} atau kurang"


def format_alert_list(alerts: list[dict[str, Any]]) -> str:
    """List a user's alerts with current prices."""
    if not alerts:
        return (
            "🔔 Belum ada alarm.\n\n"
            "Pilih jenis harga di bawah, atau ketik misalnya:\n"
            "/alarm cabai rawit merah di atas 70000"
        )
    lines = [f"🔔 Alarm Anda ({len(alerts)} dari maksimal {MAX_ALERTS})", ""]
    for number, alert in enumerate(alerts, 1):
        now = "belum ada harga terbaru"
        if alert["harga"] is not None:
            now = (
                f"sekarang {format_rupiah(alert['harga'])} "
                f"(data {format_date(alert['tanggal'])})"
            )
        lines += [
            f"{number}. {_alert_name(alert)}",
            f"      {_alert_rule(alert['arah'], alert['batas'])}",
            f"      {now}",
        ]
    lines += ["", "Alarm baru memakai daerah Anda sekarang (ganti lewat /daerah)."]
    return "\n".join(lines)


def format_alert_choice(price: dict[str, Any]) -> str:
    """Ask at which price the user wants to be told."""
    return (
        f"{_alert_name(price)}\n"
        f"Harga sekarang {format_rupiah(price['harga'])}/{price['satuan']} "
        f"(data {format_date(price['tanggal'])})\n\n"
        "Beri tahu saya kalau harganya:\n"
        f"(angka lain: /alarm {price['jenis']} {price['komoditas'].lower()} "
        "di atas <harga>)"
    )


def format_alert_status(
    status: str,
    price: dict[str, Any] | None,
    kode_daerah: str,
    arah: str,
    batas: int,
) -> str:
    """Explain the result of creating an alert."""
    if not price:
        return (
            "❌ Tidak ada harga terbaru untuk komoditas itu di "
            f"{REGIONS[kode_daerah]}, jadi alarmnya tidak akan berbunyi."
        )
    if status == "penuh":
        return f"❌ Sudah ada {MAX_ALERTS} alarm. Hapus salah satu dulu lewat /alarm."
    if status == "ada":
        return "Alarm itu sudah ada."
    text = f"✅ Alarm disimpan: {_alert_name(price)}, {_alert_rule(arah, batas)}."
    if status == "terpenuhi":
        text += (
            f"\nHarga sekarang {format_rupiah(price['harga'])} sudah memenuhi batas "
            "itu, jadi alarm baru berbunyi kalau harga menjauh lalu melewatinya lagi."
        )
    return text


def format_alert_message(alerts: list[dict[str, Any]]) -> str:
    """Tell a user which limits were reached."""
    lines = ["🔔 Alarm harga", ""]
    for alert in alerts:
        lines += [
            _alert_name(alert),
            f"      Sekarang {format_rupiah(alert['harga'])}/{alert['satuan']} "
            f"(data {format_date(alert['tanggal'])})",
            f"      Batas Anda: {_alert_rule(alert['arah'], alert['batas'])}",
            "",
        ]
    sources = dict.fromkeys(DATA_SOURCES[alert["jenis"]] for alert in alerts)
    lines += [f"Sumber: {', '.join(sources)}", "Atur alarm lewat /alarm"]
    return "\n".join(lines)


def split_long_message(
    message: str,
    max_length: int = SAFE_TELEGRAM_MESSAGE_LIMIT,
) -> list[str]:
    """Split long Telegram messages safely by line."""
    if len(message) <= max_length:
        return [message]

    chunks: list[str] = []
    current_lines: list[str] = []
    current_length = 0

    for line in message.splitlines():
        additional_length = len(line) + 1
        if current_lines and current_length + additional_length > max_length:
            chunks.append("\n".join(current_lines))
            current_lines = [line]
            current_length = additional_length
        else:
            current_lines.append(line)
            current_length += additional_length

    if current_lines:
        chunks.append("\n".join(current_lines))

    return chunks
