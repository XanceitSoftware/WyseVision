"""Apps: het Apps-scherm en de YouTube-app.

YouTube werkt via yt-dlp (met QuickJS als JavaScript-runtime) en mpv:
- zoeken: yt-dlp "ytsearch"
- gevolgde kanalen: de RSS-feeds van YouTube (licht en snel)
- afspelen: mpv met zijn ingebouwde yt-dlp-koppeling, in H.264 zodat de
  Wyse de video in hardware decodeert.
Er is geen Google-account nodig; gevolgde kanalen en "verder kijken"
worden alleen op de Wyse bewaard.
"""
import io
import json
import os
import queue
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import requests
from PIL import Image

from .keyboards import at as kbd_at, move as kbd_move

YTDLP = "/opt/wysevision-ytdlp/bin/yt-dlp"
YTPY = "/opt/wysevision-ytdlp/bin/python"
DENO = "/opt/wysevision-ytdlp/deno"
RESOLVER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "ytresolver.py")
QJS = next((p for p in ("/usr/bin/qjs", "/usr/bin/quickjs", "/usr/local/bin/qjs") if os.path.exists(p)), "/usr/bin/qjs")
RESOLVED_TTL = 4 * 3600            # adressen van YouTube verlopen na ca. 6 uur
PREFETCH_AFTER = 0.8               # zolang op een video staan voordat hij alvast wordt opgezocht


def js_runtime():
    """Deno is veel sneller dan QuickJS (JIT); QuickJS blijft reserve als Deno hier niet draait."""
    if os.path.exists(DENO) and os.access(DENO, os.X_OK):
        return f"deno:{DENO}"
    return f"quickjs:{QJS}"


def yt_format(height=1080):
    h = int(height)
    return (f"bestvideo[vcodec^=avc1][height<={h}][fps<=30]+bestaudio[acodec^=mp4a]/"
            f"bestvideo[vcodec^=avc1][height<={h}]+bestaudio/best[vcodec^=avc1][height<={h}]/"
            f"best[height<={h}]/best")


def mpv_quote(v):
    """Waarde voor een mpv-optielijst, veilig voor komma's en =-tekens."""
    v = str(v)
    return f"%{len(v.encode())}%{v}"


