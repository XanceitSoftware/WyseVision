#!/bin/bash
# Haalt de nieuwste go-librespot (Spotify Connect) op, als er een nieuwere is.
set -euo pipefail
DIR=/opt/wysevision-spotify
REPO=https://github.com/devgianlu/go-librespot
mkdir -p "$DIR"
# de nieuwste versie staat in de doorverwijzing van /releases/latest
LOCAL=""
if [ -n "${WV_POOL:-}" ] && [ -f "$WV_POOL/extra/go-librespot.tgz" ]; then
    LOCAL="$WV_POOL/extra/go-librespot.tgz"          # vanaf de installatiestick
    TAG="$(cat "$WV_POOL/extra/go-librespot.tag")"
else
    TAG="$(curl -fsSI "$REPO/releases/latest" | tr -d '\r' | sed -n 's|^[Ll]ocation: .*/tag/||p' | tail -n1)"
fi
[ -n "$TAG" ] || { echo "go-librespot: geen versie gevonden"; exit 1; }
if [ -x "$DIR/go-librespot" ] && [ "$(cat "$DIR/VERSION" 2>/dev/null)" = "$TAG" ]; then
    exit 0
fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if [ -n "$LOCAL" ]; then
    cp "$LOCAL" "$TMP/gl.tgz"
else
    curl -fsSL -o "$TMP/gl.tgz" "$REPO/releases/download/$TAG/go-librespot_linux_x86_64.tar.gz"
fi
tar -xzf "$TMP/gl.tgz" -C "$TMP" go-librespot
install -m 755 "$TMP/go-librespot" "$DIR/go-librespot.new"
mv -f "$DIR/go-librespot.new" "$DIR/go-librespot"
echo "$TAG" > "$DIR/VERSION"
echo "go-librespot $TAG geïnstalleerd"
systemctl try-restart wysevision-spotify >/dev/null 2>&1 || true
