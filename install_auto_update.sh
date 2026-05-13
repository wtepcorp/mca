#!/usr/bin/env sh
set -eu

SERVICE_NAME="${MC_ADMIN_SERVICE_NAME:-mc-admin-dashboard}"
RUN_USER="${MC_ADMIN_USER:-${SUDO_USER:-$(id -un)}}"
BUILD_FRONTEND="${MC_ADMIN_BUILD_FRONTEND:-auto}"
UPDATE_INTERVAL="${MC_ADMIN_UPDATE_INTERVAL:-1h}"
RANDOM_DELAY="${MC_ADMIN_UPDATE_RANDOM_DELAY:-10min}"
ADMIN_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
UPDATE_SERVICE_NAME="${SERVICE_NAME}-update"
UPDATE_SERVICE_FILE="/etc/systemd/system/${UPDATE_SERVICE_NAME}.service"
UPDATE_TIMER_FILE="/etc/systemd/system/${UPDATE_SERVICE_NAME}.timer"

if [ "$(id -u)" -ne 0 ]; then
  printf '%s\n' "Run with sudo: sudo admin_dashboard/install_auto_update.sh"
  exit 1
fi

if [ ! -f "$ADMIN_DIR/update.sh" ]; then
  printf '%s\n' "update.sh not found in $ADMIN_DIR"
  exit 1
fi

if [ ! -d "$ADMIN_DIR/.git" ]; then
  printf '%s\n' "Auto-update requires a git clone. Install with: git clone https://github.com/wtepcorp/mca.git admin_dashboard"
  exit 1
fi

if [ ! -f "/etc/systemd/system/${SERVICE_NAME}.service" ]; then
  printf '%s\n' "${SERVICE_NAME}.service is not installed yet. Run: sudo $ADMIN_DIR/install_systemd.sh"
  exit 1
fi

cat > "$UPDATE_SERVICE_FILE" <<EOF
[Unit]
Description=Minecraft Admin Dashboard Update
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=root
WorkingDirectory=$ADMIN_DIR
Environment=MC_ADMIN_SERVICE_NAME=$SERVICE_NAME
Environment=MC_ADMIN_RUN_USER=$RUN_USER
Environment=MC_ADMIN_BUILD_FRONTEND=$BUILD_FRONTEND
ExecStart=$ADMIN_DIR/update.sh
Nice=10
IOSchedulingClass=best-effort
IOSchedulingPriority=7
EOF

cat > "$UPDATE_TIMER_FILE" <<EOF
[Unit]
Description=Run Minecraft Admin Dashboard Update Periodically

[Timer]
OnBootSec=10min
OnUnitActiveSec=$UPDATE_INTERVAL
RandomizedDelaySec=$RANDOM_DELAY
Persistent=true
Unit=${UPDATE_SERVICE_NAME}.service

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now "${UPDATE_SERVICE_NAME}.timer"
systemctl status "${UPDATE_SERVICE_NAME}.timer" --no-pager

printf '\n%s\n' "Installed $UPDATE_SERVICE_FILE"
printf '%s\n' "Installed $UPDATE_TIMER_FILE"
printf '%s\n' "Update interval: $UPDATE_INTERVAL, randomized delay: $RANDOM_DELAY"
printf '%s\n' "Manual update run: sudo systemctl start ${UPDATE_SERVICE_NAME}.service"
