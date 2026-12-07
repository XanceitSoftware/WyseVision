#!/bin/sh
# Wysevision: netwerknaam van deze Wyse zetten (aangeroepen via sudo door de tv-gebruiker).
# Alleen kleine letters, cijfers en streepjes; altijd beginnend met "wysevision".
set -e
NAME="$1"
case "$NAME" in
    wysevision|wysevision-*) ;;
    *) echo "naam moet met wysevision beginnen" >&2; exit 2 ;;
esac
if ! printf '%s' "$NAME" | grep -Eq '^[a-z0-9-]{1,63}$' || printf '%s' "$NAME" | grep -q -- '-$'; then
    echo "ongeldige naam" >&2; exit 2
fi
OLD=$(hostname)
[ "$OLD" = "$NAME" ] && exit 0
hostnamectl set-hostname "$NAME"
# /etc/hosts bijwerken, anders klaagt sudo over een onbekende naam
if grep -q '^127\.0\.1\.1' /etc/hosts; then
    sed -i -E "s/^127\.0\.1\.1.*/127.0.1.1\t$NAME/" /etc/hosts
else
    printf '127.0.1.1\t%s\n' "$NAME" >> /etc/hosts
fi
# meteen bekend maken: .local via avahi, en de router via een nieuwe DHCP-aanvraag
systemctl try-restart avahi-daemon 2>/dev/null || true
nmcli general hostname "$NAME" 2>/dev/null || true
for dev in $(nmcli -t -f DEVICE,STATE device 2>/dev/null | awk -F: '$2=="connected"{print $1}'); do
    nmcli device reapply "$dev" >/dev/null 2>&1 || true
done
echo "$OLD -> $NAME"
