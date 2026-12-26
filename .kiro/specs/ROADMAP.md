# Roadmap

| Fase | Hasil untuk pengguna | Task | Bergantung pada |
|---|---|---|---|
| 0. Fondasi | Bot stabil: start, backup, `/termurah` benar | *Selesai* | – |
| 1. Data | Harga seluruh Jatim tersimpan tiap hari, per daerah dan per pasar | 1–4 | Verifikasi sumber |
| 2. Tampilan ringkas | `/cek` berkategori, pencarian, favorit, panah naik/turun | 5–7 | Fase 1 |
| 3. Analisis | Grafik tren, perbandingan pasar, daftar naik/turun | 8–10 | Fase 1 + histori |
| 4. Alat makelar | Peluang beli di A jual di B, hitung untung, alarm harga | 11–14 | Fase 3 |
| 5. Nanti | Mini App/web dengan peta, catatan transaksi, prediksi | – | Dipakai pengguna nyata |

**Kenapa data dulu:** tren, perbandingan, dan peluang semuanya butuh histori. Setiap hari
tanpa pengumpulan data adalah histori yang harus diisi mundur (atau hilang).

**Kenapa web belakangan:** semua logika ditaruh di `src/services/` tanpa ketergantungan
Telegram, jadi web nanti tinggal memakai ulang. Membuat web sekarang menggandakan
pekerjaan tampilan sebelum fiturnya terbukti berguna.
