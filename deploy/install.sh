#!/usr/bin/env bash
# Install or update BakoBot on Ubuntu 22.04+/Debian 12+. Safe to run again.
#   sudo bash install.sh [branch]
set -euo pipefail

REPO=${BAKOBOT_REPO:-https://github.com/rab781/BakoBot.git}
DIR=/opt/bakobot
RUN_USER=bakobot

say() { printf '\n==> %s\n' "$*"; }
die() { printf '\nGAGAL: %s\n' "$*" >&2; exit 1; }
as_bot() { runuser -u "$RUN_USER" -- env HOME="$DIR/data" PYTHONDONTWRITEBYTECODE=1 "$@"; }

# Bash reads scripts as it runs them. The function makes it read all of this first,
# so an update may safely replace this very file.
main() {
[[ $EUID -eq 0 ]] || die "jalankan dengan sudo."
command -v apt-get >/dev/null || die "skrip ini hanya untuk Ubuntu/Debian."

say "Memasang paket sistem"
apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -yq git curl ca-certificates python3 python3-venv
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' ||
  die "butuh Python 3.10 atau lebih baru. Pakai Ubuntu 22.04 ke atas."

say "Mengecek akses ke sumber harga dari server ini"
today=$(date +%F)
if curl -fsS -m 30 -o /dev/null -d "tanggal=$today" -d "tanggal_pembanding=$today" \
  -d kode_provinsi=35 -d kode_kab_kota=3509 \
  https://api-sp2kp.kemendag.go.id/report/api/average-price/generate-perbandingan-harga; then
  echo "SP2KP bisa diakses."
else
  die "SP2KP tidak bisa diakses dari server ini, jadi bot tidak akan punya data. Coba lagi nanti, atau pakai VPS lain."
fi

say "Mengambil kode BakoBot"
id "$RUN_USER" >/dev/null 2>&1 ||
  useradd --system --home-dir "$DIR/data" --no-create-home --shell /usr/sbin/nologin "$RUN_USER"
if [[ -d $DIR/.git ]]; then
  branch=${1:-$(git -C "$DIR" rev-parse --abbrev-ref HEAD)}
  git -C "$DIR" fetch -q origin "$branch"
  git -C "$DIR" checkout -q "$branch"
  git -C "$DIR" merge -q --ff-only FETCH_HEAD ||
    die "ada perubahan lokal di $DIR. Tidak ada yang ditimpa."
else
  branch=${1:-main}
  git clone -q --branch "$branch" "$REPO" "$DIR"
fi
[[ -f $DIR/deploy/bakobot.service ]] || die "branch '$branch' belum berisi versi VPS."
echo "Branch: $branch ($(git -C "$DIR" rev-parse --short HEAD))"

say "Memasang dependensi Python (beberapa menit)"
[[ -x $DIR/venv/bin/python ]] || python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install -q --disable-pip-version-check -r "$DIR/requirements.txt"
install -d -o "$RUN_USER" -g "$RUN_USER" -m 750 "$DIR/data" "$DIR/logs" "$DIR/backups"

if [[ ! -f $DIR/.env ]]; then
  say "Pengaturan bot"
  echo "Token tidak akan terlihat saat ditempel. Tekan Enter setelahnya."
  while true; do
    read -rsp "Token dari BotFather: " token </dev/tty; echo
    [[ $token =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] || { echo "Format token salah, coba lagi."; continue; }
    # Pass the URL on stdin so the token does not show up in the process list.
    if curl -fsS -m 20 -o /dev/null -K - <<<"url = \"https://api.telegram.org/bot$token/getMe\""; then
      break
    fi
    echo "Telegram menolak token itu atau tidak bisa dihubungi. Coba lagi (Ctrl+C untuk batal)."
  done
  while true; do
    read -rp "Chat ID admin untuk laporan (Enter untuk lewati): " admin </dev/tty
    [[ $admin =~ ^-?[0-9]*$ ]] && break
    echo "Chat ID hanya berisi angka."
  done
  umask 077
  sed -e "s|^TELEGRAM_BOT_TOKEN=.*|TELEGRAM_BOT_TOKEN=$token|" \
    -e "s|^ADMIN_CHAT_ID=.*|ADMIN_CHAT_ID=$admin|" "$DIR/.env.example" >"$DIR/.env.tmp"
  mv "$DIR/.env.tmp" "$DIR/.env"
  umask 022
fi
chown root:"$RUN_USER" "$DIR/.env"
chmod 640 "$DIR/.env"

say "Mengisi harga 10 hari kerja terakhir (sekitar 5 menit)"
systemctl stop bakobot 2>/dev/null || true
(cd "$DIR" && as_bot LOG_LEVEL=WARNING "$DIR/venv/bin/python" -m scripts.isi_histori --hari 10) ||
  echo "Sebagian data belum terisi. Bot akan mencoba lagi sesuai jadwal."

say "Menyalakan bot"
install -m 644 "$DIR/deploy/bakobot.service" /etc/systemd/system/bakobot.service
systemctl daemon-reload
systemctl enable -q bakobot
systemctl restart bakobot
sleep 8
if ! systemctl is-active -q bakobot; then
  journalctl -u bakobot -n 20 --no-pager
  die "bot tidak mau menyala. Lihat pesan di atas."
fi
cat <<'TEXT'

SELESAI. Bot sudah menyala dan akan hidup lagi sendiri setelah server restart.
Buka Telegram, kirim /start, pilih daerah, lalu /cek.

Lihat log  : sudo journalctl -u bakobot -f
Perbarui   : sudo bash /opt/bakobot/deploy/install.sh
TEXT
}

main "$@"
exit
