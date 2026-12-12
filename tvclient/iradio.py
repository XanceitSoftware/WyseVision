"""Internetradio via radio-browser.info: zenders zoeken, favorieten, afspelen in het radioscherm.

Logo's worden net als zenderlogo's van tvheadend getekend: sleutels die met "url:" beginnen komen
uit de LogoCache hieronder (zie MixedIcons), zodat het radioscherm, de gloed en de zenderstrook
gewoon werken.
"""
import hashlib
import io
import os
import queue
import random
import threading
import time
import urllib.parse

import requests
from PIL import Image

SERVERS = ["https://de1.api.radio-browser.info", "https://de2.api.radio-browser.info",
           "https://fi1.api.radio-browser.info", "https://nl1.api.radio-browser.info"]
UA = {"User-Agent": "Wysevision/1 (tvheadend-client)"}
IR_TABS = ["Favorieten", "Nederland", "Populair", "Genres", "Zoeken"]
IR_COLS, IR_ROWS = 5, 2
GENRES_NL = {"pop": "Pop", "rock": "Rock", "jazz": "Jazz", "classical": "Klassiek", "dance": "Dance",
             "news": "Nieuws", "talk": "Praat", "oldies": "Oldies", "80s": "Jaren 80", "90s": "Jaren 90",
             "70s": "Jaren 70", "60s": "Jaren 60", "electronic": "Elektronisch", "hits": "Hits",
             "country": "Country", "chillout": "Chill-out", "ambient": "Ambient", "lounge": "Lounge",
             "hip hop": "Hiphop", "metal": "Metal", "blues": "Blues", "reggae": "Reggae", "soul": "Soul",
             "funk": "Funk", "folk": "Folk", "christian": "Christelijk", "sports": "Sport", "kids": "Kinderen",
             "dutch": "Nederlandstalig", "local": "Regionaal", "top 40": "Top 40", "house": "House",
             "techno": "Techno", "trance": "Trance", "schlager": "Schlager", "indie": "Indie"}


def station(d):
    tags = [t.strip() for t in (d.get("tags") or "").split(",") if t.strip()]
    return {"id": d.get("stationuuid") or d.get("id"), "name": (d.get("name") or "Zender").strip()[:60],
            "url": d.get("url_resolved") or d.get("url") or "", "logo": d.get("favicon") or "",
            "tags": tags[:3], "country": d.get("countrycode") or "", "state": (d.get("state") or "")[:24],
            "bitrate": int(d.get("bitrate") or 0), "codec": d.get("codec") or ""}


class RadioBrowser:
    def __init__(self):
        self.servers = SERVERS[:]
        random.shuffle(self.servers)

    def get(self, path, **params):
        params.setdefault("hidebroken", "true")
        last = None
        for base in self.servers:
            try:
                r = requests.get(base + path, params=params, headers=UA, timeout=8)
                r.raise_for_status()
                if base != self.servers[0]:              # deze werkte: volgende keer eerst
                    self.servers.remove(base)
                    self.servers.insert(0, base)
                return r.json()
            except (requests.RequestException, ValueError) as exc:
                last = exc
        raise RuntimeError(f"radio-browser niet bereikbaar ({last})")

    def stations(self, kind, arg=""):
        common = {"order": "clickcount", "reverse": "true", "limit": 200}
        if kind == "country":
            data = self.get(f"/json/stations/bycountrycodeexact/{arg}", **common)
        elif kind == "top":
            data = self.get("/json/stations/topclick/150")
        elif kind == "tag":
            data = self.get(f"/json/stations/bytagexact/{urllib.parse.quote(arg)}", **common)
        else:
            data = self.get("/json/stations/search", name=arg, **dict(common, limit=80))
        seen, out = set(), []
        for d in data:
            s = station(d)
            key = s["name"].lower()
            if s["url"] and key not in seen:          # dubbele zenders (andere stream-kwaliteit) één keer
                seen.add(key)
                out.append(s)
        return out

    def tags(self):
        data = self.get("/json/tags", order="stationcount", reverse="true", limit=120)
        out = [{"tag": d["name"], "name": GENRES_NL.get(d["name"], d["name"].capitalize()),
                "count": d.get("stationcount", 0)} for d in data if d.get("name") in GENRES_NL]
        return out[:30]

    def click(self, uuid):
        """Netjes doorgeven dat een zender beluisterd wordt (houdt de populariteit bij)."""
        try:
            self.get(f"/json/url/{uuid}")
        except Exception:
            pass


