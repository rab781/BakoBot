# Desain: Asisten Makelar

> **Yang sudah dibangun (menggantikan bagian yang berbeda di bawah):**
> - Sumber: SP2KP lewat `scraper/sp2kp.py`. Satu permintaan memuat dua tanggal; 0 = kosong.
> - Tabel: `commodities`, `prices` (kunci komoditas + tanggal + daerah), `broadcast_state`.
>   Tabel `markets` dan `collection_status` tidak dibuat: belum ada data pasar, dan tanggal
>   yang belum ada di `prices` sudah cukup sebagai penanda lanjut.
> - `price_history` lama dibiarkan dan **tidak** disalin, karena beda sumber dan beda nama.
> - Koleksi 4 hari kerja terakhir, dua kali sehari, supaya data yang telat masuk ikut terisi.
>   Lima kegagalan beruntun menghentikan putaran.
> - Broadcast (`services/digest.py`) berisi favorit dan maksimal 3 kenaikan + 3 penurunan lain
>   per jenis harga; tanpa favorit, hanya yang bergerak dari harga eceran. "Data baru" dinilai
>   dari harga jenis yang diikuti pengguna, jadi mengganti favorit tidak memicu kiriman. Untuk
>   BI, tanggal baru dengan harga yang sama bukan data baru.
> - Grosir dan produsen dari `scraper/pihps.py`; daftar daerahnya di `config/bi_regions.py`.
>   `commodities.jenis` memisahkan eceran, grosir, dan produsen, dan tiap jenis punya id
>   komoditas sendiri, jadi perbandingan tidak mungkin tercampur. Kalkulator web memakai
>   produsen sebagai harga beli dan grosir sebagai harga jual (sama-sama BI).
> - Alarm (`services/alerts.py`) diperiksa setelah tiap putaran koleksi terhadap harga
>   terbaru (maksimal 14 hari). Ditandai terkirim hanya bila pengiriman berhasil, dan aktif
>   lagi setelah harga melewati batas kembali. Bila batas sudah tercapai saat dibuat, alarm
>   menunggu lintasan berikutnya. `/stop` tidak mematikan alarm.
> - SP2KP mengumumkan batas 100 permintaan per menit. Bot dijeda 0,8 detik antar permintaan
>   dan menunggu 60 detik setelah satu daerah gagal.
> - `/naikturun` memakai alur dan tombol `/cek` (awalan callback `nt:`), dengan peringkat
>   dari `top_movers`. "Kemarin" berarti data terakhir sebelumnya, dan tanggalnya ditulis.
> - Tampilan web: papan harga semua komoditas, peta dengan label di titik termurah/termahal,
>   detail daerah di bawah peta, lalu daftar di samping kalkulator. `deploy/web-publik.sh`
>   membuka web ke publik lewat Tailscale Funnel.
> - Web statis lewat nginx: bot menulis `public/harga.json` (30 tanggal terakhir) secara
>   atomik setelah koleksi. Tidak ada server aplikasi, jadi web tidak menyentuh database.
> - Kode Siskaperbapo (`siskaperbapo.py`, `parser.py`, `url_builder.py`) disimpan tetapi
>   tidak dipakai, untuk data per pasar bila aksesnya pulih.

## Alur
```mermaid
flowchart LR
  S[Siskaperbapo] --> P[scraper]
  P --> C[services/collector]
  C --> D[(SQLite)]
  D --> A[services/analytics]
  D --> O[services/opportunity]
  A --> B[bot: handler, broadcast]
  O --> B
  C -->|data baru| L[services/alerts]
  L --> B
```
Perubahan utama: **pengumpulan data dipisah dari broadcast**, dan bot hanya membaca database.

## Data
```sql
CREATE TABLE markets (
  id INTEGER PRIMARY KEY, kode_sumber TEXT NOT NULL UNIQUE,
  kode_daerah TEXT NOT NULL, nama TEXT NOT NULL, aktif INTEGER NOT NULL DEFAULT 1);
CREATE TABLE commodities (
  id INTEGER PRIMARY KEY, nama TEXT NOT NULL, satuan TEXT NOT NULL,
  kategori TEXT NOT NULL, UNIQUE (nama, satuan));
CREATE TABLE prices (
  commodity_id INTEGER NOT NULL, tanggal TEXT NOT NULL, kode_daerah TEXT NOT NULL,
  market_id INTEGER NOT NULL DEFAULT 0,        -- 0 = rata-rata daerah
  harga INTEGER NOT NULL CHECK (harga > 0), updated_at TEXT NOT NULL,
  PRIMARY KEY (commodity_id, tanggal, kode_daerah, market_id)) WITHOUT ROWID;
CREATE TABLE collection_status (
  tanggal TEXT, kode_daerah TEXT, market_id INTEGER, status TEXT, percobaan INTEGER,
  PRIMARY KEY (tanggal, kode_daerah, market_id));
CREATE TABLE user_favorites (chat_id INTEGER, commodity_id INTEGER, PRIMARY KEY (chat_id, commodity_id));
CREATE TABLE user_regions   (chat_id INTEGER, kode_daerah TEXT, PRIMARY KEY (chat_id, kode_daerah));
CREATE TABLE user_costs     (chat_id INTEGER PRIMARY KEY, ongkos INTEGER, susut_persen REAL);
CREATE TABLE alerts (
  id INTEGER PRIMARY KEY, chat_id INTEGER, commodity_id INTEGER, kode_daerah TEXT,
  arah TEXT CHECK (arah IN ('atas','bawah')), batas INTEGER, sudah_terkirim INTEGER DEFAULT 0);
```
- Versi skema memakai `PRAGMA user_version`; backup dijalankan sebelum migrasi (R11.3).
- `price_history` lama disalin ke `prices` (baris terbaru per hari) dan tabel aslinya dibiarkan.
  Data lama tidak punya satuan; satuan diisi dari komoditas bernama sama setelah koleksi
  pertama, dan yang tidak punya padanan unik tidak disalin.

