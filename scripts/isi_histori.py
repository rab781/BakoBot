"""Backfill price history: python -m scripts.isi_histori --hari 20

Safe to interrupt and run again; days already stored are skipped.
"""

import argparse

from src.database.operations import init_db
from src.services.collector import collect_all, collect_bi, recent_workdays
from src.services.web_export import export_web_data

BI_WORKDAYS = 30


def show_progress(done: int, total: int) -> None:
    """Print progress every ten regions."""
    if done % 10 == 0 or done == total:
        print(f"  {done}/{total} daerah", flush=True)


def main() -> None:
    """Collect missing prices for the given number of workdays."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hari", type=int, default=20, help="jumlah hari kerja")
    parser.add_argument(
        "--tanpa-bi", action="store_true", help="lewati harga grosir dan produsen BI"
    )
    args = parser.parse_args()
    if not 1 <= args.hari <= 260:
        parser.error("--hari harus antara 1 dan 260")

    init_db()
    print("Harga eceran (SP2KP):")
    results = [
        collect_all(
            recent_workdays(args.hari), only_missing=True, on_progress=show_progress
        )
    ]
    export_web_data()
    if not args.tanpa_bi:
        # One request covers any range, so BI always gets the full comparison period.
        print("Harga grosir dan produsen (BI):")
        days = recent_workdays(max(args.hari, BI_WORKDAYS))
        results.append(collect_bi(days, on_progress=show_progress))
        export_web_data()

    for result in results:
        print(
            f"{result.source}: {result.saved} harga baru/berubah, "
            f"{len(result.failed)} gagal"
        )
    if any(result.failed for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
