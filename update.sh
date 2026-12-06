#!/bin/bash
# Zoekt een nieuwe versie van Wysevision in git en installeert die.
#   update.sh timer   - automatisch (alleen als dat in Instellingen aan staat)
#   update.sh manual  - vanuit Instellingen → Updates
set -uo pipefail
MODE="${1:-manual}"
STATE=/var/lib/tvclient
SRC="$STATE/src"
STATUS="$STATE/update.json"
LOG="$STATE/update.log"
CONFIG=/etc/tvclient/config.toml
TVUSER="$(cat /etc/tvclient/user 2>/dev/null || echo tv)"
mkdir -p "$STATE"

read_cfg() {
    python3 - "$CONFIG" "$1" "$2" <<'PY'
import sys, tomllib
try:
    cfg = tomllib.load(open(sys.argv[1], "rb"))
except Exception:
    cfg = {}
print(cfg.get("update", {}).get(sys.argv[2]) or sys.argv[3])
PY
}

status() {
    python3 - "$STATUS" "$SOURCE" "$1" <<'PY'
import json, sys, time
data = {"source": sys.argv[2], "message": sys.argv[3],
        "checked": time.strftime("%d-%m-%Y %H:%M")}
json.dump(data, open(sys.argv[1], "w"))
PY
    chmod 644 "$STATUS"
}

SOURCE="$(read_cfg source "")"
# geen bron in de config: dan de bron die met Wysevision zelf is meegeleverd
if [ -z "$SOURCE" ] && [ -f /opt/tvclient/UPDATE_SOURCE ]; then
    SOURCE="$(head -n1 /opt/tvclient/UPDATE_SOURCE | tr -d '[:space:]')"
fi
BRANCH="$(read_cfg branch main)"

if [ "$MODE" = "timer" ]; then
    AUTO=$(python3 -c "
import json
try:
    print(json.load(open('/home/$TVUSER/.local/state/tvclient/settings.json')).get('auto_update', True))
except Exception:
    print(True)")
    [ "$AUTO" = "True" ] || exit 0
fi

if [ -z "$SOURCE" ]; then
    status "Geen updatebron ingesteld"
    exit 0
fi

{
    echo "== $(date) ($MODE)"
    if [ -d "$SRC/.git" ]; then
        git -C "$SRC" remote set-url origin "$SOURCE"
        git -C "$SRC" fetch --depth 1 origin "$BRANCH" && git -C "$SRC" reset --hard FETCH_HEAD
    else
        rm -rf "$SRC"
        git clone --depth 1 --branch "$BRANCH" "$SOURCE" "$SRC"
    fi
} >>"$LOG" 2>&1 || { status "Kon de updatebron niet bereiken"; exit 1; }

# go-librespot (Spotify Connect) bijwerken als er een nieuwe versie is
[ -x "$SRC/tools/spotify-update.sh" ] && [ -x /opt/wysevision-spotify/go-librespot ] \
    && bash "$SRC/tools/spotify-update.sh" >>"$LOG" 2>&1 || true

# Deno (rekenhulp voor YouTube) bijwerken
[ -x "$SRC/tools/deno-update.sh" ] && bash "$SRC/tools/deno-update.sh" >>"$LOG" 2>&1 || true

# yt-dlp elke nacht bijwerken: YouTube verandert vaak
if [ -x /opt/wysevision-ytdlp/bin/pip ]; then
    /opt/wysevision-ytdlp/bin/pip install -q -U --disable-pip-version-check "yt-dlp[default]" >>"$LOG" 2>&1 || true
fi

NEW="$(git -C "$SRC" rev-parse HEAD)"
OLD="$(cat /opt/tvclient/.commit 2>/dev/null || true)"
if [ "$NEW" = "$OLD" ]; then
    status "Je hebt de nieuwste versie"
    exit 0
fi

status "Bezig met bijwerken…"
if bash "$SRC/install.sh" --update >>"$LOG" 2>&1; then
    echo "$NEW" > /opt/tvclient/.commit
    status "Bijgewerkt naar versie $(cat "$SRC/VERSION" 2>/dev/null || echo '?')"
    # Wysevision herstarten; run.sh start hem meteen opnieuw
    pkill -TERM -u "$TVUSER" -f "python3 -m tvclient" || true
else
    status "Bijwerken mislukt, oude versie blijft actief (zie $LOG)"
    exit 1
fi