class LogoCache:
    """Zenderlogo's van internetradio (favicon-adressen), op schijf en in het geheugen."""

    def __init__(self, cache_dir, events):
        self.dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.events = events
        self.mem, self.fitted, self.busy, self.bad = {}, {}, set(), set()
        self.todo = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    def _path(self, url):
        return os.path.join(self.dir, hashlib.sha1(url.encode()).hexdigest()[:20] + ".png")

    def _worker(self):
        while True:
            url = self.todo.get()
            try:
                r = requests.get(url, headers=UA, timeout=8)
                r.raise_for_status()
                img = Image.open(io.BytesIO(r.content))
                img.load()
                img = img.convert("RGBA")
                if img.width < 16 or img.height < 16:
                    raise ValueError("te klein")
                img.thumbnail((256, 256))
                img.save(self._path(url))
                self.events.put(("ir-logo", url))
            except Exception:
                self.bad.add(url)
            finally:
                self.busy.discard(url)

    def image(self, url):
        if url in self.mem:
            return self.mem[url]
        p = self._path(url)
        if os.path.exists(p):
            try:
                self.mem[url] = Image.open(p).convert("RGBA")
                if len(self.mem) > 200:
                    self.mem.pop(next(iter(self.mem)))
                return self.mem[url]
            except OSError:
                os.unlink(p)
        if url not in self.busy and url not in self.bad and url.startswith("http"):
            self.busy.add(url)
            self.todo.put(url)
        return None

    def get(self, url, w, h):
        key = (url, w, h)
        if key in self.fitted:
            return self.fitted[key]
        img = self.image(url)
        if img is None:
            return None
        out = img.copy()
        out.thumbnail((w, h), Image.LANCZOS)
        if len(self.fitted) > 400:
            self.fitted.clear()
        self.fitted[key] = out
        return out


class MixedIcons:
    """tvheadend-logo's en internetradio-logo's achter één ingang."""

    def __init__(self, icons, logos):
        self.icons, self.logos = icons, logos

    def get(self, key, w, h):
        if isinstance(key, str) and key.startswith("url:"):
            return self.logos.get(key[4:], w, h) if self.logos else None
        return self.icons.get(key, w, h) if self.icons else None

    def __getattr__(self, name):
        return getattr(self.icons, name)


