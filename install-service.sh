#!/usr/bin/env bash
# Install signd as a systemd *user* service that starts at login (and, with
# linger, at boot). Run from anywhere; paths are filled in from this checkout.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
py="$here/.venv/bin/python"
[ -x "$py" ] || { echo "Create the venv first: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"; exit 1; }
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$unit_dir"
cat > "$unit_dir/led-sign.service" <<UNIT
[Unit]
Description=LED door sign scheduler (CoolLEDX BLE)
After=bluetooth.target

[Service]
WorkingDirectory=$here
ExecStart=$py $here/signd.py
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now led-sign
echo "Installed. Logs: journalctl --user -u led-sign -f"
echo "To keep it running while logged out: loginctl enable-linger \$USER"
