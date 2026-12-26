#!/usr/bin/env bash
# Run a Cloudflare Tunnel for the web page as its own service.
#   sudo bash tunnel-cloudflare.sh        install, or replace the token
#   sudo bash tunnel-cloudflare.sh hapus  remove
# Another cloudflared service on the same computer (cloudflared.service and
# /etc/cloudflared) is never read, changed or stopped.
set -euo pipefail

NAME=bakobot-tunnel
CONF=/etc/$NAME
UNIT=/etc/systemd/system/$NAME.service

die() {
  echo "GAGAL: $*" >&2
  exit 1
}

remove() {
  systemctl disable -q --now "$NAME" 2>/dev/null || true
  rm -f "$UNIT" "$CONF/config.yml" "$CONF/token.env"
  rmdir "$CONF" 2>/dev/null || true
  systemctl daemon-reload
  echo "Layanan $NAME sudah dihapus. Tunnel lain di komputer ini tidak diubah."
}

install_service() {
  local binary token id started
  binary=$(command -v cloudflared) || die "cloudflared belum terpasang di komputer ini."

  echo "Tempel token tunnel BakoBot dari Cloudflare, lalu Enter (tidak akan terlihat)."
  read -rsp "Token: " token
  echo
  # Accept the whole command copied from the dashboard as well.
  token=$(grep -oE 'eyJ[A-Za-z0-9+/=_-]+' <<<"$token" | head -n 1) || die "itu bukan token tunnel. Token diawali eyJ."
  id=$(base64 -d <<<"$token" 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin)["t"])' 2>/dev/null) ||
    die "token tidak lengkap. Salin ulang dari Cloudflare."
  # Patterns go through a pipe, so the token never shows in the process list.
  if grep -qrsF -f <(printf '%s\n' "$id" "$token") /etc/cloudflared /etc/systemd/system/cloudflared.service; then
    die "token itu milik tunnel yang sudah dipakai layanan lain di komputer ini. Pakai token tunnel BakoBot."
  fi

  install -d -m 755 "$CONF"
  # Without its own file, cloudflared would load /etc/cloudflared/config.yml.
  echo "no-autoupdate: true" >"$CONF/config.yml"
  (umask 077 && echo "TUNNEL_TOKEN=$token" >"$CONF/token.env")
  chmod 600 "$CONF/token.env"
  cat >"$UNIT" <<UNIT_TEXT
[Unit]
Description=Cloudflare Tunnel for the BakoBot web page
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
EnvironmentFile=$CONF/token.env
ExecStart=$binary --config $CONF/config.yml --no-autoupdate tunnel run
DynamicUser=yes
ProtectHome=yes
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT_TEXT
  systemctl daemon-reload
  systemctl enable -q "$NAME"
  started=$(date +%s)
  systemctl restart "$NAME"

  echo "Menyambungkan ke Cloudflare..."
  for _ in $(seq 20); do
    sleep 2
    if [[ $(journalctl -u "$NAME" --since "@$started" --no-pager 2>/dev/null) == *"Registered tunnel connection"* ]]; then
      echo
      echo "SELESAI. Tunnel $id tersambung."
      echo "Tunnel tetap jalan setelah SSH ditutup dan setelah komputer restart."
      return
    fi
  done
  journalctl -u "$NAME" -n 15 --no-pager
  die "tunnel belum tersambung dalam 40 detik. Lihat pesan di atas."
}

main() {
  [[ $EUID -eq 0 ]] || die "jalankan dengan sudo."
  case ${1:-pasang} in
    pasang) install_service ;;
    hapus) remove ;;
    *) die "pilihan tidak dikenal. Kosongkan untuk memasang, atau tulis: hapus" ;;
  esac
}

main "$@"