# == mixin ======================================================================
class InternetRadioMixin:
    ir_on = False          # speelt er nu een internetzender?
    ir_play = None         # die zender

    def _init_iradio(self, saved):
        self.ir_favs = saved.get("ir_favs", [])
        self.ir_last = saved.get("ir_last")
        self.ir = {"tab": 0, "sel": 0, "top": 0, "lists": {}, "busy": "", "error": "", "kbd": False,
                   "query": "", "kx": 0, "ky": 1, "genre": None}
        self.rb = RadioBrowser()
        self.ir_fail = 0

    def _iradio_state(self):
        return {"ir_favs": self.ir_favs[:100], "ir_last": self.ir_last}

    def ir_logo_key(self, s):
        return "url:" + s["logo"] if s and s.get("logo") else None

    # -- scherm --
    def open_iradio(self):
        self.close_overlay()
        self.overlay = "iradio"
        if self.ir["tab"] == 0 and not self.ir_favs:
            self.ir_tab(1)
        else:
            self.ir_tab(self.ir["tab"])

    def ir_tab(self, tab):
        ir = self.ir
        ir.update(tab=tab, sel=0, top=0, genre=None, error="")
        name = IR_TABS[tab]
        if name == "Nederland" and "Nederland" not in ir["lists"]:
            self.ir_load("Nederland", lambda: self.rb.stations("country", "NL"))
        elif name == "Populair" and "Populair" not in ir["lists"]:
            self.ir_load("Populair", lambda: self.rb.stations("top"))
        elif name == "Genres" and "Genres" not in ir["lists"]:
            self.ir_load("Genres", self.rb.tags)
        elif name == "Zoeken" and not ir["lists"].get("Zoeken"):
            ir["kbd"] = True

    def ir_load(self, key, fn):
        self.ir["busy"] = "Zenders ophalen…"
        self._bg(lambda: (key, fn()), "ir-list")

    def ir_items(self):
        ir = self.ir
        name = IR_TABS[ir["tab"]]
        if name == "Favorieten":
            return self.ir_favs
        if name == "Genres":
            if ir["genre"]:
                return ir["lists"].get("genre:" + ir["genre"], [])
            return [{"genre": True, **t} for t in ir["lists"].get("Genres", [])]
        return ir["lists"].get(name, [])

    def ir_is_fav(self, s):
        return any(f["id"] == s.get("id") for f in self.ir_favs)

    def ir_toggle_fav(self, s):
        if not s or s.get("genre"):
            return
        if self.ir_is_fav(s):
            self.ir_favs = [f for f in self.ir_favs if f["id"] != s["id"]]
            self.flash("Uit favorieten", s["name"], seconds=2)
        else:
            self.ir_favs.append({k: s[k] for k in ("id", "name", "url", "logo", "tags", "country", "state",
                                                   "bitrate", "codec")})
            self.flash("Favoriet", s["name"], color=self.painter_accent(), seconds=2)
        self._save_state()

    def key_iradio(self, key):
        from .keyboards import at as kbd_at, move as kbd_move
        ir = self.ir
        if ir["kbd"]:
            rows = self.kbd_rows("youtube")
            ir["ky"] = min(ir["ky"], len(rows) - 1)
            if key in ("UP", "DOWN", "LEFT", "RIGHT"):
                ir["typed"] = False
                ir["kx"], ir["ky"] = kbd_move(rows, ir["kx"], ir["ky"], key)
            elif key == "OK":
                k = kbd_at(rows, ir["kx"], ir["ky"])
                if k == "SPATIE":
                    ir["query"] += " "
                elif k == "←":
                    ir["query"] = ir["query"][:-1]
                elif k == "WIS":
                    ir["query"] = ""
                elif k == "ZOEK":
                    self.ir_search()
                else:
                    ir["query"] = (ir["query"] + k.lower())[:40]
            elif key.isdigit():
                ir["query"] += key
            elif key == "BACK":
                ir["kbd"] = False
                if not ir["lists"].get("Zoeken"):
                    self.ir_tab(0 if self.ir_favs else 1)
            return
        items = self.ir_items()
        n = len(items)
        if key in ("CHUP", "CHDN"):
            self.ir_tab((ir["tab"] + (1 if key == "CHDN" else -1)) % len(IR_TABS))
            return
        if key == "LEFT":
            if ir["sel"] % IR_COLS == 0:
                self.ir_tab((ir["tab"] - 1) % len(IR_TABS))
                return
            ir["sel"] -= 1
        elif key == "RIGHT":
            if ir["sel"] % IR_COLS == IR_COLS - 1 or ir["sel"] >= n - 1:
                self.ir_tab((ir["tab"] + 1) % len(IR_TABS))
                return
            ir["sel"] += 1
        elif key == "UP":
            if ir["sel"] >= IR_COLS:
                ir["sel"] -= IR_COLS
        elif key == "DOWN":
            if ir["sel"] + IR_COLS < n:
                ir["sel"] += IR_COLS
            elif n and ir["sel"] // IR_COLS < (n - 1) // IR_COLS:
                ir["sel"] = n - 1
        elif key == "OK":
            if IR_TABS[ir["tab"]] == "Zoeken" and not n:
                ir["kbd"] = True
            elif n:
                s = items[ir["sel"]]
                if s.get("genre"):
                    ir.update(genre=s["tag"], sel=0, top=0)
                    if "genre:" + s["tag"] not in ir["lists"]:
                        tag = s["tag"]
                        self.ir_load("genre:" + tag, lambda: self.rb.stations("tag", tag))
                else:
                    self.ir_start(s, items)
                    return
        elif key in ("FAV", "GREEN") and n:
            self.ir_toggle_fav(items[ir["sel"]])
        elif key in ("SEARCH", "BLUE"):
            ir.update(tab=IR_TABS.index("Zoeken"), kbd=True)
        elif key in ("FF", "PLAYPAUSE") and self.ir_play:
            self.close_overlay()                       # naar het nu-speelt-scherm
            return
        elif key == "BACK":
            if ir["genre"]:
                ir.update(genre=None, sel=0, top=0)
            else:
                self.close_overlay()
                if not self.ir_on:
                    self.open_apps()
            return
        ir["sel"] = max(0, min(ir["sel"], max(0, len(self.ir_items()) - 1)))
        row = ir["sel"] // IR_COLS
        if row < ir["top"]:
            ir["top"] = row
        elif row >= ir["top"] + IR_ROWS:
            ir["top"] = row - IR_ROWS + 1

    def ir_raw(self, name):
        from .keys import TYPE_KEYS
        if self.overlay != "iradio" or not self.ir["kbd"]:
            return False
        if name == "KEY_BACKSPACE":
            self.ir["query"] = self.ir["query"][:-1]
            return True
        if name in ("KEY_ENTER", "KEY_KPENTER") and self.ir.get("typed"):
            self.ir_search()
            return True
        if name in TYPE_KEYS:
            self.ir["typed"] = True
            self.ir["query"] = (self.ir["query"] + TYPE_KEYS[name].lower())[:40]
            return True
        return False

    def ir_search(self):
        q = self.ir["query"].strip()
        if len(q) < 2:
            return
        self.ir.update(kbd=False, sel=0, top=0)
        self.ir_load("Zoeken", lambda: self.rb.stations("search", q))

    # -- afspelen --
    def ir_start(self, s, context=None):
        if self.sp_on:
            self.spotify_leave(resume_tv=False)
        if self.ap_on:
            self.airplay_leave(resume_tv=False)
        if self.rec_play:
            self.stop_recording_playback(reopen=False)
        if self.ttx:
            self.stop_teletext()
        self.ir_play = s
        self.ir_context = [x for x in (context or []) if not x.get("genre")] or [s]
        self.ir_on = True
        self.ir_fail = 0
        self.ir_last = s
        self.svc = "radio"
        self.playing_meta = ""
        self.dls = None
        self.close_overlay()
        self.mg = None
        self.reset_playback()
        self.player.set("pause", False)
        self.player.play(s["url"])
        self.tune_time = self.last_progress = time.time()
        threading.Thread(target=self.rb.click, args=(s["id"],), daemon=True).start()
        self._save_state()
        self.dirty = True

    def ir_zap(self, step):
        ctx = self.ir_context or self.ir_favs
        if not ctx:
            return
        idx = next((i for i, x in enumerate(ctx) if x["id"] == self.ir_play["id"]), -1)
        self.ir_start(ctx[(idx + step) % len(ctx)], ctx)

    def ir_stop(self):
        self.ir_on = False
        self.dirty = True

    def on_ir_end_file(self):
        """Stream weggevallen: twee keer opnieuw proberen, daarna melden."""
        self.ir_fail += 1
        if self.ir_fail <= 2:
            self.retry_ir_at = time.time() + 3
        else:
            self.flash("Zender niet bereikbaar", self.ir_play["name"] if self.ir_play else "", seconds=4)

    def ir_tick(self, t):
        at = getattr(self, "retry_ir_at", None)
        if at and t >= at and self.ir_on:
            self.retry_ir_at = None
            self.player.play(self.ir_play["url"])

    def key_ir_playing(self, key):
        if key in ("UP", "CHUP"):
            self.ir_zap(1)
        elif key in ("DOWN", "CHDN"):
            self.ir_zap(-1)
        elif key in ("OK", "LIST", "BACK"):
            self.open_iradio()
        elif key in ("FAV", "GREEN"):
            self.ir_toggle_fav(self.ir_play)
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        elif key in ("TV", "RADIO", "TVRADIO"):
            self.ir_stop()
            self.switch_svc("radio" if key == "RADIO" else "tv")
        elif key in ("HOME", "GUIDE", "MENU", "APPS", "RECORDINGS", "OPTIONS"):
            if key == "GUIDE":
                self.ir_stop()
                self.switch_svc("tv")
            self.on_key(key)
        elif key.isdigit():
            self.ir_stop()
            self.key_digit(key)
        self.dirty = True

    def handle_iradio(self, kind, data):
        if kind == "ir-list":
            key, items = data
            self.ir["lists"][key] = items
            self.ir["busy"] = ""
            self.ir["error"] = ""
        elif kind == "ir-list-error":
            self.ir["busy"] = ""
            self.ir["error"] = "Lukt niet: " + str(data)[:90]
        elif kind == "ir-logo":
            pass
        else:
            return False
        self.dirty = True
        return True

    # -- beeldmodellen --
    def _vm_iradio(self):
        ir = self.ir
        items = self.ir_items()
        top = ir["top"]
        cards = []
        for i, s in enumerate(items[top * IR_COLS:(top + IR_ROWS) * IR_COLS], start=top * IR_COLS):
            if s.get("genre"):
                cards.append({"name": s["name"], "sub": f"{s['count']} zenders", "br": "", "logo": None,
                              "genre": True, "fav": False, "sel": i == ir["sel"] and not ir["kbd"]})
                continue
            sub = " · ".join(x for x in ([GENRES_NL.get(s["tags"][0], s["tags"][0].capitalize())]
                                          if s.get("tags") else []) + [s.get("state") or s.get("country") or ""] if x)
            logo = self.ir_logo_key(s)
            ready = bool(logo and self.icons and self.icons.get(logo, 160, 100) is not None)
            cards.append({"name": s["name"], "sub": sub, "br": f"{s['bitrate']}k" if s.get("bitrate") else "",
                          "logo": logo if ready else None, "genre": False, "fav": self.ir_is_fav(s),
                          "sel": i == ir["sel"] and not ir["kbd"],
                          "playing": bool(self.ir_on and self.ir_play and s["id"] == self.ir_play["id"])})
        tab = IR_TABS[ir["tab"]]
        empty = {"Favorieten": "Nog geen favorieten. Druk op groen bij een zender om hem toe te voegen.",
                 "Zoeken": "Druk op OK om te zoeken.", "Nederland": "Geen zenders.", "Populair": "Geen zenders.",
                 "Genres": "Geen genres."}[tab]
        title = "Internetradio"
        if tab == "Genres" and ir["genre"]:
            title += " · " + GENRES_NL.get(ir["genre"], ir["genre"])
        now = None
        if self.ir_on and self.ir_play:
            song = self.playing_meta
            now = {"name": self.ir_play["name"], "logo": self.ir_logo_key(self.ir_play), "text": song}
        return {"title": title, "tabs": IR_TABS, "tab": ir["tab"], "cards": cards, "busy": ir["busy"],
                "error": ir["error"], "empty": empty, "count": len(items), "kbd": ir["kbd"], "query": ir["query"],
                "keyboard": self.kbd_rows("youtube"), "kx": ir["kx"], "ky": ir["ky"], "now": now}

    def _vm_ir_playing(self, t):
        from .radio import split_song
        s = self.ir_play
        song = split_song(self.playing_meta)
        logo = self.ir_logo_key(s)
        cover = self.covers.ready(*song) if song and self.covers else None
        ctx = self.ir_context or [s]
        idx = next((i for i, x in enumerate(ctx) if x["id"] == s["id"]), 0)
        strip = []
        if len(ctx) > 1:
            span = min(3, (len(ctx) - 1) // 2)
            for off in range(-span, span + 1):
                c = ctx[(idx + off) % len(ctx)]
                strip.append({"uuid": self.ir_logo_key(c), "name": c["name"], "cur": off == 0})
        hist = [(time.strftime("%H:%M", time.localtime(ts)), f"{a} – {ti}")
                for ts, (a, ti) in self.radio_hist.get("ir:" + s["id"], []) if not song or (a, ti) != song][:3]
        bits = [GENRES_NL.get(x, x.capitalize()) for x in s.get("tags", [])[:2]]
        if s.get("bitrate"):
            bits.append(f"{s['bitrate']} kbit/s {s.get('codec', '')}".strip())
        dls = self.dls_text()
        return {"uuid": logo, "num": "", "name": s["name"], "now": None, "next": None,
                "playing": "" if song else (self.playing_meta or ""), "song": song, "cover": cover,
                "strip": strip, "history": hist, "source": "internet", "subtitle": " · ".join(bits),
                "dls": dls, "internet": True, "fav": self.ir_is_fav(s)}
