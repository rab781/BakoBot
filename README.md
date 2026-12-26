# BakoBot

Bot Telegram harga bahan pokok untuk 119 kabupaten/kota di Pulau Jawa: harga terbaru,
perubahan dari hari sebelumnya, dan perbandingan antar daerah.

| Harga | Sumber | Cakupan |
|---|---|---|
| Eceran | SP2KP Kementerian Perdagangan | 119 kabupaten/kota, 17 komoditas |
| Grosir (pedagang besar) | PIHPS Bank Indonesia | 23 kabupaten/kota, 21 komoditas |
| Produsen | PIHPS Bank Indonesia | 67 kabupaten/kota, 20 komoditas |

Eceran biasanya kosong pada akhir pekan dan hari libur; bot memakai data terakhir yang ada.
Harga grosir BI berganti kira-kira tiap minggu dan produsen kira-kira tiap bulan. Eceran tidak dibandingkan dengan harga BI karena beda
sumber dan beda jenis barang. Alamat data keduanya tidak berdokumentasi resmi, jadi bisa
berubah sewaktu-waktu.

## Menjalankan

Butuh Python 3.10 atau lebih baru.

1. Buat virtual environment dan jalankan `pip install -r requirements.txt`.
2. Salin `.env.example` menjadi `.env`, lalu isi `TELEGRAM_BOT_TOKEN` dari BotFather dan
   `ADMIN_CHAT_ID` (penerima laporan kegagalan).
3. Isi histori (opsional): `python -m scripts.isi_histori --hari 20`. Aman diulang.
4. Jalankan `python main.py`. Harga diambil otomatis sesuai `COLLECTION_TIME`.

Untuk mengembangkan: `pip install -r requirements-dev.txt`, lalu `pytest -q`.
Di Windows, bot bisa dijalankan dengan PM2 lewat `ecosystem.config.js`.
**Satu token hanya boleh dipakai satu bot yang berjalan**; matikan yang lama sebelum pindah.

## Memasang di VPS

Butuh Ubuntu 22.04+ atau Debian 12+ dengan RAM 1 GB. Bot memakai sekitar 110 MB.

```bash
curl -fsSL https://raw.githubusercontent.com/rab781/BakoBot/main/deploy/install.sh -o install.sh
sudo bash install.sh
```

Skrip mengecek akses ke sumber harga, meminta token dan chat ID admin, mengisi histori,
lalu menyalakan bot. Perintah yang sama dipakai untuk memperbarui. Data ada di
`/opt/bakobot/data`, cadangan di `/opt/bakobot/backups`, pengaturan di `/opt/bakobot/.env`.

Di komputer tanpa IP publik yang memakai Tailscale, alamat web memakai IP Tailscale-nya. Bila
port 80 sudah dipakai program lain, web dilewati dan bot tetap dipasang.

| Keperluan | Perintah |
|---|---|
| Status | `systemctl status bakobot` |
| Log | `sudo journalctl -u bakobot -f` |
| Ubah pengaturan | `sudo nano /opt/bakobot/.env`, lalu `sudo systemctl restart bakobot` |
| Perbarui | `sudo bash /opt/bakobot/deploy/install.sh` |

## Memperbarui dari versi Siskaperbapo

Database lama dicadangkan ke `backups/`, lalu daerah pilihan pengguna dipindahkan ke kode
baru secara otomatis. Tabel `price_history` lama tidak diubah.

## Command

- `/start`, `/daerah` untuk memilih provinsi dan kabupaten/kota.
- `/cek` untuk harga eceran, grosir, atau produsen, dibanding data sebelumnya, 7 hari, atau
  30 hari.
- `/termurah [komoditas]` untuk membandingkan harga se-Jawa.
- `/peluang` untuk mencari daerah beli dan jual yang untung setelah ongkos dan susut.
- `/atur` untuk ongkos, susut, dan provinsi jangkauan, misalnya `/atur ongkos 1750`.
- `/naikturun` untuk 5 kenaikan dan 5 penurunan terbesar di daerah Anda.
- `/favorit` untuk memilih hingga 15 barang. Kiriman harian berisi favorit dan yang paling
  bergerak, bukan seluruh daftar.
- `/hitung 30000 45000 100` untuk modal, untung bersih, dan harga impas (beli, jual, jumlah).
  Bisa juga dibuka dari tombol 🧮 di `/peluang`.
- `/alarm` untuk diberi tahu saat harga mencapai batas, misalnya
  `/alarm grosir cabai rawit merah di atas 70000`. Maksimal 10, dicek tiap pengambilan harga.
- `/stop` untuk berhenti berlangganan, `/help` untuk bantuan.

## Web

`web/index.html` menampilkan peta, daftar harga, tren, dan kalkulator untung. Bot menulis
`public/harga.json` setiap selesai mengambil harga; isinya hanya harga, tanpa data pengguna.
Skrip VPS memasang nginx, jadi web terbuka di `http://IP-SERVER` dan alamatnya muncul di
`/help` dan `/termurah` (atur lewat `WEB_URL` di `.env`).

Komputer tanpa IP publik yang memakai Tailscale bisa membuka web ke publik lewat Tailscale
Funnel, dengan HTTPS dan tanpa domain. Yang dibuka hanya halaman web di port 80:

```bash
sudo bash /opt/bakobot/deploy/web-publik.sh
```

Tambahkan `tutup` di akhir perintah itu untuk menutupnya lagi.

Dengan domain sendiri di Cloudflare, pakai Cloudflare Tunnel. Buat tunnel di dashboard, arahkan
route-nya ke `http://localhost:80`, lalu jalankan skrip ini dan tempel tokennya. Tunnel berjalan
sebagai layanan `bakobot-tunnel`, terpisah dari `cloudflared` lain di komputer yang sama:

```bash
sudo bash /opt/bakobot/deploy/tunnel-cloudflare.sh
```

Di server dengan IP publik, siapa pun yang tahu alamatnya bisa membuka web ini. Untuk HTTPS dibutuhkan domain:
arahkan domain ke IP server, isi `server_name` di `/etc/nginx/sites-available/bakobot`, lalu
pasang certbot. Pembaruan tidak menimpa file itu.

Mencoba di komputer dengan data contoh: `python -m http.server -d web`.
