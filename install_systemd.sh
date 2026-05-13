#!/usr/bin/env sh
set -eu

SERVICE_NAME="${MC_ADMIN_SERVICE_NAME:-mc-admin-dashboard}"
RUN_USER="${MC_ADMIN_USER:-${SUDO_USER:-$(id -un)}}"
ADMIN_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

if [ "$(id -u)" -ne 0 ]; then
  printf '%s\n' "Run with sudo: sudo admin_dashboard/install_systemd.sh"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update
    apt-get install -y python3
  else
    printf '%s\n' "python3 is missing and apt-get was not found. Install Python 3 manually."
    exit 1
  fi
fi

PYTHON_BIN=$(command -v python3)

if [ ! -f "$ADMIN_DIR/config.json" ]; then
  printf '%s\n' "config.json not found in $ADMIN_DIR"
  exit 1
fi

cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Minecraft Admin Heatmap Dashboard
After=network.target

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$ADMIN_DIR
ExecStart=$PYTHON_BIN $ADMIN_DIR/bin/mc_admin_dashboard.py --config $ADMIN_DIR/config.json
Restart=always
RestartSec=5
Nice=10
IOSchedulingClass=best-effort
IOSchedulingPriority=7

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now "$SERVICE_NAME.service"
systemctl status "$SERVICE_NAME.service" --no-pager

printf '\n%s\n' "Installed $SERVICE_FILE"
printf '%s\n' "Dashboard directory: $ADMIN_DIR"
printf '%s\n' "Run user: $RUN_USER"
