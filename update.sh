#!/usr/bin/env sh
set -eu

SERVICE_NAME="${MC_ADMIN_SERVICE_NAME:-mc-admin-dashboard}"
RUN_USER="${MC_ADMIN_RUN_USER:-${SUDO_USER:-}}"
BUILD_FRONTEND="${MC_ADMIN_BUILD_FRONTEND:-auto}"
FORCE_RESTART="${MC_ADMIN_FORCE_RESTART:-0}"
SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
UPDATED=0
BUILT_FRONTEND=0

install_apt_packages() {
  if ! command -v apt-get >/dev/null 2>&1; then
    printf '%s\n' "apt-get was not found. Install missing packages manually: $*"
    exit 1
  fi

  if [ "$(id -u)" -eq 0 ]; then
    apt-get update
    apt-get install -y "$@"
  elif command -v sudo >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y "$@"
  else
    printf '%s\n' "Missing packages and sudo is not available. Install as root: apt-get update && apt-get install -y $*"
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

install_python3() {
  ensure_command python3 python3
}

install_git() {
  ensure_command git git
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

run_repo_cmd() {
  if [ "$(id -u)" -eq 0 ] && [ -n "$RUN_USER" ] && [ "$RUN_USER" != "root" ] && command -v runuser >/dev/null 2>&1; then
    (cd "$SCRIPT_DIR" && runuser -u "$RUN_USER" -- "$@")
  else
    (cd "$SCRIPT_DIR" && "$@")
  fi
}

pull_repo() {
  if [ ! -d "$SCRIPT_DIR/.git" ]; then
    printf '%s\n' "No .git directory found; skipping git pull."
    return 0
  fi

  install_git
  before=$(run_repo_cmd git rev-parse HEAD 2>/dev/null || printf '')
  run_repo_cmd git pull --ff-only
  after=$(run_repo_cmd git rev-parse HEAD 2>/dev/null || printf '')
  if [ -n "$before" ] && [ -n "$after" ] && [ "$before" != "$after" ]; then
    UPDATED=1
    printf '%s\n' "Repository updated: $before -> $after"
  else
    printf '%s\n' "Repository already up to date."
  fi
}

should_build_frontend() {
  case "$BUILD_FRONTEND" in
    1|true|yes|always) return 0 ;;
    0|false|no|never) return 1 ;;
    auto|"") [ ! -f "$SCRIPT_DIR/web/index.html" ] && return 0 || return 1 ;;
    *) printf '%s\n' "Unknown MC_ADMIN_BUILD_FRONTEND=$BUILD_FRONTEND. Use auto, always, or never."; exit 1 ;;
  esac
}

build_frontend() {
  if [ ! -f "$SCRIPT_DIR/package.json" ]; then
    return 0
  fi

  if ! should_build_frontend; then
    printf '%s\n' "Frontend build skipped; using existing web/ files. Set MC_ADMIN_BUILD_FRONTEND=always to rebuild on server."
    return 0
  fi

  install_nodejs_npm
  if [ -f "$SCRIPT_DIR/package-lock.json" ]; then
    run_repo_cmd npm ci
  else
    run_repo_cmd npm install
  fi
  run_repo_cmd npm run build
  BUILT_FRONTEND=1
}

should_restart_service() {
  case "$FORCE_RESTART" in
    1|true|yes|always) return 0 ;;
  esac
  [ "$UPDATED" = "1" ] || [ "$BUILT_FRONTEND" = "1" ]
}

restart_service() {
  if ! command -v systemctl >/dev/null 2>&1; then
    printf '%s\n' "systemctl not found; restart manually if dashboard is running."
    return 0
  fi

  if ! systemctl cat "${SERVICE_NAME}.service" >/dev/null 2>&1; then
    printf '%s\n' "${SERVICE_NAME}.service is not installed; skipping restart."
    return 0
  fi

  if [ "$(id -u)" -eq 0 ]; then
    systemctl restart "${SERVICE_NAME}.service"
    systemctl status "${SERVICE_NAME}.service" --no-pager
  elif command -v sudo >/dev/null 2>&1; then
    sudo systemctl restart "${SERVICE_NAME}.service"
    sudo systemctl status "${SERVICE_NAME}.service" --no-pager
  else
    printf '%s\n' "sudo is not available; run: systemctl restart ${SERVICE_NAME}.service"
  fi
}

install_python3
cd "$SCRIPT_DIR" || exit 1

pull_repo
build_frontend

python3 -m py_compile bin/mc_admin_dashboard.py app/*.py
if should_restart_service; then
  restart_service
else
  printf '%s\n' "No update installed and frontend was not rebuilt; service restart skipped."
fi

printf '%s\n' "Update finished. Local health check: curl http://127.0.0.1:8765/api/health"
