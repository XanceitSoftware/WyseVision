"""Extra functies: timeshift, opnames, teletekst, zoeken, herinneringen,
startmenu, opstartscherm en updates. Wordt als mixin in App gebruikt."""
import os
import subprocess
import time
from datetime import datetime

from .anim import AnimMixin
from .twitch import TwitchMixin
from .remote import RemoteMixin
from .samen import SamenMixin
from .backupmix import BackupMixin
from .onderweg import OnderwegMixin
from .proginfo import EventPopupMixin
from .manualrec import NEW_ITEM_UUID, ManualRecMixin
from .apps import AppsMixin
from .minigids import MinigidsMixin
from .notify import NotifyMixin
from .ntfy import NtfyMixin
from .jellyfin import JellyfinMixin
from .cd import CdMixin
from .themepick import ThemePickMixin
from .quickmenu import QuickMenuMixin
from .longpress import LongPressMixin
from .proginfo import ProgInfoMixin
from .spotify import SpotifyMixin
from .airplay import AirPlayMixin
from .screensaver import ScreensaverMixin
from .sigmeter import SignalMixin
from .audioout import AudioOutMixin
from .weather import WeatherMixin, WARN_SEL
from .iradio import InternetRadioMixin
from .wifiscreen import WifiMixin
from .recview import RecViewMixin
from .tips import TipsMixin
from .keyboards import at as kbd_at, layout as kbd_layout, move as kbd_move
from .keys import COLOR_CONTEXT, COLOR_KEYS, TYPE_KEYS
from .settings import VERSION
from .teletext import sub_code, sub_index, TeletextReader, page_label, render, valid_page

DAYS_SHORT = ["ma", "di", "wo", "do", "vr", "za", "zo"]
MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
REC_TABS = ["Opnames", "Gepland", "Series", "Herinneringen"]
REC_ROWS = 8
REC_ROOM, REC_ROW_H, REC_HEAD_H = 500, 68, 34      # tabblad Opnames: hoogte van de lijst, een regel, een kopje
SEARCH_ROWS = 8
HOME_TILES = [("Tv kijken", "TV"), ("Radio", "RADIO"), ("Tv-gids", "GUIDE"), ("Opnames", "RECORDINGS"),
              ("Zoeken", "SEARCH"), ("Apps", "APPS"), ("Instellingen", "MENU"), ("Aan/uit", "POWER")]
POWER_ITEMS = [("standby", "Stand-by", "Beeld en geluid uit, snel weer aan met een toets"),
               ("poweroff", "Uitschakelen", "De Wyse gaat helemaal uit; aanzetten met de knop op de Wyse"),
               ("reboot", "Opnieuw opstarten", "De Wyse herstart"),
               ("cancel", "Annuleren", "")]
POWER_HOLD = 1.2   # seconden vasthouden voor het aan/uit-menu


