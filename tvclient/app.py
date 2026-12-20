"""Wysevision: tv-ontvanger met tvheadend, mpv en eigen schermen."""
import glob
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
import tomllib
from datetime import datetime

from PIL import Image

from .extras import ExtrasMixin
from .setup import SetupMixin
from .icons import Icons
from .keys import DEFAULT_MAP, REPEATABLE
from .settings import Settings, build_menu  # noqa: F401  (build_menu: oude import)
from .settingsview import SettingsViewMixin
from .changelog import WhatsNewMixin
from .homestyles import HomeStylesMixin
from .zapruis import ZapruisMixin
from .eggs import EggsMixin
from . import taal
from . import wifi
from .iradio import LogoCache, MixedIcons
from .radio import Covers, split_song
from .tvh import Tvheadend
from .ui import GUIDE_PREVIEW, REC, WARN, Painter, apply_theme, hex_rgba, to_bgra_premultiplied

DAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
LANGS = {"dut": "Nederlands", "nld": "Nederlands", "nl": "Nederlands", "eng": "Engels", "en": "Engels",
         "ger": "Duits", "deu": "Duits", "fre": "Frans", "fra": "Frans", "fry": "Fries", "fy": "Fries",
         "spa": "Spaans", "ita": "Italiaans", "tur": "Turks", "ara": "Arabisch", "qaa": "Origineel",
         "und": "Onbekend", "mis": "Overig"}
LIST_ROWS = 8
GUIDE_ROWS = 7
SETTINGS_ROWS = 8
GUIDE_SPAN = 2 * 3600
STEP = 30 * 60
CONFIRM = {"clear_favs", "reboot", "poweroff", "ts_unlink"}


