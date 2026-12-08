#!/bin/sh
# Wysevision: een USB-stick koppelen en weer loskoppelen voor back-ups
# (aangeroepen via sudo door de tv-gebruiker).
#   wysevision-usb mount /dev/sdX1   -> koppelt aan /media/wysevision-usb en zegt waar
#   wysevision-usb umount            -> alles wegschrijven en loskoppelen
# Alleen USB-apparaten, alleen FAT, exFAT, NTFS en ext; nooit iets uitvoeren vanaf de stick.
set -e
MNT=/media/wysevision-usb
TVUSER=$(cat /etc/tvclient/user 2>/dev/null || echo tv)
OPTS="noexec,nosuid,nodev"

case "$1" in
mount)
    DEV="$2"
    case "$DEV" in
        /dev/sd[a-z]|/dev/sd[a-z][0-9]|/dev/sd[a-z][0-9][0-9]) ;;
        *) echo "ongeldig apparaat" >&2; exit 2 ;;
    esac
    [ -b "$DEV" ] || { echo "apparaat bestaat niet" >&2; exit 2; }
    DISK=$(lsblk -no PKNAME "$DEV" 2>/dev/null | head -n1)
    [ -n "$DISK" ] || DISK=$(basename "$DEV")
    [ "$(lsblk -dno TRAN "/dev/$DISK" 2>/dev/null)" = "usb" ] || { echo "geen USB-apparaat" >&2; exit 2; }
    FS=$(lsblk -no FSTYPE "$DEV" | head -n1)
    if mountpoint -q "$MNT"; then umount "$MNT"; fi
    mkdir -p "$MNT"
    case "$FS" in
        vfat|exfat)
            mount -t "$FS" -o "$OPTS,uid=$TVUSER,gid=$TVUSER,umask=022" "$DEV" "$MNT" ;;
        ntfs)
            mount -t ntfs3 -o "$OPTS,uid=$TVUSER,gid=$TVUSER,umask=022" "$DEV" "$MNT" 2>/dev/null \
                || mount -t ntfs-3g -o "$OPTS,uid=$TVUSER,gid=$TVUSER,umask=022" "$DEV" "$MNT" ;;
        ext2|ext3|ext4)
            mount -o "$OPTS" "$DEV" "$MNT"
            install -d -o "$TVUSER" -g "$TVUSER" "$MNT/Wysevision-backup" ;;
        *)
            echo "bestandssysteem ${FS:-onbekend} wordt niet ondersteund" >&2; exit 3 ;;
    esac
    echo "$MNT"
    ;;
umount)
    sync
    if mountpoint -q "$MNT"; then umount "$MNT"; fi
    echo ok
    ;;
*)
    echo "gebruik: wysevision-usb mount /dev/sdX1 | umount" >&2
    exit 2
    ;;
esac
