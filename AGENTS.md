# Panduan agent

Baca sebelum mengubah kode:
1. `.kiro/steering/` berisi arah produk, aturan teknis, dan struktur folder.
2. `.kiro/specs/ROADMAP.md` berisi urutan fase.
3. `.kiro/specs/asisten-makelar/` berisi `requirements.md` → `design.md` → `tasks.md`.

Cara kerja:
- Kerjakan **satu task** dari `tasks.md` sesuai urutan; jangan melompati gerbang fase.
- Tiap task menyebut nomor kebutuhan (mis. _R3.2_). Kriteria itu yang diuji.
- Task selesai bila tes dan lint lulus; setelah itu baru centang `[x]`.
- Kalau implementasi harus menyimpang dari desain, ubah `design.md` di commit yang sama.
