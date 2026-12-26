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
DEBIAN_FRONTEND=noninteractive apt-get install -yq git curl ca-certificates iproute2 python3 python3-venv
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
# Readable by nginx; holds only the price file.
install -d -o "$RUN_USER" -g "$RUN_USER" -m 755 "$DIR/public"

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

say "Mengisi harga 10 hari kerja terakhir (sekitar 12 menit)"
systemctl stop bakobot 2>/dev/null || true
(cd "$DIR" && as_bot LOG_LEVEL=WARNING "$DIR/venv/bin/python" -m scripts.isi_histori --hari 10) ||
  echo "Sebagian data belum terisi. Bot akan mencoba lagi sesuai jadwal."

say "Menyiapkan web"
web_ok=1
others=$(find /etc/nginx/sites-enabled -mindepth 1 ! -name default ! -name bakobot 2>/dev/null || true)
port80=$(ss -ltnpH 'sport = :80')
if [[ -n $port80 && $port80 != *nginx* ]]; then
  echo "Port 80 sudah dipakai program lain, jadi web BakoBot tidak dipasang. Bot tetap jalan."
  web_ok=0
elif [[ ! -e /etc/nginx/sites-available/bakobot && -n $others ]]; then
  echo "Server ini sudah punya situs nginx lain, jadi web BakoBot tidak dipasang otomatis."
  echo "Contoh pengaturannya ada di $DIR/deploy/nginx-bakobot.conf."
  web_ok=0
else
  DEBIAN_FRONTEND=noninteractive apt-get install -yq nginx
  # Keep an installed copy: certbot may have added HTTPS to it.
  if [[ ! -e /etc/nginx/sites-available/bakobot ]]; then
    install -m 644 "$DIR/deploy/nginx-bakobot.conf" /etc/nginx/sites-available/bakobot
    # nginx refuses to start on servers without IPv6 if this line stays.
    [[ -e /proc/net/if_inet6 ]] || sed -i '/\[::\]/d' /etc/nginx/sites-available/bakobot
  fi
  ln -sf ../sites-available/bakobot /etc/nginx/sites-enabled/bakobot
  rm -f /etc/nginx/sites-enabled/default
  nginx -t -q || die "pengaturan nginx bermasalah, lihat pesan di atas."
  systemctl enable -q nginx
  systemctl reload-or-restart nginx
  if command -v ufw >/dev/null && [[ $(ufw status) == 'Status: active'* ]]; then
    ufw allow 80/tcp >/dev/null
  fi
  if ! grep -q '^WEB_URL=http' "$DIR/.env"; then
    ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p')
    # A computer without a public address is still reachable over Tailscale.
    tailnet=$(tailscale ip -4 2>/dev/null | head -n 1 || true)
    if [[ -n $tailnet ]]; then
      sed -i "s|^WEB_URL=.*|WEB_URL=http://$tailnet|" "$DIR/.env"
      echo "Web hanya bisa dibuka dari perangkat di Tailscale Anda atau jaringan yang sama."
    elif [[ -z $ip || $ip =~ ^(10|127|192\.168|172\.(1[6-9]|2[0-9]|3[01])|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7]))\. ]]; then
      echo "IP publik server tidak terbaca. Isi WEB_URL=http://IP-PUBLIK di $DIR/.env,"
      echo "lalu jalankan: sudo systemctl restart bakobot"
    else
      sed -i "s|^WEB_URL=.*|WEB_URL=http://$ip|" "$DIR/.env"
    fi
  fi
fi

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
[[ $web_ok -eq 0 ]] || ! grep -q '^WEB_URL=http' "$DIR/.env" || printf '\nWeb: %s\n' "$(sed -n 's/^WEB_URL=//p' "$DIR/.env")"
cat <<'TEXT'

SELESAI. Bot sudah menyala dan akan hidup lagi sendiri setelah server restart.
Buka Telegram, kirim /start, pilih daerah, lalu /cek.

Lihat log  : sudo journalctl -u bakobot -f
Perbarui   : sudo bash /opt/bakobot/deploy/install.sh

Terakhir: mengisi histori lama untuk perbandingan 30 hari (sekitar 20 menit).
Bot sudah bisa dipakai. Boleh dihentikan dengan Ctrl+C dan dilanjutkan lain kali.
TEXT
(cd "$DIR" && as_bot LOG_LEVEL=ERROR "$DIR/venv/bin/python" -m scripts.isi_histori --hari 25 --tanpa-bi) ||
  echo "Histori lama belum lengkap. Jalankan skrip ini lagi untuk melanjutkan."
}

main "$@"
exit
