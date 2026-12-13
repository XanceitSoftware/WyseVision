"""AirPlay-muziek: de Wyse als AirPlay-speaker, met Shairport Sync.

Shairport Sync draait als eigen dienst (wysevision-airplay) onder de gebruiker van Wysevision:
  * het geluid gaat als ruwe PCM (16 bit, 44,1 kHz, stereo) naar een FIFO, die mpv afspeelt (net als Spotify);
  * wat er speelt (titel, artiest, album, hoes, voortgang) komt via de metadata-FIFO;
  * pauze, volgende en vorige gaan via D-Bus naar de iPhone, als de iPhone dat toestaat.
Met AirPlay 2 (als nqptp er is) is de vertraging ongeveer een halve seconde, anders zo'n twee seconden.
"""
import base64
import hashlib
import io
import os
import re
import subprocess
import threading
import time

from PIL import Image

RUN = "/run/wysevision-airplay"
FIFO = RUN + "/audio.pcm"
META = RUN + "/metadata"
STATE = "/var/lib/tvclient/airplay"
CONF = STATE + "/shairport-sync.conf"
BINARY = "/usr/bin/shairport-sync"
SERVICE = "wysevision-airplay"
PCM_OPTS = ("demuxer=rawaudio,demuxer-rawaudio-format=s16le,demuxer-rawaudio-rate=44100,"
            "demuxer-rawaudio-channels=2,cache=no,demuxer-readahead-secs=0")
RATE = 44100
DBUS_DEST = "org.gnome.ShairportSync"


def installed():
    return os.path.exists(BINARY)


_VERSION = {}


def version():
    """(versie, airplay2) uit 'shairport-sync -V', bijvoorbeeld ('4.3.7', True). Eén keer opgevraagd."""
    if "v" not in _VERSION:
        out = ""
        try:
            r = subprocess.run([BINARY, "-V"], capture_output=True, text=True, timeout=4)
            out = (r.stdout or r.stderr).strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
        _VERSION["v"] = (out.split("-")[0] if out else "", "AirPlay2" in out)
    return _VERSION["v"]


def config_text(name, ignore_volume=False):
    """De instellingen van Shairport Sync. Per Wyse verschillen de naam en of het iPhone-volume telt."""
    name = re.sub(r'["\\\n]', "", str(name or "Wysevision"))[:40] or "Wysevision"
    ignore = '\n    ignore_volume_control = "yes";' if ignore_volume else ""
    return f"""// Gemaakt door Wysevision; wordt overschreven als je de naam of het volume verandert.
general = {{
    name = "{name}";{ignore}
    output_backend = "pipe";
    interpolation = "basic";
    dbus_service_bus = "system";
    mpris_service_bus = "system";
}};
pipe = {{
    name = "{FIFO}";
}};
metadata = {{
    enabled = "yes";
    include_cover_art = "yes";
    pipe_name = "{META}";
    pipe_timeout = 5000;
}};
sessioncontrol = {{
    session_timeout = 20;
}};
"""


def current_config():
    """(naam, iPhone-volume negeren) uit het instellingenbestand, voor zover het er staat."""
    try:
        with open(CONF) as f:
            txt = f.read()
    except OSError:
        return None, False
    m = re.search(r'^\s*name = "([^"]*)";', txt, re.M)
    return (m.group(1) if m else None), bool(re.search(r'ignore_volume_control\s*=\s*"yes"', txt))


def set_device_name(name, ignore_volume=None):
    """Naam (en eventueel het iPhone-volume) in de instellingen zetten en de dienst herstarten.
    ignore_volume None: laten zoals het was."""
    if ignore_volume is None:
        ignore_volume = current_config()[1]
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(CONF + ".tmp", "w") as f:
            f.write(config_text(name, ignore_volume))
        os.replace(CONF + ".tmp", CONF)
    except OSError:
        return False
    service("restart")
    return True


