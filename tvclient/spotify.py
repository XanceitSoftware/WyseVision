"""Spotify Connect via go-librespot.

go-librespot draait als eigen dienst (wysevision-spotify) en verschijnt als "Wysevision" in de Spotify-app.
Het geluid schrijft hij als ruwe PCM naar een FIFO; Wysevision speelt die af met zijn eigen mpv, zodat
er geen gevecht is om de HDMI-geluidsuitgang en de volumetoetsen gewoon werken.
De status (nummer, hoes, pauze) komt van de lokale API van go-librespot.
"""
import io
import os
import subprocess
import threading
import time

import requests
from PIL import Image

API = "http://127.0.0.1:3678"
API_ALT = "http://localhost:3678"
FIFO = "/run/wysevision-spotify/audio.pcm"
CONFIG = "/var/lib/tvclient/spotify/config.yml"
BINARY = "/opt/wysevision-spotify/go-librespot"
PCM_OPTS = ("demuxer=rawaudio,demuxer-rawaudio-format=s16le,demuxer-rawaudio-rate=44100,"
            "demuxer-rawaudio-channels=2,cache=no")
NAMES = ["Wysevision", "Woonkamer", "Tv", "Slaapkamer", "Keuken", "Zolder"]


def installed():
    return os.path.exists(BINARY)