def hm(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def screen_size(cfg):
    if cfg.get("screen"):
        return tuple(cfg["screen"])
    for st in sorted(glob.glob("/sys/class/drm/card*-*/status")):
        try:
            if open(st).read().strip() == "connected":
                mode = open(os.path.join(os.path.dirname(st), "modes")).readline().strip()
                w, h = mode.split("x")
                return int(w), int("".join(ch for ch in h if ch.isdigit()))
        except (OSError, ValueError):
            continue
    return 1920, 1080



# Beeldverwerking in mpv's gpu-uitvoer. Mooi = mpv's standaard (lanczos, lineair verkleinen);
# Licht = mpv's profiel "fast": op de Atom scheelt dat veel GPU-tijd per beeld bij 1080/50.
RENDER = {
    "licht": {"scale": "bilinear", "cscale": "bilinear", "dscale": "bilinear", "dither-depth": "no",
              "correct-downscaling": False, "linear-downscaling": False, "sigmoid-upscaling": False},
    "mooi": {"scale": "lanczos", "cscale": "", "dscale": "hermite", "dither-depth": "auto",
             "correct-downscaling": True, "linear-downscaling": True, "sigmoid-upscaling": True},
}


# instellingen met een lijst namen: OK opent een venstertje (Taal heeft er een eigen)
LIST_CHOICES = {"font", "weather_area", "remote_profile", "device_name", "infobar_style", "home_style"}


def is_list_choice(item_id):
    return item_id in LIST_CHOICES or item_id.startswith("long-")

class App(SettingsViewMixin, WhatsNewMixin, HomeStylesMixin, ZapruisMixin, EggsMixin, ExtrasMixin, SetupMixin):
    def __init__(self, cfg, state_dir, player=None, painter=None, screen=(1920, 1080)):
        self.cfg = cfg
        cfg.setdefault("tvheadend", {})
        self.state_dir = state_dir
        os.makedirs(state_dir, exist_ok=True)
        self.settings = Settings(os.path.join(state_dir, "settings.json"), cfg)
        taal.set_language(self.settings["language"])
        from .themes import set_custom
        set_custom(self.settings["custom_themes"])
        apply_theme(self.settings["theme"])
        self.tvh = Tvheadend(self.tvh_config())
        self.events = queue.Queue()
        self.player = player
        self.painter = painter
        self.screen = screen
        self.icons = None
        self.keyreader = None
        # gegevens uit tvheadend
        self.channels, self.tags, self.profiles = [], [], []
        self.epg, self.epg_time = {}, 0
        self.rec_channels, self.planned = set(), set()
        self.server_status = "nog niet verbonden"
        # toestand
        saved = self._load_state()
        self.favs = set(saved.get("favs", []))
        last = saved.get("last")
        self.last = last if isinstance(last, dict) else {"tv": last, "radio": None}
        self.svc = saved.get("svc", "tv") if saved.get("svc") in ("tv", "radio") else "tv"
        self.current = None
        self.prev = None
        self.overlay = None            # None | list | guide | settings
        self.standby = False
        self.boxed = False             # beeld verkleind in de gids
        self.until = {}
        self.list_tab = {"tv": 0, "radio": 0}
        self.list_sel = 0
        self.g_ch = self.g_top = 0
        self.g_cursor = self.g_start = 0
        self._init_settingsview()
        self.confirm = None
        self.learning = None
        self.learn_until = 0
        self.digits = ""
        self.volume = self.settings["start_volume"]
        self.muted = False
        self.toast = None
        self.retry_at = None
        self.sleep_at = None
        # wat mpv meldt
        self.video_h = 0
        self.video_params = {}
        self.audio_ch = 0
        self.tracks, self.aid, self.sid = [], None, None
        self.audio_devices = []
        self.hwdec_current = ""
        self.display_fps = 0.0
        self.playing_meta = ""
        self.source = ""
        self.last_raw_key = ""
        self.last_input = time.time()
        self.dirty = True
        self._osd_flip = 0
        self._osd_shown = False
        self.ttx_channel = None
        self.covers = None
        self.radio_hist = {}
        self._init_extras(saved)

    # == opslag ===============================================================
    def _load_state(self):
        try:
            with open(os.path.join(self.state_dir, "state.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_state(self):
        if getattr(self, "restoring", False):
            return                          # er is net een back-up teruggezet: die niet overschrijven
        data = {"svc": self.svc, "last": self.last, "favs": sorted(self.favs)}
        data.update(self._extra_state())
        tmp = os.path.join(self.state_dir, "state.json.tmp")
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, os.path.join(self.state_dir, "state.json"))

    # == gegevens =============================================================
    def svc_channels(self, svc=None):
        radio = (svc or self.svc) == "radio"
        return [c for c in self.channels if c.radio == radio]

    def tabs(self, svc=None):
        svc = svc or self.svc
        chans = self.svc_channels(svc)
        out = [("Alle", None), ("Favorieten", "fav"), ("Recent", "recent")]
        hidden = set(self.settings["hidden_tags"])
        for t in self.tags:
            if t["uuid"] in hidden:
                continue
            if svc == "radio" and "radio" in t["name"].lower():
                continue          # die is gelijk aan "Alle"
            if any(t["uuid"] in c.tags for c in chans):
                out.append((t["name"], t["uuid"]))
        return out

    def tab_channels(self, svc=None, tab=None):
        svc = svc or self.svc
        tabs = self.tabs(svc)
        tab = self.list_tab[svc] if tab is None else tab
        tab = min(tab, len(tabs) - 1)
        key = tabs[tab][1]
        chans = self.svc_channels(svc)
        if key == "fav":
            return [c for c in chans if c.uuid in self.favs]
        if key == "recent":
            ids = {c.uuid: c for c in chans}
            return [ids[u] for u in self.recent if u in ids]
        if key:
            return [c for c in chans if key in c.tags]
        return chans

    def chan(self, uuid):
        for c in self.channels:
            if c.uuid == uuid:
                return c
        return None

    def now_next(self, uuid, t=None):
        t = t or time.time()
        now = nxt = None
        for e in self.epg.get(uuid, []):
            if e.start <= t < e.stop:
                now = e
            elif e.start >= t:
                nxt = e
                break
        return now, nxt

    def all_sources(self):
        return sorted({s for c in self.channels for s in c.sources})

    def epg_status(self):
        if not self.epg_time:
            return "nog niet opgehaald"
        n = sum(len(v) for v in self.epg.values())
        return f"{n} programma's · bijgewerkt {hm(self.epg_time)}"

    def input_devices(self):
        if self.keyreader:
            return self.keyreader.names()
        return ["toetsenbord via terminal"]

    def video_desc(self):
        vp = self.video_params or {}
        if not vp.get("w"):
            return ""
        return f"{vp.get('w')} × {vp.get('h')} · {vp.get('hw-pixelformat') or vp.get('pixelformat') or ''}".strip(" ·")

    def track_label(self, t):
        lang = LANGS.get((t.get("lang") or "").lower(), (t.get("lang") or "").upper() or f"Spoor {t.get('id')}")
        parts = [lang]
        title = (t.get("title") or "").strip()
        if title and title.lower() not in lang.lower():
            parts.append(title)
        if t.get("codec"):
            parts.append(str(t["codec"]).upper().replace("_", "-"))
        if t.get("type") == "audio" and t.get("demux-channel-count"):
            parts.append({1: "mono", 2: "stereo", 6: "5.1"}.get(t["demux-channel-count"], ""))
        return " · ".join(p for p in parts if p)

    # == achtergrondtaken =====================================================
    def _bg(self, fn, done):
        def run():
            try:
                self.events.put((done, fn()))
            except Exception as exc:  # netwerkfout e.d.
                self.events.put((done + "-error", exc))
        threading.Thread(target=run, daemon=True).start()

    def refresh_channels(self):
        self._bg(self.tvh.channels, "channels")

    def refresh_epg(self):
        hours = self.settings["epg_hours"]
        self._bg(lambda: self.tvh.epg(hours), "epg")

    def epg_retry(self):
        """Gids ophalen mislukt: opnieuw na 10, 20, 40 en daarna elke 60 seconden."""
        self.epg_wait = min(60, (getattr(self, "epg_wait", 0) or 5) * 2)
        self.epg_retry_at = time.time() + self.epg_wait

    def refresh_recordings(self):
        self._bg(self.tvh.recordings_active, "recs")

    def refresh_server(self):
        self._bg(lambda: (self.tvh.server_info(), self.tvh.profiles()), "server")

    def refresh_all(self):
        self.refresh_channels()
        self.refresh_epg()
        self.refresh_recordings()
        self.refresh_server()
        self.flash("Zenders en gids worden ververst", color=self.painter_accent())

    def painter_accent(self):
        return hex_rgba(self.settings["accent"])

    # == afspelen =============================================================
    def tune(self, uuid, show_info=True):
        c = self.chan(uuid)
        if not c:
            return
        if self.standby:
            self.standby = False
        if self.rec_play:
            if self.pos:
                self.resume[self.rec_play["uuid"]] = int(self.pos)
                self.note_resume(self.rec_play["uuid"], self.pos)
            self.rec_play = None
        if self.ttx and self.ttx_channel != uuid:
            self.stop_teletext()
        self.ir_on = False                  # internetradio stopt bij gewoon afstemmen
        self.cd_on = False                  # cd ook
        if self.sp_on:                      # zappen tijdens Spotify: Spotify pauzeren
            self.sp_on = False
            from .spotify import call
            call("/player/pause")
        if self.ap_on:                      # en AirPlay ook
            self.ap_on = False
            from .airplay import remote_async
            remote_async("Pause")
        self.reset_playback()
        if uuid != self.current:
            self.prev = self.current
        svc = "radio" if c.radio else "tv"
        if svc != self.svc:
            self.svc = svc
        self.current = uuid
        self.last[svc] = uuid
        self.recent = [uuid] + [u for u in self.recent if u != uuid][:11]
        self.video_h, self.playing_meta, self.source = 0, "", ""
        self.frame_info, self.fps = {}, None
        self.last_progress = self.tune_time = time.time()
        self.reconnect = None                     # zelf gezapt: geen uitgestelde herverbinding meer
        st = getattr(self, "stall", None)
        if not st or st.get("uuid") != uuid:
            self.stall = None                     # andere zender: opnieuw tellen
        if self.player:
            self.player.set("pause", False)       # een gepauzeerde zender mag nooit blijven hangen
            self.player.play(self.tvh.stream_url(c, self.settings["profile"]))
            self.apply_aspect()                    # beeldinstelling per zender
        self._save_state()
        if show_info and svc == "tv" and self.settings["infobar_seconds"]:
            self.show("infobar", self.settings["infobar_seconds"])
        if show_info and svc == "tv":
            self.zapruis_start()                   # verstopte sneeuw bij het zappen (zapruis.py)
        self.dirty = True

    def zap_list(self):
        chans = self.svc_channels()
        scope = self.settings["zap_radio_scope" if self.svc == "radio" else "zap_scope"]
        if scope == "favs":
            favs = [c for c in chans if c.uuid in self.favs]
            chans = favs or chans
        return chans

    def zap(self, step):
        chans = self.zap_list()
        if not chans:
            return
        idx = next((i for i, c in enumerate(chans) if c.uuid == self.current), -1)
        self.tune(chans[(idx + step) % len(chans)].uuid)

    def switch_svc(self, svc):
        if self.rec_play:
            self.stop_recording_playback(reopen=False)
        if self.overlay:
            self.close_overlay()
        chans = self.svc_channels(svc)
        if not chans:
            self.flash("Geen radiozenders gevonden" if svc == "radio" else "Geen tv-zenders gevonden",
                       "Geef radiozenders in tvheadend een tag met ‘radio’ in de naam" if svc == "radio" else "")
            return
        target = self.last.get(svc)
        if not self.chan(target) or self.chan(target).radio != (svc == "radio"):
            target = chans[0].uuid
        self.tune(target)

    def enter_standby(self):
        if self.cd_on:
            self.cd_stop(resume_tv=False)
        self.close_overlay()
        if self.rec_play:
            self.stop_recording_playback(reopen=False)
        self.stop_teletext()
        self.standby = True
        self.sleep_at = None
        self.settings.data["sleep"] = 0
        if self.player:
            if self.anim_level() == "vol":
                self.standby_stop_at = time.time() + 0.5 * self.anim_mult()   # eerst het zwart laten invallen
            else:
                self.player.command("stop")
        self.dirty = True

    def leave_standby(self):
        self.standby = False
        self.standby_stop_at = None
        self.bright_prepare()
        target = self.last.get(self.svc) or (self.svc_channels()[0].uuid if self.svc_channels() else None)
        if target:
            self.tune(target)
        self.dirty = True

    def show(self, name, seconds):
        self.until[name] = time.time() + seconds
        self.dirty = True

    def visible(self, name):
        return self.until.get(name, 0) > time.time()

    def flash(self, title, sub="", color=None, seconds=3.5):
        self.toast = {"title": title, "sub": sub, "color": color}
        self.show("toast", seconds)

    # == instellingen toepassen ==============================================
    def change_setting(self, key, value):
        if key == "sleep":
            self.settings.data["sleep"] = value
            self.sleep_at = time.time() + value * 60 if value else None
            if value:
                self.flash(f"Slaaptimer: stand-by over {value} minuten", color=self.painter_accent())
            return
        self.settings.set(key, value)
        if key in ("theme", "accent"):
            self.boot_theme_dirty = True
        if key == "theme":
            from .themes import get as theme_get
            apply_theme(value)
            accent = theme_get(value)["accent"]
            self.settings.set("accent", accent)
            if self.painter:
                self.painter.accent = hex_rgba(accent)
        elif key == "accent" and self.painter:
            self.painter.accent = hex_rgba(value)
        elif key in ("hwdec", "deinterlace", "render", "aspect", "zoom", "audio_device", "audio_delay", "night_mode",
                     "start_buffer"):
            self.apply_player(key)
        elif key == "profile" and self.current:
            self.tune(self.current, show_info=False)
        elif key == "epg_hours":
            self.refresh_epg()
        elif key == "ui_quality" and self.painter:
            self.apply_ui_quality()
        elif key == "language":
            taal.set_language(value)
            self._last_vm = None
            self.apply_player("language")
        elif key == "phone_remote":
            self.phone_apply()
        elif key == "share_house":
            self.house_apply()
        elif key == "cec":
            self.cec_apply()
        elif key == "font" and self.painter:
            self.painter.set_font(value)
            self._last_vm = None
        self.dirty = True

    def apply_player(self, *only):
        if not self.player:
            return
        st = self.settings
        todo = only or ("hwdec", "deinterlace", "render", "aspect", "zoom", "audio_device", "audio_delay",
                        "night_mode", "start_buffer", "language")
        for k in todo:
            v = st[k]
            if k == "hwdec":
                self.player.set("hwdec", v)
            elif k == "deinterlace":
                self.apply_deint()
            elif k == "language":
                kb = self.settings["keyboard"]
                if v == "de" and kb == "qwerty":
                    self.settings.set("keyboard", "qwertz")     # Duits: meteen het Duitse toetsenbord
                elif v != "de" and kb == "qwertz":
                    self.settings.set("keyboard", "qwerty")     # en weer terug als je Duits verlaat
                # geluid in je eigen taal als de zender dat heeft; anders Nederlands (ondertitels niet automatisch)
                self.player.set("alang", {"en": "eng,en,dut,nld,nl", "fy": "fry,fy,dut,nld,nl",
                                 "de": "ger,deu,de,dut,nld,nl"}
                                .get(v, "dut,nld,nl"))
            elif k == "render":
                for prop, val in RENDER[v if v in RENDER else "licht"].items():
                    self.player.set(prop, val)
            elif k == "aspect":
                self.player.set("video-aspect-override", "-1" if v == "auto" else v)
            elif k == "zoom":
                self.player.set("video-zoom", math.log2(1 + v / 100))
            elif k == "audio_device":
                self.snd_applied = None              # opnieuw kiezen: USB, vast, of terug op HDMI
                self.apply_audio_device()
            elif k == "audio_delay":
                self.player.set("audio-delay", v / 1000)
            elif k == "start_buffer":
                self.player.set("cache-pause-initial", bool(v))
                self.player.set("cache-pause-wait", float(v or 1))
            elif k == "night_mode":
                self.player.set("af", "lavfi=[acompressor=threshold=0.1:ratio=4:makeup=2]" if v else "")

    def apply_deint(self):
        """Uit, mpv's beste deinterlacer (op de Wyse: VAAPI motion-adaptive) of de lichte
        bob-variant. Bob gaat via vavpp en dat werkt alleen op VAAPI-beelden zonder kopie;
        anders valt hij terug op mpv's eigen keuze."""
        if not self.player:
            return
        v = self.settings["deinterlace"]
        if v == "bob" and self.hwdec_current == "vaapi":
            self.player.set("deinterlace", "no")
            self.player.command("vf", "set", "@deint:vavpp=deint=bob:interlaced-only=yes")
        else:
            self.player.command("vf", "set", "")
            self.player.set("deinterlace", "yes" if v else "no")

    def player_set(self, prop, value):
        if self.player and value is not None:
            self.player.set(prop, value)
        if prop == "aid":
            self.aid = value
        elif prop == "sid":
            self.sid = value
        self.dirty = True

    def cycle_track(self, kind):
        ids = [t["id"] for t in self.tracks if t.get("type") == kind]
        if kind == "sub":
            ids = ["no"] + ids
        if len(ids) < (2 if kind == "audio" else 1) or ids == ["no"]:
            self.flash("Geen andere audiosporen" if kind == "audio" else "Geen ondertiteling op deze zender")
            return
        cur = self.aid if kind == "audio" else (self.sid if self.sid not in (None, False) else "no")
        nxt = ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]
        self.player_set("aid" if kind == "audio" else "sid", nxt)
        if nxt == "no":
            self.flash("Ondertiteling uit")
        else:
            t = next(t for t in self.tracks if t["id"] == nxt and t.get("type") == kind)
            self.flash(("Audiospoor: " if kind == "audio" else "Ondertiteling: ") + self.track_label(t),
                       color=self.painter_accent())

    def toggle_tag(self, uuid, show):
        hidden = set(self.settings["hidden_tags"])
        hidden.discard(uuid) if show else hidden.add(uuid)
        self.settings.set("hidden_tags", sorted(hidden))
        self.list_tab = {"tv": 0, "radio": 0}

    def clear_favs(self):
        self.favs.clear()
        self._save_state()
        self.flash("Favorieten gewist")

    def keys_for(self, action):
        """Toetsen met deze functie: zelf ingestelde eerst, daarna profiel en standaard."""
        learned = self.settings["keys"]
        allk = self.keys_with(action)
        return [k for k in allk if k in learned] + [k for k in allk if k not in learned]

    def reset_keys(self):
        self.settings.set("keys", {})
        self.flash("Toetsen teruggezet naar standaard")

    def restart_app(self):
        raise SystemExit(3)

    def _system(self, what):
        try:
            subprocess.Popen(["sudo", "-n", "systemctl", what])
            self.flash("Wyse wordt herstart" if what == "reboot" else "Wyse wordt uitgeschakeld")
        except OSError as exc:
            self.flash("Lukt niet", str(exc))

    def reboot(self):
        self._system("reboot")

    def poweroff(self):
        self._system("poweroff")

    # == invoer ===============================================================
    def on_raw_key(self, name, repeat=False, dev=None):
        """Een toets van evdev (of HDMI-CEC): eerst leren, dan vertalen naar een actie."""
        self.last_raw_key = name
        if self.ss_on and not repeat and self.ss_wake(self.action_of(name, dev)):
            return
        if self.remote_raw(name, dev, repeat):
            self.last_input = time.time()
            return
        if self.learning:
            if repeat:
                return
            self.learn_key(name)
            self.dirty = True
            return
        if not repeat and self.setup_raw(name):
            self.last_input = time.time()
            return
        if not repeat and self.raw_context(name):
            self.last_input = time.time()
            self.dirty = True
            return
        action = self.action_of(name, dev)
        if action and not repeat and self.cross_source_dup(name, dev, action):
            return
        if action and not repeat and self.simple_blocks(action):
            return
        if self.hold and self.hold["name"] == name:
            return                        # toets wordt vastgehouden: herhalingen negeren
        if action and not repeat and self.hold_start(name, action):
            self.last_input = time.time()
            return                        # kort of lang? dat blijkt bij loslaten of na de houdtijd
        if action == "STANDBY" and self.keyreader is not None and self.overlay != "setup":
            if not repeat:
                self.last_input = time.time()
                self.power_press(name)    # kort of lang? dat blijkt bij het loslaten
            return
        if not action or (repeat and action not in REPEATABLE):
            if not action:
                self.remote_unknown(name, repeat)
            if self.overlay == "settings":
                self.dirty = True     # "laatste toets" bijwerken
            return
        self.on_key(action)

    def cross_source_dup(self, name, dev, action, now=None):
        """Eén druk die via twee bronnen binnenkomt, bijvoorbeeld de tv-afstandsbediening via HDMI-CEC én
        via een IR-ontvanger: dezelfde functie van een ander apparaat binnen een paar tiende seconde."""
        from .keys import KeyFilter
        now = now or time.monotonic()
        cfg = KeyFilter.MODES.get(self.settings["key_dedupe"])
        prev = getattr(self, "_last_act", None)
        self._last_act = (action, dev, now)
        if cfg is None or not prev:
            return False
        p_act, p_dev, p_t = prev
        window = max(cfg[1], 0.25)                 # CEC is trager dan USB: iets ruimer
        if p_act == action and p_dev != dev and now - p_t < window:
            self._last_act = prev                  # de eerste blijft de maat
            self._drop_up = name
            self.key_dropped(name, dev or "", "tweede bron", int((now - p_t) * 1000))
            return True
        return False

    def key_dropped(self, name, dev, why, ms):
        """Bijhouden wat er is tegengehouden: voor het testscherm, de instellingen en het logboek."""
        self.key_drops = ([{"name": name, "dev": dev, "why": why, "ms": ms, "t": time.time()}]
                          + (getattr(self, "key_drops", None) or []))[:20]
        print(f"dubbele toets tegengehouden: {name} van {dev} ({why}, {ms} ms)", file=sys.stderr, flush=True)
        if self.overlay in ("keytest", "settings"):
            self.dirty = True

    def learning_label(self):
        from .keys import ACTIONS
        return dict(ACTIONS).get(self.learning, self.learning)

    def on_key(self, key):
        self.last_input = time.time()
        self.dirty = True
        if self.ss_wake(key):
            return                        # schermbeveiliging: de eerste toets maakt alleen wakker
        if self.standby:
            if key in ("VOLUP", "VOLDOWN", "MUTE"):
                return
            return self.leave_standby()
        if self.egg_key(key):
            return                        # de pixelcode is af (eggs.py)
        if self.overlay == "setup":
            if key in ("VOLUP", "VOLDOWN", "MUTE"):
                return self.key_volume(key)
            return self.key_setup(key)
        if self.overlay == "wifi":
            if key in ("VOLUP", "VOLDOWN", "MUTE"):
                return self.key_volume(key)
            return self.key_wifi(key)
        if key == "OK" and self.overlay is None and self.wn_offer_open():
            return self.open_whatsnew(self.wn_since)
        if key == "OK" and self.overlay is None and self.cd_offer and time.time() - self.cd_offer < 20:
            self.open_cd()
            return self.cd_play(0)
        if self.cd_on and self.overlay == "cd" and key in ("GUIDE", "LIST", "RECORDINGS", "SEARCH", "MENU", "APPS",
                                                          "TELETEXT", "OPTIONS", "TV", "RADIO", "TVRADIO"):
            self.cd_stop(resume_tv=True)        # weg uit de cd-speler: terug naar tv
        if key == "OK" and self.overlay is None and self.sp_offer and time.time() - self.sp_offer < 20 \
                and self.sp_playing():
            return self.spotify_take_over()
        if self.sp_on and self.overlay is None and key not in ("STANDBY", "POWER"):
            return self.key_spotify(key)
        if key == "OK" and self.overlay is None and self.ap_offer and time.time() - self.ap_offer < 30 \
                and self.ap.active:
            return self.airplay_take_over()
        if self.ap_on and self.overlay is None and key not in ("STANDBY", "POWER"):
            return self.key_airplay(key)
        if self.ir_on and self.overlay is None and not self.rec_play and key not in ("STANDBY", "POWER"):
            return self.key_ir_playing(key)
        if key == "PREV":
            return self.run_long("PREV")
        if self.overlay in ("keytest", "remotewiz") or self.learn_confirm:
            return                            # die schermen lezen de toetsen zelf
        if key == "STANDBY":
            return self.enter_standby()
        if key == "POWER":
            return self.close_overlay() if self.overlay == "power" else self.open_power()
        if self.ntfy_cur is not None and self.ntfy_key(key):
            return
        if key == "OK" and self.overlay is None and self.take_reminder():
            return
        if self.overlay == "teletext" and (key.isdigit() or key == "TELETEXT"):
            return self.key_teletext(key)
        if self.overlay is None and self.rec_play and self.rec_play.get("kind") == "twitch" \
                and self.key_tw_playing(key):
            return
        if self.overlay == "twitch" and self.tw["kbd"] and key.isdigit():
            return self.key_twitch(key)
        if key.isdigit() and self.overlay not in ("settings", "search", "youtube", "mrec", "jellyfin", "cd", "themes",
                                                  "themeedit"):
            if self.rec_play:
                self.stop_recording_playback(reopen=False)
            return self.key_digit(key)
        if key in ("VOLUP", "VOLDOWN", "MUTE"):
            return self.key_volume(key)
        if key in ("TV", "RADIO", "TVRADIO") and self.overlay != "settings":
            target = {"TV": "tv", "RADIO": "radio"}.get(key, "radio" if self.svc == "tv" else "tv")
            if target != self.svc or self.overlay:
                self.switch_svc(target)
            return
        if key == "AUDIO":
            return self.cycle_track("audio")
        if key == "SUBS":
            return self.cycle_track("sub")
        if key == "MENU" and self.overlay != "settings":
            return self.open_settings()
        if key == "HOME":
            return self.close_overlay() if self.overlay == "home" else self.open_home()
        if key == "RECSTOP" and self.overlay not in ("settings", "search", "youtube", "mrec", "jellyfin"):
            return self.rec_stop_key()
        if key == "RECORDINGS" and self.overlay != "recordings":
            return self.open_recordings()
        if key == "TELETEXT":
            return self.open_teletext()
        if key == "OPTIONS":
            if self.overlay == "quick":
                return self.close_overlay()
            if self.overlay is None and not self.rec_play:
                return self.open_quickmenu()
            return
        if key == "APPS":
            return self.close_overlay() if self.overlay == "apps" else self.open_apps()
        if key == "SEARCH" and self.overlay not in ("search", "guide", "youtube", "jellyfin", "recordings"):
            return self.open_search()
        if self.evpop:
            return self.key_evpop(key)
        handler = {None: self.key_watch, "list": self.key_list, "guide": self.key_guide,
                   "settings": self.key_settings, "whatsnew": self.key_whatsnew, "egg999": self.key_egg,
                   "testcard": self.key_egg, "credits": self.key_egg, "home": self.key_home, "recordings": self.key_recordings,
                   "search": self.key_search, "teletext": self.key_teletext,
                   "power": self.key_power, "apps": self.key_apps, "youtube": self.key_youtube, "twitch": self.key_twitch,
                   "jellyfin": self.key_jellyfin, "cd": self.key_cd,
                   "themes": self.key_themes, "themeedit": self.key_themeedit,
                   "quick": self.key_quick, "pinfo": self.key_pinfo, "signal": self.key_signal,
                   "weather": self.key_weather,
                   "iradio": self.key_iradio, "mrec": self.key_mrec, "tslogin": self.key_tslogin,
                   "picker": self.key_picker, "phoneqr": self.key_phoneqr}[self.overlay]
        handler(key)

    def key_digit(self, d):
        if self.overlay:
            self.close_overlay()
        if len(self.digits) >= 4:
            self.digits = ""
        self.digits += d
        self.show("digits", 2.5)
        numbers = [str(c.number) for c in self.svc_channels() if c.number]
        if self.digits in numbers and not any(n != self.digits and n.startswith(self.digits) for n in numbers):
            self.until["digits"] = time.time() + 0.6   # uniek: snel afstemmen

    def find_number(self, n):
        for chans in (self.svc_channels(), self.channels):
            c = next((c for c in chans if c.number == n), None)
            if c:
                return c
        return None

    def commit_digits(self):
        if self.egg_digits(self.digits):               # 999 en 0000: paaseitjes (eggs.py), als ze aan staan
            self.digits = ""
            return
        n = int(self.digits) if self.digits else 0
        self.digits = ""
        c = self.find_number(n)
        if c:
            self.tune(c.uuid)
        else:
            self.flash(f"Zender {n} bestaat niet", seconds=2.5)

    def key_volume(self, key):
        if key == "MUTE":
            self.muted = not self.muted
            if self.player:
                self.player.set("mute", self.muted)
        else:
            self.muted = False
            self.volume = max(0, min(100, self.volume + (5 if key == "VOLUP" else -5)))
            if self.player:
                self.player.set("mute", False)
                self.player.set("volume", self.volume)
        self.show("volume", 2)

    def key_watch(self, key):
        if self.rec_play:
            if key in ("BACK", "LIVE"):
                self.stop_recording_playback()
            elif key in ("CHUP", "CHDN"):
                pass
            elif key in ("INFO", "LIST"):
                self.show("seekbar", 6)
            elif not self.key_media(key) and key == "GUIDE":
                self.open_guide()
            return
        if self.minigids_key(key):
            return
        if key in ("LEFT", "RIGHT", "PLAYPAUSE", "REW", "FF", "LIVE"):
            self.key_media(key)
            return
        if key in ("UP", "CHUP"):
            self.zap(1)
        elif key in ("DOWN", "CHDN"):
            self.zap(-1)
        elif key in ("OK", "LIST"):
            self.open_list()
        elif key == "GUIDE":
            self.open_guide()
        elif key == "INFO" and self.svc == "tv":
            if self.visible("infobar"):
                self.open_proginfo(self.now_next(self.current)[0], self.current)   # tweede keer: alles
            else:
                self.show("infobar", 8)
        elif key == "BACK":
            if self.visible("infobar"):
                self.until.pop("infobar", None)
            elif self.prev and self.chan(self.prev) and self.chan(self.prev).radio == (self.svc == "radio"):
                self.tune(self.prev)
        elif key == "REC":
            now, _ = self.now_next(self.current)
            if now:
                self.record(now)
            else:
                self.open_mrec(self.current)          # geen gids: zelf de tijd kiezen

    # -- zenderlijst --
    def open_list(self):
        self.overlay = "list"
        self.until.pop("infobar", None)
        chans = self.tab_channels()
        if not any(c.uuid == self.current for c in chans):
            self.list_tab[self.svc] = 0
            chans = self.tab_channels()
        self.list_sel = next((i for i, c in enumerate(chans) if c.uuid == self.current), 0)

    def key_list(self, key):
        chans = self.tab_channels()
        n = len(chans)
        if key in ("UP", "DOWN", "CHUP", "CHDN") and n:
            step = {"UP": -1, "DOWN": 1, "CHUP": -LIST_ROWS, "CHDN": LIST_ROWS}[key]
            if abs(step) == 1:
                self.list_sel = (self.list_sel + step) % n
            else:
                self.list_sel = max(0, min(n - 1, self.list_sel + step))
        elif key in ("LEFT", "RIGHT"):
            ntabs = len(self.tabs())
            self.list_tab[self.svc] = (self.list_tab[self.svc] + (1 if key == "RIGHT" else -1)) % ntabs
            self.list_sel = 0
        elif key == "OK" and n:
            self.close_overlay()
            self.tune(chans[self.list_sel].uuid)
        elif key == "FAV" and n:
            u = chans[self.list_sel].uuid
            self.favs.symmetric_difference_update({u})
            self._save_state()
            self.flash(("Toegevoegd aan" if u in self.favs else "Verwijderd uit") + " favorieten",
                       chans[self.list_sel].name, color=self.painter_accent(), seconds=2)
            if self.tabs()[self.list_tab[self.svc]][1] == "fav":
                self.list_sel = max(0, min(self.list_sel, len(self.tab_channels()) - 1))
        elif key == "GUIDE":
            self.close_overlay()
            self.open_guide()
        elif key in ("BACK", "LIST"):
            self.close_overlay()

    # -- gids --
    def open_guide(self):
        self.overlay = "guide"
        self.until.pop("infobar", None)
        chans = self.svc_channels()
        self.g_ch = next((i for i, c in enumerate(chans) if c.uuid == self.current), 0)
        now = time.time()
        self.g_cursor = now
        self.g_start = int(now // STEP * STEP)
        self.g_top = max(0, min(self.g_ch - GUIDE_ROWS // 2, len(chans) - GUIDE_ROWS))
        if self.svc == "tv" and self.player:
            self.player.video_box(self.preview_margins())
            self.boxed = True

    def preview_margins(self):
        x, y, w, h = GUIDE_PREVIEW
        return (x / 1280, y / 720, (1280 - x - w) / 1280, (720 - y - h) / 720)

    def close_overlay(self):
        if self.overlay == "teletext" and self.ttx:
            # nog twee minuten doorlezen: dan staan de subpagina's klaar als je teletekst weer opent
            self.ttx_stop_at = time.time() + 120
        if self.overlay == "settings" and getattr(self, "boot_theme_dirty", False):
            self.boot_theme_dirty = False
            try:   # opstartscherm in de nieuwe kleuren zetten (op de achtergrond)
                subprocess.Popen(["sudo", "-n", "systemctl", "start", "--no-block", "tvclient-boottheme.service"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
        if self.boxed and self.player:
            self.player.video_box(None)
        self.boxed = False
        self.overlay = None
        self.learning = None
        self.confirm = None
        self.evpop = None
        self.dirty = True

    def guide_event(self):
        chans = self.svc_channels()
        if not chans:
            return None, None
        self.g_ch = min(self.g_ch, len(chans) - 1)
        c = chans[self.g_ch]
        for e in self.epg.get(c.uuid, []):
            if e.start <= self.g_cursor < e.stop:
                return c, e
        return c, None

    def key_guide(self, key):
        chans = self.svc_channels()
        n = len(chans)
        if not n:
            if key in ("BACK", "GUIDE"):
                self.close_overlay()
            return
        if key in ("UP", "DOWN", "CHUP", "CHDN"):
            step = {"UP": -1, "DOWN": 1, "CHUP": -GUIDE_ROWS, "CHDN": GUIDE_ROWS}[key]
            self.g_ch = max(0, min(n - 1, self.g_ch + step))
        elif key in ("LEFT", "RIGHT"):
            c, e = self.guide_event()
            evs = self.epg.get(c.uuid, [])
            now = time.time()
            if key == "RIGHT":
                nxt = next((x for x in evs if x.start > self.g_cursor), None)
                self.g_cursor = nxt.start + 1 if nxt else self.g_cursor + STEP
            else:
                cur_start = e.start if e else self.g_cursor
                prv = [x for x in evs if x.stop <= cur_start]
                target = prv[-1].start + 1 if prv else self.g_cursor - STEP
                self.g_cursor = max(now, target)
            self.g_cursor = min(self.g_cursor, now + self.settings["epg_hours"] * 3600)
        elif key in ("REW", "FF"):
            now = time.time()
            if key == "FF":
                self.g_cursor = min(self.g_cursor + 86400, now + self.settings["epg_hours"] * 3600)
            else:
                self.g_cursor = max(now, self.g_cursor - 86400)
        elif key == "OK":
            c, e = self.guide_event()
            if e:
                self.open_evpop(e, back="guide")       # kijken, opnemen, serie, herinnering, info
            elif c:
                if self.rec_play:
                    self.stop_recording_playback(reopen=False)
                self.close_overlay()
                self.tune(c.uuid)
            return
        elif key == "REC":
            self.record(self.guide_event()[1])
        elif key == "INFO":
            c, e = self.guide_event()
            self.open_proginfo(e, c.uuid if c else None, back="guide")
            return
        elif key == "REMIND":
            self.toggle_reminder(self.guide_event()[1])
        elif key == "SERIES":
            self.record_series(self.guide_event()[1])
        elif key == "SEARCH":
            self.open_search()
            return
        elif key == "FAV":
            u = chans[self.g_ch].uuid
            self.favs.symmetric_difference_update({u})
            self._save_state()
        elif key in ("BACK", "GUIDE"):
            self.close_overlay()
            return
        if self.g_cursor < self.g_start:
            self.g_start = int(self.g_cursor // STEP * STEP)
        while self.g_cursor >= self.g_start + GUIDE_SPAN - STEP / 2 and self.g_cursor > self.g_start + STEP:
            self.g_start += STEP
        self.g_start = max(self.g_start, int(time.time() // STEP * STEP))
        if self.g_ch < self.g_top:
            self.g_top = self.g_ch
        elif self.g_ch >= self.g_top + GUIDE_ROWS:
            self.g_top = self.g_ch - GUIDE_ROWS + 1

    def record(self, event):
        if not event:
            self.flash("Geen programma om op te nemen", seconds=2.5)
            return
        if event.id in self.planned:
            self.flash("Staat al ingepland", event.title, seconds=3)
            return
        self.planned.add(event.id)
        c = self.chan(event.channel)
        sub = f"{c.name if c else ''} · {hm(event.start)} – {hm(event.stop)}"
        self.flash("Opname ingepland: " + event.title, sub, color=REC, seconds=3)
        self._bg(lambda: self.tvh.record_event(event.id), "recorded")

    # -- instellingen (de tabbladen staan in settingsview.py) --
    def open_language_picker(self):
        """Taal kiezen in een venstertje: elke taal met een groet in die taal zelf."""
        from .setup import WELCOME
        items = [(code, name, WELCOME[code]) for code, name in taal.LANGS]
        cur = [c for c, _n, _d in items].index(self.settings["language"]) \
            if self.settings["language"] in WELCOME else 0
        self.open_picker("Taal", "Taal van de menu's", items,
                         lambda v: self.change_setting("language", v), back="settings", sel=cur)

    def open_choice_picker(self, it):
        """Lange lijst met namen kiezen in een venstertje (getallen houden ◀ ▶). Terug verandert niets."""
        font = it["id"] == "font"
        if it["id"] in ("infobar_style", "home_style"):
            from .settings import INFOBAR_DESC, HOME_DESC
            home = it["id"] == "home_style"
            desc = HOME_DESC if home else INFOBAR_DESC
            items = [(v, lbl, desc.get(v, "")) for v, lbl in it["choices"]]
            vals = [v for v, _l, _d in items]
            self.open_picker(it["label"], "Erachter zie je het startscherm in die stijl" if home else
                             "Hieronder zie je de infobalk van de zender waar je naar kijkt", items,
                             it["on_set"], back="settings",
                             sel=vals.index(it["value"]) if it["value"] in vals else 0)
            self.picker["preview"] = "home" if home else "infobar"     # voorbeeld in de gekozen stijl
            return
        if font:
            from .fonts import describe, USER_DIR
            items = [(v, lbl, describe(v) or "") for v, lbl in it["choices"]]
            sub = f"Eigen lettertype: zet het in {USER_DIR}"
        else:
            items = [(v, lbl, "") for v, lbl in it["choices"]]
            sub = it["desc"]
        vals = [v for v, _l, _d in items]
        sel = vals.index(it["value"]) if it["value"] in vals else 0
        self.open_picker(it["label"], sub, items, it["on_set"], back="settings", sel=sel)
        if font:
            self.picker["fonts"] = vals          # elke naam in zijn eigen letter

    def _step_choice(self, it, step):
        vals = [v for v, _ in it["choices"]]
        if not vals:
            return
        i = vals.index(it["value"]) if it["value"] in vals else -1
        it["on_set"](vals[(i + step) % len(vals)])

    # == beeldmodel ===========================================================
    def build_vm(self):
        t = time.time()
        vm = {"clock": hm(t), "logos": self.settings["show_logos"], "numbers": self.settings["show_numbers"],
              "logo_accent": self.settings["logo_accent"]}
        zr = self.zapruis_frame(t)
        if zr is not None and self.svc == "tv" and not self.overlay and not self.standby:
            vm["zapruis"] = zr
        if getattr(self, "shutting_down", None):
            vm["standby"] = {"text": "Wysevision wordt uitgeschakeld…" if self.shutting_down == "poweroff"
                             else "Wysevision start opnieuw op…"}
            return vm
        if self.standby:
            vm["standby"] = {"text": "Stand-by · druk op een toets om verder te kijken"}
            return vm
        if self.overlay == "wifi":
            vm["wifi"] = self._vm_wifi()
            if self.toast and self.visible("toast"):
                vm["toast"] = self.toast
            return vm
        if self.overlay == "setup":
            vm["setup"] = self._vm_setup()
            if self.visible("volume"):
                vm["volume"] = {"value": self.volume, "muted": self.muted}
            return vm
        if self.booting:
            vm["boot"] = {"text": "Even geduld…" if not self.retry_at else "Verbinden met tvheadend…"}
            if self.toast and self.retry_at:
                vm["toast"] = self.toast
            return vm
        if self.ss_on:
            vm["screensaver"] = self._vm_screensaver(t)
            if self.visible("volume"):
                vm["volume"] = {"value": self.volume, "muted": self.muted}
            return vm
        cur = self.chan(self.current)
        if self.rec_play:
            cur = None
            if not self.overlay and (self.visible("seekbar") or self.paused) and self.rec_play.get("kind") != "twitch":
                vm["seekbar"] = self._vm_seekbar()
        if self.ap_on:
            if not self.overlay:
                vm["airplay"] = self._vm_airplay(t)
                if self.visible("volume"):
                    vm["volume"] = {"value": self.volume, "muted": self.muted}
                if self.toast and self.visible("toast"):
                    vm["toast"] = self.toast
                return vm
            cur = None
        if self.sp_on:
            if not self.overlay:
                vm["spotify"] = self._vm_spotify(t)
                if self.visible("volume"):
                    vm["volume"] = {"value": self.volume, "muted": self.muted}
                if self.toast and self.visible("toast"):
                    vm["toast"] = self.toast
                return vm
            cur = None
        if self.ir_on and self.ir_play and not self.rec_play \
                and self.overlay not in ("guide", "settings", "teletext", "youtube", "iradio", "jellyfin", "cd"):
            vm["radio"] = self._vm_ir_playing(t)
            vm["radio"]["list_open"] = False
        elif self.svc == "radio" and not self.rec_play and not self.sp_on and not self.ap_on \
                and self.overlay not in ("guide", "settings", "teletext", "youtube", "iradio", "jellyfin", "cd"):
            vm["radio"] = self._vm_radio(cur, t)
            vm["radio"]["list_open"] = self.overlay == "list"
        if self.svc == "tv" and not self.overlay and cur:
            if self.mg and self.visible("infobar"):
                vm["infobar"] = self._vm_minigids(t) or self._vm_infobar(cur, t)
            elif self.visible("infobar"):
                self.mg = None
                vm["infobar"] = self._vm_infobar(cur, t)
            if vm.get("infobar"):
                vm["infobar"].setdefault("style", self.settings["infobar_style"])
                self._add_strip(vm["infobar"], t)
                if cur.uuid in self.rec_channels:
                    vm["rec"] = cur.name + " wordt opgenomen"
            elif self.settings["clock_always"]:
                vm["clock_only"] = True
            if self.visible("seekbar") or self.paused:
                vm["seekbar"] = self._vm_seekbar()
                vm.pop("infobar", None)
            elif self.behind() > 10 and self.live_seekable():
                vm["delay"] = "UITGESTELD " + self._vm_seekbar()["label"]
        if self.overlay == "list":
            vm["list"] = self._vm_list(t)
        elif self.overlay == "guide":
            vm["guide"] = self._vm_guide(t)
        elif self.overlay == "settings":
            vm["settings"] = self._vm_settings()
        elif self.overlay == "whatsnew" and self.wn:
            vm["whatsnew"] = self._vm_whatsnew()
        elif self.overlay == "home":
            vm["home"] = self._vm_home(t)
        elif self.overlay == "recordings":
            vm["recordings"] = self._vm_recordings(t)
        elif self.overlay == "search":
            vm["search"] = self._vm_search(t)
        elif self.overlay == "teletext":
            vm["teletext"] = self._vm_teletext()
        elif self.overlay == "power":
            vm["power"] = self._vm_power()
        elif self.overlay == "quick":
            vm["quick"] = self._vm_quick(t)
        elif self.overlay == "signal":
            vm["signal"] = self._vm_signal(t)
        elif self.overlay == "weather":
            vm["weather"] = self._vm_weather(t)
        elif self.overlay == "pinfo":
            vm["pinfo"] = self._vm_pinfo(t)
        elif self.overlay == "mrec" and self.mrec:
            vm["mrec"] = self._vm_mrec(t)
        if self.evpop and self.overlay == self.evpop.get("back"):
            vm["evpop"] = self._vm_evpop(t)
        elif self.overlay == "iradio":
            vm["iradio"] = self._vm_iradio()
        elif self.overlay == "apps":
            vm["apps"] = self._vm_apps()
        elif self.overlay == "youtube":
            vm["youtube"] = self._vm_youtube(t)
        elif self.overlay == "jellyfin":
            vm["jellyfin"] = self._vm_jellyfin()
        elif self.overlay == "cd":
            vm["cd"] = self._vm_cd()
        elif self.overlay == "themes" and self.tp:
            vm["themes"] = self._vm_themes()
        elif self.overlay == "themeedit" and self.te:
            vm["themeedit"] = self._vm_themeedit()
        elif self.overlay == "twitch":
            vm["twitch"] = self._vm_twitch(t)
        elif self.overlay == "tslogin":
            vm["tslogin"] = self._vm_tslogin()
        elif self.overlay == "keytest" and self.kt:
            vm["keytest"] = self._vm_keytest()
        elif self.overlay == "remotewiz" and self.wz:
            vm["remotewiz"] = self._vm_remotewiz(t)
        elif self.overlay == "picker" and self.picker:
            vm["picker"] = self._vm_picker()
            if self.picker.get("preview") == "home":
                vm["picker"]["preview"] = "home"
                vm["home"] = self._vm_home(t, self.picker["items"][self.picker["sel"]][0])
            if self.picker.get("preview") == "infobar" and cur and self.svc == "tv":
                vm["picker"]["preview"] = True
                vm["infobar"] = dict(self._vm_infobar(cur, t), style=self.picker["items"][self.picker["sel"]][0])
                self._add_strip(vm["infobar"], t)
        elif self.overlay == "phoneqr":
            vm["phoneqr"] = self._vm_phoneqr()
        if self.learn_confirm:
            vm["keyconfirm"] = self._vm_keyconfirm()
        if self.overlay is None and self.rec_play and self.rec_play.get("kind") == "twitch":
            vm["twplay"] = self._vm_twplay(t)
        if self.digits and self.visible("digits"):
            c = self.find_number(int(self.digits))
            vm["digits"] = {"digits": self.digits, "name": c.name if c else ""}
        if self.visible("volume"):
            vm["volume"] = {"value": self.volume, "muted": self.muted}
        if self.toast and (self.visible("toast") or self.retry_at):
            vm["toast"] = self.toast
        return vm

    def _now_dict(self, now, t):
        return now and {"title": now.title, "time": f"{hm(now.start)} – {hm(now.stop)}",
                        "pct": round((t - now.start) / max(1, now.stop - now.start), 3),
                        "start": hm(now.start), "end": hm(now.stop), "left": max(0, round((now.stop - t) / 60))}

    def _vm_infobar(self, cur, t):
        now, nxt = self.now_next(cur.uuid, t)
        badges = self.stream_badges(cur)
        after = None
        if nxt:                         # het programma ná straks (voor Zijbalk en Kaarten)
            later = [e for e in self.epg.get(cur.uuid, []) if e.start >= nxt.stop - 1]
            after = later[0] if later else None
        return {"uuid": cur.uuid, "num": str(cur.number or ""), "name": cur.name, "badges": badges,
                "now": self._now_dict(now, t), "next": self._ev_dict(nxt), "after": self._ev_dict(after)}

    def _add_strip(self, ib, t):
        """Gidsstrook: de zender met die ervoor en erna, twee uur gids rond nu."""
        if ib.get("style") != "gidsstrook" or not ib.get("uuid"):
            return
        chans = self.zap_list()
        idx = next((i for i, c in enumerate(chans) if c.uuid == ib["uuid"]), None)
        if idx is None:
            picks = [c for c in chans if c.uuid == ib["uuid"]]
        else:
            picks = [chans[(idx + d) % len(chans)] for d in (-1, 0, 1)] if len(chans) >= 3 else chans
        t0 = (int(t) - 15 * 60) // 1800 * 1800
        t1 = t0 + 2 * 3600
        sel = None
        if self.mg and ib.get("browse"):
            evs = self.mg_events(self.mg["uuid"], t)
            if 0 <= self.mg["idx"] < len(evs):
                sel = evs[self.mg["idx"]].start
        rows = []
        for c in picks:
            evs = [{"start": e.start, "stop": e.stop, "title": e.title}
                   for e in self.epg.get(c.uuid, []) if e.stop > t0 and e.start < t1]
            rows.append({"uuid": c.uuid, "num": str(c.number or ""), "name": c.name, "cur": c.uuid == ib["uuid"],
                         "events": evs})
        ib["strip"] = {"t0": t0, "t1": t1, "now": t, "rows": rows, "sel": sel}

    @staticmethod
    def _ev_dict(e):
        return e and {"title": e.title, "time": hm(e.start), "end": hm(e.stop)}

    def note_played(self, meta):
        """Een nummer dat net klaar is in ‘eerder gedraaid’ zetten."""
        song = split_song(meta)
        key = ("ir:" + self.ir_play["id"]) if self.ir_on and self.ir_play else self.current
        if not song or not key:
            return
        hist = self.radio_hist.setdefault(key, [])
        if hist and hist[0][1] == song:
            return
        hist.insert(0, (time.time(), song))
        del hist[4:]

    def dls_text(self):
        """Laatste radiotekst die geen nummer was, als hij niet te oud is en niet al groot in beeld staat."""
        d = getattr(self, "dls", None)
        if not d or time.time() - d[1] > 15 * 60:
            return ""
        text = d[0].strip()
        return "" if text == (self.playing_meta or "").strip() and not split_song(self.playing_meta) else text

    def _vm_radio(self, cur, t):
        if not cur:
            return {"name": ""}
        if self.covers is None:
            self.covers = Covers(os.path.expanduser("~/.cache/tvclient/covers"), self.events)
            if self.painter is not None:
                self.painter.covers = self.covers
        now, nxt = self.now_next(cur.uuid, t)
        src = self.source or (cur.sources[0] if len(cur.sources) == 1 else "")
        song = split_song(self.playing_meta)
        cover = self.covers.ready(*song) if song else None
        chans = self.zap_list()
        idx = next((i for i, c in enumerate(chans) if c.uuid == cur.uuid), 0)
        strip = []
        if len(chans) > 1:
            span = min(3, (len(chans) - 1) // 2)
            for off in range(-span, span + 1):
                c = chans[(idx + off) % len(chans)]
                strip.append({"uuid": c.uuid, "name": c.name, "cur": off == 0})
        hist = [(hm(ts), f"{a} – {ti}") for ts, (a, ti) in self.radio_hist.get(cur.uuid, [])
                if not song or (a, ti) != song][:3]
        return {"uuid": cur.uuid, "num": str(cur.number or ""), "name": cur.name,
                "now": self._now_dict(now, t), "next": nxt and {"title": nxt.title, "time": hm(nxt.start)},
                "playing": "" if song else self.playing_meta, "song": song, "cover": cover,
                "strip": strip, "history": hist, "source": src, "dls": self.dls_text()}

    def _vm_list(self, t):
        chans = self.tab_channels()
        tabs = self.tabs()
        n = len(chans)
        self.list_sel = max(0, min(self.list_sel, n - 1)) if n else 0
        top = max(0, min(self.list_sel - LIST_ROWS // 2, n - LIST_ROWS))
        rows = []
        for i, c in enumerate(chans[top:top + LIST_ROWS], start=top):
            now, _ = self.now_next(c.uuid, t)
            rows.append({
                "uuid": c.uuid, "num": str(c.number or ""), "name": c.name, "fav": c.uuid in self.favs,
                "now": now.title if now else "Geen informatie",
                "time": hm(now.start) if now else "",
                "pct": round((t - now.start) / max(1, now.stop - now.start), 3) if now else None,
                "sel": i == self.list_sel,
            })
        detail = None
        if n:
            c = chans[self.list_sel]
            now, nxt = self.now_next(c.uuid, t)
            if now:
                detail = {"label": f"{c.name} · {hm(now.start)} – {hm(now.stop)}", "title": now.title,
                          "text": now.text or (nxt and "Straks: " + nxt.title) or ""}
            else:
                detail = {"label": c.name, "title": "Geen programma-informatie", "text": ""}
        tab_i = min(self.list_tab[self.svc], len(tabs) - 1)
        empty = "Nog geen favorieten. Druk op F bij een zender." if tabs[tab_i][1] == "fav" else \
            "Geen zenders in deze lijst"
        return {"radio": self.svc == "radio", "title": "Radio" if self.svc == "radio" else "Zenders", "tabs": [x[0] for x in tabs],
                "tab_index": tab_i, "rows": rows, "detail": detail, "empty": empty}

    def _vm_guide(self, t):
        chans = self.svc_channels()
        c, e = self.guide_event()
        d = datetime.fromtimestamp(self.g_cursor or t)
        g = {
            "radio": self.svc == "radio",
            "uuid": c.uuid if c else None,
            "date": f"{DAYS[d.weekday()].capitalize()} {d.day} {MONTHS[d.month - 1]}",
            "times": [hm(self.g_start + i * STEP) for i in range(GUIDE_SPAN // STEP)],
            "now_frac": round((t - self.g_start) / GUIDE_SPAN, 3),
            "hints": ["OK  " + ("keuzes" if e else "kijken"), "◀ ▶  tijd", "« »  dag"],
            "legend": [((255, 90, 90, 255), "opnemen"), ((90, 200, 110, 255), "herinnering"),
                       ((240, 200, 60, 255), "serie"), ((90, 140, 255, 255), "zoeken")],
            "rows": [],
        }
        if c and e:
            g["label"] = f"{c.name} · {hm(e.start)} – {hm(e.stop)}" + (" · ingepland" if e.id in self.planned else "") \
                + (" · herinnering" if str(e.id) in self.reminders else "")
            g["title"] = e.title
            g["text"] = " · ".join(x for x in (e.episode, e.text) if x)
        else:
            g["label"] = (c.name if c else ("Radiogids" if self.svc == "radio" else "Tv-gids"))
            g["title"] = "Geen programma-informatie" if c else "Geen zenders"
            g["text"] = ""
        end = self.g_start + GUIDE_SPAN
        for i, ch in enumerate(chans[self.g_top:self.g_top + GUIDE_ROWS], start=self.g_top):
            progs = []
            for ev in self.epg.get(ch.uuid, []):
                if ev.stop <= self.g_start or ev.start >= end:
                    continue
                progs.append({"x0": (ev.start - self.g_start) / GUIDE_SPAN, "x1": (ev.stop - self.g_start) / GUIDE_SPAN,
                              "title": ev.title, "sel": i == self.g_ch and e is not None and ev.id == e.id,
                              "rec": ev.id in self.planned, "remind": str(ev.id) in self.reminders})
            g["rows"].append({"uuid": ch.uuid, "num": str(ch.number or ""), "name": ch.name,
                              "sel": i == self.g_ch, "progs": progs})
        return g

    # == tekenen ==============================================================
    def apply_ui_quality(self):
        """Snel: tekenen op 720p en door de GPU laten opschalen. Scherp: op schermresolutie."""
        sw, sh = self.screen
        fast = self.settings["ui_quality"] == "fast" and getattr(self, "mpv_scale", False) and sw > 1280
        if fast:
            self.painter.set_size(1280, max(1, round(sh * 1280 / sw)))
        else:
            self.painter.set_size(sw, sh)
        self._last_vm = None
        self.dirty = True

    def screen_vm(self):
        """Alles wat op het scherm hoort, inclusief meldingen bovenop."""
        vm = self.build_vm()
        self.eggs_vm(vm, time.time())
        notes = self._vm_notices(time.time())
        if notes and not self.standby and not self.booting:
            vm["notices"] = notes
        big = self._vm_ntfy()
        if big and not self.standby and not self.booting:
            vm["ntfy"] = big
        return vm

    def draw(self):
        self.dirty = False
        vm = self.screen_vm()
        key = repr(vm)
        if key == getattr(self, "_last_vm", None):
            return                    # er verandert niets op het scherm
        prev = getattr(self, "_prev_vm", None)
        self._last_vm, self._prev_vm = key, vm
        self.anim_cancel()            # het scherm verandert: een lopende animatie meteen afbreken
        plan = self.anim_plan(prev, vm)
        if plan and self.anim_start(plan[0], plan[1], prev, vm):
            return
        if not self.anim:
            self._present(self.painter.render(vm))

    def _present(self, img):
        if img is None:
            if self._osd_shown:
                for oid in range(getattr(self, "_osd_ids", 3)):
                    self.player.overlay_off(oid)
                self._osd_shown = False
                self._osd_ids = 0
            return
        # alleen de delen met inhoud doorgeven (bijv. zenderlijst links en klok rechts als twee lagen):
        # scheelt veel rekenwerk en geheugenverkeer op de Atom
        regions = osd_regions(img)
        self._osd_flip ^= 1
        k = self.screen[0] / self.painter.W
        for oid, box in enumerate(regions):
            part = img.crop(box)
            path = f"/dev/shm/tvclient-osd-{oid}-{self._osd_flip}.bgra"
            with open(path, "wb") as f:
                f.write(to_bgra_premultiplied(part))
            x0, y0 = box[0], box[1]
            if abs(k - 1) < 1e-3:
                self.player.overlay(path, x0, y0, part.width, part.height, oid=oid)
            else:
                self.player.overlay(path, round(x0 * k), round(y0 * k), part.width, part.height,
                                    round(part.width * k), round(part.height * k), oid=oid)
        for oid in range(len(regions), getattr(self, "_osd_ids", 3)):
            self.player.overlay_off(oid)
        self._osd_ids = len(regions)
        self._osd_shown = True

    # == gebeurtenissen =======================================================
    def handle(self, kind, data):
        if self.handle_extra(kind, data) or self.handle_setup(kind, data):
            return
        if kind == "rawkey":
            name, dev, repeat = data
            self.on_raw_key(name, repeat, dev)
        elif kind == "rawkey-dropped":
            self.key_dropped(*data)
        elif kind == "rawkey-up":
            if data == getattr(self, "_drop_up", None):    # loslaten van een tegengehouden dubbele druk
                self._drop_up = None
                return
            self.setup_raw_up(data)
            released = self.hold_release(data)      # altijd eerst: anders blijft een toets "vastgehouden"
            if self.remote_raw_up(data) or released:
                return
            action = self.action_of(data)
            if action == "STANDBY":
                self.power_release(data)
        elif kind == "key":      # terugval: toetsen via de terminal van mpv
            if data and data[0] == "tv" and len(data) > 1:
                self.on_key(data[1])
        elif kind == "quit":
            raise SystemExit(0)
        elif kind == "channels":
            self.channels, self.tags = data
            if not self.epg:
                self.refresh_epg()                # zenders zijn er (weer): de gids er meteen bij
            if self.icons:
                self.icons.set_channels(self.channels)
            self.server_status = "verbonden"
            if self.current is None and self.channels:
                self.start_playback()
            self.toast, self.retry_at = None, None
            self.dirty = True
        elif kind == "channels-error":
            self.server_status = "geen verbinding"
            self.route_check()                    # thuis niet bereikbaar: misschien onderweg?
            self.toast = {"title": "Geen verbinding met tvheadend", "sub": "Opnieuw proberen over 5 s"}
            self.retry_at = time.time() + 5
            self.dirty = True
        elif kind == "server":
            info, profiles = data
            self.server_status = f"verbonden · tvheadend {info.get('sw_version', '')}".strip()
            self.profiles = profiles
            self.dirty = True
        elif kind == "server-error":
            self.server_status = "geen verbinding"
            self.route_check()
            self.dirty = True
        elif kind == "epg":
            if not data and not self.epg:
                self.epg_retry()                  # leeg (tvheadend nog niet klaar): zo opnieuw
            else:
                self.epg_wait = 0
                self.epg_retry_at = None
            if data or not self.epg:
                self.epg, self.epg_time = data, time.time()
            self.dirty = True
        elif kind == "epg-error":
            self.epg_retry()                      # bijv. netwerk nog niet klaar na het opstarten
        elif kind == "recs":
            self.rec_channels, self.planned = data
            self.dirty = True
        elif kind == "recorded-error":
            self.flash("Opname mislukt", str(data)[:80])
        elif kind == "source":
            uuid, src = data
            if uuid == self.current and src:
                self.source = src
                self.dirty = True
        elif kind == "icon":
            self.dirty = True
        elif kind == "mpv":
            self.on_mpv(data)
        elif kind == "mpv-dead":
            raise SystemExit("mpv is gestopt")

    def start_playback(self):
        target = None
        if self.settings["start_channel"] == "last":
            target = self.last.get(self.svc)
        c = self.chan(target)
        if not c:
            chans = self.svc_channels("tv") or self.channels
            c = chans[0]
        self.tune(c.uuid)

    def on_mpv(self, msg):
        ev = msg.get("event")
        if self.cd_on and ev == "end-file" and msg.get("reason") in ("error", "eof"):
            self.cd_end_file(msg.get("reason"))
            return
        if self.sp_on and ev == "end-file" and msg.get("reason") in ("error", "eof"):
            self.on_spotify_end_file()
            return
        if self.ap_on and ev == "end-file" and msg.get("reason") in ("error", "eof"):
            self.on_airplay_end_file()
            return
        if self.ir_on and ev == "end-file" and msg.get("reason") in ("error", "eof"):
            self.on_ir_end_file()
            return
        if self.ir_on and ev == "playback-restart":
            self.ir_fail = 0
        if self.rec_play and ev == "end-file" and msg.get("reason") in ("error", "eof"):
            title = self.rec_play["title"]
            yt = self.rec_play.get("kind") == "youtube"
            if msg.get("reason") == "eof":
                self.flash("Einde van de video" if yt else "Einde van de opname", title)
            else:
                self.flash("Video kan niet worden afgespeeld" if yt else "Opname kan niet worden afgespeeld", title)
            self.stop_recording_playback(finished=msg.get("reason") == "eof")
            return
        if ev == "file-loaded" and self.pending_seek:
            self.player.seek(self.pending_seek, "absolute")
            self.pending_seek = None
        if ev == "playback-restart" and self.booting:
            self.booting = False
            self.dirty = True
            self.announce_version()
        if ev == "end-file" and msg.get("reason") in ("error", "eof") and self.current and not self.standby \
                and not self.rec_play:
            what = "geluid" if self.svc == "radio" else "beeld"
            self.toast = {"title": f"Geen {what} van tvheadend",
                          "sub": "Opnieuw proberen over 5 s · laatste zender wordt hervat"}
            self.retry_at = time.time() + 5
            self.dirty = True
        elif ev in ("playback-restart", "file-loaded"):
            if self.retry_at:
                self.toast, self.retry_at = None, None
                self.dirty = True
            if ev == "playback-restart":
                self.bright_go()
                self.frame_probe_at = time.time() + 2.5     # beeldsnelheid en interlace even later uitlezen
            if ev == "playback-restart" and self.current and not self.rec_play:
                cur = self.chan(self.current)
                if cur and len(cur.sources) != 1:
                    self._bg(lambda u=cur.uuid, n=cur.name: (u, self.tvh.active_source(n)), "source")
        elif ev == "property-change":
            name, val = msg.get("name"), msg.get("data")
            if name == "volume" and val is not None:
                self.volume = round(val)
            elif name == "mute" and val is not None:
                self.muted = bool(val)
            elif name == "height":
                self.video_h = int(val or 0)
                self.dirty = True
            elif name == "audio-params/channel-count":
                self.audio_ch = int(val or 0)
            elif name == "track-list":
                self.tracks = val or []
            elif name == "aid":
                self.aid = val
            elif name == "sid":
                self.sid = val
            elif name == "audio-device-list":
                self.audio_devices = val or []
            elif name == "hwdec-current":
                if (val or "") != self.hwdec_current:
                    self.hwdec_current = val or ""
                    self.apply_deint()          # bob via vavpp kan alleen met VAAPI-beelden
            elif name == "display-fps":
                self.display_fps = float(val or 0)
            elif name == "video-params":
                self.video_params = val or {}
            elif name == "metadata":
                md = {k.lower(): v for k, v in (val or {}).items()}
                meta = (md.get("icy-title") or md.get("streamtitle") or "").strip()
                if meta != self.playing_meta:
                    self.note_played(self.playing_meta)
                    if meta and not split_song(meta):
                        self.dls = (meta, time.time())      # radiotekst (DLS/RDS-achtig): geen nummer
                self.playing_meta = meta
                self.dirty = True
            if self.overlay == "settings":
                self.dirty = True

    def tick(self):
        t = time.time()
        if getattr(self, "epg_retry_at", None) and t >= self.epg_retry_at:
            self.epg_retry_at = None
            self.refresh_epg()
        if self.digits and not self.visible("digits"):
            self.commit_digits()
        if self.learning and t > self.learn_until:
            self.learning = None
            self.dirty = True
        if self.retry_at and t >= self.retry_at:
            self.retry_at = t + 5
            if not self.channels:
                self.refresh_channels()
            elif self.current and not self.standby:
                self.tune(self.current, show_info=False)
        if self.sleep_at and t >= self.sleep_at:
            self.enter_standby()
        self.tick_extra(t)
        limits = {"list": 30, "guide": 120, "settings": 300, "home": 60, "recordings": 300, "search": 300}
        if self.overlay in limits and t - self.last_input > limits[self.overlay]:
            self.close_overlay()
        for name, until in list(self.until.items()):
            if until <= t:
                del self.until[name]
                self.dirty = True

    def run(self):
        self.player.start()
        self.player.get("mpv-version")
        wifi.start_poller()
        self.start_spotify_poller()
        self.start_airplay_reader()
        self.player.set("volume", self.volume)
        self.apply_player()
        if not self.tvh_config().get("url"):
            self.open_setup(first=True)
        else:
            self.refresh_channels()
            self.refresh_epg()
            self.refresh_recordings()
            self.refresh_server()
        now = time.time()
        timers = {"epg": now, "recs": now, "chan": now, "min": int(now // 60), "notify": now - 20}
        while True:
            try:
                kind, data = self.events.get(timeout=0.016 if self.anim_active() else 0.2)
                self.handle(kind, data)
                while not self.events.empty():
                    self.handle(*self.events.get_nowait())
            except queue.Empty:
                pass
            self.tick()
            t = time.time()
            if t - timers["epg"] > 600:
                timers["epg"] = t
                self.refresh_epg()
            if t - timers["recs"] > 30:
                timers["recs"] = t
                self.refresh_recordings()
            if t - timers["notify"] > 30:
                timers["notify"] = t
                self.refresh_notify()
            if t - timers["chan"] > 3600:
                timers["chan"] = t
                self.refresh_channels()
            if int(t // 60) != timers["min"]:
                timers["min"] = int(t // 60)
                if self._osd_shown:
                    self.dirty = True   # klok en voortgang bijwerken
            if self.dirty:
                self.draw()


def osd_regions(img, max_regions=3, gap=48):
    """Kolomblokken met inhoud zoeken; elk blok wordt een eigen mpv-laag."""
    full = img.getchannel("A")
    bbox = full.getbbox()
    if not bbox:
        return [(0, 0, 1, 1)]
    step = 8
    cols = full.crop((0, bbox[1], img.width, bbox[3])).resize((max(1, img.width // step), 1), Image.BOX).tobytes()
    runs, start, last = [], None, None
    for i, v in enumerate(cols):
        if v:
            if start is None:
                start = i
            elif (i - last) * step > gap:
                runs.append((start, last))
                start = i
            last = i
    if start is not None:
        runs.append((start, last))
    if len(runs) > max_regions or len(runs) <= 1:
        return [bbox]
    out = []
    for a, b in runs:
        x0, x1 = max(0, a * step - step), min(img.width, (b + 2) * step)
        sub = full.crop((x0, 0, x1, img.height)).getbbox()
        if sub:
            out.append((x0 + sub[0], sub[1], x0 + sub[2], sub[3]))
    return out or [bbox]


def main():
    import signal
    from .keys import KeyReader, device_available
    # netjes stoppen bij een update of herstart (mpv mee afsluiten)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(3))
    from .player import Player
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg_path = os.environ.get("TVCLIENT_CONFIG") or os.path.join(base, "config.toml")
    with open(cfg_path, "rb") as f:
        cfg = tomllib.load(f)
    state_dir = os.path.expanduser("~/.local/state/tvclient")
    w, h = screen_size(cfg)
    app = App(cfg, state_dir, screen=(w, h))
    app.icons = Icons(app.tvh, os.path.expanduser("~/.cache/tvclient/icons"), app.events)
    app.ir_logos = LogoCache(os.path.expanduser("~/.cache/tvclient/radiologos"), app.events)
    app.icons = MixedIcons(app.icons, app.ir_logos)
    app.painter = Painter(w, h, app.settings["accent"], app.icons)
    if app.settings["font"] != "inter":
        app.painter.set_font(app.settings["font"])
    use_evdev = cfg.get("input", "evdev") == "evdev" and device_available()
    if use_evdev:
        app.keyreader = KeyReader(app.events)
        app.keyreader.filter.set_mode(app.settings["key_dedupe"])
    app.player = Player(cfg.get("player", {}), app.events, base, terminal_input=not use_evdev)
    app.phone_apply()
    app.cec_apply()
    app.house_apply()
    app.cd_start_watcher()
    try:
        app.run()
    finally:
        app.player.stop()


if __name__ == "__main__":
    sys.exit(main())
