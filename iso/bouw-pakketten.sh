#!/bin/bash
# Zet alles klaar wat install.sh anders van internet haalt, voor op de installatiestick:
#   pakketten/debs + Packages   Debian-pakketten (met afhankelijkheden) en Tailscale
#   pakketten/wheels            yt-dlp voor Python 3.13 (Debian 13)
#   pakketten/extra             Deno en go-librespot, met hun versie
# Gebruikt door bouw-iso.sh; los te draaien met: ./iso/bouw-pakketten.sh debian-13.x-amd64-netinst.iso
set -euo pipefail
ISODIR="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$ISODIR/.." && pwd)"
DEBISO="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
UIT="$ISODIR/pakketten"
for t in apt-get dpkg-deb dpkg-scanpackages xorriso python3 curl; do
    command -v $t >/dev/null || { echo "Ontbreekt: $t  (sudo apt install dpkg-dev xorriso curl python3-pip)"; exit 1; }
done

R="$(mktemp -d)"
chmod 755 "$R"
trap 'rm -rf "$R"' EXIT
mkdir -p "$R/keys" "$R/state/lists/partial" "$R/cache/archives/partial" "$R/apt.conf.d" "$R/prefs.d"
touch "$R/status"

echo "==> Sleutel van Debian uit de ISO halen"
KR="$(xorriso -indev "$DEBISO" -find /pool/main/d/debian-archive-keyring -name 'debian-archive-keyring_*.deb' 2>/dev/null \
      | tr -d "'" | grep '\.deb$' | head -n1)"
xorriso -osirrox on -indev "$DEBISO" -extract "$KR" "$R/keyring.deb" >/dev/null 2>&1
dpkg-deb -x "$R/keyring.deb" "$R/keyring"
DKEY="$R/keyring/usr/share/keyrings/debian-archive-keyring.gpg"

echo "==> Sleutel van Tailscale ophalen"
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg -o "$R/keys/tailscale.gpg"

C="main contrib non-free non-free-firmware"
cat > "$R/sources.list" <<EOF
deb [signed-by=$DKEY] http://deb.debian.org/debian trixie $C
deb [signed-by=$DKEY] http://deb.debian.org/debian trixie-updates $C
deb [signed-by=$DKEY] http://security.debian.org/debian-security trixie-security $C
deb [signed-by=$R/keys/tailscale.gpg] https://pkgs.tailscale.com/stable/debian trixie main
EOF
APT=(apt-get -q -o Dir="$R" -o Dir::Etc::sourcelist="$R/sources.list" -o Dir::Etc::sourceparts=-
     -o Dir::Etc::parts="$R/apt.conf.d" -o Dir::Etc::preferencesparts="$R/prefs.d"
     -o Dir::State="$R/state" -o Dir::State::status="$R/status" -o Dir::Cache="$R/cache"
     -o APT::Architecture=amd64 -o APT::Architectures::=amd64 -o APT::Install-Recommends=false
     -o Debug::NoLocking=1 -o APT::Sandbox::User=root)

# de pakketlijsten staan in install.sh
eval "$(sed -n '/^PACKAGES="/,/"$/p' "$REPO/install.sh"; grep -E '^(FONT|EXTRA)_PACKAGES="[^"]*"$' "$REPO/install.sh")"
echo "==> Debian-pakketten ophalen"
"${APT[@]}" update >/dev/null
# shellcheck disable=SC2086
"${APT[@]}" install -y --download-only $PACKAGES $FONT_PACKAGES $EXTRA_PACKAGES tailscale >/dev/null
# AirPlay: Shairport Sync, en nqptp voor AirPlay 2 als Debian dat pakket heeft
for p in shairport-sync dbus nqptp; do
    "${APT[@]}" install -y --download-only "$p" >/dev/null 2>&1 && echo "   $p" || echo "   $p niet in Debian"
done

rm -rf "$UIT"
mkdir -p "$UIT/debs" "$UIT/wheels" "$UIT/extra"
mv "$R"/cache/archives/*.deb "$UIT/debs/"
( cd "$UIT" && dpkg-scanpackages -m debs /dev/null 2>/dev/null > Packages && gzip -9k Packages )
echo "   $(ls "$UIT/debs" | wc -l) pakketten, $(du -sh "$UIT/debs" | cut -f1)"

echo "==> yt-dlp voor Python 3.13"
python3 -m pip download -q --disable-pip-version-check -d "$UIT/wheels" --only-binary=:all: \
    --python-version 3.13 --implementation cp --abi cp313 --abi abi3 --abi none \
    --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 \
    --platform manylinux_2_34_x86_64 --platform any "yt-dlp[default]"

echo "==> Deno en go-librespot (lukt dit niet, dan haalt de installatie ze van internet)"
latest() { curl -fsSI "$1/releases/latest" | tr -d '\r' | sed -n 's|^[Ll]ocation: .*/tag/||p' | tail -n1; }
extra() {   # naam repo bestand-in-release
    local tag
    tag="$(latest "$2")" && [ -n "$tag" ] \
        && curl -fsSL -o "$UIT/extra/$1.tmp" "$2/releases/download/$tag/$3" \
        && mv "$UIT/extra/$1.tmp" "$UIT/extra/$1" && echo "$tag" > "$UIT/extra/${1%%.*}.tag" \
        && echo "   $1 $tag" || { rm -f "$UIT/extra/$1.tmp"; echo "   $1 niet opgehaald"; }
}
extra deno.zip https://github.com/denoland/deno deno-x86_64-unknown-linux-gnu.zip
extra go-librespot.tgz https://github.com/devgianlu/go-librespot go-librespot_linux_x86_64.tar.gz

echo "Klaar: $(du -sh "$UIT" | cut -f1) in iso/pakketten"
