#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)

install_python3() {
  if command -v python3 >/dev/null 2>&1; then
    return 0
  fi

  if command -v apt-get >/dev/null 2>&1; then
    if [ "$(id -u)" -eq 0 ]; then
      apt-get update
      apt-get install -y python3
    elif command -v sudo >/dev/null 2>&1; then
      sudo apt-get update
      sudo apt-get install -y python3
    else
      printf '%s\n' "python3 is missing and sudo is not available. Install it as root: apt-get update && apt-get install -y python3"
      exit 1
    fi
  else
    printf '%s\n' "python3 is missing and apt-get was not found. Install Python 3 manually."
    exit 1
  fi
}

install_python3
cd "$SCRIPT_DIR" || exit 1
exec python3 "$SCRIPT_DIR/bin/mc_admin_dashboard.py" --config "$SCRIPT_DIR/config.json"