def hm(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def day_label(ts, now=None):
    now = now or time.time()
    d, n = datetime.fromtimestamp(ts).date(), datetime.fromtimestamp(now).date()
    diff = (d - n).days
    if diff == 0:
        return "Vandaag"
    if diff == 1:
        return "Morgen"
    if diff == -1:
        return "Gisteren"
    return f"{DAYS_SHORT[d.weekday()].capitalize()} {d.day} {MONTHS[d.month - 1]}"


def clock(seconds, sign=False):
    seconds = int(max(0, seconds))
    h, m, s = seconds // 3600, seconds % 3600 // 60, seconds % 60
    txt = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
    return ("−" + txt) if sign else txt


WARN_COLOR = (245, 165, 36, 255)

LANG_SHORT = {"dut": "NL", "nld": "NL", "nl": "NL", "eng": "EN", "en": "EN", "ger": "DE", "deu": "DE",
              "fre": "FR", "fra": "FR", "fry": "FY", "und": ""}


class ExtrasMixin(RecViewMixin, TipsMixin, WeatherMixin, AudioOutMixin, SignalMixin, ScreensaverMixin, AirPlayMixin, ThemePickMixin, CdMixin, JellyfinMixin, NtfyMixin, BackupMixin, SamenMixin, RemoteMixin, OnderwegMixin, AppsMixin, WifiMixin, MinigidsMixin, NotifyMixin, QuickMenuMixin, LongPressMixin,
                  ProgInfoMixin, SpotifyMixin, InternetRadioMixin, AnimMixin, ManualRecMixin, EventPopupMixin, TwitchMixin):
    # == toestand =============================================================
    def _init_extras(self, saved):
        self.booting = True
        self.boot_started = time.time()
        self.seen_version = saved.get("seen_version")
        self.reminders = saved.get("reminders", {})
        self.resume = saved.get("resume", {})
        self.recent = saved.get("recent", [])
        self.reminder_alert = None
        # timeshift / afspelen
        self.paused = False
        self.pos = None
        self.cache_start = self.cache_end = None
        self.duration = None
        self.rec_play = None
        self.pending_seek = None
        self.ads, self.ads_done, self.ad_prompt = [], set(), None
        self.last_poll = 0
        # opnames
        self.rec_tab = 0
        self.rec_sel = 0
        self.rec_data = {"done": None, "upcoming": None, "series": None}
        self.rec_confirm = None
        # teletekst
        self.ttx = None
        self.ttx_page = 0x100
        self.ttx_sub = None
        self.ttx_input = ""
        self.ttx_mix = False
        self.ttx_error = ""
        # zoeken
        self.s_text = ""
        self.s_results = None
        self.s_focus = "kbd"
        self.s_kx, self.s_ky = 0, 1
        self.s_sel = 0
        self.s_due = None
        self.s_busy = False
        # startmenu
        self.home_sel = 0
        self.aspect_modes = saved.get("aspect_modes", {})
        self.qm = {"row": 0, "rec": 0}
        self._init_apps(saved)
        self._init_notify()
        self._init_spotify()
        self._init_airplay()
        self._init_screensaver()
        self._init_signal()
        self._init_audioout()
        self._init_weather()
        self._init_iradio(saved)
        self._init_twitch(saved)
        self._init_onderweg()
        self._init_remote()
        self._init_samen(saved)
        self._init_recview(saved)
        self._init_tips(saved)
        self._init_backup()
        self._init_ntfy()
        self._init_jellyfin()
        self._init_cd()
        self._init_themepick()

    def kbd_rows(self, screen, sym=False):
        return kbd_layout(screen, self.settings["keyboard"], sym=sym)

    def stream_badges(self, cur):
        """Kenmerken van de uitzending als badges: (soort, ...) – tuples zodat het beeldmodel vergelijkbaar blijft."""
        out = []
        now = self.now_next(cur.uuid)[0] if cur else None
        if now and now.age:                  # leeftijd uit de gids (ageRating van tvheadend)
            out.append(("age", f"{now.age}+"))
        h = self.video_h
        fi = getattr(self, "frame_info", None) or {}
        scan = ("i" if fi.get("interlaced") else "p") if "interlaced" in fi else ""
        if h:
            fps = getattr(self, "fps", None)
            rate = ""
            if fps and scan:
                # zoals omroepen het schrijven: 1080i50 (50 velden), 720p50
                rate = str(round(fps * (2 if scan == "i" and fps < 31 else 1)))
            fmt = f"{h}{scan}{rate}"
            if h >= 2000:
                out.append(("video", "4K", "UHD" + (f" {rate}p" if rate else "")))
            elif h >= 1000:
                out.append(("video", "FULL HD", fmt.replace(str(h), "1080", 1)))
            elif h >= 700:
                out.append(("video", "HD", fmt.replace(str(h), "720", 1)))
            else:
                out.append(("video", "SD", fmt))
            asp = (getattr(self, "video_params", None) or {}).get("aspect")
            if asp:
                ratio = min(((16 / 9, "16:9"), (4 / 3, "4:3"), (21 / 9, "21:9"), (1.85, "1.85:1"), (2.39, "2.39:1")),
                            key=lambda r: abs(r[0] - asp))
                if abs(ratio[0] - asp) < 0.06:
                    out.append(("aspect", ratio[1], round(asp, 2)))
        audio = [x for x in self.tracks if x.get("type") == "audio"]
        cur_a = next((x for x in audio if x.get("id") == self.aid), audio[0] if audio else {})
        codec = {"ac3": "AC-3", "eac3": "E-AC-3", "aac": "AAC", "mp2": "", "mp3": "", "aac_latm": "AAC",
                 "opus": "Opus", "dts": "DTS"}.get((cur_a.get("codec") or "").lower(), "")
        ch = self.audio_ch
        if ch:
            if ch == 1:
                out.append(("audio", "mono", "Mono", ""))
            elif ch == 2:
                out.append(("audio", "stereo", "Stereo", ""))
            else:
                out.append(("audio", "surround", {6: "5.1", 8: "7.1"}.get(ch, f"{ch} kan."), codec))
        if any(x.get("visual-impaired") or (x.get("lang") or "").lower() in ("nar", "qad")
               or "audiodescri" in (x.get("title") or "").lower() for x in audio):
            out.append(("ad",))
        langs = {(x.get("lang") or "").lower() for x in audio
                 if x.get("lang") and (x.get("lang") or "").lower() not in ("nar", "qad", "und")}
        if len(langs) > 1:
            out.append(("langs", f"{len(langs)} talen"))
        subs = [x for x in self.tracks if x.get("type") == "sub"]
        if any((x.get("codec") or "") == "dvb_teletext" for x in subs):
            out.append(("txt",))
        if subs:
            lang = (subs[0].get("lang") or "").lower()
            out.append(("subs", LANG_SHORT.get(lang, lang[:2].upper() if lang else "")))
        if cur and cur.uuid in getattr(self, "rec_channels", ()):
            out.append(("rec",))
        src = self.source or (cur.sources[0] if cur and len(cur.sources) == 1 else "")
        sb = self.sig_badge()
        if not src and sb and self.sig:
            src = {"DVB-C": "Kabel", "DVB-T": "Antenne", "DVB-S": "Satelliet"}.get(self.sig["system"], "")
        if src or sb:
            ip = "iptv" in src.lower() or src.lower().startswith("ip")
            out.append(("src", src, "ip" if ip else "cable") + ((sb[0], sb[1]) if sb else ()))
        out += self.onderweg_badge()
        return out

    def _extra_state(self):
        return {"seen_version": self.seen_version, "reminders": self.reminders,
                "resume": self.resume, "recent": self.recent[:12], "aspect_modes": self.aspect_modes,
                **self._apps_state(), **self._iradio_state(), **self._twitch_state(), **self._samen_state(),
                **self._recview_state(), **self._tips_state()}

    # == ruwe toetsen per scherm ==============================================
    def raw_context(self, name):
        """Geeft True als de toets door het huidige scherm is afgehandeld."""
        if self.yt_raw(name) or self.wifi_raw(name) or self.ir_raw(name) or self.tw_raw(name) or self.jf_raw(name):
            return True
        if self.overlay == "search" and self.s_focus == "kbd":
            if name == "KEY_BACKSPACE":
                self.search_type("⌫")
                return True
            if name in TYPE_KEYS:
                self.search_type(TYPE_KEYS[name])
                return True
        if name in COLOR_KEYS:
            idx = COLOR_KEYS[name]
            if self.overlay == "teletext":
                self.ttx_color(idx)
                return True
            ctx = COLOR_CONTEXT.get(self.overlay or "")
            if ctx and ctx[idx]:
                self.on_key(ctx[idx])
                return True
        if self.rv_raw(name):
            return True
        if name == "KEY_DELETE" and self.overlay == "recordings":
            self.on_key("DELETE")
            return True
        return False

    # == timeshift ============================================================
    def live_seekable(self):
        return self.settings["timeshift"] != "off" and self.svc == "tv" and not self.rec_play

    def key_media(self, key):
        """Pauze, spoelen en live in kijkmodus. Geeft True als afgehandeld."""
        if not (self.rec_play or self.live_seekable() or (key == "PLAYPAUSE" and self.svc == "radio"
                                                          and self.settings["timeshift"] != "off")):
            if key in ("PLAYPAUSE", "REW", "FF", "LIVE"):
                self.flash("Pauzeren staat uit", "Zet het aan in Instellingen → Tv kijken", seconds=2.5)
                return True
            return False
        steps = {"LEFT": -30, "RIGHT": 30, "REW": -120, "FF": 120}
        if self.rec_play:
            steps.update({"UP": 600, "DOWN": -600})
        if key == "OK" and self.rec_play and self.ad_prompt is not None:
            self.skip_ad(self.ad_prompt)
            self.poll_position(force=True)
            return True
        if key == "PLAYPAUSE" or (key == "OK" and self.rec_play):
            self.paused = not self.paused
            self.player.set("pause", self.paused)
        elif key in steps:
            self.player.seek(steps[key])
            if self.paused:
                self.paused = False
                self.player.set("pause", False)
        elif key == "LIVE" and not self.rec_play:
            if self.cache_end:
                self.player.seek(self.cache_end - 1.0, "absolute")
            self.paused = False
            self.player.set("pause", False)
            self.flash("Live", seconds=1.5, color=self.painter_accent())
        else:
            return False
        self.show("seekbar", 5)
        self.poll_position(force=True)
        return True

    def poll_position(self, force=False):
        if not self.player or (not force and time.time() - self.last_poll < 0.5):
            return
        self.last_poll = time.time()
        self.player.get("time-pos")
        if self.rec_play:
            self.player.get("duration")
        elif self.live_seekable():
            self.player.get("demuxer-cache-state")

    def on_prop(self, name, data):
        if name == "mpv-version":
            import re
            m = re.search(r"(\d+)\.(\d+)", str(data or ""))
            self.mpv_scale = bool(m) and (int(m.group(1)), int(m.group(2))) >= (0, 38)
            if self.painter:
                self.apply_ui_quality()
            return
        if name == "video-frame-info":
            self.frame_info = data or {}
            self.dirty = True
            return
        if name == "container-fps":
            self.fps = data
            self.dirty = True
            return
        if name == "time-pos":
            if data is not None and data != self.pos:
                self.last_progress = time.time()
            self.pos = data
            if self.rec_play and self.ads:
                self.ad_check()
        elif name == "duration":
            self.duration = data
        elif name == "demuxer-cache-state" and isinstance(data, dict):
            ranges = data.get("seekable-ranges") or []
            if ranges:
                self.cache_start = min(r.get("start", 0) for r in ranges)
                self.cache_end = max(r.get("end", 0) for r in ranges)
            elif data.get("cache-end") is not None:
                self.cache_end = data.get("cache-end")
        if self.visible("seekbar") or self.paused or self.behind() > 10:
            self.dirty = True

    def behind(self):
        if self.rec_play or self.pos is None or self.cache_end is None:
            return 0
        return max(0, self.cache_end - self.pos)

    def watchdog(self, t):
        """Staat het beeld (of geluid) stil terwijl het zou moeten lopen? Dan opnieuw verbinden."""
        if self.paused or self.retry_at or self.overlay == "setup" or self.sp_on or self.ap_on or self.ir_on \
                or self.cd_on:
            return
        started = getattr(self, "tune_time", t)
        stuck = t - getattr(self, "last_progress", t)
        grace = 45 if (self.rec_play or {}).get("kind") == "youtube" else 15
        if t - started < grace or stuck < 10:
            return
        self.last_progress = t
        if self.rec_play:
            rec, pos = self.rec_play, self.pos or 0
            self.flash("Video hapert, opnieuw laden…" if rec.get("kind") == "youtube"
                       else "Opname hapert, opnieuw laden…", seconds=3)
            self.pending_seek = pos
            self.tune_time = t
            self.player.set("pause", False)
            self.player.play(self.rec_url(rec), rec.get("mpv_opts"), getattr(self, "mpv_scale", True))
        else:
            self.recover_live(t)

    # -- vastgelopen zender herstellen ---------------------------------------
    def recover_live(self, t):
        """Steeds een stap zwaarder, want hetzelfde adres opnieuw openen hielp niet altijd:
        1) stoppen, tvheadend de oude verbinding laten opruimen, dan opnieuw (zoals weg- en terugzappen);
        2) een andere bron van dezelfde zender proberen (kabel <-> IPTV), als die er is;
        3) daarna rustiger blijven proberen en het duidelijk melden."""
        c = self.chan(self.current)
        if not c:
            return
        st = self.__dict__.get("stall")
        if not st or st["uuid"] != c.uuid or t - st["at"] > 120:
            st = {"uuid": c.uuid, "n": 0, "at": t}
        st["n"] += 1
        st["at"] = t
        self.stall = st
        what = "Radiozender" if self.svc == "radio" else "Zender"
        url = self.tvh.stream_url(c, self.settings["profile"])
        wait = 1.5
        if st["n"] == 2 and len(c.services) > 1:
            alt = c.services[(st.get("svc_i", 0) + 1) % len(c.services)]
            st["svc_i"] = c.services.index(alt)
            url = self.tvh.service_url(alt, self.settings["profile"])
            self.flash(f"{what} hapert, andere bron proberen…", seconds=3)
        elif st["n"] >= 3:
            wait = 4
            self.flash(f"{what} geeft nog geen beeld", "Wysevision blijft het proberen · of kies een andere zender",
                       seconds=5)
        else:
            self.flash(f"{what} hapert, opnieuw verbinden…", seconds=3)
        # eerst echt loslaten: zo ruimt tvheadend de oude (vastgelopen) aansluiting op
        self.player.command("stop")
        self.reset_playback()
        self.reconnect = (t + wait, c.uuid, url)
        self.tune_time = self.last_progress = t + wait + (15 if st["n"] >= 3 else 0)

    def reconnect_tick(self, t):
        rc = self.__dict__.get("reconnect")
        if not rc or t < rc[0]:
            return
        self.reconnect = None
        if self.current != rc[1] or self.standby or self.rec_play or self.sp_on or self.ap_on or self.ir_on \
                or self.cd_on:
            return                       # intussen gezapt of iets anders gestart
        self.player.set("pause", False)
        self.player.play(rc[2])
        self.apply_aspect()

    def reset_playback(self):
        self.paused = False
        self.pos = self.cache_start = self.cache_end = self.duration = None
        self.until.pop("seekbar", None)
        self.ads, self.ads_done, self.ad_prompt = [], set(), None

    def _vm_seekbar(self):
        if self.rec_play:
            dur = self.duration or self.rec_play.get("duration") or 0
            return {"mode": "rec", "title": self.rec_play["title"], "paused": self.paused,
                    "pos": self.pos or 0, "dur": dur, "left": clock(self.pos or 0), "right": clock(dur),
                    "ads": [(a / dur, b / dur) for a, b in self.ads] if dur else []}
        if self.cache_end is None or self.pos is None:
            return {"mode": "live", "paused": self.paused, "frac0": 0, "frac": 1, "label": "LIVE",
                    "left": "", "right": "nu"}
        start = self.cache_start or 0
        span = max(1, self.cache_end - start)
        b = self.behind()
        return {"mode": "live", "paused": self.paused, "frac": (self.pos - start) / span,
                "label": "LIVE" if b < 5 else clock(b, sign=True),
                "left": "−" + clock(span), "right": "nu"}

    # == opnames ==============================================================
    def open_recordings(self):
        self.close_overlay()
        self.house_fetch_positions()           # waar was je in een andere kamer?
        self.overlay = "recordings"
        self.rec_sel = 0
        self.rec_confirm = None
        self.rv.update(folder=None, kbd=False)
        self.refresh_recording_lists()

    def refresh_recording_lists(self):
        def load():
            series = self.tvh.autorecs()
            try:
                series += self.tvh.timerecs()
            except Exception:
                pass
            for it in series:                       # tvheadend geeft hier de uuid van de zender
                c = self.chan(it.get("channel"))
                if c:
                    it["channel"] = c.name
            from .notify import disk_space
            return self.tvh.recordings(), self.tvh.upcoming(), series, disk_space(self.tvh)
        self._bg(load, "reclists")

    def rec_items(self):
        tab = REC_TABS[self.rec_tab]
        if tab == "Opnames":
            return self.rv_items()
        if tab == "Gepland":
            up = self.rec_data["upcoming"]
            new = {"uuid": NEW_ITEM_UUID, "title": "＋  Handmatig opnemen", "new": True,
                   "text": "Zelf zender, dag en tijd kiezen, eenmalig of elke dag/week. "
                           "Handig voor zenders zonder gids of een programma dat uitloopt."}
            return None if up is None else [new] + up
        if tab == "Series":
            return self.rec_data["series"]
        items = []
        for r in sorted(self.reminders.values(), key=lambda r: r["start"]):
            items.append({"uuid": str(r["id"]), "title": r["title"], "start": r["start"],
                          "channel": r.get("channel_name", ""), "text": "Je krijgt een melding voor het begint"})
        return items

    def key_recordings(self, key):
        opnames = REC_TABS[self.rec_tab] == "Opnames"
        if opnames and self.rv_key(key):
            return
        if key == "SEARCH":
            return self.open_search()
        items = self.rec_items() or []
        n = len(items)
        if key in ("UP", "DOWN", "CHUP", "CHDN") and n:
            step = {"UP": -1, "DOWN": 1, "CHUP": -REC_ROWS, "CHDN": REC_ROWS}[key]
            self.rec_sel = self.rv_select(items, self.rec_sel, step)
            self.rec_confirm = None
        elif key in ("LEFT", "RIGHT"):
            self.rec_tab = (self.rec_tab + (1 if key == "RIGHT" else -1)) % len(REC_TABS)
            self.rec_sel = self.rv_first(self.rec_items())
            self.rec_confirm = None
        elif key == "OK" and n and items[self.rec_sel].get("new"):
            self.open_mrec(back="recordings")
        elif key == "OK" and n:
            it = items[self.rec_sel]
            if REC_TABS[self.rec_tab] == "Opnames":
                self.play_recording(it)
            elif REC_TABS[self.rec_tab] == "Gepland" and it.get("recording"):
                c = next((c for c in self.channels if c.name == it["channel"]), None)
                if c:
                    self.close_overlay()
                    self.tune(c.uuid)
        elif key in ("DELETE", "REC") and n and not items[self.rec_sel].get("new"):
            it = items[self.rec_sel]
            if it.get("kind") == "head":
                return
            if not self.rec_confirm or self.rec_confirm[0] != it["uuid"] or time.time() - self.rec_confirm[1] > 4:
                self.rec_confirm = (it["uuid"], time.time())
                return
            self.rec_confirm = None
            if it.get("kind") == "folder":
                return self.rv_delete_folder(it)
            self.delete_item(it)
        elif key in ("BACK", "RECORDINGS"):
            self.close_overlay()

    def delete_item(self, it):
        tab = REC_TABS[self.rec_tab]
        if tab == "Herinneringen":
            self.reminders.pop(it["uuid"], None)
            self._save_state()
            self.flash("Herinnering verwijderd", it["title"])
            return
        if tab == "Gepland" and it.get("recording"):
            fn = lambda: self.tvh.stop_recording(it["uuid"])  # noqa: E731
        else:
            fn = lambda: self.tvh.delete_node(it["uuid"])     # noqa: E731
        lst = self.rec_data[{"Opnames": "done", "Gepland": "upcoming", "Series": "series"}[tab]]
        if lst is not None:
            lst[:] = [x for x in lst if x.get("uuid") != it["uuid"]]     # ook als 'it' een kopie is (Verder kijken)
        items = self.rec_items() or []
        self.rec_sel = max(0, min(self.rec_sel, len(items) - 1))
        if items and items[self.rec_sel].get("kind") == "head":
            self.rec_sel = self.rv_select(items, self.rec_sel, 1)
        self.resume.pop(it["uuid"], None)
        word = {"Opnames": "Opname gewist", "Gepland": "Opname geannuleerd", "Series": "Serie-opname verwijderd"}[tab]
        self.flash(word, it["title"])
        self._bg(fn, "deleted")

    def play_recording(self, rec):
        if self.sp_on:
            self.spotify_leave(resume_tv=False)
        if self.ap_on:
            self.airplay_leave(resume_tv=False)
        if self.ttx:
            self.stop_teletext()
        self.close_overlay()
        self.apply_aspect("orig")
        self.reset_playback()
        self.rec_play = rec
        self.rec_started = time.time()
        if not rec.get("kind"):
            self.house_fetch_positions()
        pos = self.resume.get(rec["uuid"], 0)
        dur = rec.get("duration") or 0
        self.pending_seek = pos if pos > 30 and (not dur or pos < dur - 60) else None
        self.last_progress = self.tune_time = time.time()
        self.player.set("pause", False)
        self.player.play(self.rec_url(rec), rec.get("mpv_opts"), getattr(self, "mpv_scale", True))
        self.show("seekbar", 5)
        if self.pending_seek:
            room = self.resume_from.get(rec["uuid"], "")
            self.flash("Verder vanaf " + clock(self.pending_seek), f"Waar je in de {room} was" if room else "",
                       seconds=2.5, color=self.painter_accent())
        if not rec.get("kind"):                         # alleen tvheadend-opnames, niet YouTube of Twitch
            uuid = rec.get("uuid")
            self._bg(lambda: (uuid, self.tvh.cutpoints(rec)), "cutpoints")

    # -- reclame in opnames ----------------------------------------------------
    def ad_at(self, pos):
        for i, (a, b) in enumerate(self.ads):
            if a <= pos < b - 2:
                return i
        return None

    def ad_check(self):
        """Bij elke nieuwe afspeelpositie: zitten we in een reclameblok?"""
        mode = self.settings["skip_ads"]
        if not (self.rec_play and self.ads) or self.pos is None or self.paused or mode == "off":
            self.ad_prompt = None
            return
        i = self.ad_at(self.pos)
        if i is None:
            self.ad_prompt = None
            return
        if i in self.ads_done:                          # al overgeslagen en bewust teruggegaan: gewoon laten spelen
            return
        a, b = self.ads[i]
        if mode == "auto":
            self.skip_ad(i)
        elif self.ad_prompt != i:
            self.ad_prompt = i
            self.flash("Reclame", "OK slaat over · " + clock(b - a), seconds=min(8, max(3, b - self.pos)),
                       color=WARN_COLOR)

    def skip_ad(self, i):
        a, b = self.ads[i]
        self.ads_done.add(i)
        self.ad_prompt = None
        self.player.seek(b, "absolute")
        self.flash("Reclame overgeslagen", clock(b - a) + " · ◀ gaat terug", seconds=3,
                   color=self.painter_accent())
        self.show("seekbar", 4)

    def rec_url(self, rec):
        return rec.get("play_url") or self.tvh.recording_url(rec)

    def stop_recording_playback(self, finished=False, reopen=True):
        rec = self.rec_play
        if not rec:
            return
        if rec.get("kind") == "twitch":
            self.tw_leave()
        if rec.get("kind") == "jellyfin":
            self.jf_stopped(rec, finished)
        if rec.get("kind") == "youtube" and self.duration:
            vid = rec["uuid"][3:]
            for h in self.yt_history:
                if h["id"] == vid and not h.get("duration"):
                    h["duration"] = int(self.duration)
        if finished:
            self.rec_mark_seen(rec)
        elif self.pos:
            self.rec_mark_seen(rec, self.pos, self.duration)
        if finished or rec.get("kind") == "twitch":     # live: nooit 'verder kijken'
            self.resume.pop(rec["uuid"], None)
            self.note_resume(rec["uuid"], None)
        elif self.pos:
            self.resume[rec["uuid"]] = int(self.pos)
            self.note_resume(rec["uuid"], self.pos)
        self.rec_play = None
        self._save_state()
        target = self.last.get(self.svc) or self.current
        self.current = None
        if target:
            self.tune(target, show_info=False)
        if reopen and rec.get("kind") == "youtube":
            self.overlay = "youtube"
        elif reopen and rec.get("kind") == "jellyfin":
            self.overlay = "jellyfin"
        elif reopen and rec.get("kind") == "twitch":
            self.overlay = "twitch"
            self.tw_check_live(quiet=True)
        elif reopen:
            self.overlay = "recordings"
            self.refresh_recording_lists()

    def _vm_recordings(self, t):
        items = self.rec_items()
        tab = REC_TABS[self.rec_tab]
        if tab == "Opnames":
            return self._vm_opnames(t, items)
        rows = []
        if items:
            self.rec_sel = max(0, min(self.rec_sel, len(items) - 1))
            top = max(0, min(self.rec_sel - REC_ROWS // 2, len(items) - REC_ROWS))
            for i, it in enumerate(items[top:top + REC_ROWS], start=top):
                sub = []
                if it.get("start"):
                    sub.append(f"{day_label(it['start'], t)} {hm(it['start'])}")
                if it.get("channel"):
                    sub.append(it["channel"])
                if it.get("duration"):
                    sub.append(f"{round(it['duration'] / 60)} min")
                pct = None
                if tab == "Opnames" and it["uuid"] in self.resume and it.get("duration"):
                    pct = self.resume[it["uuid"]] / it["duration"]
                if it.get("new"):
                    sub = ["Zender, dag en tijd zelf kiezen"]
                rows.append({"title": it["title"] + (" – " + it["subtitle"] if it.get("subtitle") else ""),
                             "sub": " · ".join(sub), "pct": pct, "sel": i == self.rec_sel,
                             "live": bool(it.get("recording")),
                             "confirm": bool(self.rec_confirm and self.rec_confirm[0] == it["uuid"])})
        detail = None
        if items:
            it = items[self.rec_sel]
            detail = {"title": it["title"], "sub": it.get("subtitle", ""), "text": it.get("text", "")}
        hints = {"Opnames": "OK  afspelen   ·   Rood / Delete  wissen",
                 "Gepland": "OK op ＋  handmatig opnemen   ·   Rood / Delete  annuleren",
                 "Series": "Rood / Delete  serie stoppen",
                 "Herinneringen": "Rood / Delete  verwijderen"}[tab]
        empty = "Laden…" if items is None else {
            "Opnames": "Nog geen opnames", "Gepland": "Niets ingepland",
            "Series": "Geen serie-opnames. Druk op geel in de gids.",
            "Herinneringen": "Geen herinneringen. Druk op groen in de gids."}[tab]
        return {"tabs": REC_TABS, "tab": self.rec_tab, "rows": rows, "detail": detail,
                "hints": hints, "empty": empty}

    def _vm_opnames(self, t, items):
        """Het tabblad Opnames (recview.py): mappen, kopjes, nieuw/half/gezien, ruimte, zoeken."""
        if items:
            self.rec_sel = max(0, min(self.rec_sel, len(items) - 1))
            if items[self.rec_sel].get("kind") == "head":
                self.rec_sel = self.rv_select(items, self.rec_sel, 1)
        v = self.rv_vm(t, items, day_label, hm)
        rows, sel = v["rows"], self.rec_sel
        # zoveel regels als er passen: kopjes zijn lager dan opnames
        room, heights = REC_ROOM, [REC_HEAD_H if r["kind"] == "head" else REC_ROW_H for r in rows]
        top = 0
        if rows:
            while sum(heights[top:sel + 1]) > room - REC_ROW_H and top < sel:
                top += 1
            used, end = 0, top
            while end < len(rows) and used + heights[end] <= room:
                used += heights[end]
                end += 1
            while top > 0 and used + heights[top - 1] <= room:
                top -= 1
                used += heights[top]
            rows = rows[top:end]
        if self.rv["folder"] is not None:
            hints = "◀ terug   ·   OK afspelen   ·   Zoeken"
        else:
            hints = "◀ ▶ tabblad   ·   OK afspelen of map openen   ·   Zoeken"
        if self.rv["kbd"]:
            hints = "OK typen   ·   lijst: naar de opnames   ·   Terug sluit het toetsenbord"
        empty = v["empty_override"] or ("Laden…" if items is None else "Nog geen opnames")
        return {"tabs": REC_TABS, "tab": self.rec_tab, "rows": rows, "detail": v["detail"], "hints": hints,
                "empty": empty, "opnames": True, "bar": v["bar"], "disk": v["disk"], "kbd": v["kbd"],
                "colors": v["colors"], "more_above": top > 0, "more_below": bool(rows) and top + len(rows) <
                len(v["rows"])}

    # == herinneringen en series ==============================================
    def toggle_reminder(self, event):
        if not event:
            return
        key = str(event.id)
        if key in self.reminders:
            del self.reminders[key]
            self.flash("Herinnering verwijderd", event.title, seconds=2.5)
        elif event.start <= time.time():
            self.flash("Dit programma is al begonnen", "Druk op OK om te kijken", seconds=2.5)
            return
        else:
            c = self.chan(event.channel)
            self.reminders[key] = {"id": event.id, "channel": event.channel, "start": event.start,
                                   "title": event.title, "channel_name": c.name if c else ""}
            self.flash("Herinnering gezet: " + event.title,
                       f"{day_label(event.start)} {hm(event.start)}" + (f" · {c.name}" if c else ""),
                       color=self.painter_accent(), seconds=3)
        self._save_state()
        self.dirty = True

    def record_series(self, event):
        if not event:
            self.flash("Geen programma gekozen", seconds=2)
            return
        self.flash("Serie-opname: " + event.title, "Alle afleveringen worden opgenomen",
                   color=(255, 122, 144, 255), seconds=3)
        self._bg(lambda: self.tvh.record_series(event), "series")

    def check_reminders(self, t):
        lead = self.settings["reminder_lead"] * 60
        for key, r in list(self.reminders.items()):
            if r["start"] < t - 3600:
                del self.reminders[key]
                continue
            if t >= r["start"] - lead:
                del self.reminders[key]
                c = self.chan(r["channel"])
                when = "Begint nu" if t >= r["start"] - 30 else f"Begint om {hm(r['start'])}"
                self.toast = {"title": f"{when}: {r['title']}",
                              "sub": (c.name + " · " if c else "") + "druk op OK om te kijken",
                              "color": self.painter_accent()}
                self.show("toast", 30)
                self.reminder_alert = (r["channel"], t + 30)
                self._save_state()
                self.dirty = True

    def take_reminder(self):
        if self.reminder_alert and self.reminder_alert[1] > time.time():
            ch = self.reminder_alert[0]
            self.reminder_alert = None
            self.until.pop("toast", None)
            if self.rec_play:
                self.stop_recording_playback(reopen=False)
            self.close_overlay()
            self.tune(ch)
            return True
        return False

    # == teletekst ============================================================
    def open_teletext(self):
        if self.rec_play or self.svc == "radio" or not self.chan(self.current):
            self.flash("Geen teletekst beschikbaar", seconds=2)
            return
        self.close_overlay()
        self.ttx_stop_at = None
        self.overlay = "teletext"
        self.ttx_input = ""
        self.ttx_sub = None
        self.ttx_mix = False
        self.ttx_error = ""
        if not self.ttx or self.ttx_channel != self.current:
            self.stop_teletext()
            self.ttx_channel = self.current
            url = f"{self.tvh.base}/stream/channel/{self.current}?profile=pass"
            self.ttx = TeletextReader(url, self.tvh.session,
                                      lambda n: self.events.put(("ttx", n)),
                                      lambda e: self.events.put(("ttx-error", e)))

    def stop_teletext(self):
        if self.ttx:
            self.ttx.stop()
        self.ttx = None
        self.ttx_channel = None

    def ttx_goto(self, page):
        if 0x100 <= page <= 0x899 and valid_page(page):
            self.ttx_page = page
            self.ttx_sub = None
            self.dirty = True

    def ttx_step(self, step):
        nums = self.ttx.decoder.numbers() if self.ttx else []
        if nums:
            if step > 0:
                nxt = next((n for n in nums if n > self.ttx_page), nums[0])
            else:
                prv = [n for n in nums if n < self.ttx_page]
                nxt = prv[-1] if prv else nums[-1]
            self.ttx_goto(nxt)
        else:
            n = int(f"{self.ttx_page:X}") + step
            self.ttx_goto(int(str(max(100, min(899, n))), 16))

    def ttx_color(self, idx):
        page = self.ttx.decoder.get(self.ttx_page)[0] if self.ttx else None
        link = page.links[idx] if page else None
        if link:
            self.ttx_goto(link)
        else:
            self.ttx_step([-1, 1, -100, 100][idx])

    def key_teletext(self, key):
        if key.isdigit():
            self.ttx_input += key
            if len(self.ttx_input) == 3:
                n = int(self.ttx_input, 16)
                self.ttx_input = ""
                if valid_page(n) and 0x100 <= n <= 0x899:
                    self.ttx_goto(n)
        elif key in ("UP", "CHUP"):
            self.ttx_step(1)
        elif key in ("DOWN", "CHDN"):
            self.ttx_step(-1)
        elif key in ("LEFT", "RIGHT") and self.ttx:
            step = 1 if key == "RIGHT" else -1
            page, subs = self.ttx.decoder.get(self.ttx_page, self.ttx_sub)
            total = self.ttx.decoder.sub_total(self.ttx_page)
            numbered = subs and all(sub_index(c) for c in subs)
            if numbered and total >= len(subs):
                # genummerde subpagina's: ook naar een subpagina die nog niet voorbij is gekomen
                cur = sub_index(self.ttx_sub if self.ttx_sub is not None else (page.sub if page else subs[0])) or 1
                self.ttx_sub = sub_code((cur - 1 + step) % total + 1)
            elif subs:
                cur = self.ttx_sub if self.ttx_sub in subs else (page.sub if page else subs[0])
                i = subs.index(cur) if cur in subs else 0
                self.ttx_sub = subs[(i + step) % len(subs)]
        elif key in ("TELETEXT", "OK"):
            if self.ttx_mix and key == "TELETEXT":
                self.close_overlay()
            else:
                self.ttx_mix = not self.ttx_mix
        elif key == "BACK":
            if self.ttx_input:
                self.ttx_input = ""
            else:
                self.close_overlay()

    def _vm_teletext(self):
        label = self.ttx_input.ljust(3, "-") if self.ttx_input else page_label(self.ttx_page)
        page, subs = self.ttx.decoder.get(self.ttx_page, self.ttx_sub) if self.ttx else (None, [])
        vm = {"label": label, "mix": self.ttx_mix, "rows": None, "status": ""}
        if page:
            header = self.ttx.decoder.header
            vm["rows"] = render(page, header, label, national=self.settings["ttx_national"])
            total = self.ttx.decoder.sub_total(self.ttx_page)
            if len(subs) > 1 or total > 1:
                want = self.ttx_sub if self.ttx_sub is not None else page.sub
                i = sub_index(want) if all(sub_index(c) for c in subs) else None
                if i is None:
                    i = subs.index(want) + 1 if want in subs else 1
                label = f"{i}/{max(total, len(subs))}"
                if self.ttx_sub is None:
                    label += " (wisselt)"
                elif self.ttx_sub not in subs:
                    label += " · komt eraan…"      # nog niet voorbijgekomen; verschijnt vanzelf
                elif len(subs) < total:
                    label += f" · {len(subs)} binnen"
                vm["subs"] = label
        elif self.ttx_error:
            vm["status"] = "Teletekst niet beschikbaar: " + self.ttx_error
        elif self.ttx and self.ttx.demux.pmt_pid and self.ttx.demux.ttx_pid is None:
            vm["status"] = "Deze zender heeft geen teletekst"
        else:
            vm["status"] = f"Pagina {page_label(self.ttx_page)} wordt gezocht…"
        return vm

    # == zoeken ===============================================================
    def open_search(self):
        self.close_overlay()
        self.overlay = "search"
        self.s_focus = "kbd"
        self.s_sel = 0

    def search_type(self, ch):
        if ch == "⌫":
            self.s_text = self.s_text[:-1]
        elif ch == "WIS":
            self.s_text = ""
            self.s_results = None
        elif ch == "▸":
            if self.s_results:
                self.s_focus = "results"
                self.s_sel = 0
            return
        elif len(self.s_text) < 30:
            self.s_text += ch
        self.s_due = time.time() + 0.7 if len(self.s_text.strip()) >= 2 else None
        if len(self.s_text.strip()) < 2:
            self.s_results = None
        self.dirty = True

    def run_search(self):
        text = self.s_text.strip()
        self.s_due = None
        self.s_busy = True

        def work():
            try:
                res = self.tvh.search(text)
            except Exception:
                low = text.lower()
                res = sorted((e for evs in self.epg.values() for e in evs
                              if low in e.title.lower() and e.stop > time.time()), key=lambda e: e.start)
            return text, res[:80]
        self._bg(work, "search")

    def search_event(self):
        if self.s_results and 0 <= self.s_sel < len(self.s_results):
            return self.s_results[self.s_sel]
        return None

    def key_search(self, key):
        if self.s_focus == "kbd":
            rows = self.kbd_rows("search")
            self.s_ky = min(self.s_ky, len(rows) - 1)
            row = rows[self.s_ky]
            if key == "RIGHT" and self.s_kx >= len(row) - 1 and self.s_results:
                self.s_focus, self.s_sel = "results", 0
            elif key in ("UP", "DOWN", "LEFT", "RIGHT"):
                self.s_kx, self.s_ky = kbd_move(rows, self.s_kx, self.s_ky, key)
            elif key == "OK":
                self.search_type(kbd_at(rows, self.s_kx, self.s_ky))
            elif key in ("BACK", "SEARCH"):
                self.close_overlay()
            return
        n = len(self.s_results or [])
        if key in ("UP", "DOWN") and n:
            self.s_sel = (self.s_sel + (1 if key == "DOWN" else -1)) % n
        elif key in ("CHUP", "CHDN") and n:
            self.s_sel = max(0, min(n - 1, self.s_sel + (SEARCH_ROWS if key == "CHDN" else -SEARCH_ROWS)))
        elif key in ("LEFT", "BACK"):
            self.s_focus = "kbd"
        elif key == "OK" and n:
            self.open_evpop(self.search_event(), back="search")
        elif key == "REC":
            self.record(self.search_event())
        elif key == "REMIND":
            self.toggle_reminder(self.search_event())
        elif key == "SERIES":
            self.record_series(self.search_event())
        elif key == "SEARCH":
            self.close_overlay()

    def _vm_search(self, t):
        rows = []
        res = self.s_results or []
        top = max(0, min(self.s_sel - SEARCH_ROWS // 2, len(res) - SEARCH_ROWS))
        for i, e in enumerate(res[top:top + SEARCH_ROWS], start=top):
            c = self.chan(e.channel)
            rows.append({"title": e.title, "when": f"{day_label(e.start, t)} {hm(e.start)}",
                         "channel": c.name if c else "", "uuid": e.channel,
                         "now": e.start <= t < e.stop, "rec": e.id in self.planned,
                         "remind": str(e.id) in self.reminders,
                         "sel": self.s_focus == "results" and i == self.s_sel})
        e = self.search_event() if self.s_focus == "results" else None
        if self.s_busy:
            status = "Zoeken…"
        elif self.s_results is None:
            status = "Typ minstens twee letters" if len(self.s_text.strip()) < 2 else ""
        elif not res:
            status = "Niets gevonden"
        else:
            status = f"{len(res)} gevonden"
        return {"text": self.s_text, "keyboard": self.kbd_rows("search"), "kx": self.s_kx, "ky": self.s_ky,
                "focus": self.s_focus, "rows": rows, "status": status,
                "hint": "OK  kijken, opnemen, herinnering, info   ·   ● rood opnemen   ·   ● geel serie" if e else
                "Kies letters met de pijltjes en OK, of typ op een toetsenbord"}

    # == startmenu ============================================================
    def open_home(self):
        self.close_overlay()
        self.overlay = "home"
        sel = getattr(self, "home_sel", 0)
        self.home_sel = sel if sel == WARN_SEL and self.weather_now() else min(sel, len(HOME_TILES) - 1)
        self.house_refresh(force=True)
        self.home_style_opened()

    def key_home(self, key):
        if self.home_style() != "klassiek":            # Live en Rijen: homestyles.py
            return self.key_home_styled(key)
        n = len(HOME_TILES)
        k = len(self.house_cards()) if self.house else 0
        sel = self.home_sel
        warn = self._vm_home_warn(time.time()) is not None
        if sel == WARN_SEL:                            # op de strook met de weerwaarschuwing
            if not warn:
                self.home_sel = 4
            elif key == "UP":
                self.home_sel = n + min(3, k - 1) if k else 4
            elif key == "DOWN":
                self.home_sel = 0
            elif key == "OK":
                self.open_weather()
            elif key in ("BACK", "HOME"):
                self.close_overlay()
            return
        if sel >= n:                                   # in de strook "In huis"
            i = sel - n
            if key == "LEFT":
                self.home_sel = n + (i - 1) % k
            elif key == "RIGHT":
                self.home_sel = n + (i + 1) % k
            elif key == "UP":
                self.home_sel = 4 + min(i, 3)
            elif key == "DOWN":
                self.home_sel = WARN_SEL if warn else min(i, 3)
            elif key == "OK":
                self.house_take(i)
            elif key in ("BACK", "HOME"):
                self.close_overlay()
            return
        if key == "LEFT":
            self.home_sel = (self.home_sel - 1) % n
        elif key == "RIGHT":
            self.home_sel = (self.home_sel + 1) % n
        elif key == "DOWN" and sel >= 4 and k:
            self.home_sel = n + min(sel - 4, k - 1)
        elif key == "DOWN" and sel >= 4 and warn:
            self.home_sel = WARN_SEL
        elif key == "UP" and sel < 4 and not k and warn:
            self.home_sel = WARN_SEL
        elif key == "UP" and sel < 4 and k:
            self.home_sel = n + min(sel, k - 1)
        elif key in ("UP", "DOWN"):
            self.home_sel = (self.home_sel + 4) % n
        elif key == "OK":
            action = HOME_TILES[self.home_sel][1]
            self.close_overlay()
            if action == "TV" and self.svc == "tv":
                return
            self.on_key(action)
        elif key in ("BACK", "HOME"):
            self.close_overlay()

    def _vm_home(self, t, style=None):
        style = style or self.home_style()
        base = {"version": "Wysevision " + VERSION, "house": self.house_cards() if self.house else [],
                "warn": self._vm_home_warn(t), "tiles": [x[0] for x in HOME_TILES],
                "icons": [x[1] for x in HOME_TILES]}
        if style != "klassiek":
            return dict(self._vm_home_styled(t, style), **base)
        cur = self.chan(self.current)
        now = self.now_next(cur.uuid, t)[0] if cur else None
        return {"tiles": [x[0] for x in HOME_TILES], "icons": [x[1] for x in HOME_TILES], "sel": self.home_sel,
                "now": (f"{cur.name} · {now.title}" if now else cur.name) if cur else "",
                "version": "Wysevision " + VERSION,
                "house": self.house_cards() if self.house else [], "warn": self._vm_home_warn(t)}

    # == aan/uit ==============================================================
    def power_press(self, name):
        """Aan/uit-knop ingedrukt: kort = stand-by, vasthouden = aan/uit-menu."""
        if self.standby:
            self.leave_standby()
            return
        self.power_down = (name, time.time())

    def power_release(self, name):
        pd = getattr(self, "power_down", None)
        if not pd or pd[0] != name:
            return
        self.power_down = None
        if time.time() - pd[1] >= POWER_HOLD:
            if self.overlay != "power":
                self.open_power()
        else:
            self.enter_standby()

    def open_power(self):
        self.close_overlay()
        self.overlay = "power"
        self.power_sel = 0
        self.dirty = True

    def key_power(self, key):
        n = len(POWER_ITEMS)
        if key in ("UP", "DOWN"):
            self.power_sel = (self.power_sel + (1 if key == "DOWN" else -1)) % n
        elif key == "OK":
            what = POWER_ITEMS[self.power_sel][0]
            self.close_overlay()
            if what == "standby":
                self.enter_standby()
            elif what in ("poweroff", "reboot"):
                self.shutting_down = what
                self.dirty = True
                if self.player:
                    self.player.command("stop")
                self.draw()
                self._system(what)
        elif key in ("BACK", "POWER", "HOME"):
            self.close_overlay()

    def _vm_power(self):
        return {"items": [(label, desc) for _, label, desc in POWER_ITEMS], "sel": self.power_sel}

    # == updates ==============================================================
    def check_update(self):
        try:
            subprocess.Popen(["sudo", "-n", "systemctl", "start", "--no-block", "tvclient-update-now.service"])
            self.flash("Zoeken naar updates…", "Bij een nieuwe versie start Wysevision vanzelf opnieuw",
                       color=self.painter_accent(), seconds=4)
        except OSError as exc:
            self.flash("Lukt niet", str(exc))

    def announce_version(self):
        if self.seen_version and self.seen_version != VERSION:
            self.announce_update(self.seen_version)       # melding met OK voor "Wat is er nieuw"
        if self.seen_version != VERSION:
            self.seen_version = VERSION
            self._save_state()

    # == gebeurtenissen en tik ================================================
    def handle_extra(self, kind, data):
        if self.handle_apps(kind, data) or self.handle_wifi(kind, data) or self.handle_notify(kind, data) \
                or self.handle_pinfo(kind, data) or self.handle_spotify(kind, data) or self.handle_airplay(kind, data) or self.handle_signal(kind, data) or self.handle_weather(kind, data) \
                or self.handle_iradio(kind, data) or self.handle_recstop(kind, data) \
                or self.handle_twitch(kind, data) or self.handle_onderweg(kind, data) \
                or self.handle_remote(kind, data) or self.handle_samen(kind, data) \
                or self.handle_backup(kind, data) or self.handle_ntfy(kind, data) or self.handle_jellyfin(kind, data) or self.handle_cd(kind, data):
            return True
        if kind == "cover":
            if self.svc == "radio":
                self.dirty = True
            return True
        if kind == "prop":
            self.on_prop(*data)
        elif kind == "cutpoints":
            uuid, segs = data
            if self.rec_play and self.rec_play.get("uuid") == uuid and segs:
                self.ads = segs
                n = len(segs)
                if self.settings["skip_ads"] != "off":
                    self.flash(f"{n} reclameblok" if n == 1 else f"{n} reclameblokken",
                               "worden overgeslagen" if self.settings["skip_ads"] == "auto"
                               else "OK slaat over", seconds=3)
                self.dirty = True
        elif kind == "cutpoints-error":
            pass                                        # geen HTSP of geen rechten: gewoon zonder
        elif kind == "reclists":
            done, upcoming, series, disk = data
            self.rec_data = {"done": done, "upcoming": upcoming, "series": series, "disk": disk}
            if self.overlay == "recordings" and REC_TABS[self.rec_tab] == "Opnames":
                items = self.rec_items() or []
                if items and items[min(self.rec_sel, len(items) - 1)].get("kind") == "head":
                    self.rec_sel = self.rv_first(items)        # niet op een kopje beginnen
            self.dirty = True
        elif kind == "reclists-error":
            self.rec_data = {"done": [], "upcoming": [], "series": [], "disk": None}
            self.flash("Opnames ophalen mislukt", str(data)[:80])
        elif kind == "deleted":
            self.refresh_recordings()
        elif kind == "deleted-error":
            self.flash("Wissen mislukt", str(data)[:80])
            self.refresh_recording_lists()
        elif kind == "series":
            self.refresh_recordings()
        elif kind == "series-error":
            self.flash("Serie-opname mislukt", str(data)[:80])
        elif kind == "search":
            text, res = data
            self.s_busy = False
            if text == self.s_text.strip():
                self.s_results = res
                self.s_sel = 0
                self.dirty = True
        elif kind == "search-error":
            self.s_busy = False
            self.s_results = []
            self.dirty = True
        elif kind == "ttx":
            if self.overlay == "teletext" and data == self.ttx_page:
                self.dirty = True
        elif kind == "ttx-error":
            self.ttx_error = str(data)[:60]
            self.dirty = True
        else:
            return False
        return True

    def tick_extra(self, t):
        due = getattr(self, "ttx_stop_at", None)
        if due and t >= due:
            self.ttx_stop_at = None
            if self.overlay != "teletext":
                self.stop_teletext()
        self.anim_tick(t)
        self.reconnect_tick(t)
        self.hold_tick(t)
        self.yt_tick(t)
        self.tw_tick(t)
        self.onderweg_tick(t)
        self.remote_tick(t)
        self.samen_tick(t)
        self.backup_tick(t)
        self.tmdb_tick(t)
        self.ntfy_tick(t)
        self.jf_tick(t)
        self.cd_tick(t)
        self.ss_tick(t)
        self.signal_tick(t)
        self.audio_tick(t)
        self.weather_tick(t)
        self.zapruis_tick(t)
        self.eggs_tick(t)
        self.tips_tick(t)
        self.ir_tick(t)
        if self.sp_on and not self.overlay and self.sp and not self.sp.get("paused"):
            self.dirty = True
        if self.ap_on and not self.overlay and not self.ap.paused:
            self.dirty = True                     # tijd in de balk loopt door (alleen getekend als hij verandert)
        if self.notices and any(n["until"] <= t for n in self.notices):
            self.dirty = True
        pd = getattr(self, "power_down", None)
        if pd and t - pd[1] >= POWER_HOLD:
            self.power_down = None            # nog steeds vast: menu meteen tonen
            if self.overlay != "power":
                self.open_power()
        if getattr(self, "frame_probe_at", None) and t >= self.frame_probe_at and self.player:
            self.frame_probe_at = None
            self.player.get("video-frame-info")
            self.player.get("container-fps")
        if self.booting and t - self.boot_started > 25:
            self.booting = False
            self.dirty = True
        if self.s_due and t >= self.s_due:
            self.run_search()
        if self.reminders:
            self.check_reminders(t)
        if self.current and not self.standby and not self.booting:
            self.poll_position()
            self.watchdog(t)
        if self.overlay == "teletext" and int(t) != getattr(self, "_ttx_sec", 0):
            self._ttx_sec = int(t)
            self.dirty = True     # klok in de kopregel
