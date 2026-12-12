#!/bin/bash
# Installeert Wysevision op een kale Debian 12 of 13 (Wyse 3040).
#   sudo ./install.sh            eerste installatie of handmatig bijwerken
#   sudo ./install.sh --update   gebruikt door de automatische update
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Draai dit met sudo."; exit 1; }
SRC="$(cd "$(dirname "$0")" && pwd)"
TVUSER="${TVUSER:-$(cat /etc/tvclient/user 2>/dev/null || echo tv)}"
UPDATE=0
[ "${1:-}" = "--update" ] && UPDATE=1
ISO=0
[ "${1:-}" = "--iso" ] && ISO=1
# Pakketbron van de installatiestick (WV_POOL, zie iso/bouw-pakketten.sh): scheelt downloaden
POOL="${WV_POOL:-}"
[ -n "$POOL" ] && [ -f "$POOL/Packages" ] || POOL=""
export WV_POOL="$POOL"

# Voortgang voor het installatieprogramma (WV_PROGRESS): "stap aantal tekst" per regel
STAP=0
STAPPEN=$(grep -c '^ *stap "' "$0" || echo 1)
stap() {
    STAP=$((STAP + 1))
    echo "==> $*"
    if [ -n "${WV_PROGRESS:-}" ]; then echo "$STAP $STAPPEN ${*%% (*}" >> "$WV_PROGRESS"; fi
}
export DEBIAN_FRONTEND=noninteractive

PACKAGES="mpv avahi-daemon libnss-mdns python3 python3-pil python3-fonttools python3-requests python3-evdev sudo git \
    fonts-inter fonts-dejavu-core fontconfig \
    i965-va-driver-shaders vainfo alsa-utils \
    firmware-misc-nonfree firmware-intel-sound \
    plymouth initramfs-tools quickjs python3-venv \
    network-manager polkitd iw wireless-regdb curl \
    firmware-libertas firmware-realtek firmware-atheros firmware-mediatek"
FONT_PACKAGES="fonts-open-sans fonts-atkinson-hyperlegible fonts-montserrat fonts-roboto-unhinted fonts-ibm-plex"
EXTRA_PACKAGES="python3-qrcode cec-utils libcdio-utils"

if [ -n "$POOL" ]; then
    echo "deb [trusted=yes] file:$POOL ./" > /etc/apt/sources.list.d/wysevision-stick.list
    trap 'rm -f /etc/apt/sources.list.d/wysevision-stick.list; apt-get update -q >/dev/null 2>&1 || true' EXIT
fi

missing=""
for p in $PACKAGES; do
    dpkg -s "$p" >/dev/null 2>&1 || missing="$missing $p"
done
if [ -n "$missing" ] || [ $UPDATE -eq 0 ]; then
    stap "Pakketbronnen instellen"
    if [ -f /etc/apt/sources.list ]; then
        sed -i -E '/^deb(-src)? /s/ main( [a-z-]+)*[[:space:]]*$/ main contrib non-free non-free-firmware/' /etc/apt/sources.list
    fi
    for f in /etc/apt/sources.list.d/*.sources; do
        [ -f "$f" ] && sed -i -E 's/^Components:.*/Components: main contrib non-free non-free-firmware/' "$f"
    done
    # verwijzingen naar de installatiestick uitzetten (anders faalt apt-get update)
    [ -f /etc/apt/sources.list ] && sed -i -E 's|^(deb(-src)? cdrom:)|# \1|' /etc/apt/sources.list
    # zonder internet gaat het ook, als de stick de pakketten heeft
    apt-get -o DPkg::Lock::Timeout=300 update || [ -n "$POOL" ]
    stap "Pakketten installeren"
    # shellcheck disable=SC2086
    apt-get install -y --no-install-recommends -o DPkg::Lock::Timeout=300 \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold $PACKAGES
fi

