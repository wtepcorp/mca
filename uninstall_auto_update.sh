#!/usr/bin/env sh
set -eu

SERVICE_NAME="${MC_ADMIN_SERVICE_NAME:-mc-admin-dashboard}"
UPDATE_SERVICE_NAME="${SERVICE_NAME}-update"
UPDATE_SERVICE_FILE="/etc/systemd/system/${UPDATE_SERVICE_NAME}.service"
UPDATE_TIMER_FILE="/etc/systemd/system/${UPDATE_SERVICE_NAME}.timer"

if [ "$(id -u)" -ne 0 ]; then
  printf '%s\n' "Run with sudo: sudo admin_dashboard/uninstall_auto_update.sh"
  exit 1
fi

systemctl disable --now "${UPDATE_SERVICE_NAME}.timer" 2>/dev/null || true
rm -f "$UPDATE_SERVICE_FILE" "$UPDATE_TIMER_FILE"
systemctl daemon-reload

printf '%s\n' "Removed ${UPDATE_SERVICE_NAME}.service and ${UPDATE_SERVICE_NAME}.timer"