def mmss(ms):
    s = max(0, int(ms or 0) // 1000)
    return f"{s // 60}:{s % 60:02d}"


def call(path, body=None):
    try:
        if body is None:
            requests.post(API + path, timeout=2)
        else:
            requests.post(API + path, json=body, timeout=2)
    except requests.RequestException:
        pass


def set_device_name(name):
    """Naam in config.yml aanpassen (geldt na een herstart) en meteen via de API doorgeven."""
    try:
        lines = open(CONFIG).read().splitlines()
        q = '"' + str(name).replace('"', "") + '"'      # aanhalingstekens: spaties en : mogen erin
        lines = [f"device_name: {q}" if l.startswith("device_name:") else l for l in lines]
        if not any(l.startswith("device_name:") for l in lines):
            lines.insert(0, f"device_name: {q}")
        with open(CONFIG, "w") as f:
            f.write("\n".join(lines) + "\n")
    except OSError:
        pass
    call("/set_device_name", {"name": name})


def service(action):
    """aanzetten/uitzetten van de dienst (via sudo, zie install.sh)."""
    cmd = {"on": ["enable", "--now"], "off": ["disable", "--now"], "restart": ["restart"]}[action]
    try:
        subprocess.Popen(["sudo", "-n", "systemctl"] + cmd + ["wysevision-spotify"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


class SpotifyPoller:
    """Leest elke seconde /status; stuurt ("spotify", status) bij elke wijziging."""

    def __init__(self, events):
        self.events = events
        self.last = None
        threading.Thread(target=self.loop, daemon=True).start()

    def fetch(self):
        global API
        for base in (API, API_ALT if API != API_ALT else "http://127.0.0.1:3678"):
            try:
                r = requests.get(base + "/status", timeout=1.5)
            except requests.RequestException:
                continue
            API = base
            try:
                return r.json() if r.status_code == 200 and r.content else {}
            except ValueError:
                return {}
        return None

    def loop(self):
        diag_last = None
        while True:
            st = self.fetch() if installed() else None
            key = repr(st)
            if key != self.last:
                self.last = key
                self.events.put(("spotify", st))
            if st is None and installed():
                diag = diagnose()
                if diag != diag_last:
                    diag_last = diag
                    self.events.put(("spotify-diag", diag))
            elif diag_last is not None:
                diag_last = None
                self.events.put(("spotify-diag", None))
            time.sleep(1 if st and st.get("track") else 2.5)


def short_log(line):
    """logfmt-regel van go-librespot inkorten tot 'melding: fout' (zonder tijd en niveau)."""
    import re
    f = dict(re.findall(r'(\w+)=("(?:[^"\\]|\\.)*"|\S+)', line))
    msg, err = (f.get(k, "").strip('"') for k in ("msg", "error"))
    text = f"{msg}: {err}" if msg and err else (msg or err or line)
    return text.replace('\\"', '"')[-140:]


def diagnose():
    """Waarom reageert go-librespot niet? (toestand van de dienst en de laatste logregel)"""
    try:
        state = subprocess.run(["systemctl", "is-active", "wysevision-spotify"], capture_output=True,
                               text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        state = "onbekend"
    last = ""
    try:
        out = subprocess.run(["journalctl", "-u", "wysevision-spotify", "-n", "8", "-o", "cat", "--no-pager"],
                             capture_output=True, text=True, timeout=4).stdout.strip().splitlines()
        errs = [l for l in out if any(w in l.lower() for w in ("error", "fatal", "failed", "panic", "level=erro"))]
        last = short_log((errs or out or [""])[-1])
    except (OSError, subprocess.TimeoutExpired):
        pass
    return state, last


class SpotifyMixin:
    sp = None            # laatste status van go-librespot
    sp_on = False        # speelt Spotify nu via Wysevision?
    sp_offer = 0         # tijdstip van een aanbod ("OK om te wisselen") in de vraag-stand

    def _init_spotify(self):
        self.sp_covers = {}
        self.sp_busy = set()
        self.sp_at = 0.0
        self.sp_return = None
        self.sp_poller = None
        self.sp_diag = None

    def start_spotify_poller(self):
        if self.sp_poller is None and installed():
            self.sp_poller = SpotifyPoller(self.events)

    # -- status --
    def sp_playing(self, st=None):
        st = self.sp if st is None else st
        return bool(st and st.get("track") and not st.get("stopped") and not st.get("paused"))

    def handle_spotify(self, kind, data):
        if kind == "spotify-diag":
            self.sp_diag = data
            self.dirty = True
            return True
        if kind == "sp-cover":
            url, img = data
            self.sp_covers[url] = img
            self.sp_busy.discard(url)
            if self.painter is not None:
                self.painter.sp_covers = self.sp_covers
            self.dirty = True
            return True
        if kind == "sp-cover-error":
            return True
        if kind != "spotify":
            return False
        was_playing = self.sp_playing()
        old_uri = ((self.sp or {}).get("track") or {}).get("uri")
        self.sp, self.sp_at = data, time.time()
        now_playing = self.sp_playing()
        track = (data or {}).get("track") or {}
        if track.get("album_cover_url"):
            self.sp_fetch_cover(track["album_cover_url"])
        if now_playing and not was_playing and not self.sp_on:
            if self.settings["spotify_switch"] == "auto" or self.standby:
                self.spotify_take_over()
            else:
                self.sp_offer = time.time()
                self.notice("spotify", f"{', '.join(track.get('artist_names') or [])} – {track.get('name', '')}",
                            "Spotify wil afspelen · OK om te wisselen")
        elif self.sp_on and not data:
            self.spotify_leave(resume_tv=True, pause=False)          # dienst gestopt
        elif self.sp_on and data and data.get("stopped") and not data.get("track"):
            self.spotify_leave(resume_tv=True, pause=False)          # telefoon heeft losgekoppeld
        elif self.sp_on and track.get("uri") != old_uri and self.overlay is None:
            self.dirty = True
        if self.sp_on:
            self.dirty = True
        return True

    def sp_fetch_cover(self, url):
        if url in self.sp_covers or url in self.sp_busy:
            return
        self.sp_busy.add(url)

        def fetch():
            r = requests.get(url, timeout=8)
            r.raise_for_status()
            return url, Image.open(io.BytesIO(r.content)).convert("RGBA")
        self._bg(fetch, "sp-cover")

    # -- overschakelen --
    def spotify_take_over(self):
        if self.standby:
            self.leave_standby()
        if getattr(self, "ap_on", False):
            self.airplay_leave(resume_tv=False)
        if self.rec_play:
            self.stop_recording_playback(reopen=False)
        if self.ttx:
            self.stop_teletext()
        self.sp_return = self.current if self.svc == "tv" else self.last.get("tv")
        self.close_overlay()
        self.mg = None
        self.sp_on = True
        self.sp_offer = 0
        self.until.pop("infobar", None)
        self.sp_play_fifo()
        self.dirty = True

    def sp_play_fifo(self):
        if not self.player:
            return
        self.player.set("pause", False)
        if getattr(self, "mpv_scale", True):          # mpv 0.38+: loadfile url flags index opties
            self.player.command("loadfile", FIFO, "replace", -1, PCM_OPTS)
        else:
            self.player.command("loadfile", FIFO, "replace", PCM_OPTS)
        self.tune_time = self.last_progress = time.time()

    def spotify_leave(self, resume_tv=True, pause=True):
        if not self.sp_on:
            return
        self.sp_on = False
        if pause:
            call("/player/pause")
        self.dirty = True
        if resume_tv:
            target = self.sp_return or self.last.get("tv") or self.current
            if target and self.chan(target):
                self.tune(target)
            elif self.player:
                self.player.command("stop")

    def on_spotify_end_file(self):
        """mpv las de FIFO leeg: speelt Spotify nog, dan opnieuw aansluiten."""
        if self.sp_on:
            if self.sp and self.sp.get("track") and not self.sp.get("stopped"):
                self.sp_play_fifo()
            else:
                self.spotify_leave(resume_tv=True, pause=False)
            return True
        return False

    # -- toetsen --
    def key_spotify(self, key):
        if key in ("OK", "PLAYPAUSE", "PLAY", "PAUSE"):
            call("/player/playpause")
            if self.sp:
                self.sp["paused"] = not self.sp.get("paused")
                self.sp_at = time.time()
        elif key in ("RIGHT", "FF", "NEXT"):
            call("/player/next")
        elif key in ("LEFT", "REW", "PREV"):
            call("/player/prev")
        elif key in ("BACK", "STOP", "LIVE", "TV", "CHUP", "CHDN"):
            self.spotify_leave(resume_tv=True)
            if key in ("CHUP", "CHDN"):
                self.zap(1 if key == "CHUP" else -1)
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        elif key.isdigit():
            self.spotify_leave(resume_tv=False)
            self.key_digit(key)
        elif key in ("HOME", "GUIDE", "MENU", "RECORDINGS", "APPS"):
            self.spotify_leave(resume_tv=True)
            self.on_key(key)
        self.dirty = True

    def _vm_spotify(self, t):
        st = self.sp or {}
        tr = st.get("track") or {}
        nxt = st.get("next_track") or {}
        pos = int(tr.get("position") or 0)
        if not st.get("paused") and not st.get("stopped"):
            pos += int((t - self.sp_at) * 1000)
        dur = int(tr.get("duration") or 0)
        pos = min(pos, dur) if dur else pos
        cover = tr.get("album_cover_url") or ""
        return {"name": tr.get("name") or "Spotify", "artists": ", ".join(tr.get("artist_names") or []),
                "album": tr.get("album_name") or "", "year": (tr.get("release_date") or "")[:4],
                "context": st.get("context_name") or "", "paused": bool(st.get("paused")),
                "pos": mmss(pos), "dur": mmss(dur), "pct": round(pos / dur, 3) if dur else 0,
                "cover": cover if cover in self.sp_covers else "",
                "next": (nxt.get("name") or "") and {"name": nxt.get("name"),
                                                     "artists": ", ".join(nxt.get("artist_names") or [])},
                "device": st.get("device_name") or ""}
