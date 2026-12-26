# Teknologi

- Python 3.10+, python-telegram-bot 21/22 (async, polling), APScheduler, SQLite (WAL)
- Scraping: requests + tenacity + BeautifulSoup/lxml
- Grafik: matplotlib `Figure` langsung, **bukan** `pyplot` (tidak aman antar-thread)
- Deploy: systemd (Linux) atau PM2 (Windows), satu proses, batas memori 250 MB

## Aturan
- Kerja yang memblokir (HTTP, grafik, query berat) lewat `asyncio.to_thread`.
- SQL selalu berparameter; koneksi lewat `get_connection()`.
- Teks dari pengguna/situs di-`html.escape` sebelum dikirim dengan `parse_mode="HTML"`.
- `callback_data` Telegram maksimal 64 byte: kirim ID pendek, bukan nama.
- Tanggal lewat `today_local()`, bukan `date.today()`.
- Ke situs sumber: berurutan, ada jeda, ada retry, jangan paralel agresif.

## Pemeriksaan sebelum commit
```bash
black --check main.py config src tests && flake8 main.py config src tests && pytest -q
```
