#!/bin/bash
# Deno ophalen voor yt-dlp (lost de JavaScript-puzzel van YouTube veel sneller op dan QuickJS).
# Draait Deno niet op deze processor, dan blijft QuickJS in gebruik.
set -euo pipefail
DIR=/opt/wysevision-ytdlp
REPO=https://github.com/denoland/deno
[ -d "$DIR" ] || exit 0
[ -e "$DIR/deno-unsupported" ] && exit 0
TAG="$(curl -fsSI "$REPO/releases/latest" | tr -d '\r' | sed -n 's|^[Ll]ocation: .*/tag/||p' | tail -n1)"
[ -n "$TAG" ] || { echo "deno: geen versie gevonden"; exit 1; }
if [ -x "$DIR/deno" ] && [ "$(cat "$DIR/DENO_VERSION" 2>/dev/null)" = "$TAG" ]; then
    exit 0
fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL -o "$TMP/deno.zip" "$REPO/releases/download/$TAG/deno-x86_64-unknown-linux-gnu.zip"
python3 -c "import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extract('deno', sys.argv[2])" "$TMP/deno.zip" "$TMP"
chmod 755 "$TMP/deno"
if ! "$TMP/deno" --version >/dev/null 2>&1; then
    echo "deno draait niet op deze processor; QuickJS blijft in gebruik"
    touch "$DIR/deno-unsupported"
    exit 0
fi
mv -f "$TMP/deno" "$DIR/deno"
echo "$TAG" > "$DIR/DENO_VERSION"
echo "deno $TAG geïnstalleerd"
