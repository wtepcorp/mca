#!/usr/bin/env sh
set -eu

SERVICE_NAME="${MC_ADMIN_SERVICE_NAME:-mc-admin-dashboard}"
RUN_USER="${MC_ADMIN_USER:-${SUDO_USER:-$(id -un)}}"
BUILD_FRONTEND="${MC_ADMIN_BUILD_FRONTEND:-auto}"
AUTO_UPDATE="${MC_ADMIN_AUTO_UPDATE:-1}"
ADMIN_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

if [ "$(id -u)" -ne 0 ]; then
  printf '%s\n' "Run with sudo: sudo admin_dashboard/install_systemd.sh"
  exit 1
fi

install_apt_packages() {
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update
    apt-get install -y "$@"
  else
    printf '%s\n' "apt-get was not found. Install missing packages manually: $*"
    exit 1
  fi
}

ensure_command() {
  command_name="$1"
  shift
  if command -v "$command_name" >/dev/null 2>&1; then
    return 0
  fi
  install_apt_packages "$@"
}

node_major() {
  version=$(node -v 2>/dev/null || true)
  version=${version#v}
  printf '%s\n' "${version%%.*}"
}

install_nodejs_npm() {
  if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
    install_apt_packages nodejs npm
  fi

  major=$(node_major)
  if [ -z "$major" ] || [ "$major" -lt 18 ] 2>/dev/null; then
    printf '%s\n' "Node.js 18+ is required for frontend build. Installed: $(node -v 2>/dev/null || printf 'missing')"
    printf '%s\n' "Install Node.js 18+ manually or keep committed web/ files and set MC_ADMIN_BUILD_FRONTEND=never."
    exit 1
  fi
}

run_as_service_user() {
  if [ "$RUN_USER" != "root" ] && command -v runuser >/dev/null 2>&1; then
    (cd "$ADMIN_DIR" && runuser -u "$RUN_USER" -- "$@")
  else
    (cd "$ADMIN_DIR" && "$@")
  fi
}

should_build_frontend() {
  case "$BUILD_FRONTEND" in
    1|true|yes|always) return 0 ;;
    0|false|no|never) return 1 ;;
    auto|"") [ ! -f "$ADMIN_DIR/web/index.html" ] && return 0 || return 1 ;;
    *) printf '%s\n' "Unknown MC_ADMIN_BUILD_FRONTEND=$BUILD_FRONTEND. Use auto, always, or never."; exit 1 ;;
  esac
}

build_frontend() {
  if [ ! -f "$ADMIN_DIR/package.json" ] || ! should_build_frontend; then
    return 0
  fi

  install_nodejs_npm
  if [ -f "$ADMIN_DIR/package-lock.json" ]; then
    run_as_service_user npm ci
  else
    run_as_service_user npm install
  fi
  run_as_service_user npm run build
}

should_enable_auto_update() {
  case "$AUTO_UPDATE" in
    1|true|yes|always|auto|"") return 0 ;;
    0|false|no|never) return 1 ;;
    *) printf '%s\n' "Unknown MC_ADMIN_AUTO_UPDATE=$AUTO_UPDATE. Use 1 or 0."; exit 1 ;;
  esac
}

if ! command -v python3 >/dev/null 2>&1; then
  install_apt_packages python3
fi

PYTHON_BIN=$(command -v python3)

if [ ! -f "$ADMIN_DIR/config.json" ]; then
  printf '%s\n' "config.json not found in $ADMIN_DIR"
  exit 1
fi

build_frontend

if [ -f "$SERVICE_FILE" ]; then
  cp "$SERVICE_FILE" "$SERVICE_FILE.bak.$(date +%Y%m%d-%H%M%S)"
fi

cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Minecraft Admin Heatmap Dashboard
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$ADMIN_DIR
Environment=PYTHONUNBUFFERED=1
Environment=MC_ADMIN_SERVICE_NAME=$SERVICE_NAME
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
systemctl enable "$SERVICE_NAME.service"
systemctl restart "$SERVICE_NAME.service"
systemctl status "$SERVICE_NAME.service" --no-pager

if should_enable_auto_update; then
  if [ -d "$ADMIN_DIR/.git" ]; then
    MC_ADMIN_SERVICE_NAME="$SERVICE_NAME" MC_ADMIN_USER="$RUN_USER" MC_ADMIN_BUILD_FRONTEND="$BUILD_FRONTEND" "$ADMIN_DIR/install_auto_update.sh"
  else
    printf '%s\n' "Auto-update was not enabled because $ADMIN_DIR is not a git clone. Install via: git clone https://github.com/wtepcorp/mca.git admin_dashboard"
  fi
else
  printf '%s\n' "Auto-update disabled by MC_ADMIN_AUTO_UPDATE=$AUTO_UPDATE"
fi

printf '\n%s\n' "Installed $SERVICE_FILE"
printf '%s\n' "Dashboard directory: $ADMIN_DIR"
printf '%s\n' "Run user: $RUN_USER"
printf '%s\n' "Public URL: http://<SERVER_IP>:8765"
printf '%s\n' "Auto-update default: enabled for git clones; set MC_ADMIN_AUTO_UPDATE=0 to disable"
