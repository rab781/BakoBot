# Task: Asisten Makelar

## Fase 1: Data
- [x] 1. Verifikasi sumber: SP2KP dipakai; rincian di bawah hanya untuk Siskaperbapo
- [ ] 1b. Verifikasi Siskaperbapo bila aksesnya pulih (data per pasar)
  - [ ] 1.0 Jalankan scraper dari **mesin tempat bot akan di-deploy**; pastikan tidak dijawab 403
        (26 Des 2026: server cloud pengembangan ditolak, lihat `design.md`)
  - [ ] 1.1 Pastikan cara mendapat daftar pasar dan kodenya; tentukan apakah parameter `pasar` bekerja
  - [ ] 1.2 Cek data tanggal lampau, jam pembaruan, serta aturan akses situs (`robots.txt`)
  - [ ] 1.3 Cek apakah tersedia harga produsen di samping harga konsumen
  - [ ] 1.4 Simpan HTML asli ke `tests/fixtures/` dan perbarui `design.md`
- [x] 2. Skema baru dan migrasi bertahap dengan backup otomatis _R1.3, R11.3_
- [x] 3. Kolektor
  - [x] 3.1 Bedakan gagal dan kosong di scraper(tanpa data pasar) _R1.4, R1.6_
  - [x] 3.2 `services/collector.py`: berurutan, berjeda, coba ulang, ringkasan admin _R1.1, R1.4, R1.5_
  - [x] 3.3 Jadwalkan terpisah; broadcast membaca database _R1.1, R2.6_
- [x] 4. Skrip pengisian mundur yang bisa dilanjutkan _R1.7_

**Gerbang fase 1:** koleksi berjalan 3 hari berturut-turut tanpa intervensi.

## Fase 2: Tampilan ringkas
- [x] 5. `services/analytics.py`: harga terbaru dan perubahan periode _R3.1–R3.4_
- [x] 5b. Harga grosir dan produsen PIHPS BI di bot dan web
- [ ] 6. Menu, `/cek` berkategori dan berhalaman, `/cari` _R2.1–R2.5, R11.2_
- [ ] 7. Favorit dan broadcast ringkas _R7.1, R7.2_
- [x] 7b. Broadcast hanya bila ada data baru; tangani rate limit _R7.3, R7.4_

## Fase 3: Analisis
- [ ] 8. Grafik tren 7/30/90 hari _R4.1–R4.4_
- [ ] 9. Banding pasar dengan filter; arahkan `/termurah` ke sini _R5.1–R5.3_
- [ ] 10. `/naikturun` _R6.1, R6.2_

## Fase 4: Alat makelar
- [x] 11. Pengaturan daerah jangkauan, ongkos, dan susut _R8.2, R8.3_
- [x] 12. `services/opportunity.py` dan `/peluang` _R8.1–R8.7_
- [ ] 13. Kalkulator `/hitung` _R9.1–R9.3_
- [x] 14. Alarm harga _R10.1–R10.3_

**Gerbang fase 4:** minta 2–3 makelar mencoba, lalu bandingkan angka peluang dengan harga nyata.

Setiap task mencakup tesnya sendiri. Ukur waktu respons (R11.1) di akhir fase 2 dan 3.
