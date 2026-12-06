#!/bin/bash
# Haalt de nieuwste go-librespot (Spotify Connect) op, als er een nieuwere is.
set -euo pipefail
DIR=/opt/wysevision-spotify
REPO=https://github.com/devgianlu/go-librespot
mkdir -p "$DIR"
# de nieuwste versie staat in de doorverwijzing van /releases/latest
TAG="$(curl -fsSI "$REPO/releases/latest" | tr -d '\r' | sed -n 's|^[Ll]ocation: .*/tag/||p' | tail -n1)"
[ -n "$TAG" ] || { echo "go-librespot: geen versie gevonden"; exit 1; }
if [ -x "$DIR/go-librespot" ] && [ "$(cat "$DIR/VERSION" 2>/dev/null)" = "$TAG" ]; then
    exit 0
fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL -o "$TMP/gl.tgz" "$REPO/releases/download/$TAG/go-librespot_linux_x86_64.tar.gz"
tar -xzf "$TMP/gl.tgz" -C "$TMP" go-librespot
install -m 755 "$TMP/go-librespot" "$DIR/go-librespot.new"
mv -f "$DIR/go-librespot.new" "$DIR/go-librespot"
echo "$TAG" > "$DIR/VERSION"
echo "go-librespot $TAG geïnstalleerd"
systemctl try-restart wysevision-spotify >/dev/null 2>&1 || true
