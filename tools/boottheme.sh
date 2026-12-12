#!/bin/bash
# Zet het opstartscherm (Plymouth) in de kleuren en het logo van het gekozen thema.
# Wordt gebruikt door install.sh en na het wisselen van thema in de instellingen.
set -euo pipefail
SRC="${1:-/opt/tvclient}"
TVUSER="$(cat /etc/tvclient/user 2>/dev/null || echo tv)"
BOOTNAME="$(python3 -c "
import tomllib
try:
    print(tomllib.load(open('/etc/tvclient/config.toml','rb')).get('boot_name') or 'Wysevision')
except Exception:
    print('Wysevision')")"
# kleuren uit het gekozen thema (Instellingen → Weergave)
read -r ACCENT TEXTCOL BGCOL < <(cd "$SRC" && python3 -c "
import json
from tvclient.themes import get, hex_of, set_custom
try:
    st = json.load(open('/home/$TVUSER/.local/state/tvclient/settings.json'))
except Exception:
    st = {}
set_custom(st.get('custom_themes') or {})
t = get(st.get('theme', 'nacht'))
bg = ', '.join(f'{c / 255:.3f}' for c in t['bg'])
print(st.get('accent') or t['accent'], hex_of(t['text']), bg.replace(' ', ''))")
THEME=/usr/share/plymouth/themes/tvclient
mkdir -p "$THEME"
TMPT="$(mktemp -d)"
python3 "$SRC/tools/make_bootlogo.py" "$TMPT" "$BOOTNAME" "$ACCENT" "$TEXTCOL"
# eigen logo heeft voorrang
[ -f /etc/tvclient/bootlogo.png ] && cp /etc/tvclient/bootlogo.png "$TMPT/logo.png"
cp "$SRC/boot/tvclient.plymouth" "$TMPT/"
sed "s/@BG@/$BGCOL/g" "$SRC/boot/tvclient.script" > "$TMPT/tvclient.script"
THEME_CHANGED=0
for f in logo.png dot.png tvclient.plymouth tvclient.script; do
    cmp -s "$TMPT/$f" "$THEME/$f" || THEME_CHANGED=1
done
cp "$TMPT"/* "$THEME/"
rm -rf "$TMPT"

INITRD_CHANGED=0
grep -qx "i915" /etc/initramfs-tools/modules 2>/dev/null || { echo "i915" >> /etc/initramfs-tools/modules; INITRD_CHANGED=1; }
if [ "$(plymouth-set-default-theme 2>/dev/null || true)" != "tvclient" ]; then
    plymouth-set-default-theme tvclient
    INITRD_CHANGED=1
fi
if [ $THEME_CHANGED -eq 1 ] || [ $INITRD_CHANGED -eq 1 ]; then
    echo "    initramfs bijwerken (duurt even)"
    update-initramfs -u >/dev/null
fi