stap "Wifi (NetworkManager)"
# De kabel blijft via ifupdown lopen; NetworkManager doet alleen wifi (en neemt een kabel over als die er niet is)
mkdir -p /etc/NetworkManager/conf.d /etc/polkit-1/rules.d
cat > /etc/NetworkManager/conf.d/50-wysevision.conf <<'NMEOF'
[connection]
# geen energiebesparing op wifi: die geeft haperend beeld
wifi.powersave=2
NMEOF
cat > /etc/polkit-1/rules.d/50-wysevision-wifi.rules <<PKEOF
// Wysevision (gebruiker $TVUSER) mag wifi-netwerken kiezen, toevoegen en vergeten
polkit.addRule(function(action, subject) {
    if (action.id.indexOf("org.freedesktop.NetworkManager.") == 0 && subject.user == "$TVUSER") {
        return polkit.Result.YES;
    }
});
PKEOF
systemctl enable NetworkManager >/dev/null 2>&1 || true
systemctl try-restart polkit >/dev/null 2>&1 || true

stap "YouTube-ondersteuning (yt-dlp)"
YTDIR=/opt/wysevision-ytdlp
if [ ! -x "$YTDIR/bin/yt-dlp" ]; then
    # yt-dlp uit Debian is te oud voor YouTube; de versie van PyPI bevat ook yt-dlp-ejs
    rm -rf "$YTDIR"
    WHEELS=()
    [ -n "$POOL" ] && [ -d "$POOL/wheels" ] && WHEELS=(--no-index --find-links "$POOL/wheels")
    python3 -m venv "$YTDIR" && "$YTDIR/bin/pip" install -q --disable-pip-version-check --timeout 30 --retries 2 \
        "${WHEELS[@]}" "yt-dlp[default]" \
        || echo "!! yt-dlp kon niet worden geïnstalleerd; YouTube werkt pas na de volgende update"
fi
bash "$SRC/tools/deno-update.sh" || echo "!! Deno kon niet worden opgehaald; YouTube gebruikt QuickJS (trager)"

stap "Lettertypes (keuze onder Instellingen > Weergave)"
for f in $FONT_PACKAGES; do
    apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 "$f" >/dev/null 2>&1 \
        || echo "   ($f niet beschikbaar, wordt overgeslagen)"
done
mkdir -p /var/lib/tvclient/fonts      # eigen lettertypes (.ttf/.otf) hierin zetten
mkdir -p /var/lib/tvclient/talen      # eigen verbeteringen van vertalingen (teksten.txt), optioneel
mkdir -p /var/lib/tvclient/twitch     # eigen Twitch-sleutel (sleutel.json), optioneel

stap "Tailscale (onderweg kijken; doet niets tot je koppelt in Instellingen > Onderweg)"
if ! command -v tailscale >/dev/null 2>&1 && [ -n "$POOL" ]; then
    apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 tailscale >/dev/null 2>&1 \
        && echo "   Tailscale geïnstalleerd (van de stick)"
    CODENAME=$(. /etc/os-release && echo "$VERSION_CODENAME")
    # de officiële bron alvast klaarzetten voor latere updates (lukt alleen met internet)
    curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.noarmor.gpg" \
            -o /usr/share/keyrings/tailscale-archive-keyring.gpg \
        && curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.tailscale-keyring.list" \
            -o /etc/apt/sources.list.d/tailscale.list || true
fi
if ! command -v tailscale >/dev/null 2>&1; then
    CODENAME=$(. /etc/os-release && echo "$VERSION_CODENAME")
    if curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.noarmor.gpg" \
            -o /usr/share/keyrings/tailscale-archive-keyring.gpg \
        && curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.tailscale-keyring.list" \
            -o /etc/apt/sources.list.d/tailscale.list \
        && apt-get -o DPkg::Lock::Timeout=300 update -q >/dev/null \
        && apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 tailscale >/dev/null; then
        echo "   Tailscale geïnstalleerd"
    else
        rm -f /etc/apt/sources.list.d/tailscale.list
        echo "!! Tailscale kon niet worden geïnstalleerd; dat wordt bij de volgende update opnieuw geprobeerd"
    fi
fi
if command -v tailscale >/dev/null 2>&1; then
    systemctl enable --now tailscaled >/dev/null 2>&1 || true
    # ook na een installatie vanaf de stick (zonder draaiende tailscaled) wordt tv operator
    mkdir -p /etc/systemd/system/tailscaled.service.d
    cat > /etc/systemd/system/tailscaled.service.d/wysevision.conf <<TSEOF
