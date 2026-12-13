#!/usr/bin/env bash
# Installs two systemd services for the current user, from the repo folder:
#   longtail-radar  - the 24/7 scan loop (reads .env)
#   longtail-web    - dashboard on 127.0.0.1:${PORT:-8090}
# Usage: cd ~/longtail-radar && bash deploy/install.sh        (DRY_RUN=1 to only print the units)
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
U="$(id -un)"
PY="$(command -v python3)"
PORT="${PORT:-8090}"
[ -f "$DIR/.env" ] || { echo "no $DIR/.env with COINGECKO_DEMO_KEY"; exit 1; }
grep -q '^COINGECKO_DEMO_KEY=.\+' "$DIR/.env" || { echo ".env has no COINGECKO_DEMO_KEY"; exit 1; }

unit() { # name, description, exec
cat <<UNIT
[Unit]
Description=$2
After=network-online.target
Wants=network-online.target

[Service]
User=$U
WorkingDirectory=$DIR
EnvironmentFile=$DIR/.env
Environment=PYTHONUNBUFFERED=1 PORT=$PORT
ExecStart=$PY -m $3
Restart=always
RestartSec=20

[Install]
WantedBy=multi-user.target
UNIT
}

if [ "${DRY_RUN:-}" = 1 ]; then unit longtail-radar "Long Tail radar scan loop" radar.loop; unit longtail-web "Long Tail radar dashboard" radar.serve; exit 0; fi
sudo -n true 2>/dev/null || { echo "needs passwordless sudo"; exit 1; }
unit longtail-radar "Long Tail radar scan loop" radar.loop | sudo tee /etc/systemd/system/longtail-radar.service >/dev/null
unit longtail-web "Long Tail radar dashboard" radar.serve | sudo tee /etc/systemd/system/longtail-web.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now longtail-radar longtail-web
sudo systemctl restart longtail-radar longtail-web
sleep 3
systemctl --no-pager --lines=5 status longtail-radar longtail-web | grep -E 'Active|pass ok|Error' || true
curl -s -o /dev/null -w "dashboard http %{http_code} on 127.0.0.1:$PORT\n" "http://127.0.0.1:$PORT/" || true
echo "logs: journalctl -u longtail-radar -f"
