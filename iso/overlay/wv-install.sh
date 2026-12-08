#!/bin/sh
# Draait aan het eind van de Debian-installatie (preseed/late_command): installeert Wysevision in /target
# en laat de stappen van install.sh zien in de voortgangsbalk. Daarna het eigen eindscherm.
. /usr/share/debconf/confmodule
. /lib/chroot-setup.sh
debconf-loadtemplate wysevision /wv.templates

PROG=/target/tmp/wv-progress
KLAAR=/target/tmp/wv-klaar
rm -f "$PROG" "$KLAAR"
cp -r /cdrom/wysevision /target/root/wysevision
POOL=""
if [ -f /cdrom/pakketten/Packages ]; then
    mkdir -p /target/media/wvpool
    mount -o bind /cdrom/pakketten /target/media/wvpool && POOL=/media/wvpool
fi

db_progress START 0 100 wysevision/titel
db_subst wysevision/stap STAP "Voorbereiden…"
db_progress INFO wysevision/stap

chroot_setup
(
    chroot /target /usr/bin/env WV_PROGRESS=/tmp/wv-progress WV_POOL="$POOL" \
        bash /root/wysevision/install.sh --iso > /target/var/log/wysevision-install.log 2>&1
    echo $? > "$KLAAR"
) &

last=""
while [ ! -f "$KLAAR" ]; do
    if [ -s "$PROG" ]; then
        line="$(tail -n 1 "$PROG")"
        if [ "$line" != "$last" ]; then
            last="$line"
            set -- $line
            n=$1; tot=$2; shift 2
            db_subst wysevision/stap STAP "Wysevision: $* ($n van $tot)"
            db_progress INFO wysevision/stap
            db_progress SET $(( (n - 1) * 100 / tot ))
        fi
    fi
    sleep 1
done
code="$(cat "$KLAAR")"
chroot_cleanup
[ -n "$POOL" ] && umount /target/media/wvpool && rmdir /target/media/wvpool
rm -f "$PROG" "$KLAAR"
db_progress SET 100
db_progress STOP

if [ "$code" != "0" ]; then
    set -- $last
    [ $# -gt 2 ] && shift 2
    db_subst wysevision/mislukt STAP "${*:-de voorbereiding}"
    db_input critical wysevision/mislukt || true
    db_go || true
    exit 1
fi

in-target chage -d 0 beheer
rm -rf /target/root/wysevision
VERSIE="$(cat /cdrom/wysevision/VERSION 2>/dev/null)"
OND="✓ Systeem   ✓ Wysevision"
[ -x /target/opt/wysevision-ytdlp/bin/yt-dlp ] && OND="$OND   ✓ YouTube"
[ -x /target/opt/wysevision-spotify/go-librespot ] && OND="$OND   ✓ Spotify"
[ -x /target/usr/bin/tailscale ] && OND="$OND   ✓ Tailscale"
db_subst wysevision/klaar VERSIE "$VERSIE"
db_subst wysevision/klaar ONDERDELEN "$OND"
db_input critical wysevision/klaar || true
db_go || true
exit 0