[Service]
ExecStartPost=-/usr/bin/tailscale set --operator=$TVUSER
TSEOF
    systemctl daemon-reload >/dev/null 2>&1 || true
    # gebruiker tv mag zelf koppelen en ontkoppelen (zonder sudo)
    for _ in 1 2 3 4 5 6; do tailscale set --operator="$TVUSER" >/dev/null 2>&1 && break; sleep 1; done
fi
apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 python3-qrcode >/dev/null 2>&1 \
    || echo "   (python3-qrcode niet beschikbaar: koppelen toont dan alleen het adres)"
apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 cec-utils >/dev/null 2>&1 \
    || echo "   (cec-utils niet beschikbaar: de tv-afstandsbediening via HDMI-CEC werkt dan niet)"
apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 libcdio-utils >/dev/null 2>&1 \
    || echo "   (libcdio-utils niet beschikbaar: cd's zonder internet krijgen dan geen titels van de schijf)"

stap "Spotify Connect (go-librespot)"
SPDIR=/opt/wysevision-spotify
SPSTATE=/var/lib/tvclient/spotify
mkdir -p "$SPDIR" "$SPSTATE"
if [ ! -x "$SPDIR/go-librespot" ]; then
    bash "$SRC/tools/spotify-update.sh" || echo "!! go-librespot kon niet worden opgehaald; Spotify werkt pas na de volgende update"
fi
# oudere config: API op 127.0.0.1 (niet op 'localhost', dat ook ::1 kan zijn)
[ -f "$SPSTATE/config.yml" ] && sed -i 's/^  address: localhost$/  address: 127.0.0.1/' "$SPSTATE/config.yml"
if [ ! -f "$SPSTATE/config.yml" ]; then
    cat > "$SPSTATE/config.yml" <<'SPEOF'
device_name: Wysevision
device_type: tv
# het geluid gaat als ruwe PCM naar Wysevision, dat het met mpv afspeelt
audio_backend: pipe
audio_output_pipe: /run/wysevision-spotify/audio.pcm
audio_output_pipe_format: s16le
audio_output_pipe_wait_for_reader: true
bitrate: 320
zeroconf_enabled: true
credentials:
  type: zeroconf
  zeroconf:
    persist_credentials: true
server:
  enabled: true
  address: 127.0.0.1
  port: 3678
log_level: info
SPEOF
fi
cat > /etc/systemd/system/wysevision-spotify.service <<SVCEOF
[Unit]
Description=Wysevision Spotify Connect
Wants=network-online.target
After=network-online.target

[Service]
User=$TVUSER
RuntimeDirectory=wysevision-spotify
RuntimeDirectoryMode=0755
ExecStartPre=/usr/bin/mkfifo -m 660 /run/wysevision-spotify/audio.pcm
ExecStart=$SPDIR/go-librespot --config_dir $SPSTATE
Restart=on-failure
RestartSec=10
Nice=5

[Install]
WantedBy=multi-user.target
SVCEOF
id "$TVUSER" >/dev/null 2>&1 && chown -R "$TVUSER:$TVUSER" "$SPSTATE"
systemctl daemon-reload || true
if [ -x "$SPDIR/go-librespot" ] && id "$TVUSER" >/dev/null 2>&1; then
    # bij een update de keuze van de gebruiker (aan/uit) laten staan
    if [ $UPDATE -eq 0 ] || [ ! -e /var/lib/tvclient/.spotify-seen ]; then
        systemctl enable wysevision-spotify >/dev/null 2>&1 || true
        touch /var/lib/tvclient/.spotify-seen
    fi
    systemctl try-restart wysevision-spotify >/dev/null 2>&1 || true
    systemctl is-enabled -q wysevision-spotify 2>/dev/null && systemctl start wysevision-spotify >/dev/null 2>&1 || true
fi

stap "AirPlay (Shairport Sync)"
APSTATE=/var/lib/tvclient/airplay
apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 shairport-sync avahi-daemon dbus >/dev/null 2>&1 \
    || echo "!! shairport-sync kon niet worden geïnstalleerd; AirPlay werkt dan niet"
