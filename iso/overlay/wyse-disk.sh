#!/bin/sh
# Kies de interne schijf: eerst eMMC, dan NVMe/SATA, nooit de installatie-USB.
CD=$(mount | awk '$3=="/cdrom"{print $1}' | sed -E 's/p?[0-9]+$//')
pick=""
for d in $(list-devices disk); do
    [ "$d" = "$CD" ] && continue
    case "$d" in
        *boot[0-9]|*rpmb) continue ;;
        /dev/mmcblk*) pick="$d"; break ;;
    esac
done
if [ -z "$pick" ]; then
    for d in $(list-devices disk); do
        [ "$d" = "$CD" ] && continue
        case "$d" in *boot[0-9]|*rpmb) continue ;; esac
        pick="$d"; break
    done
fi
[ -n "$pick" ] && debconf-set partman-auto/disk "$pick"
logger -t wysevision "installatieschijf: $pick (installatiemedium: $CD)"
