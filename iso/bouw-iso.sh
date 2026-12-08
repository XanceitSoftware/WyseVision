#!/bin/bash
# Bouwt de Wysevision-installatie-ISO uit de officiële Debian-netinst-ISO,
# met de Wysevision-versie uit deze repository erin.
# Nodig: Linux (of WSL op Windows) met git, curl, xorriso, cpio, gzip, dpkg-dev en pip.
#   sudo apt install git xorriso cpio curl dpkg-dev python3-pip
#   ./iso/bouw-iso.sh                 met pakketten op de stick (aanbevolen, ±1,2 GB)
#   ZONDER_PAKKETTEN=1 ./iso/bouw-iso.sh   alles van internet tijdens het installeren (±0,8 GB)
set -euo pipefail
ISODIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$ISODIR/.." && pwd)"
cd "$ISODIR"
VERSIE="$(cat "$REPO/VERSION")"
DEB="13.8.0"
ISO="debian-$DEB-amd64-netinst.iso"
SHA="3770c7a54890f7574a68a8b402e553806a81d6bccfb379554caad3a9a857931e"
UIT="wysevision-$VERSIE-amd64.iso"

for t in git curl xorriso cpio gzip sha256sum; do
    command -v $t >/dev/null || { echo "Ontbreekt: $t  (sudo apt install git xorriso cpio curl)"; exit 1; }
done

if [ ! -f "$ISO" ]; then
    echo "==> Debian $DEB downloaden"
    curl -fL -o "$ISO" "https://cdimage.debian.org/cdimage/archive/$DEB/amd64/iso-cd/$ISO" \
      || curl -fL -o "$ISO" "https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/$ISO"
fi
echo "$SHA  $ISO" | sha256sum -c -

PAKKETTEN=()
if [ "${ZONDER_PAKKETTEN:-0}" != "1" ]; then
    # opnieuw ophalen als install.sh nieuwer is dan de vorige keer, of na een week
    if [ ! -f pakketten/Packages ] || [ "$REPO/install.sh" -nt pakketten/Packages ] \
            || [ -n "$(find pakketten/Packages -mtime +7)" ]; then
        bash "$ISODIR/bouw-pakketten.sh" "$ISO"
    fi
    PAKKETTEN=(-map pakketten /pakketten)
fi

echo "==> Wysevision $VERSIE klaarzetten"
WERK="$(mktemp -d)"
trap 'rm -rf "$WERK"' EXIT
git -C "$REPO" archive --format=tar HEAD -- . ':!iso' | tar -x -C "$WERK"
echo "$(git -C "$REPO" rev-parse HEAD)" > "$WERK/.commit"
( cd overlay && find . -mindepth 1 | sed 's|^\./||' | sort | cpio -o -H newc --quiet | gzip -9 > "$WERK.gz" )

echo "==> ISO samenstellen"
rm -f "$UIT"
xorriso -indev "$ISO" -outdev "$UIT" -volid "WYSEVISION" \
  -map "$WERK.gz" /install.amd/wysevision.gz \
  -map grub.cfg /boot/grub/grub.cfg \
  -map grubtheme /boot/grub/wysevision \
  -map isolinux.cfg /isolinux/isolinux.cfg \
  -map splash.png /isolinux/splash.png \
  -map "$WERK" /wysevision \
  "${PAKKETTEN[@]}" \
  -boot_image any replay
rm -f "$WERK.gz"
sha256sum "$UIT" | tee "$UIT.sha256"
echo
echo "Klaar: iso/$UIT. Zet hem met balenaEtcher of Rufus (DD-modus) op een USB-stick."
