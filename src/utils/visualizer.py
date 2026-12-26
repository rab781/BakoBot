"""Data visualization module for price arbitrage."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from matplotlib.figure import Figure

from config.constants import DAERAH_LIST
from src.utils.logger import logger

COLOR_CHEAPEST = "#2ecc71"
COLOR_MOST_EXPENSIVE = "#e74c3c"
COLOR_DEFAULT = "#3498db"


def _bar_color(price: int, min_price: int, max_price: int) -> str:
    """Highlight the cheapest and most expensive regions."""
    if price == min_price:
        return COLOR_CHEAPEST
    if price == max_price:
        return COLOR_MOST_EXPENSIVE
    return COLOR_DEFAULT


def generate_price_chart(komoditas: str, data: list[dict[str, Any]]) -> bytes | None:
    """
    Generate horizontal bar chart (PNG) for one commodity across regions.

    Uses matplotlib's Figure directly instead of pyplot: pyplot keeps global
    state and is not safe to call from worker threads.

    Args:
        komoditas: Name of the commodity
        data: List of dicts with 'kode_daerah' and 'harga_int', one per region

    Returns:
        PNG image bytes, or None if failed
    """
    if not data:
        return None

    try:
        items = sorted(data, key=lambda item: item["harga_int"])
        # Keep the "Kab."/"Kota" prefix: Malang, Madiun, Kediri, etc. have both.
        regions = [
            DAERAH_LIST.get(item["kode_daerah"], item["kode_daerah"]) for item in items
        ]
        prices = [item["harga_int"] for item in items]
        min_price, max_price = prices[0], prices[-1]

        fig = Figure(figsize=(10, max(4, len(regions) * 0.3 + 2)))
        ax = fig.subplots()
        ax.barh(
            range(len(prices)),
            prices,
            color=[_bar_color(price, min_price, max_price) for price in prices],
        )
        ax.set_yticks(range(len(regions)), labels=regions)
        ax.invert_yaxis()  # Cheapest at the top
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#cccccc")
        ax.spines[["top", "right"]].set_visible(False)

        ax.set_title(
            f"Peta Harga Lintas Daerah\n{komoditas.upper()}",
            fontsize=16,
            pad=20,
            fontweight="bold",
        )
        ax.set_xlabel("Harga (Rp)", fontsize=12)
        ax.set_ylabel("Daerah", fontsize=12)

        for index, price in enumerate(prices):
            ax.text(
                price + max_price * 0.01,
                index,
                f"Rp {price:,}".replace(",", "."),
                va="center",
                fontsize=9,
            )
        ax.set_xlim(0, max_price * 1.15)

        buffer = BytesIO()
        fig.savefig(buffer, format="png", dpi=150, bbox_inches="tight")
        logger.info("Generated chart for %s (%s regions)", komoditas, len(regions))
        return buffer.getvalue()

    except Exception:
        logger.exception("Failed to generate price chart")
        return None
