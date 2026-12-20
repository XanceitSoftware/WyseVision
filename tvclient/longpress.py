"""Lang indrukken: een tweede functie onder dezelfde toets.

Alleen toetsen met een lange functie wachten op het loslaten (kort) of op de houdtijd (lang);
alle andere toetsen reageren meteen zoals altijd. Werkt alleen met evdev, want daar komt ook het
loslaten van een toets binnen.
"""
import time

LONG_ACTIONS = [("", "Niets"), ("OPTIONS", "Snelmenu"), ("HOME", "Startmenu"), ("GUIDE", "Tv-gids"),
                ("LIST", "Zenderlijst"), ("RECORDINGS", "Opnames"), ("SEARCH", "Zoeken"), ("APPS", "Apps"),
                ("TVRADIO", "Tv ↔ radio"), ("PREV", "Vorige zender"), ("SUBS", "Ondertitels wisselen"),
                ("AUDIO", "Audiotaal wisselen"), ("TELETEXT", "Teletekst"), ("SLEEP", "Slaaptimer +15 min"),
                ("SERIES", "Serie opnemen"), ("RECSTOP", "Opname stoppen"), ("SIGNAL", "Signaal"), ("MENU", "Instellingen"), ("STANDBY", "Stand-by")]
LONG_KEYS = [("OK", "OK"), ("BACK", "Terug"), ("INFO", "Info"), ("MUTE", "Geluid uit"), ("GUIDE", "Gids"),
             ("REC", "Opnemen (rood)"), ("0", "Toets 0")]
LONG_DEFAULTS = {"OK": "OPTIONS", "BACK": "HOME", "INFO": "SUBS", "MUTE": "SLEEP", "GUIDE": "RECORDINGS",
                 "REC": "SERIES", "0": "PREV"}
# deze toetsen hebben alleen tijdens het kijken een lange functie; in menu's reageren ze meteen
WATCH_ONLY = {"OK", "INFO", "REC", "0"}


class LongPressMixin:
    hold = None

    def long_map(self):
        m = dict(LONG_DEFAULTS)
        m.update(self.settings["long_keys"] or {})
        return m

    def long_for(self, action):
        if not self.settings["long_press"] or self.keyreader is None or self.learning \
                or self.settings["simple_mode"]:
            return ""
        if self.overlay in ("setup", "wifi") or self.standby:
            return ""
        if action in WATCH_ONLY and (self.overlay is not None or self.rec_play):
            return ""
        if action == "0" and getattr(self, "digits", ""):
            return ""                              # midden in een zendernummer
        return self.long_map().get(action, "")

    def hold_start(self, name, action):
        """Geeft True als deze toets op lang/kort moet wachten."""
        long_action = self.long_for(action)
        egg = self.egg_hold_wanted(action)        # 0 vijf seconden vasthouden: de aftiteling (eggs.py)
        if not long_action and not egg:
            return False
        self.hold = {"name": name, "short": action, "long": long_action, "t": time.time(), "fired": False,
                     "egg": egg}
        return True

    def hold_release(self, name):
        h = self.hold
        if not h or h["name"] != name:
            return False
        self.hold = None
        self.dirty = True
        if not h["fired"]:
            if h.get("egg") and h["long"] and time.time() - h["t"] >= self.settings["long_press_time"]:
                self.run_long(h["long"])             # lang, maar niet lang genoeg voor de aftiteling
            else:
                self.on_key(h["short"])
        return True

    def hold_tick(self, t):
        h = self.hold
        if not h or h["fired"]:
            return
        if h.get("egg") == "secret":
            from .eggs import SECRET_HOLD
            if t - h["t"] >= SECRET_HOLD:          # OK vasthouden op Versie: het geheime menu
                h["fired"] = True
                self.zr_egg = None
                self.open_secret_menu()
            return
        if h.get("egg"):
            from .eggs import CREDITS_HOLD
            if t - h["t"] >= CREDITS_HOLD:
                h["fired"] = True
                self.open_egg("credits")
            return
        if t - h["t"] >= self.settings["long_press_time"]:
            h["fired"] = True
            self.dirty = True
            self.run_long(h["long"])

    def run_long(self, act):
        self.last_input = time.time()
        if act == "PREV":
            if self.prev and self.chan(self.prev):
                self.close_overlay()
                self.tune(self.prev)
            return
        if act == "SLEEP":
            steps = [15, 30, 60, 90, 0]
            cur = self.settings["sleep"] if self.sleep_at else 0
            nxt = next((v for v in steps if v > cur), 0) if cur else 15
            self.change_setting("sleep", nxt)
            if not nxt:
                self.flash("Slaaptimer uit", color=self.painter_accent())
            return
        if act == "SIGNAL":
            self.open_signal()
            return
        if act == "SERIES":
            now, _ = self.now_next(self.current)
            self.record_series(now)
            return
        if act in ("GUIDE", "LIST", "OPTIONS", "SEARCH") and self.overlay:
            self.close_overlay()
        if act == "LIST" and self.overlay is None:
            self.open_list()
            return
        if act == "GUIDE" and self.overlay is None:
            self.open_guide()
            return
        if act == "SEARCH" and self.overlay is None:
            self.open_search()
            return
        self.on_key(act)