# AirPlay 2 (korte vertraging) als het pakket nqptp bestaat; anders klassieke AirPlay
apt-get install -y -q --no-install-recommends -o DPkg::Lock::Timeout=300 nqptp >/dev/null 2>&1 \
    && systemctl enable --now nqptp >/dev/null 2>&1 || true
# de eigen dienst van het pakket niet gebruiken: Wysevision start Shairport Sync zelf, met een eigen instelling
systemctl disable --now shairport-sync >/dev/null 2>&1 || true
mkdir -p "$APSTATE"
if [ ! -f "$APSTATE/shairport-sync.conf" ]; then
    (cd "$SRC" && python3 -c "from tvclient.airplay import config_text; print(config_text('Wysevision'), end='')") \
        > "$APSTATE/shairport-sync.conf" || true
fi
# pauze, vorige en volgende gaan via D-Bus; de gebruiker van Wysevision mag de naam van Shairport Sync gebruiken
cat > /etc/dbus-1/system.d/wysevision-airplay.conf <<DBEOF
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <policy user="$TVUSER">
    <allow own="org.gnome.ShairportSync"/>
    <allow own="org.mpris.MediaPlayer2.ShairportSync"/>
    <allow send_destination="org.gnome.ShairportSync"/>
    <allow send_destination="org.mpris.MediaPlayer2.ShairportSync"/>
  </policy>
</busconfig>
DBEOF
systemctl reload dbus >/dev/null 2>&1 || true
cat > /etc/systemd/system/wysevision-airplay.service <<SVCEOF
[Unit]
Description=Wysevision AirPlay (Shairport Sync)
Wants=network-online.target avahi-daemon.service
After=network-online.target avahi-daemon.service nqptp.service

[Service]
User=$TVUSER
RuntimeDirectory=wysevision-airplay
RuntimeDirectoryMode=0755
ExecStartPre=/usr/bin/mkfifo -m 660 /run/wysevision-airplay/audio.pcm
ExecStartPre=/usr/bin/mkfifo -m 660 /run/wysevision-airplay/metadata
ExecStart=/usr/bin/shairport-sync -c $APSTATE/shairport-sync.conf
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
SVCEOF
id "$TVUSER" >/dev/null 2>&1 && chown -R "$TVUSER:$TVUSER" "$APSTATE"
systemctl daemon-reload || true
if [ -x /usr/bin/shairport-sync ] && id "$TVUSER" >/dev/null 2>&1; then
    # bij een update de keuze van de gebruiker (aan/uit) laten staan
    if [ $UPDATE -eq 0 ] || [ ! -e /var/lib/tvclient/.airplay-seen ]; then
        systemctl enable wysevision-airplay >/dev/null 2>&1 || true
        touch /var/lib/tvclient/.airplay-seen
    fi
    systemctl try-restart wysevision-airplay >/dev/null 2>&1 || true
    systemctl is-enabled -q wysevision-airplay 2>/dev/null && systemctl start wysevision-airplay >/dev/null 2>&1 || true
fi

stap "Gebruiker aanmaken ($TVUSER)"
id "$TVUSER" >/dev/null 2>&1 || adduser --disabled-password --gecos "TV" "$TVUSER"
usermod -aG video,render,audio,input,cdrom "$TVUSER"     # cdrom: de cd-speler
mkdir -p /etc/tvclient
echo "$TVUSER" > /etc/tvclient/user

stap "Programma installeren (/opt/tvclient)"
# welke git-versie dit is (van de ISO, of van de vorige installatie)
COMMIT="$(cat "$SRC/.commit" 2>/dev/null || cat /opt/tvclient/.commit 2>/dev/null || true)"
rm -rf /opt/tvclient.new
mkdir -p /opt/tvclient.new
cp -r "$SRC/tvclient" "$SRC/input.conf" "$SRC/run.sh" "$SRC/update.sh" "$SRC/demo.py" \
      "$SRC/VERSION" "$SRC/tools" /opt/tvclient.new/
