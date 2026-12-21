#!/usr/bin/env bash
set -euo pipefail

# 1. Create userspace directories
EDAM_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/edam-studio"
mkdir -p "$EDAM_HOME"/{models,generated,zen-cache} "$HOME/.local/bin" "$HOME/.config/systemd/user"

# 2. Pull image (or load from offline Zenodo tarball if present)
CONTAINER_RT="${CONTAINER_RT:-docker}" # Set to 'podman' if preferred
if ! $CONTAINER_RT image inspect loctet/edam-studio:latest >/dev/null 2>&1; then
    $CONTAINER_RT pull loctet/edam-studio:latest
fi

# 3. Seed built-in models into userspace so you can add custom .edam files seamlessly
$CONTAINER_RT run --rm --entrypoint bash loctet/edam-studio:latest \
    -c "tar -cf - -C /app/Studio/edams-models ." | tar -xf - -C "$EDAM_HOME/models"

# 4. Create rootless systemd user unit
cat <<EOF > "$HOME/.config/systemd/user/edam-studio.service"
[Unit]
Description=EDAM Studio Userspace Daemon (ECOOP 2026 Artifact)
After=network.target

[Service]
Type=simple
Restart=on-failure
ExecStartPre=-/usr/bin/env $CONTAINER_RT rm -f edam-studio
ExecStart=/usr/bin/env $CONTAINER_RT run --name edam-studio \\
    --platform linux/amd64 \\
    -p 127.0.0.1:3000:3000 \\
    -p 127.0.0.1:5000:5000 \\
    -v %h/.local/share/edam-studio/models:/app/Studio/edams-models:Z \\
    -v %h/.local/share/edam-studio/generated:/app/Studio/Generated-code:Z \\
    loctet/edam-studio:latest
ExecStop=/usr/bin/env $CONTAINER_RT stop edam-studio

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now edam-studio.service
echo "[+] EDAM Studio active -> GUI: http://127.0.0.1:3000 | API: http://127.0.0.1:5000"
