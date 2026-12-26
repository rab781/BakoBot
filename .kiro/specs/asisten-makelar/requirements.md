# Kebutuhan: Asisten Makelar

> **Berlaku sejak 26 Des 2026:** "38 daerah" dan "seluruh Jatim" dibaca sebagai 119
> kabupaten/kota se-Jawa. Data per pasar (R1.2, R5) belum tersedia, jadi pembandingnya daerah.

## Kondisi awal (sebelum pindah ke SP2KP)
- `/cek` dan broadcast mengirim **semua** komoditas sebagai teks panjang.
- Kolom "harga kemarin" dan "perubahan" tersedia di tabel sumber, tetapi dibuang parser.
- Parameter `pasar` tersedia di form sumber, tetapi selalu dikirim kosong.
- Harga hanya disimpan untuk daerah yang punya pelanggan, dan satuannya tidak disimpan.

## R1. Pengumpulan data harian
Sebagai makelar, saya ingin data seluruh Jatim supaya perbandingan antar pasar lengkap.
1. WHEN jadwal koleksi tiba, THE SYSTEM SHALL mengambil harga 38 daerah, terlepas dari jumlah pelanggan.
2. WHERE sumber menyediakan data per pasar, THE SYSTEM SHALL menyimpan harga tiap pasar.
3. WHEN koleksi diulang pada tanggal yang sama, THE SYSTEM SHALL memperbarui baris yang ada, tanpa duplikat.
4. IF satu daerah/pasar gagal, THEN THE SYSTEM SHALL melanjutkan yang lain dan mencoba ulang yang gagal.
5. IF masih ada yang gagal setelah percobaan ulang, THEN THE SYSTEM SHALL mengirim satu ringkasan ke admin.
6. THE SYSTEM SHALL menganggap harga kosong, "-", atau 0 sebagai "tidak ada data".
7. THE SYSTEM SHALL menyediakan pengisian histori mundur yang bisa dilanjutkan bila terputus.

## R2. Cek harga yang ringkas dan bisa difilter
Sebagai makelar, saya ingin melihat hanya barang yang saya perlukan.
1. WHEN pengguna mengirim `/cek`, THE SYSTEM SHALL menampilkan favorit bila ada, atau pilihan kategori bila belum ada.
2. WHEN pengguna memilih kategori, THE SYSTEM SHALL mengubah pesan yang sama, bukan mengirim pesan baru.
3. IF hasil lebih dari 10 komoditas, THEN THE SYSTEM SHALL membaginya per halaman.
4. WHEN pengguna mengirim `/cari <kata>`, THE SYSTEM SHALL menampilkan komoditas yang cocok sebagai tombol.
5. IF tidak ada yang cocok, THEN THE SYSTEM SHALL menawarkan nama yang mirip.
6. THE SYSTEM SHALL menjawab dari database, bukan scraping saat pengguna menunggu.

## R3. Perbandingan dengan hari sebelumnya
1. THE SYSTEM SHALL menampilkan harga dengan 🔺 naik, 🔻 turun, atau ➖ tetap, beserta selisih rupiah dan persen.
2. THE SYSTEM SHALL membandingkan dengan tanggal data terakhir sebelumnya, dan menyebut tanggal itu bila bukan kemarin.
3. WHEN pengguna memilih 7 atau 30 hari, THE SYSTEM SHALL menghitung perubahan terhadap periode itu.
4. IF pembanding tidak ada, THEN THE SYSTEM SHALL menulis "belum ada pembanding", bukan 0%.

## R4. Grafik tren
1. WHEN pengguna membuka tren komoditas, THE SYSTEM SHALL mengirim grafik garis dengan pilihan 7, 30, dan 90 hari.
2. THE SYSTEM SHALL menampilkan harga terendah, tertinggi, rata-rata, dan perubahan periode sebagai teks.
3. WHERE data hari tertentu kosong, THE SYSTEM SHALL memutus garis, bukan mengisi angka karangan.
4. IF titik data kurang dari 3, THEN THE SYSTEM SHALL menampilkan teks saja dan alasannya.