**Perkiraan ukuran:** 38 daerah + ±166 pasar × ±70 komoditas ≈ 14 ribu baris/hari, atau
±5 juta/tahun. SQLite masih sanggup; ukur lagi setelah 30 hari sebelum memutuskan retensi.

## Koleksi (R1)
- ±200 permintaan berurutan dengan jeda 1 detik, sekitar 4–8 menit per putaran.
- Jadwal awal 10:00 dan 15:00, disesuaikan setelah tahu jam situs diperbarui.
- `scrape_harga` harus membedakan *gagal* (exception) dan *kosong* (daftar kosong);
  sekarang keduanya menjadi `[]`.
- Pengisian mundur memakai `collection_status` sebagai penanda lanjut; default 30 hari,
  hanya rata-rata daerah (38 × 30 = 1.140 permintaan), dijalankan malam.

## Antarmuka bot
Menu utama berupa tombol tetap: `💰 Cek Harga` `📈 Naik/Turun` `🔄 Peluang` `⭐ Favorit` `🔔 Alarm` `⚙️ Atur`

`/cek` (R2, R3):
```
💰 Kab. Jember · data 26 Des 2026
🌶️ Cabai Rawit Merah   Rp 62.000/kg  🔺 +4.000 (6,9%)
🧅 Bawang Merah        Rp 38.000/kg  🔻 −1.500 (3,8%)
🌾 Beras Premium       Rp 15.900/kg  ➖ tetap
Dibanding 25 Des · Sumber: Siskaperbapo
[Beras] [Cabai] [Bawang] [Daging] [Lainnya]   [Kemarin•] [7 hari] [30 hari]
```
Detail komoditas menyediakan `[📈 Tren] [🏪 Banding pasar] [🔄 Peluang] [⭐] [🔔]`.

`/peluang` (R8):
```
🔄 Cabai Rawit Merah · data 26 Des
Beli  Pasar A, Kab. X   Rp 42.000/kg
Jual  Pasar B, Kota Y   Rp 50.000/kg
Untung bersih ± Rp 4.000/kg (9,2%)
(ongkos 1.500/kg, susut 5%)
⚠️ Estimasi dari harga pantauan. Cek harga asli sebelum beli.
[🧮 Hitung] [Berikutnya ▸]
```
- `callback_data`: `aksi:id:param`, mis. `tr:12:30`. Data tak dikenal dijawab "menu kedaluwarsa".
- `/termurah` tetap ada dan diarahkan ke tampilan Banding pasar.

## Rumus
Per satuan yang dibeli, dengan `s` = susut:
- `modal = beli + ongkos`
- `untung = jual × (1 − s) − modal`
- `persen = untung / modal`
- `impas = modal / (1 − s)`

Contoh: 50.000 × 0,95 − 43.500 = **4.000**, yaitu 9,2% dari modal; impas di ±45.789.

**Yang dibangun** (`services/opportunity.py`): bawaan beli = produsen BI dan jual = grosir
BI, atau eceran ke eceran. Harga produsen BI terlihat baru berganti sekitar tanggal 25 tiap
bulan dan di antaranya nilai lama disalin ke tanggal baru, jadi tanggal yang sama tidak
menjamin sama segar. Karena itu dipakai harga terbaru tiap daerah, harga yang baru berubah
didahulukan, dan pencilan diukur terhadap harga yang segar. Pengaturan disimpan di satu tabel
`user_settings`; jangkauan dipilih per provinsi. Kalkulator
(`services/calculator.py`) menyimpan semua angkanya di `callback_data`, tanpa tabel atau sesi.

Peringkat: untuk tiap komoditas ambil termurah dan termahal di daerah jangkauan setelah
membuang pencilan terhadap median (R8.5), lalu urutkan menurut `persen`.

## Batasan yang perlu diterima
1. **Harga pantauan pasar kemungkinan harga eceran.** Makelar biasanya membeli lebih murah
   (partai/petani) dan menjual di bawah eceran, jadi selisih di bot adalah *petunjuk*.
   Karena itu harga di kalkulator bisa diganti dengan harga nyata pengguna.
2. **Jarak tidak dihitung** pada versi awal; diganti daerah jangkauan dan ongkos dari pengguna.
3. **Struktur situs bisa berubah.** Parser dicek dengan HTML asli yang disimpan sebagai
   fixture, dan admin diberi tahu bila jumlah komoditas anjlok.

4. **Situs menolak sebagian jaringan.** Pada 26 Des 2026 semua permintaan dari server cloud
   pengembangan dijawab 403, termasuk dari scraper bot apa adanya. Penyebab pastinya belum
   diketahui (dugaan: penyaringan alamat IP). VPS bisa bernasib sama, jadi uji dulu sebelum
   memilih tempat deploy. Blokir tidak diakali; jalurnya koneksi yang memang diterima, atau
   meminta akses data ke Disperindag Jatim.

**Belum terverifikasi:** daftar dan kode pasar, data tanggal lampau, serta jam pembaruan.
Jumlah pasar (±166) berasal dari berita, bukan dari situs. Bila data pasar tidak tersedia,
Fase 2–4 tetap jalan dengan perbandingan **antar daerah** (R5.3).

## Pengujian
Rumus dan analitik: unit test murni. Database: file sementara. Parser: fixture.
Handler: mock Telegram. Tidak ada tes yang mengakses situs asli.
