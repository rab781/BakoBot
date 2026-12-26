# Struktur

| Folder | Isi | Tidak boleh |
|---|---|---|
| `config/` | Setting env dan konstanta | Logika |
| `src/scraper/` | Ambil dan parse data sumber | Akses database, Telegram |
| `src/database/` | Skema, migrasi, query | Teks untuk pengguna |
| `src/services/` *(baru)* | Logika bisnis: koleksi, analisis, peluang | Import `telegram` |
| `src/bot/` | Handler, keyboard, broadcast | SQL langsung, rumus bisnis |
| `src/utils/` | Format teks, grafik, waktu, log | State bisnis |
| `tests/` | Pytest tanpa jaringan; HTML contoh di `tests/fixtures/` | Akses situs asli |

Kode dan docstring berbahasa Inggris; teks untuk pengguna berbahasa Indonesia.