## R5. Perbandingan antar pasar dan daerah
1. WHEN pengguna memilih komoditas, THE SYSTEM SHALL mengurutkan pasar dari termurah, beserta perubahan harganya.
2. THE SYSTEM SHALL menyediakan filter seluruh Jatim, daerah jangkauan, atau satu daerah.
3. WHERE data pasar tidak tersedia, THE SYSTEM SHALL memakai harga rata-rata daerah dan menandainya.

## R6. Barang yang paling bergerak
1. WHEN pengguna mengirim `/naikturun`, THE SYSTEM SHALL menampilkan 5 kenaikan dan 5 penurunan persen terbesar di daerahnya.
2. THE SYSTEM SHALL menyediakan pilihan kemarin, 7 hari, dan 30 hari.

## R7. Favorit dan broadcast ringkas
1. THE SYSTEM SHALL mengizinkan hingga 15 komoditas favorit per pengguna.
2. WHEN jadwal broadcast tiba, THE SYSTEM SHALL mengirim favorit dan pergerakan terbesar, bukan seluruh daftar.
3. IF tidak ada data baru sejak broadcast sebelumnya, THEN THE SYSTEM SHALL tidak mengirim broadcast.
4. IF Telegram meminta menunggu (rate limit), THEN THE SYSTEM SHALL menunggu lalu mengirim ulang.

## R8. Peluang beli di A, jual di B
1. WHEN pengguna mengirim `/peluang`, THE SYSTEM SHALL menampilkan maksimal 5 pasangan daerah (satu per komoditas) dengan persentase untung bersih tertinggi.
2. THE SYSTEM SHALL menghitung untung bersih setelah ongkos per satuan dan persentase susut.
3. THE SYSTEM SHALL hanya memakai daerah jangkauan yang dipilih pengguna.
4. THE SYSTEM SHALL hanya membandingkan komoditas, satuan, dan sumber yang sama, dengan tanggal data berjarak maksimal 7 hari, dan menandai serta menaruh di bawah harga yang tetap lebih dari 14 hari.
5. IF harga menyimpang lebih dari 50% dari median, THEN THE SYSTEM SHALL menandainya "perlu dicek" dan tidak memeringkatnya.
6. IF tidak ada untung bersih positif, THEN THE SYSTEM SHALL mengatakannya apa adanya.
7. THE SYSTEM SHALL menulis bahwa angka adalah estimasi dari harga pantauan.

## R9. Hitung untung
1. WHEN pengguna memasukkan harga beli, harga jual, jumlah, ongkos, dan susut, THE SYSTEM SHALL menampilkan modal, untung bersih, persen untung, dan harga jual impas.
2. WHEN dibuka dari sebuah peluang, THE SYSTEM SHALL mengisi harga beli dan jual, yang tetap bisa diubah.
3. IF masukan bukan angka positif yang wajar, THEN THE SYSTEM SHALL menjelaskan yang salah dan meminta ulang.

## R10. Alarm harga
1. THE SYSTEM SHALL mendukung alarm "di atas" dan "di bawah" harga tertentu, maksimal 10 per pengguna.
2. WHEN data baru memenuhi syarat, THE SYSTEM SHALL mengirim satu notifikasi.
3. WHILE syarat masih terpenuhi, THE SYSTEM SHALL tidak mengirim ulang sampai harga melewati batas kembali.

## R11. Mutu
1. THE SYSTEM SHALL menjawab permintaan teks dari database dalam 1 detik dan grafik dalam 3 detik (p95, di server target).
2. THE SYSTEM SHALL mencantumkan tanggal data dan sumber di setiap jawaban harga.
3. WHEN skema database berubah, THE SYSTEM SHALL membuat backup dulu dan mempertahankan data lama.
