# Roadmap

> **Arah baru (26 Des 2026):** cakupan diperluas dari Jatim ke **Pulau Jawa** (119 kabupaten/kota)
> dan tampilan web dimajukan. Web ada di `web/`; `harga.json` di sana hanya contoh untuk pengembangan.
> Siskaperbapo menolak akses (403), jadi sumber utamanya sekarang SP2KP
> (17 komoditas, per kabupaten/kota), ditambah PIHPS BI untuk harga grosir dan produsen.
> (PIHPS BI belum dipasang.) Belum ada harga per pasar. Kolektor harian dan bot sudah
> memakai SP2KP, dan web membaca data yang sama lewat `services/web_export.py`.

| Fase | Hasil untuk pengguna | Task | Bergantung pada |
|---|---|---|---|
| 0. Fondasi | Bot stabil: start, backup, `/termurah` benar | *Selesai* | – |
| 1. Data | Harga seluruh Jawa tersimpan tiap hari, per kabupaten/kota | 1–4 | *Selesai, menunggu gerbang* |
| 2. Tampilan ringkas | `/cek` berkategori, pencarian, favorit, panah naik/turun | 5–7 | Fase 1 |
| 3. Analisis | Grafik tren, perbandingan pasar, daftar naik/turun | 8–10 | Fase 1 + histori |
| 4. Alat makelar | Peluang beli di A jual di B, hitung untung, alarm harga | 11–14 | Fase 3 |
| 5. Nanti | Mini App/web dengan peta, catatan transaksi, prediksi | – | Dipakai pengguna nyata |

**Kenapa data dulu:** tren, perbandingan, dan peluang semuanya butuh histori. Setiap hari
tanpa pengumpulan data adalah histori yang harus diisi mundur (atau hilang).

**Kenapa web belakangan:** semua logika ditaruh di `src/services/` tanpa ketergantungan
Telegram, jadi web nanti tinggal memakai ulang. Membuat web sekarang menggandakan
pekerjaan tampilan sebelum fiturnya terbukti berguna.
