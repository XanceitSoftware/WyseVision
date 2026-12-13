#!/bin/bash
# Start Wysevision en herstart hem als hij stopt (ook na een update).
export LIBVA_DRIVER_NAME="${LIBVA_DRIVER_NAME:-i965}"
export TVCLIENT_CONFIG="${TVCLIENT_CONFIG:-/etc/tvclient/config.toml}"
LOG="$HOME/.local/state/tvclient/tvclient.log"
mkdir -p "$(dirname "$LOG")"
cd /opt/tvclient || exit 1
# niets op het scherm zetten: het opstartbeeld blijft staan tot mpv het overneemt
setterm --cursor off --blank 0 --powersave off 2>/dev/null || true
splash() {   # zie tvclient/splash.py; mag nooit de start tegenhouden
    # altijd vanuit /opt/tvclient: na een update is de oude map weg en vindt python tvclient niet
    ( cd /opt/tvclient 2>/dev/null && timeout 10 python3 -m tvclient.splash "$1" 2>>"$LOG" ) || true
}
while true; do
    # logbestand klein houden
    [ -f "$LOG" ] && [ "$(stat -c %s "$LOG")" -gt 2000000 ] && mv "$LOG" "$LOG.1"
    cd /opt/tvclient || sleep 2
    # toetsen van de afstandsbediening niet als tekens op de console zetten
    splash quiet
    python3 -m tvclient >>"$LOG" 2>&1
    code=$?
    # Ctrl+Q = bewust stoppen: terug naar de console
    [ "$code" -eq 0 ] && break
    # herstart (bijvoorbeeld na een update): het opstartlogo in beeld in plaats van de console
    splash restart
    sleep 1
done
splash console
setterm --cursor on 2>/dev/null