[ -f "$SRC/UPDATE_SOURCE" ] && cp "$SRC/UPDATE_SOURCE" /opt/tvclient.new/
[ -d "$SRC/tests" ] && cp -r "$SRC/tests" /opt/tvclient.new/
find /opt/tvclient.new -name __pycache__ -prune -exec rm -rf {} +
chmod +x /opt/tvclient.new/run.sh /opt/tvclient.new/update.sh
[ -n "$COMMIT" ] && echo "$COMMIT" > /opt/tvclient.new/.commit
rm -rf /opt/tvclient.old
[ -d /opt/tvclient ] && mv /opt/tvclient /opt/tvclient.old
mv /opt/tvclient.new /opt/tvclient
rm -rf /opt/tvclient.old

if [ ! -f /etc/tvclient/config.toml ]; then
    cp "$SRC/config.example.toml" /etc/tvclient/config.toml
    echo "    LET OP: pas /etc/tvclient/config.toml aan (adres van tvheadend)."
fi
chmod 644 /etc/tvclient/config.toml

stap "Automatisch starten (inloggen op tty1, zonder tekst)"
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/autologin.conf <<EOF
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin $TVUSER --noclear --skip-login --nonewline --noissue --nohostname %I \$TERM
EOF
touch "/home/$TVUSER/.hushlogin"
chown "$TVUSER:$TVUSER" "/home/$TVUSER/.hushlogin"
chown -R "$TVUSER:$TVUSER" /var/lib/tvclient/spotify /var/lib/tvclient/airplay /var/lib/tvclient/fonts /var/lib/tvclient/twitch /var/lib/tvclient/talen 2>/dev/null || true
# eigen lettertypes: beheer mag er direct bestanden in zetten (bijv. met WinSCP)
chmod 2775 /var/lib/tvclient/fonts /var/lib/tvclient/twitch /var/lib/tvclient/talen 2>/dev/null || true
id beheer >/dev/null 2>&1 && usermod -aG "$TVUSER" beheer 2>/dev/null || true
usermod -aG systemd-journal "$TVUSER" 2>/dev/null || true      # zodat Wysevision foutmeldingen kan tonen
if [ -x /usr/bin/shairport-sync ] && [ ! -e /var/lib/tvclient/.airplay-seen ]; then
    sed -i "s/policy user=\"[^\"]*\"/policy user=\"$TVUSER\"/" /etc/dbus-1/system.d/wysevision-airplay.conf 2>/dev/null || true
    systemctl enable --now wysevision-airplay >/dev/null 2>&1 || true   # eerste installatie: gebruiker bestond nog niet
    touch /var/lib/tvclient/.airplay-seen
fi
if [ -x /opt/wysevision-spotify/go-librespot ] && [ ! -e /var/lib/tvclient/.spotify-seen ]; then
    systemctl enable wysevision-spotify >/dev/null 2>&1 || true      # eerste installatie: gebruiker bestond nog niet
    touch /var/lib/tvclient/.spotify-seen
fi
PROFILE="/home/$TVUSER/.bash_profile"
if ! grep -q tvclient "$PROFILE" 2>/dev/null; then
    cat >> "$PROFILE" <<'EOF'
# Wysevision direct starten op het eerste scherm
if [ "$(tty)" = "/dev/tty1" ]; then
    exec /opt/tvclient/run.sh
fi
EOF
    chown "$TVUSER:$TVUSER" "$PROFILE"
fi

stap "Rechten voor herstarten, uitschakelen en bijwerken"
cat > /etc/sudoers.d/tvclient <<EOF
$TVUSER ALL=(root) NOPASSWD: /usr/bin/systemctl reboot, /usr/bin/systemctl poweroff, /usr/bin/systemctl start --no-block tvclient-update-now.service, /usr/bin/systemctl start --no-block tvclient-boottheme.service, /usr/bin/systemctl enable --now wysevision-spotify, /usr/bin/systemctl disable --now wysevision-spotify, /usr/bin/systemctl restart wysevision-spotify, /usr/bin/systemctl enable --now wysevision-airplay, /usr/bin/systemctl disable --now wysevision-airplay, /usr/bin/systemctl restart wysevision-airplay, /usr/local/sbin/wysevision-hostname, /usr/local/sbin/wysevision-usb
EOF
chmod 440 /etc/sudoers.d/tvclient
visudo -cf /etc/sudoers.d/tvclient

