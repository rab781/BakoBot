"""Profit calculator for one purchase and sale."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from config.regions import REGIONS
from src.services.opportunity import net_profit
from src.services.preferences import (
    MAX_ONGKOS,
    MAX_SUSUT,
    parse_rupiah,
    parse_susut,
)

DEFAULT_JUMLAH = 100
_FIELDS = ("harga beli", "harga jual", "jumlah", "ongkos", "susut")
_NOISE = re.compile(r"rp\.?|kg|liter|%")


@dataclass(frozen=True)
class Calculation:
    """Inputs of a calculation; the route is only known when opened from /peluang."""

    beli: int
    jual: int
    jumlah: int
    ongkos: int
    susut: float
    commodity_id: int = 0
    kode_beli: str = ""
    kode_jual: str = ""

    @property
    def modal(self) -> int:
        """Return the capital per unit."""
        return self.beli + self.ongkos

    @property
    def untung(self) -> float:
        """Return net profit per unit bought; negative means a loss."""
        return net_profit(self.beli, self.jual, self.ongkos, self.susut)[0]

    @property
    def persen(self) -> float:
        """Return net profit in percent of capital."""
        return net_profit(self.beli, self.jual, self.ongkos, self.susut)[1]

    @property
    def impas(self) -> int:
        """Return the lowest whole selling price without a loss."""
        # Rounding first keeps float noise from adding a rupiah.
        return math.ceil(round(self.modal / (1 - self.susut / 100), 6))

    def encode(self) -> str:
        """Pack all inputs for a Telegram button (64 bytes at most)."""
        return (
            f"{self.commodity_id}:{self.kode_beli}:{self.kode_jual}:{self.beli}:"
            f"{self.jual}:{self.jumlah}:{self.ongkos}:{self.susut:g}"
        )


def decode(data: str) -> Calculation | None:
    """Unpack button data, or return None when it is not valid."""
    match = re.fullmatch(
        r"(\d{1,7}):(\d{4}|):(\d{4}|):(\d+):(\d+):(\d+):(\d+):([\d.]+)", data, re.ASCII
    )
    if not match:
        return None
    try:
        values = _validate(list(match.groups()[3:]))
    except ValueError:
        return None
    if any(kode and kode not in REGIONS for kode in (match[2], match[3])):
        return None
    return Calculation(*values, int(match[1]), match[2], match[3])


def parse_calculation(text: str, ongkos: int, susut: float) -> Calculation:
    """
    Parse "beli jual jumlah [ongkos] [susut]".

    Raises ValueError with an explanation for the user.
    """
    parts = _NOISE.sub(" ", text.lower()).split()
    if not 3 <= len(parts) <= 5:
        raise ValueError(
            "Isi harga beli, harga jual, dan jumlah. Ongkos dan susut boleh ditambah."
        )
    defaults = [str(ongkos), f"{susut:g}"]
    return Calculation(*_validate(parts + defaults[len(parts) - 3 :]))


def _validate(parts: list[str]) -> tuple[int, int, int, int, float]:
    amounts = []
    for name, part in zip(_FIELDS, parts[:4]):
        value = parse_rupiah(part)
        minimum = 0 if name == "ongkos" else 1
        if value is None or value < minimum:
            limit = f"{MAX_ONGKOS:,}".replace(",", ".")
            raise ValueError(
                f"{name.capitalize()} “{part[:20]}” tidak bisa dipakai. "
                f"Isi angka bulat dari {minimum} sampai {limit}."
            )
        amounts.append(value)
    susut = parse_susut(parts[4])
    if susut is None:
        raise ValueError(
            f"Susut “{parts[4][:20]}” tidak bisa dipakai. Isi persen dari 0 sampai "
            f"{MAX_SUSUT}, misalnya 5 atau 7,5."
        )
    return amounts[0], amounts[1], amounts[2], amounts[3], susut
