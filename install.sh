#!/usr/bin/env bash
# MZ1312 Orchestrator — installer
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/thotsl4yer69/mz1312-orchestrator/main/install.sh | bash
#   ./install.sh              # local install
#   ./install.sh --systemd    # also install systemd unit
set -euo pipefail

REPO_URL="${MZ1312_REPO_URL:-https://github.com/thotsl4yer69/mz1312-orchestrator.git}"
INSTALL_DIR="${MZ1312_HOME:-$HOME/.mz1312}"
VENV_DIR="$INSTALL_DIR/venv"
PYTHON_BIN="${PYTHON_BIN:-python3}"

c_g(){ printf '\033[32m%s\033[0m\n' "$*"; }
c_y(){ printf '\033[33m%s\033[0m\n' "$*"; }
c_r(){ printf '\033[31m%s\033[0m\n' "$*"; }

require(){ command -v "$1" >/dev/null 2>&1 || { c_r "missing: $1"; exit 1; }; }
require git
require "$PYTHON_BIN"

c_g "▸ installing MZ1312 orchestrator → $INSTALL_DIR"

if [ -d "$INSTALL_DIR/.git" ]; then
  c_y "  existing install detected — pulling updates"
  git -C "$INSTALL_DIR" pull --ff-only
else
  mkdir -p "$INSTALL_DIR"
  git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi

c_g "▸ creating venv"
"$PYTHON_BIN" -m venv "$VENV_DIR"
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet -r "$INSTALL_DIR/requirements.txt"

c_g "▸ linking binary → /usr/local/bin/mz1312"
SHIM="/usr/local/bin/mz1312"
if [ -w /usr/local/bin ] || [ "$(id -u)" -eq 0 ]; then
  cat >"$SHIM" <<EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/python" "$INSTALL_DIR/orchestrator.py" "\$@"
EOF
  chmod +x "$SHIM"
else
  c_y "  /usr/local/bin not writable — installing to ~/.local/bin instead"
  mkdir -p "$HOME/.local/bin"
  SHIM="$HOME/.local/bin/mz1312"
  cat >"$SHIM" <<EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/python" "$INSTALL_DIR/orchestrator.py" "\$@"
EOF
  chmod +x "$SHIM"
  c_y "  ensure ~/.local/bin is in PATH"
fi

if [ "${1:-}" = "--systemd" ]; then
  c_g "▸ writing systemd unit"
  UNIT=/etc/systemd/system/mz1312.service
  sudo tee "$UNIT" >/dev/null <<EOF
[Unit]
Description=MZ1312 Orchestrator
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$INSTALL_DIR
ExecStart=$VENV_DIR/bin/python $INSTALL_DIR/orchestrator.py shell
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
  sudo systemctl daemon-reload
  sudo systemctl enable --now mz1312.service
  c_g "  systemd unit started"
fi

c_g "▸ done"
echo
echo "  config: $INSTALL_DIR/config.yaml"
echo "  run:    mz1312 status"
echo "         mz1312 run \"deploy drifter to garage-pi\""
echo "         mz1312 shell"
