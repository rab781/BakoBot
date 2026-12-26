# BakoBot

Bot Telegram harga bahan pokok untuk 119 kabupaten/kota di Pulau Jawa: harga terbaru,
perubahan dari hari sebelumnya, dan perbandingan antar daerah.

Sumber data: SP2KP Kementerian Perdagangan (17 komoditas, satu harga per kabupaten/kota).
Data biasanya kosong pada akhir pekan dan hari libur; bot memakai data terakhir yang ada.
Alamat datanya tidak berdokumentasi resmi, jadi bisa berubah sewaktu-waktu.

## Menjalankan

Butuh Python 3.10 atau lebih baru.

1. Buat virtual environment dan jalankan `pip install -r requirements.txt`.
2. Salin `.env.example` menjadi `.env`, lalu isi `TELEGRAM_BOT_TOKEN` dari BotFather dan
   `ADMIN_CHAT_ID` (penerima laporan kegagalan).
3. Isi histori (opsional): `python -m scripts.isi_histori --hari 20`. Aman diulang.
4. Jalankan `python main.py`. Harga diambil otomatis sesuai `COLLECTION_TIME`.

Untuk server, pakai `botbako.service` (Linux) atau `ecosystem.config.js` (PM2, Windows).
**Satu token hanya boleh dipakai satu bot yang berjalan**; matikan yang lama sebelum pindah.

## Memperbarui dari versi Siskaperbapo

Database lama dicadangkan ke `backups/`, lalu daerah pilihan pengguna dipindahkan ke kode
baru secara otomatis. Tabel `price_history` lama tidak diubah.

## Command

- `/start`, `/daerah` untuk memilih provinsi dan kabupaten/kota.
- `/cek` untuk harga terbaru, dibanding data sebelumnya, 7 hari, atau 30 hari.
- `/termurah [komoditas]` untuk membandingkan harga se-Jawa.
- `/stop` untuk berhenti berlangganan, `/help` untuk bantuan.

## Contoh web

Folder `web/` berisi contoh tampilan dengan data tetap. Coba dengan
`python -m http.server -d web`.
