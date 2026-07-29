#!/usr/bin/env bash
# Bootstrap PoliGuesser on a fresh Ubuntu 22.04 droplet.
# Run as root after cloning the repo to /opt/poliguesser.
set -euo pipefail

REPO=/opt/poliguesser
DB_DIR=/var/poliguesser
ENV_FILE=/etc/poliguesser/env
SERVICE_USER=poliguesser

# ── System packages ──────────────────────────────────────────────────────────
apt-get update -q
apt-get install -y -q python3 python3-pip curl nodejs npm

# uv
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
# Copy to a location on every user's PATH: the systemd unit runs as the
# unprivileged `poliguesser` user, which can't traverse into /root/.local/bin.
install -m 755 "$HOME/.local/bin/uv" /usr/local/bin/uv

# mapshaper (needed by seed_territories.py to read the NE shapefile)
npm install -g mapshaper

# ── Service user ─────────────────────────────────────────────────────────────
id -u $SERVICE_USER &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin $SERVICE_USER

# ── DB directory ─────────────────────────────────────────────────────────────
mkdir -p $DB_DIR
chown $SERVICE_USER:$SERVICE_USER $DB_DIR

# ── Environment file ─────────────────────────────────────────────────────────
mkdir -p /etc/poliguesser
if [ ! -f "$ENV_FILE" ]; then
    cp $REPO/.env.example $ENV_FILE
    echo "→ Review $ENV_FILE and set DB_PATH before starting the service."
fi
chmod 640 $ENV_FILE

# ── Python deps ──────────────────────────────────────────────────────────────
cd $REPO
uv sync --no-dev

# ── Seed database ────────────────────────────────────────────────────────────
# SVG assets are committed; this only needs mapshaper to extract shapefile metadata.
export DB_PATH=$DB_DIR/poliguesser.db
uv run python db/seed_territories.py
chown $SERVICE_USER:$SERVICE_USER $DB_DIR/poliguesser.db

# ── systemd service ──────────────────────────────────────────────────────────
cp $REPO/deploy/poliguesser.service /etc/systemd/system/poliguesser.service

systemctl daemon-reload
systemctl enable poliguesser
systemctl start poliguesser
systemctl status poliguesser