install -m 755 "$SRC/tools/set-hostname.sh" /usr/local/sbin/wysevision-hostname
install -m 755 "$SRC/tools/usb-stick.sh" /usr/local/sbin/wysevision-usb      # back-up naar USB-stick

stap "Aan/uit-knop: stand-by in plaats van uitschakelen"
mkdir -p /etc/systemd/logind.conf.d
cat > /etc/systemd/logind.conf.d/tvclient.conf <<EOF
[Login]
HandlePowerKey=ignore
HandleSuspendKey=ignore
EOF

stap "Automatisch bijwerken"
cp "$SRC"/system/tvclient-*.service "$SRC"/system/tvclient-update.timer /etc/systemd/system/
mkdir -p /var/lib/tvclient
systemctl daemon-reload >/dev/null 2>&1 || true      # faalt in het installatieprogramma; geen probleem
systemctl enable tvclient-update.timer >/dev/null 2>&1 || true

stap "Opstartscherm"
bash "$SRC/tools/boottheme.sh" "$SRC"

# Opstartbeeld laten staan tot Wysevision het scherm overneemt
mkdir -p /etc/systemd/system/plymouth-quit.service.d
cat > /etc/systemd/system/plymouth-quit.service.d/tvclient.conf <<EOF
[Service]
ExecStart=
ExecStart=-/usr/bin/plymouth quit --retain-splash
EOF

stap "Herstarten en uitzetten op de Wyse 3040"
# Bekend probleem: de DMA-driver van de HS-UART laat de 3040 hangen bij herstarten/uitzetten
# (zwart beeld, er gebeurt niets meer). Oplossing uit de Debian-wiki: die modules niet laden.
if grep -qi "3040" /sys/class/dmi/id/product_name 2>/dev/null; then
    WANT='# Wysevision: Wyse 3040 hangt anders bij herstarten/uitzetten
blacklist dw_dmac_core
install dw_dmac /bin/true
install dw_dmac_core /bin/true'
    if [ "$(cat /etc/modprobe.d/wysevision-wyse3040.conf 2>/dev/null)" != "$WANT" ]; then
        printf '%s\n' "$WANT" > /etc/modprobe.d/wysevision-wyse3040.conf
        update-initramfs -u >/dev/null 2>&1 || echo "    let op: update-initramfs lukte niet"
        echo "    herstart-fix geplaatst; werkt na de eerstvolgende koude start"
    fi
fi

stap "Geen Linux-tekst bij het opstarten"
if [ -f /etc/default/grub ]; then
    set_grub() {
        if grep -q "^$1=" /etc/default/grub; then
            sed -i -E "s|^$1=.*|$1=$2|" /etc/default/grub
        else
            echo "$1=$2" >> /etc/default/grub
        fi
    }
    set_grub GRUB_TIMEOUT 0
    set_grub GRUB_TIMEOUT_STYLE hidden
    set_grub GRUB_DISABLE_OS_PROBER true
    set_grub GRUB_CMDLINE_LINUX_DEFAULT '"quiet splash loglevel=0 systemd.show_status=false rd.systemd.show_status=false rd.udev.log_level=0 udev.log_level=0 vt.global_cursor_default=0 consoleblank=0 plymouth.ignore-serial-consoles"'
    # de regels "Loading Linux …" en "Loading initial ramdisk …" weghalen
    sed -i "/echo.*\\\$message/d" /etc/grub.d/10_linux
    update-grub >/dev/null 2>&1 || echo "    let op: update-grub lukte niet"
fi
echo "kernel.printk = 0 0 0 0" > /etc/sysctl.d/20-quiet-printk.conf
systemctl disable NetworkManager-wait-online.service systemd-networkd-wait-online.service >/dev/null 2>&1 || true

echo
if [ $UPDATE -eq 1 ]; then
    echo "Bijgewerkt naar versie $(cat "$SRC/VERSION")."
else
    echo "Wysevision is geïnstalleerd. Controleer de hardwaredecoder met:  LIBVA_DRIVER_NAME=i965 vainfo"
    echo "Pas /etc/tvclient/config.toml aan en herstart:  sudo reboot"
fi
