"""Backfill price history: python -m scripts.isi_histori --hari 20

Safe to interrupt and run again; days already stored are skipped.
"""

import argparse

from src.database.operations import init_db
from src.services.collector import collect_all, recent_workdays
from src.services.web_export import export_web_data


def show_progress(done: int, total: int) -> None:
    """Print progress every ten regions."""
    if done % 10 == 0 or done == total:
        print(f"  {done}/{total} daerah", flush=True)


def main() -> None:
    """Collect missing prices for the given number of workdays."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hari", type=int, default=20, help="jumlah hari kerja")
    args = parser.parse_args()
    if not 1 <= args.hari <= 260:
        parser.error("--hari harus antara 1 dan 260")

    init_db()
    result = collect_all(
        recent_workdays(args.hari), only_missing=True, on_progress=show_progress
    )
    export_web_data()
    print(f"Harga baru/berubah: {result.saved}, daerah gagal: {len(result.failed)}")
    if result.failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
