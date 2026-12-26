# Roadmap

> **Arah baru (26 Des 2026):** cakupan diperluas dari Jatim ke **Pulau Jawa** (119 kabupaten/kota)
> dan tampilan web dimajukan. Contoh web ada di `web/` memakai data tetap dari SP2KP Kemendag.
> Siskaperbapo menolak akses (403), jadi sumber utama yang diusulkan adalah SP2KP
> (17 komoditas, per kabupaten/kota), ditambah PIHPS BI untuk harga grosir dan produsen.
> Belum ada harga per pasar. `requirements.md`, `design.md`, dan `tasks.md` masih versi Jatim
> dan disesuaikan setelah contoh web disetujui.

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