class Resolver:
    """Houdt één yt-dlp warm (tools/ytresolver.py) en stuurt antwoorden als ("yt-resolved", ...) door."""

    def __init__(self, events, fmt):
        self.events, self.fmt = events, fmt
        self.proc = None
        self.lock = threading.Lock()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.alive() or not (os.path.exists(YTPY) and os.path.exists(RESOLVER)):
            return self.alive()
        os.makedirs(os.path.expanduser("~/.cache/tvclient"), exist_ok=True)
        log = open(os.path.expanduser("~/.cache/tvclient/ytresolver.log"), "ab")
        self.proc = subprocess.Popen([YTPY, RESOLVER, js_runtime(), self.fmt], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        return True

    def _read(self, proc):
        for line in proc.stdout:
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if not data.get("ready"):
                self.events.put(("yt-resolved", data))
        self.events.put(("yt-resolver-gone", None))

    def ask(self, vid):
        with self.lock:
            if not self.start():
                return False
            try:
                self.proc.stdin.write(json.dumps({"id": vid, "url": f"https://www.youtube.com/watch?v={vid}"}) + "\n")
                self.proc.stdin.flush()
                return True
            except (BrokenPipeError, OSError):
                self.proc = None
                return False

    def stop(self):
        if self.alive():
            self.proc.terminate()
        self.proc = None
APPS = [("youtube", "YouTube", "PLAY", "Video's zoeken en kanalen volgen"),
        ("iradio", "Internetradio", "RADIO", "Duizenden zenders van over de hele wereld"),
        ("twitch", "Twitch", "PLAY", "Live streams van kanalen die je volgt, met chat"),
        ("jellyfin", "Jellyfin", "PLAY", "Films en series van je eigen Jellyfin-server"),
        ("cd", "Cd-speler", "RADIO", "Audio-cd's afspelen met een USB-cd-speler")]
YT_TABS = ["Gevolgd", "Verder kijken", "Zoeken", "Kanalen"]
YT_COLS, YT_ROWS = 4, 2


def ytdlp_available():
    return os.path.exists(YTDLP)


def ago(ts, now=None):
    if not ts:
        return ""
    d = (now or time.time()) - ts
    if d < 3600:
        return f"{max(1, int(d // 60))} min geleden"
    if d < 86400:
        return f"{int(d // 3600)} uur geleden"
    if d < 86400 * 30:
        n = int(d // 86400)
        return f"{n} dag{'en' if n > 1 else ''} geleden"
    if d < 86400 * 365:
        n = int(d // (86400 * 30))
        return f"{n} maand{'en' if n > 1 else ''} geleden"
    n = int(d // (86400 * 365))
    return f"{n} jaar geleden"


def hms(sec):
    if not sec:
        return ""
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# -- gegevens ophalen -----------------------------------------------------------
def yt_search(query, limit=24):
    cmd = [YTDLP, "--flat-playlist", "-J", "--no-warnings", "--ignore-config",
           "--js-runtimes", js_runtime(), f"ytsearch{limit}:{query}"]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or "zoeken mislukt").strip().splitlines()[-1][:120])
    data = json.loads(out.stdout)
    vids = []
    for e in data.get("entries") or []:
        if not e or not e.get("id") or e.get("ie_key", "Youtube") not in ("Youtube", None):
            continue
        vids.append({"id": e["id"], "title": e.get("title") or "Video",
                     "channel": e.get("channel") or e.get("uploader") or "",
                     "channel_id": e.get("channel_id") or "",
                     "duration": e.get("duration"), "published": e.get("timestamp"),
                     "views": e.get("view_count")})
    return vids


def yt_feed(channel_id):
    """Laatste video's van een kanaal via de openbare RSS-feed."""
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "media": "http://search.yahoo.com/mrss/"}
    root = ET.fromstring(r.content)
    name = root.findtext("a:title", "", ns)
    vids = []
    for e in root.findall("a:entry", ns):
        vid = e.findtext("yt:videoId", "", ns)
        if not vid:
            continue
        pub = e.findtext("a:published", "", ns)
        try:
            ts = datetime.fromisoformat(pub.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
        except ValueError:
            ts = None
        views = None
        stats = e.find("media:group/media:community/media:statistics", ns)
        if stats is not None and stats.get("views", "").isdigit():
            views = int(stats.get("views"))
        vids.append({"id": vid, "title": e.findtext("a:title", "Video", ns),
                     "channel": e.findtext("a:author/a:name", name, ns), "channel_id": channel_id,
                     "duration": None, "published": ts, "views": views})
    return name, vids


class Thumbs:
    """Miniaturen van YouTube-video's: ophalen, bewaren en passend maken."""

    def __init__(self, cache_dir, events):
        self.dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.events = events
        self.mem, self.fitted, self.busy = {}, {}, set()
        self.todo = queue.Queue()
        for _ in range(2):
            threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        while True:
            vid = self.todo.get()
            try:
                r = requests.get(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg", timeout=10)
                r.raise_for_status()
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                img.save(os.path.join(self.dir, vid + ".jpg"), quality=85)
                self.events.put(("thumb", vid))
            except Exception:
                self.mem[vid] = None
            finally:
                self.busy.discard(vid)

    def _load(self, vid):
        if vid in self.mem:
            return self.mem[vid]
        path = os.path.join(self.dir, vid + ".jpg")
        if os.path.exists(path):
            try:
                self.mem[vid] = Image.open(path).convert("RGBA")
                if len(self.mem) > 300:
                    self.mem.pop(next(iter(self.mem)))
                return self.mem[vid]
            except OSError:
                os.unlink(path)
        if vid not in self.busy:
            self.busy.add(vid)
            self.todo.put(vid)
        return None

    def ready(self, vid):
        """Is de miniatuur er al? Zo niet, dan wordt hij opgehaald."""
        if not vid:
            return False
        if self.mem.get(vid) is not None or os.path.exists(os.path.join(self.dir, vid + ".jpg")):
            return True
        if vid not in self.busy and vid not in self.mem:
            self.busy.add(vid)
            self.todo.put(vid)
        return False

    def get(self, vid, w, h):
        key = (vid, w, h)
        if key in self.fitted:
            return self.fitted[key]
        img = self._load(vid)
        if img is None:
            return None
        out = img.resize((w, h), Image.LANCZOS)
        if len(self.fitted) > 200:
            self.fitted.pop(next(iter(self.fitted)))
        self.fitted[key] = out
        return out

    def prune(self, keep=1500):
        """Oude miniaturen opruimen zodat de eMMC niet volloopt."""
        try:
            files = sorted((os.path.getmtime(os.path.join(self.dir, f)), f) for f in os.listdir(self.dir))
            for _, f in files[:-keep]:
                os.unlink(os.path.join(self.dir, f))
        except OSError:
            pass


# == mixin ======================================================================
class AppsMixin:
    def _init_apps(self, saved):
        self.apps_sel = 0
        self.yt_follow = saved.get("yt_follow", {})          # channel_id -> naam
        self.yt_history = saved.get("yt_history", [])        # laatst bekeken video's
        self.yt = {"tab": 0, "sel": 0, "top": 0, "lists": {}, "busy": "", "query": "",
                   "kbd": False, "kx": 0, "ky": 1, "channel": None, "error": "", "confirm": None}
        self.thumbs = None
        self.yt_res = {}            # video-id -> (tijd, adressen)
        self.yt_pending = None      # video-id waar de resolver nu mee bezig is
        self.yt_want = None         # video die moet starten zodra hij klaar is
        self.yt_queue = None        # volgende om alvast op te zoeken
        self.yt_sel_at = (None, 0.0)
        self.resolver = None

    def _apps_state(self):
        return {"yt_follow": self.yt_follow, "yt_history": self.yt_history[:60]}

    # -- Apps-scherm --
    def open_apps(self):
        self.close_overlay()
        self.overlay = "apps"

    def key_apps(self, key):
        n = len(APPS)
        if key in ("LEFT", "UP"):
            self.apps_sel = (self.apps_sel - 1) % n
        elif key in ("RIGHT", "DOWN"):
            self.apps_sel = (self.apps_sel + 1) % n
        elif key == "OK":
            if APPS[self.apps_sel][0] == "youtube":
                self.open_youtube()
            elif APPS[self.apps_sel][0] == "iradio":
                self.open_iradio()
            elif APPS[self.apps_sel][0] == "twitch":
                self.open_twitch()
            elif APPS[self.apps_sel][0] == "jellyfin":
                self.open_jellyfin()
            elif APPS[self.apps_sel][0] == "cd":
                self.open_cd()
        elif key in ("BACK", "HOME"):
            self.close_overlay()
            if key == "BACK":
                self.open_home()

    def _vm_apps(self):
        return {"apps": [(label, icon, desc) for _, label, icon, desc in APPS], "sel": self.apps_sel}

    # -- YouTube --
    def open_youtube(self):
        self.close_overlay()
        self.overlay = "youtube"
        if not ytdlp_available():
            self.yt["error"] = "yt-dlp is nog niet geïnstalleerd. Werk Wysevision bij via Instellingen → Updates."
        else:
            self.yt["error"] = ""
        if self.thumbs is None:
            self.thumbs = Thumbs(os.path.expanduser("~/.cache/tvclient/youtube"), self.events)
            self.thumbs.prune()
            if self.painter is not None:
                self.painter.thumbs = self.thumbs
        tab = 0 if self.yt_follow else (1 if self.yt_history else 2)
        self.yt_tab(tab)

    def yt_tab(self, tab):
        y = self.yt
        y.update(tab=tab, sel=0, top=0, channel=None, confirm=None)
        name = YT_TABS[tab]
        if name == "Gevolgd":
            self.yt_load_follow()
        elif name == "Zoeken" and not y["lists"].get("Zoeken"):
            y["kbd"] = True

    def yt_load_follow(self):
        if not self.yt_follow:
            self.yt["lists"]["Gevolgd"] = []
            return
        self.yt["busy"] = "Nieuwste video's ophalen…"
        ids = list(self.yt_follow)

        def work():
            vids = []
            for cid in ids:
                try:
                    _, v = yt_feed(cid)
                    vids += v[:8]
                except Exception:
                    pass
            vids.sort(key=lambda v: v.get("published") or 0, reverse=True)
            return "Gevolgd", vids[:64]
        self._bg(work, "yt-list")

    def yt_items(self):
        y = self.yt
        name = YT_TABS[y["tab"]]
        if name == "Verder kijken":
            return self.yt_history
        if name == "Kanalen":
            if y["channel"]:
                return y["lists"].get("kanaal:" + y["channel"], [])
            return [{"id": "", "channel_id": cid, "title": nm, "channel": "Kanaal", "is_channel": True}
                    for cid, nm in sorted(self.yt_follow.items(), key=lambda kv: kv[1].lower())]
        return y["lists"].get(name, [])

    # -- opzoeken van de echte video-adressen (warm en alvast) --
    def yt_resolver(self):
        fmt = yt_format(self.settings["yt_quality"])
        if self.resolver is None or self.resolver.fmt != fmt:
            if self.resolver:
                self.resolver.stop()
            self.resolver = Resolver(self.events, fmt)
            self.yt_res.clear()
        return self.resolver

    def yt_fresh(self, vid):
        hit = self.yt_res.get(vid)
        return hit[1] if hit and time.time() - hit[0] < RESOLVED_TTL else None

    def yt_request(self, vid, urgent=False):
        if not vid or self.yt_fresh(vid):
            return
        if self.yt_pending:                       # één tegelijk; de rest wacht
            if urgent or vid != self.yt_pending:
                self.yt_queue = vid if vid != self.yt_pending else self.yt_queue
            return
        if self.yt_resolver().ask(vid):
            self.yt_pending = vid

    def yt_tick(self, t):
        if self.overlay != "youtube" or not ytdlp_available() or self.yt["kbd"]:
            return
        items = self.yt_items()
        if not items or self.yt["sel"] >= len(items):
            return
        vid = items[self.yt["sel"]].get("id")
        if vid != self.yt_sel_at[0]:
            self.yt_sel_at = (vid, t)
            return
        if t - self.yt_sel_at[1] >= PREFETCH_AFTER and not self.yt_fresh(vid) and vid != self.yt_pending:
            self.yt_request(vid)

    def handle_yt_resolved(self, data):
        vid = data.get("id")
        if vid == self.yt_pending:
            self.yt_pending = None
        if data.get("ok"):
            self.yt_res[vid] = (time.time(), data)
            if len(self.yt_res) > 60:
                self.yt_res.pop(next(iter(self.yt_res)))
        if self.yt_want and self.yt_want["id"] == vid:
            v, self.yt_want = self.yt_want, None
            self.yt_start(v, data if data.get("ok") else None)
        if self.yt_queue and not self.yt_pending:
            nxt, self.yt_queue = self.yt_queue, None
            self.yt_request(nxt)

    def yt_play(self, v):
        if not ytdlp_available():
            self.flash("YouTube is nog niet klaar", "Werk Wysevision bij via Instellingen → Updates")
            return
        self.yt_history = [v] + [h for h in self.yt_history if h["id"] != v["id"]]
        self._save_state()
        ready = self.yt_fresh(v["id"])
        if ready:
            self.yt_start(v, ready)
            return
        self.flash("Video wordt geladen…", v["title"], color=self.painter_accent(), seconds=20)
        self.yt_want = v
        if self.yt_pending != v["id"]:
            if self.yt_pending:
                self.yt_queue = v["id"]
            else:
                self.yt_request(v["id"], urgent=True)
                if self.yt_pending != v["id"]:          # resolver niet beschikbaar: de oude weg via mpv
                    self.yt_want = None
                    self.yt_start(v, None)

    def yt_start(self, v, res):
        url = f"https://www.youtube.com/watch?v={v['id']}"
        rec = {"uuid": "yt:" + v["id"], "title": v["title"], "duration": v.get("duration") or 0,
               "play_url": url, "return_to": "youtube", "kind": "youtube"}
        if res:
            opts = ["cache-pause-initial=no", "force-media-title=" + mpv_quote(v["title"])]
            if res.get("audio"):
                opts.append("audio-files-append=" + mpv_quote(res["audio"]))
            if res.get("ua"):
                opts.append("user-agent=" + mpv_quote(res["ua"]))
            rec.update(play_url=res["video"], mpv_opts=",".join(opts))
            if res.get("duration"):
                rec["duration"] = res["duration"]
        self.toast = None
        self.play_recording(rec)

    def yt_toggle_follow(self, v):
        cid = v.get("channel_id")
        if not cid:
            self.flash("Kanaal onbekend", "Dit kanaal kan niet gevolgd worden", seconds=2.5)
            return
        if cid in self.yt_follow:
            name = self.yt_follow.pop(cid)
            self.flash("Niet meer gevolgd", name, seconds=2.5)
        else:
            self.yt_follow[cid] = v.get("channel") or v.get("title") or "Kanaal"
            self.flash("Kanaal gevolgd", self.yt_follow[cid], color=self.painter_accent(), seconds=2.5)
        self._save_state()

    def yt_run_search(self):
        q = self.yt["query"].strip()
        if len(q) < 2:
            return
        self.yt["kbd"] = False
        self.yt["busy"] = f"Zoeken naar ‘{q}’…"
        self.yt["sel"] = self.yt["top"] = 0
        self._bg(lambda: ("Zoeken", yt_search(q)), "yt-list")

    def yt_raw(self, name):
        """Typen op een echt toetsenbord in het YouTube-zoekveld."""
        from .keys import TYPE_KEYS
        if self.overlay != "youtube" or not self.yt["kbd"]:
            return False
        if name == "KEY_BACKSPACE":
            self.yt["query"] = self.yt["query"][:-1]
            return True
        if name in ("KEY_ENTER", "KEY_KPENTER") and self.yt.get("typed"):
            self.yt_run_search()
            return True
        if name in TYPE_KEYS:
            self.yt["typed"] = True
            self.yt["query"] = (self.yt["query"] + TYPE_KEYS[name].lower())[:60]
            return True
        return False

    def key_youtube(self, key):
        y = self.yt
        if y["kbd"]:
            rows = self.kbd_rows("youtube")
            y["ky"] = min(y["ky"], len(rows) - 1)
            if key in ("UP", "DOWN", "LEFT", "RIGHT"):
                y["typed"] = False
                y["kx"], y["ky"] = kbd_move(rows, y["kx"], y["ky"], key)
            elif key == "OK":
                k = kbd_at(rows, y["kx"], y["ky"])
                if k == "SPATIE":
                    y["query"] += " "
                elif k == "←":
                    y["query"] = y["query"][:-1]
                elif k == "WIS":
                    y["query"] = ""
                elif k == "ZOEK":
                    self.yt_run_search()
                else:
                    y["query"] = (y["query"] + k.lower())[:60]
            elif key.isdigit():
                y["query"] += key
            elif key == "BACK":
                y["kbd"] = False
                if not y["lists"].get("Zoeken"):
                    self.yt_tab(0 if self.yt_follow else 1)
            return
        items = self.yt_items()
        n = len(items)
        if key in ("CHUP", "CHDN"):
            self.yt_tab((y["tab"] + (1 if key == "CHDN" else -1)) % len(YT_TABS))
            return
        if key == "LEFT":
            if y["sel"] % YT_COLS == 0:
                self.yt_tab((y["tab"] - 1) % len(YT_TABS))
            else:
                y["sel"] -= 1
        elif key == "RIGHT":
            if y["sel"] % YT_COLS == YT_COLS - 1 or y["sel"] == n - 1 or not n:
                self.yt_tab((y["tab"] + 1) % len(YT_TABS))
            else:
                y["sel"] += 1
        elif key == "UP":
            if y["sel"] >= YT_COLS:
                y["sel"] -= YT_COLS
        elif key == "DOWN":
            if y["sel"] + YT_COLS < n:
                y["sel"] += YT_COLS
            elif n and y["sel"] // YT_COLS < (n - 1) // YT_COLS:
                y["sel"] = n - 1
        elif key == "OK":
            if YT_TABS[y["tab"]] == "Zoeken" and not n:
                y["kbd"] = True
            elif n:
                v = items[y["sel"]]
                if v.get("is_channel"):
                    self.yt_open_channel(v["channel_id"], v["title"])
                else:
                    self.yt_play(v)
        elif key in ("SEARCH", "BLUE"):
            y["tab"] = YT_TABS.index("Zoeken")
            y["kbd"] = True
        elif key in ("FAV", "REMIND") and n:
            self.yt_toggle_follow(items[y["sel"]])
        elif key in ("REC", "DELETE") and n:
            v = items[y["sel"]]
            tab = YT_TABS[y["tab"]]
            if tab == "Verder kijken":
                self.yt_history = [h for h in self.yt_history if h["id"] != v["id"]]
                self.resume.pop("yt:" + v["id"], None)
                self._save_state()
            elif tab == "Kanalen" and v.get("is_channel"):
                self.yt_toggle_follow({"channel_id": v["channel_id"], "channel": v["title"]})
        elif key == "BACK":
            if y["channel"]:
                y.update(channel=None, sel=0, top=0)
            else:
                self.close_overlay()
                self.open_apps()
            return
        y["sel"] = max(0, min(y["sel"], max(0, len(self.yt_items()) - 1)))
        row = y["sel"] // YT_COLS
        if row < y["top"]:
            y["top"] = row
        elif row >= y["top"] + YT_ROWS:
            y["top"] = row - YT_ROWS + 1

    def yt_open_channel(self, cid, name):
        y = self.yt
        y.update(channel=cid, sel=0, top=0, busy=f"Video's van {name} ophalen…")
        self._bg(lambda: ("kanaal:" + cid, yt_feed(cid)[1]), "yt-list")

    def handle_apps(self, kind, data):
        if kind == "yt-list":
            name, vids = data
            self.yt["lists"][name] = vids
            self.yt["busy"] = ""
            self.yt["error"] = ""
            self.dirty = True
        elif kind == "yt-list-error":
            self.yt["busy"] = ""
            self.yt["error"] = "Lukt niet: " + str(data)[:90]
            self.dirty = True
        elif kind == "yt-resolved":
            self.handle_yt_resolved(data)
        elif kind == "yt-resolver-gone":
            self.resolver = None
            self.yt_pending = None
            if self.yt_want:                             # resolver viel om: dan toch maar de oude weg
                v, self.yt_want = self.yt_want, None
                self.yt_start(v, None)
        elif kind == "thumb":
            if self.overlay == "youtube":
                self.dirty = True
        else:
            return False
        return True

    def _vm_youtube(self, t):
        y = self.yt
        items = self.yt_items()
        top = y["top"]
        cards = []
        for i, v in enumerate(items[top * YT_COLS:(top + YT_ROWS) * YT_COLS], start=top * YT_COLS):
            meta = []
            if v.get("is_channel"):
                meta.append("Gevolgd kanaal")
            else:
                if v.get("channel"):
                    meta.append(v["channel"])
                if v.get("published"):
                    meta.append(ago(v["published"], t))
            pos = self.resume.get("yt:" + v.get("id", ""))
            pct = (pos / v["duration"]) if pos and v.get("duration") else None
            cards.append({"id": v.get("id", ""), "thumb": bool(self.thumbs and self.thumbs.ready(v.get("id", ""))), "title": v.get("title", ""), "meta": " · ".join(meta),
                          "duration": hms(v.get("duration")), "sel": i == y["sel"] and not y["kbd"],
                          "channel": bool(v.get("is_channel")), "pct": pct,
                          "followed": v.get("channel_id") in self.yt_follow})
        tab = YT_TABS[y["tab"]]
        empty = {"Gevolgd": "Nog geen kanalen gevolgd. Zoek een video en druk op groen (of F) om het kanaal te volgen.",
                 "Verder kijken": "Nog niets bekeken.",
                 "Zoeken": "Druk op OK om te zoeken.",
                 "Kanalen": "Nog geen kanalen gevolgd."}[tab]
        title = "YouTube"
        if tab == "Kanalen" and y["channel"]:
            title = "YouTube · " + self.yt_follow.get(y["channel"], "Kanaal")
        hint = "OK  afspelen   ·   ● groen  kanaal volgen   ·   ◀ ▶  tabblad   ·   Terug  apps"
        if tab == "Verder kijken":
            hint = "OK  verder kijken   ·   ● rood  uit de lijst   ·   ● groen  kanaal volgen"
        if tab == "Kanalen" and not y["channel"]:
            hint = "OK  video's van dit kanaal   ·   ● rood  niet meer volgen"
        return {"title": title, "tabs": YT_TABS, "tab": y["tab"], "cards": cards, "busy": y["busy"],
                "error": y["error"], "empty": empty, "count": len(items), "sel": y["sel"],
                "kbd": y["kbd"], "query": y["query"], "keyboard": self.kbd_rows("youtube"), "kx": y["kx"], "ky": y["ky"],
                "hint": hint}
