"""Static constants used by the bot."""

MESSAGES = {
    "welcome": (
        "🌾 Selamat datang di BakoBot, bot harga bahan pokok se-Jawa!\n\n"
        "Bot ini akan membantu Anda mengecek harga komoditas "
        "berdasarkan daerah pilihan.\n\n"
        "Gunakan /help untuk melihat command yang tersedia."
    ),
    "help": (
        "📖 Panduan Bot\n\n"
        "/start - Mulai menggunakan bot\n"
        "/help - Tampilkan bantuan\n"
        "/cek - Harga eceran, grosir, dan produsen di daerah Anda\n"
        "/naikturun - Barang yang paling naik dan turun di daerah Anda\n"
        "/favorit - Pilih barang yang masuk kiriman harian\n"
        "/termurah - Bandingkan harga antar daerah (misal: /termurah bawang merah)\n"
        "/peluang - Cari daerah beli dan jual yang untung\n"
        "/hitung - Hitung modal, untung, dan harga impas\n"
        "/atur - Atur ongkos, susut, dan jangkauan untuk /peluang\n"
        "/alarm - Beri tahu kalau harga mencapai batas Anda\n"
        "/daerah - Pilih atau ganti daerah\n"
        "/stop - Berhenti menerima update otomatis"
    ),
    "loading": "⏳ Mengambil data harga komoditas...",
    "rate_limit": "⏱️ Terlalu banyak permintaan. Mohon tunggu sebentar.",
    "no_region": "❌ Anda belum memilih daerah. Gunakan /daerah terlebih dahulu.",
    "source_failed": (
        "⚠️ Sumber data sedang tidak bisa diakses dan belum ada harga tersimpan "
        "untuk {daerah}. Silakan coba lagi nanti."
    ),
    "no_data": "❌ Belum ada harga untuk {daerah} dalam 30 hari terakhir.",
    "error": "⚠️ Terjadi kesalahan. Silakan coba lagi nanti.",
}

KOMODITAS_EMOJI_MAP = {
    "beras": "🌾",
    "gula": "🍬",
    "minyak": "🛢️",
    "telur": "🥚",
    "ayam": "🐔",
    "daging": "🥩",
    "sapi": "🥩",
    "cabai": "🌶️",
    "cabe": "🌶️",
    "bawang": "🧅",
    "tomat": "🍅",
}

DEFAULT_COMMODITY_EMOJI = "📦"
TELEGRAM_MESSAGE_LIMIT = 4096
SAFE_TELEGRAM_MESSAGE_LIMIT = 3900

DATA_SOURCES = {
    "eceran": "SP2KP Kementerian Perdagangan",
    "grosir": "PIHPS Bank Indonesia",
    "produsen": "PIHPS Bank Indonesia",
}
PRICE_TYPE_LABELS = {
    "eceran": "Harga eceran",
    "grosir": "Harga grosir",
    "produsen": "Harga produsen",
}
