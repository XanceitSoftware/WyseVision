"""Schermbeveiliging bij alleen geluid (radio, internetradio, Spotify, AirPlay, cd).

Na een tijd zonder toetsen verschijnt een rustig scherm: een zwevende hoes, een grote klok of bijna zwart.
Alles verschuift langzaam, zodat er niets inbrandt. Een nieuw nummer verschijnt een paar seconden als kaartje.
De eerste toets maakt alleen wakker; volume en stand-by werken gewoon.
"""
import math
import time

STYLES = [("hoes", "Zwevende hoes"), ("klok", "Grote klok"), ("zwart", "Bijna zwart")]
NIGHT_STYLES = [("klok", "Grote klok"), ("zwart", "Bijna zwart")]
MORNING = 7                 # vanaf 7:00 weer de gewone stijl
SONG_SECONDS = 6
PASS_KEYS = ("VOLUP", "VOLDOWN", "MUTE", "STANDBY", "POWER")


def is_night(hour, start):
    """Valt dit uur in de avondstijl? start is 22, 23, 0 of None (uit)."""
    if start is None:
        return False
    if start == 0:
        return hour < MORNING
    return hour >= start or hour < MORNING


def drift(t, style):
    """Plek van het blok (x, y) op tijd t. Beweegt zo langzaam dat het niet opvalt, maar wel overal komt."""
    if style == "hoes":
        q = int(t // 3) * 3                       # elke 3 s een paar pixels verder
        return (round(320 + 200 * math.sin(q / 211)), round(170 + 110 * math.sin(q / 263 + 1)))
    if style == "klok":
        m = int(t // 60)                          # elke minuut een klein stukje
        return (round(24 * math.sin(m / 3)), round(18 * math.cos(m / 4)))
    m = int(t // 60)                              # zwart: elke minuut een andere plek
    h = (m * 2654435761) & 0xFFFFFFFF
    return (80 + h % 880, 80 + (h >> 12) % 520)


class ScreensaverMixin:
    def _init_screensaver(self):
        self.ss_on = False
        self.ss_preview = False
        self.ss_song_key = None
        self.ss_song_until = 0.0

    # -- wat er speelt --
    def ss_source(self):
        """Welke soort geluid speelt er (of None als er beeld is of niets speelt)."""
        if getattr(self, "ap_on", False):
            return "airplay"
        if self.sp_on:
            return "spotify"
        if self.cd_on:
            return "cd"
        if self.ir_on and getattr(self, "ir_play", None):
            return "iradio"
        if self.svc == "radio" and self.current and not self.rec_play:
            return "radio"
        return None

    def ss_info(self):
        """Titel, artiest, waar het vandaan komt en een plaatje: ('soort', sleutel) of None."""
        from .radio import split_song
        src = self.ss_source()
        title = artist = ""
        img = None
        label = ""
        if src == "airplay":
            s = self.ap
            title, artist, label = s.title, s.artist, "AirPlay" + (f" · {s.sender}" if s.sender else "")
            key = self.ap_cover_key()
            img = ("sp", key) if key else None
        elif src == "spotify":
            tr = (self.sp or {}).get("track") or {}
            title, artist, label = tr.get("name") or "", ", ".join(tr.get("artist_names") or []), "Spotify"
            url = tr.get("album_cover_url") or ""
            img = ("sp", url) if url in self.sp_covers else None
        elif src == "cd":
            c = self.cd
            album = c.get("album") or {}
            tracks = album.get("tracks") or []
            i = getattr(self, "cd_track", 0)
            if 0 <= i < len(tracks):
                title, artist = tracks[i].get("title") or "", tracks[i].get("artist") or album.get("artist") or ""
            label = album.get("title") or "Cd"
            img = ("cd", c.get("id") or "") if c.get("cover") is not None else None
        elif src in ("iradio", "radio"):
            song = split_song(self.playing_meta)
            if src == "iradio":
                label = self.ir_play.get("name") or "Internetradio"
                logo = ("logo", self.ir_logo_key(self.ir_play))
            else:
                cur = self.chan(self.current)
                label = cur.name if cur else "Radio"
                logo = ("logo", cur.uuid) if cur else None
            if song:
                artist, title = song
                key = self.covers.ready(*song) if getattr(self, "covers", None) else None
                img = ("radio", key) if key else logo
            else:
                title = (self.playing_meta or "").strip()
                if not title and src == "radio" and self.current:
                    now = self.now_next(self.current, time.time())[0]
                    title = now.title if now else ""
                img = logo
        if self.ss_preview and not src:
            title, artist, label = "Wysevision", "Zo ziet de schermbeveiliging eruit", "Voorbeeld"
        return {"title": title, "artist": artist, "label": label, "img": img}

    def ss_allowed(self):
        if self.ss_preview:
            return not self.standby
        return (not self.standby and not self.booting and self.overlay in (None, "cd") and not self.evpop
                and self.ss_source() is not None)

    def ss_style(self, t=None):
        t = time.time() if t is None else t
        if is_night(time.localtime(t).tm_hour, self.settings["ss_night"]):
            return self.settings["ss_night_style"]
        return self.settings["ss_style"]

    # -- aan en uit --
    def ss_start(self, preview=False):
        self.ss_on = True
        self.ss_preview = preview
        info = self.ss_info()
        self.ss_song_key = (info["title"], info["artist"])
        self.ss_song_until = 0.0
        self.until.pop("infobar", None)
        self.dirty = True

    def ss_stop(self):
        was_preview = self.ss_preview
        self.ss_on = self.ss_preview = False
        self.ss_song_until = 0.0
        self.last_input = time.time()
        self.dirty = True
        if was_preview and self.overlay is None:
            self.open_settings_at("Schermbeveiliging")

    def ss_try(self):
        """'Nu bekijken' in Instellingen: meteen laten zien."""
        self.close_overlay()
        self.ss_start(preview=True)

    def ss_wake(self, action):
        """Toets tijdens de schermbeveiliging. True = de toets is opgebruikt (alleen wakker gemaakt)."""
        if not self.ss_on:
            return False
        if action in PASS_KEYS:
            return False
        self.ss_stop()
        return True

    def ss_tick(self, t):
        if self.ss_on:
            if not self.ss_allowed():
                self.ss_on = self.ss_preview = False
                self.dirty = True
                return
            info = self.ss_info()
            key = (info["title"], info["artist"])
            if key != self.ss_song_key:
                self.ss_song_key = key
                if self.settings["ss_song"] and info["title"]:
                    self.ss_song_until = t + SONG_SECONDS
            self.dirty = True                 # alleen getekend als het beeld echt verandert (klok, plek)
            return
        if not self.settings["ss"] or not self.ss_allowed():
            return
        if t - self.last_input >= self.settings["ss_after"] * 60:
            self.ss_start()

    def _vm_screensaver(self, t):
        info = self.ss_info()
        style = self.ss_style(t)
        lt = time.localtime(t)
        from .taal import NL_DAYS, NL_MONTHS
        date = f"{NL_DAYS[lt.tm_wday].capitalize()} {lt.tm_mday} {NL_MONTHS[lt.tm_mon - 1]}"
        v = {"style": style, "clock": time.strftime("%H:%M", lt), "date": date,
             "title": info["title"], "artist": info["artist"], "label": info["label"], "img": info["img"],
             "pos": drift(t, style)}
        if t < self.ss_song_until and info["title"]:
            v["song"] = {"title": info["title"], "artist": info["artist"], "img": info["img"]}
        return v