def service(action):
    """aanzetten/uitzetten/herstarten van de dienst (via sudo, zie install.sh)."""
    cmd = {"on": ["enable", "--now"], "off": ["disable", "--now"], "restart": ["restart"]}[action]
    try:
        subprocess.Popen(["sudo", "-n", "systemctl"] + cmd + [SERVICE],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def remote(command):
    """PlayPause, Next of Previous naar de iPhone sturen. Geeft False als dat niet lukte."""
    try:
        r = subprocess.run(["dbus-send", "--system", "--print-reply", "--dest=" + DBUS_DEST,
                            "/org/gnome/ShairportSync", "org.gnome.ShairportSync.RemoteControl." + command],
                           capture_output=True, text=True, timeout=3)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def remote_async(command, events=None):
    def run():
        ok = remote(command)
        if events is not None and not ok:
            events.put(("airplay-remote-fail", command))
    threading.Thread(target=run, daemon=True).start()


def service_state():
    try:
        return subprocess.run(["systemctl", "is-active", SERVICE], capture_output=True, text=True,
                              timeout=3).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return "onbekend"


# -- metadata ------------------------------------------------------------------
ITEM_RE = re.compile(r"<item><type>([0-9a-f]{8})</type><code>([0-9a-f]{8})</code><length>(\d+)</length>"
                     r"(?:\s*<data encoding=\"base64\">\s*([A-Za-z0-9+/=\s]*?)\s*</data>)?\s*</item>", re.S)


def _fourcc(h):
    try:
        return bytes.fromhex(h).decode("ascii", "replace")
    except ValueError:
        return "????"


def parse_items(buf):
    """Haalt volledige <item>-blokken uit de buffer. Geeft ([(type, code, bytes)], rest)."""
    out, pos = [], 0
    for m in ITEM_RE.finditer(buf):
        data = b""
        if m.group(4):
            try:
                data = base64.b64decode("".join(m.group(4).split()))
            except (ValueError, TypeError):
                data = b""
        out.append((_fourcc(m.group(1)), _fourcc(m.group(2)), data))
        pos = m.end()
    rest = buf[pos:]
    # nooit eindeloos groeien (een beschadigd blok): na de laatste <item> afknippen
    if len(rest) > 4_000_000:
        rest = rest[rest.rfind("<item>"):] if "<item>" in rest else ""
    return out, rest


class Session:
    """Wat er via AirPlay speelt, opgebouwd uit de metadata. Pure logica: makkelijk te testen."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.active = False        # een iPhone is verbonden en speelt (of staat op pauze)
        self.paused = False
        self.title = self.artist = self.album = self.sender = ""
        self.cover = None          # PIL-plaatje
        self.cover_id = ""
        self.start = self.end = None   # voortgang in seconden: (begin, eind) van het nummer
        self.pos = 0.0
        self.pos_at = 0.0
        self._pending = {}

    def feed(self, typ, code, data, now=None):
        """Eén metadata-item verwerken. Geeft een korte naam terug van wat er veranderde, of None."""
        now = time.time() if now is None else now
        text = data.decode("utf-8", "replace").strip() if data else ""
        if typ == "core":
            key = {"minm": "title", "asar": "artist", "asal": "album"}.get(code)
            if key:
                self._pending[key] = text
            return None
        if typ != "ssnc":
            return None
        if code == "mdst":                                 # begin van een blok met gegevens van een nummer
            self._pending = {}
            return None
        if code == "mden":                                 # einde: in één keer overnemen
            changed = any(getattr(self, k) != v for k, v in self._pending.items())
            for k, v in self._pending.items():
                setattr(self, k, v)
            self._pending = {}
            return "track" if changed else None
        if code == "PICT":
            if not data or len(data) < 64:
                self.cover, self.cover_id = None, ""
                return "cover"
            cid = hashlib.md5(data).hexdigest()[:12]
            if cid == self.cover_id:
                return None
            try:
                img = Image.open(io.BytesIO(data))
                img.thumbnail((600, 600))
                self.cover, self.cover_id = img.convert("RGBA"), cid
            except Exception:
                return None
            return "cover"
        if code in ("pbeg", "abeg"):
            was = self.active
            self.active, self.paused = True, False
            self.pos_at = now
            return None if was else "start"
        if code in ("pend", "aend"):
            if not self.active:
                return None
            self.reset()
            return "stop"
        if code in ("pfls", "paus"):
            if self.active and not self.paused:
                self.pos = self.position(now)
                self.paused = True
                return "pause"
            return None
        if code in ("prsm", "pres"):
            if self.active and self.paused:
                self.paused = False
                self.pos_at = now
                return "resume"
            if not self.active:
                self.active, self.paused, self.pos_at = True, False, now
                return "start"
            return None
        if code == "prgr":                                 # "begin/nu/eind" in RTP-tijd (44,1 kHz)
            try:
                a, b, c = (int(x) for x in text.split("/"))
            except ValueError:
                return None
            span = (c - a) % 2 ** 32
            here = (b - a) % 2 ** 32
            if span <= 0 or span > RATE * 3600 * 6:
                return None
            self.start, self.end = 0.0, span / RATE
            self.pos, self.pos_at = min(here / RATE, span / RATE), now
            return "progress"
        if code == "snam":
            self.sender = text
            return None
        return None

    def position(self, now=None):
        now = time.time() if now is None else now
        p = self.pos + (0 if self.paused or not self.active else max(0.0, now - self.pos_at))
        return min(p, self.end) if self.end else p

    def duration(self):
        return self.end or 0.0


class MetaReader:
    """Leest de metadata-FIFO van Shairport Sync en stuurt ("airplay-meta", [(type, code, data)])."""

    def __init__(self, events, path=META):
        self.events = events
        self.path = path
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            if not os.path.exists(self.path):
                time.sleep(5)
                continue
            try:
                fd = os.open(self.path, os.O_RDONLY)        # wacht tot Shairport Sync schrijft
            except OSError:
                time.sleep(5)
                continue
            try:
                buf = ""
                while True:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    buf += chunk.decode("ascii", "replace")
                    items, buf = parse_items(buf)
                    if items:
                        self.events.put(("airplay-meta", items))
            except OSError:
                pass
            finally:
                os.close(fd)
            time.sleep(1)


def mmss(sec):
    s = max(0, int(sec or 0))
    return f"{s // 60}:{s % 60:02d}"


class AirPlayMixin:
    ap_on = False        # speelt AirPlay nu via Wysevision?
    ap_offer = 0         # aanbod "OK om te wisselen" (bij Eerst vragen)

    def _init_airplay(self):
        self.ap = Session()
        self.ap_reader = None
        self.ap_return = None
        self.ap_remote_ok = True
        self.ap_state = ""            # toestand van de dienst (voor Instellingen)
        self.ap_state_at = 0.0

    def start_airplay_reader(self):
        if self.ap_reader is None and installed() and self.settings["airplay"]:
            self.ap_reader = MetaReader(self.events)

    def ap_cover_key(self):
        return "airplay:" + self.ap.cover_id if self.ap.cover is not None else ""

    # -- gebeurtenissen --
    def handle_airplay(self, kind, data):
        if kind == "airplay-remote-fail":
            self.ap_remote_ok = False
            self.flash("Bedien AirPlay op je iPhone", "Deze iPhone laat pauze en volgende niet toe", seconds=3)
            return True
        if kind != "airplay-meta":
            return False
        s = self.ap
        for typ, code, payload in data:
            what = s.feed(typ, code, payload)
            if what == "cover":
                key = self.ap_cover_key()
                if key:
                    self.sp_covers[key] = s.cover
                    if self.painter is not None:
                        self.painter.sp_covers = self.sp_covers
            elif what == "start":
                self.ap_started()
            elif what == "stop":
                if self.ap_on:
                    self.airplay_leave(resume_tv=True, pause=False)
                self.ap_offer = 0
            elif what == "track" and not self.ap_on and self.ap_offer:
                self.notice("airplay", self.ap_title_line(), "AirPlay wil afspelen · OK om te wisselen")
        if self.ap_on:
            self.dirty = True
        return True

    def ap_title_line(self):
        s = self.ap
        return " – ".join(x for x in (s.artist, s.title) if x) or (s.sender or "AirPlay")

    def ap_started(self):
        if self.ap_on:
            return
        if self.settings["airplay_switch"] == "auto" or self.standby:
            self.airplay_take_over()
        else:
            self.ap_offer = time.time()
            self.notice("airplay", self.ap_title_line(), "AirPlay wil afspelen · OK om te wisselen")

    # -- overschakelen --
    def airplay_take_over(self):
        if self.standby:
            self.leave_standby()
        if self.rec_play:
            self.stop_recording_playback(reopen=False)
        if self.ttx:
            self.stop_teletext()
        if self.sp_on:
            self.spotify_leave(resume_tv=False)
        if self.cd_on:
            self.cd_stop(resume_tv=False)
        self.ir_on = False
        self.ap_return = self.current if self.svc == "tv" else self.last.get("tv")
        self.close_overlay()
        self.mg = None
        self.ap_on = True
        self.ap_offer = 0
        self.ap_remote_ok = True
        self.until.pop("infobar", None)
        self.ap_play_fifo()
        self.dirty = True

    def ap_play_fifo(self):
        if not self.player:
            return
        self.player.set("pause", False)
        if getattr(self, "mpv_scale", True):
            self.player.command("loadfile", FIFO, "replace", -1, PCM_OPTS)
        else:
            self.player.command("loadfile", FIFO, "replace", PCM_OPTS)
        self.tune_time = self.last_progress = time.time()

    def airplay_leave(self, resume_tv=True, pause=True):
        if not self.ap_on:
            return
        self.ap_on = False
        if pause and self.ap.active and not self.ap.paused:
            remote_async("Pause")
        self.dirty = True
        if resume_tv:
            target = self.ap_return or self.last.get("tv") or self.current
            if target and self.chan(target):
                self.tune(target)
            elif self.player:
                self.player.command("stop")

    def on_airplay_end_file(self):
        """mpv las de FIFO leeg (pauze of nieuw nummer): speelt AirPlay nog, dan opnieuw aansluiten."""
        if not self.ap_on:
            return False
        if self.ap.active:
            self.ap_play_fifo()
        else:
            self.airplay_leave(resume_tv=True, pause=False)
        return True

    # -- toetsen --
    def key_airplay(self, key):
        if key in ("OK", "PLAYPAUSE", "PLAY", "PAUSE"):
            remote_async("PlayPause", self.events)
        elif key in ("RIGHT", "FF", "NEXT"):
            remote_async("Next", self.events)
        elif key in ("LEFT", "REW", "PREV"):
            remote_async("Previous", self.events)
        elif key in ("BACK", "STOP", "LIVE", "TV", "CHUP", "CHDN"):
            self.airplay_leave(resume_tv=True)
            if key in ("CHUP", "CHDN"):
                self.zap(1 if key == "CHUP" else -1)
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        elif key.isdigit():
            self.airplay_leave(resume_tv=False)
            self.key_digit(key)
        elif key in ("HOME", "GUIDE", "MENU", "RECORDINGS", "APPS"):
            self.airplay_leave(resume_tv=True)
            self.on_key(key)
        self.dirty = True

    def _vm_airplay(self, t):
        s = self.ap
        pos, dur = s.position(t), s.duration()
        return {"name": s.title or "AirPlay", "artists": s.artist, "album": s.album, "year": "",
                "context": "", "from": s.sender, "paused": s.paused,
                "pos": mmss(pos), "dur": mmss(dur) if dur else "", "pct": round(pos / dur, 3) if dur else 0,
                "cover": self.ap_cover_key(), "next": "", "device": "", "label": "AIRPLAY",
                "now": "NU VIA AIRPLAY", "remote": self.ap_remote_ok}

    def ap_status(self):
        """Korte toestand voor Instellingen (hooguit eens per 5 s de dienst nagevraagd)."""
        if not self.settings["airplay"]:
            return "uit"
        if self.ap_on:
            return "speelt nu"
        if self.ap.active:
            return "verbonden"
        if time.time() - self.ap_state_at > 5:
            self.ap_state, self.ap_state_at = service_state(), time.time()
        return {"active": "klaar, kies de Wyse in het AirPlay-menu", "failed": "gestopt met een fout",
                "inactive": "draait niet", "activating": "start op…"}.get(self.ap_state, self.ap_state or "…")
