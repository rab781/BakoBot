#!/usr/bin/env bash
# Open or close the web page to the public through Tailscale Funnel.
#   sudo bash /opt/bakobot/deploy/web-publik.sh        open
#   sudo bash /opt/bakobot/deploy/web-publik.sh tutup  close
# Only the web page on port 80 is shared: not SSH, not the bot, not other ports.
set -euo pipefail

ENV_FILE=/opt/bakobot/.env

die() {
  echo "GAGAL: $*" >&2
  exit 1
}

set_url() {
  sed -i "s|^WEB_URL=.*|WEB_URL=$1|" "$ENV_FILE"
  grep -q '^WEB_URL=' "$ENV_FILE" || echo "WEB_URL=$1" >>"$ENV_FILE"
  systemctl restart bakobot
}

main() {
  [[ $EUID -eq 0 ]] || die "jalankan dengan sudo."
  command -v tailscale >/dev/null || die "Tailscale belum terpasang di komputer ini."
  [[ -f $ENV_FILE ]] || die "BakoBot belum terpasang. Jalankan install.sh dulu."

  case ${1:-buka} in
    tutup)
      tailscale funnel --https=443 off || die "Funnel tidak bisa ditutup. Lihat pesan di atas."
      set_url "http://$(tailscale ip -4 | head -n 1)"
      echo "Web sudah ditutup dari publik. Sekarang hanya bisa dibuka lewat Tailscale."
      ;;
    buka)
      # Never publish another site that happens to use port 80.
      page=$(curl -fsS -m 10 http://127.0.0.1/ || true)
      [[ $page == *BakoBot* ]] || die "port 80 tidak menampilkan web BakoBot, jadi tidak ada yang dibuka."
      status=$(tailscale funnel status 2>/dev/null || true)
      if [[ $status == *https://* && $status != *"proxy http://127.0.0.1:80"* ]]; then
        die "Tailscale di komputer ini sudah menyajikan hal lain. Cek: tailscale funnel status"
      fi
      echo "Kalau muncul alamat login.tailscale.com, buka di browser dan setujui Funnel."
      tailscale funnel --bg --https=443 80 || die "Funnel tidak bisa dinyalakan. Lihat pesan di atas."
      name=$(tailscale status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
      [[ $name == *.ts.net ]] || die "alamat Tailscale tidak terbaca. Lihat: tailscale funnel status"
      set_url "https://$name"
      echo
      echo "Web publik: https://$name"
      echo "Alamat baru bisa butuh sekitar 10 menit sampai terbuka dari semua jaringan."
      echo "Menutup lagi: sudo bash /opt/bakobot/deploy/web-publik.sh tutup"
      ;;
    *) die "pilihan tidak dikenal. Kosongkan untuk membuka, atau tulis: tutup" ;;
  esac
}

main "$@"
