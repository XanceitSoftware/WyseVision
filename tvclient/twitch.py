"""Twitch-app: gevolgde kanalen, live kijken met de chat ernaast.

Zonder Twitch-sleutel: gevolgde kanalen (live-status en afspelen via yt-dlp, tools/twitchtool.py).
Met een eigen sleutel van dev.twitch.tv (client-ID + geheim in /var/lib/tvclient/twitch/sleutel.json)
werken ook Populair, Categorieën en zoeken in heel Twitch, via de officiële Helix-API.
De chat wordt anoniem meegelezen (IRC, geen account nodig).
"""
import json
import os
import re
import socket
import ssl
import subprocess
import unicodedata
import threading
import time

import requests

from .apps import YTPY, ytdlp_available

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(HERE, "tools", "twitchtool.py")
KEYFILE = os.environ.get("TVCLIENT_TWITCH_KEY", "/var/lib/tvclient/twitch/sleutel.json")
TW_TABS = ["Gevolgd", "Populair", "Categorieën", "Zoeken"]
TW_COLS = 4
LIVE_EVERY = 300            # gevolgde kanalen op de achtergrond controleren (s)
CHAT_KEEP = 40
LOGIN_RE = re.compile(r"^[a-z0-9_]{3,25}$")
CHAT_COLORS = [(255, 120, 120), (120, 200, 255), (160, 255, 140), (255, 200, 90), (255, 140, 220),
               (130, 230, 210), (200, 170, 255), (255, 170, 120)]


def clean(text):
    """Emoji en andere tekens die het menulettertype niet heeft, weglaten."""
    out = []
    for ch in text or "":
        if ord(ch) > 0xFFFF or unicodedata.category(ch) in ("So", "Cs", "Co", "Cn") and ord(ch) > 0x2600:
            continue
        out.append(ch)
    return re.sub(r"\s{2,}", " ", "".join(out)).strip()


def login_of(text):
    """'https://twitch.tv/Naam' of 'Naam' -> 'naam' (of None)."""
    t = (text or "").strip().lower()
    t = re.sub(r"^https?://(www\.|m\.)?twitch\.tv/", "", t).split("/")[0].lstrip("@")
    return t if LOGIN_RE.match(t) else None


def kfmt(n):
    n = int(n or 0)
    if n >= 10000:
        return f"{n / 1000:.0f}k"
    if n >= 1000:
        return f"{n / 1000:.1f}k".replace(".", ",")
    return str(n)


def since(ts, now=None):
    if not ts:
        return ""
    m = int(((now or time.time()) - ts) // 60)
    return f"{m // 60} u {m % 60} min" if m >= 60 else f"{max(1, m)} min"


# -- yt-dlp-hulp ---------------------------------------------------------------
class Tool:
    """Houdt tools/twitchtool.py warm; antwoorden komen als ("tw", data) binnen."""

    def __init__(self, events):
        self.events = events
        self.proc = None
        self.lock = threading.Lock()
        self.n = 0

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self):
        if self.alive() or not (os.path.exists(YTPY) and os.path.exists(TOOL)):
            return self.alive()
        os.makedirs(os.path.expanduser("~/.cache/tvclient"), exist_ok=True)
        log = open(os.path.expanduser("~/.cache/tvclient/twitchtool.log"), "ab")
        self.proc = subprocess.Popen([YTPY, TOOL], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                                     text=True, bufsize=1)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        return True

    def _read(self, proc):
        for line in proc.stdout:
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if not data.get("ready"):
                self.events.put(("tw", data))

    def ask(self, **req):
        with self.lock:
            if not self.start():
                return None
            self.n += 1
            req["id"] = self.n
            try:
                self.proc.stdin.write(json.dumps(req) + "\n")
                self.proc.stdin.flush()
                return self.n
            except (BrokenPipeError, OSError):
                self.proc = None
                return None

    def stop(self):
        if self.alive():
            self.proc.terminate()


# -- officiële API (optioneel, met eigen sleutel) ------------------------------------
class Helix:
    def __init__(self, client_id, secret):
        self.cid, self.secret = client_id, secret
        self.token, self.exp = None, 0
        self.s = requests.Session()

    @classmethod
    def from_file(cls, path=KEYFILE):
        try:
            with open(path) as f:
                k = json.load(f)
            if k.get("client_id") and k.get("client_secret"):
                return cls(k["client_id"].strip(), k["client_secret"].strip())
        except (OSError, ValueError):
            pass
        return None

    def _auth(self):
        if self.token and time.time() < self.exp - 60:
            return
        r = self.s.post("https://id.twitch.tv/oauth2/token", timeout=8,
                        data={"client_id": self.cid, "client_secret": self.secret, "grant_type": "client_credentials"})
        r.raise_for_status()
        j = r.json()
        self.token, self.exp = j["access_token"], time.time() + int(j.get("expires_in", 3600))

    def get(self, path, params):
        self._auth()
        r = self.s.get("https://api.twitch.tv/helix/" + path, params=params, timeout=8,
                       headers={"Client-Id": self.cid, "Authorization": "Bearer " + self.token})
        if r.status_code == 401:
            self.token = None
            self._auth()
            r = self.s.get("https://api.twitch.tv/helix/" + path, params=params, timeout=8,
                           headers={"Client-Id": self.cid, "Authorization": "Bearer " + self.token})
        r.raise_for_status()
        return r.json().get("data", [])

    @staticmethod
    def _stream(s):
        return {"login": s.get("user_login", ""), "display": s.get("user_name") or s.get("user_login", ""),
                "title": s.get("title", ""), "game": s.get("game_name", ""), "viewers": s.get("viewer_count", 0),
                "started": _ts(s.get("started_at")), "live": True,
                "thumb": (s.get("thumbnail_url") or "").replace("{width}", "440").replace("{height}", "248")}

    def streams(self, logins=None, game=None, first=24):
        params = [("first", first)]
        params += [("user_login", l) for l in (logins or [])[:100]]
        if game:
            params.append(("game_id", game))
        return [self._stream(s) for s in self.get("streams", params)]

    def games(self, first=24):
        return [{"id": g["id"], "name": g["name"],
                 "art": g.get("box_art_url", "").replace("{width}", "188").replace("{height}", "250")}
                for g in self.get("games/top", [("first", first)])]

    def search(self, query, first=24):
        out = []
        for c in self.get("search/channels", [("query", query), ("first", first)]):
            out.append({"login": c.get("broadcaster_login", ""), "display": c.get("display_name", ""),
                        "title": c.get("title", ""), "game": c.get("game_name", ""), "live": c.get("is_live", False),
                        "started": _ts(c.get("started_at")), "viewers": 0, "thumb": ""})
        return out


def _ts(iso):
    if not iso:
        return 0
    try:
        return time.mktime(time.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except ValueError:
        return 0


# -- chat --------------------------------------------------------------------------
class Chat:
    """Anoniem meelezen via IRC (justinfan): geen account nodig. Berichten als ("tw-chat", (...))."""

    def __init__(self, login, events):
        self.login, self.events = login, events
        self.stopped = False
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.stopped = True

    def _run(self):
        tries = 0
        while not self.stopped and tries < 6:
            try:
                if tries % 2 == 0:      # eerst versleuteld (poort 6697), anders de gewone poort 6667
                    raw = socket.create_connection(("irc.chat.twitch.tv", 6697), timeout=15)
                    s = ssl.create_default_context().wrap_socket(raw, server_hostname="irc.chat.twitch.tv")
                else:
                    s = socket.create_connection(("irc.chat.twitch.tv", 6667), timeout=15)
                s.sendall(b"CAP REQ :twitch.tv/tags\r\nPASS SCHMOOPIIE\r\nNICK justinfan%d\r\n" % (int(time.time()) % 90000 + 10000))
                s.sendall(f"JOIN #{self.login}\r\n".encode())
                s.settimeout(1.0)
                buf = b""
                tries = 0
                while not self.stopped:
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    while b"\r\n" in buf:
                        line, buf = buf.split(b"\r\n", 1)
                        self._line(s, line.decode("utf-8", "replace"))
                s.close()
            except OSError:
                tries += 1
                time.sleep(3)

    def _line(self, s, line):
        if line.startswith("PING"):
            s.sendall(b"PONG :tmi.twitch.tv\r\n")
            return
        m = re.match(r"^(?:@(\S+) )?:(\w+)!\S+ PRIVMSG #\w+ :(.*)$", line)
        if not m:
            return
        tags = dict(t.split("=", 1) for t in (m.group(1) or "").split(";") if "=" in t)
        name = tags.get("display-name") or m.group(2)
        col = tags.get("color") or ""
        rgb = tuple(int(col[i:i + 2], 16) for i in (1, 3, 5)) if re.match(r"^#[0-9A-Fa-f]{6}$", col) else \
            CHAT_COLORS[sum(map(ord, name)) % len(CHAT_COLORS)]
        if sum(rgb) < 200:                      # te donker op de donkere chat: lichter maken
            rgb = tuple(min(255, v + 110) for v in rgb)
        text = m.group(3)
        if text.startswith("\x01ACTION "):
            text = text[8:].rstrip("\x01")
        text = clean(text)
        if text:
            self.events.put(("tw-chat", (self.login, name, rgb, text)))


# -- plaatjes ------------------------------------------------------------------------
class Pics:
    """Voorbeeldbeelden van streams; elke vijf minuten vers. Klaar: ("tw-pic", url)."""

    def __init__(self, cache_dir, events):
        self.dir, self.events = cache_dir, events
        os.makedirs(cache_dir, exist_ok=True)
        self.want, self.busy = [], set()
        self.cond = threading.Condition()
        threading.Thread(target=self._worker, daemon=True).start()

    def path(self, url):
        import hashlib
        bucket = int(time.time() // 300)
        return os.path.join(self.dir, hashlib.sha1(f"{url}|{bucket}".encode()).hexdigest()[:20] + ".jpg")

    def get(self, url):
        if not url:
            return None
        p = self.path(url)
        if os.path.exists(p):
            return p
        with self.cond:
            if url not in self.busy:
                self.busy.add(url)
                self.want.append(url)
                self.cond.notify()
        return None

    def _worker(self):
        while True:
            with self.cond:
                while not self.want:
                    self.cond.wait()
                url = self.want.pop()
            try:
                r = requests.get(url, timeout=8)
                if r.ok and r.content:
                    p = self.path(url)
                    with open(p + ".tmp", "wb") as f:
                        f.write(r.content)
                    os.replace(p + ".tmp", p)
                    self.events.put(("tw-pic", url))
            except requests.RequestException:
                pass
            finally:
                with self.cond:
                    self.busy.discard(url)


# -- app ---------------------------------------------------------------------------
class TwitchMixin:
    def _init_twitch(self, saved):
        self.tw_follow = saved.get("tw_follow", [])          # logins
        self.tw_names = saved.get("tw_names", {})            # login -> weergavenaam
        self.tw_seen = saved.get("tw_seen", {})              # login -> laatst live gezien (tijd)
        self.tw = {"tab": 0, "sel": 0, "lists": {}, "busy": "", "error": "", "kbd": False, "kx": 0, "ky": 1,
                   "query": "", "game": None, "live": {}, "checked": 0}
        self.tw_tool = None
        self.tw_helix = None
        self.tw_chat = None
        self.tw_msgs = []
        self.tw_chat_on = True
        self.tw_pics = None
        self.tw_next_check = time.time() + 90
        self.tw_was_live = None
        self.tw_play_req = None

    def _twitch_state(self):
        return {"tw_follow": self.tw_follow, "tw_names": self.tw_names, "tw_seen": self.tw_seen}

    # -- bronnen --
    def tw_toolx(self):
        if self.tw_tool is None:
            self.tw_tool = Tool(self.events)
        return self.tw_tool

    def tw_api(self):
        if self.tw_helix is None:
            self.tw_helix = Helix.from_file() or False
        return self.tw_helix or None

    def tw_check_live(self, quiet=False):
        """Live-status van de gevolgde kanalen ophalen (sleutel: één API-vraag; anders via yt-dlp)."""
        if not self.tw_follow:
            self.tw["live"] = {}
            return
        api = self.tw_api()
        if api:
            follow = list(self.tw_follow)
            self._bg(lambda: {"items": api.streams(follow, first=100), "all": follow}, "tw-live-api")
        elif ytdlp_available():
            self.tw_toolx().ask(op="live", logins=list(self.tw_follow))
        if not quiet:
            self.tw["busy"] = "Kanalen controleren…" if not self.tw["live"] else ""

    def tw_tick(self, t):
        if t >= self.tw_next_check:
            self.tw_next_check = t + LIVE_EVERY
            if self.tw_follow and (self.settings["tw_notify"] or self.overlay == "twitch"):
                self.tw_check_live(quiet=True)

    # -- openen --
    def open_twitch(self):
        self.close_overlay()
        self.overlay = "twitch"
        self.tw["error"] = "" if (ytdlp_available() or self.tw_api()) else \
            "yt-dlp is nog niet geïnstalleerd. Werk Wysevision bij via Instellingen → Updates."
        if self.tw_pics is None:
            self.tw_pics = Pics(os.path.expanduser("~/.cache/tvclient/twitch"), self.events)
            if self.painter is not None:
                self.painter.tw_pics = self.tw_pics
        self.tw_tab(self.tw["tab"])
        if time.time() - self.tw["checked"] > 60:
            self.tw_check_live()
        self.dirty = True

    def tw_tab(self, tab):
        tw = self.tw
        tw.update(tab=tab, sel=0, kbd=False, busy="")
        name = TW_TABS[tab]
        api = self.tw_api()
        if name in ("Populair", "Categorieën") and not api:
            return
        if name == "Populair":
            tw["busy"] = "Populaire streams laden…"
            self._bg(lambda: api.streams(first=24), "tw-list:Populair")
        elif name == "Categorieën":
            if tw["game"]:
                gid = tw["game"]["id"]
                tw["busy"] = "Streams laden…"
                self._bg(lambda: api.streams(game=gid, first=24), "tw-list:Categorieën")
            else:
                tw["busy"] = "Categorieën laden…"
                self._bg(lambda: api.games(24), "tw-list:games")
        elif name == "Zoeken" and not tw["query"]:
            tw["kbd"] = True

    def tw_items(self):
        tw, t = self.tw, TW_TABS[self.tw["tab"]]
        if t == "Gevolgd":
            live = [dict(tw["live"][l], login=l) for l in self.tw_follow if tw["live"].get(l, {}).get("live")]
            live.sort(key=lambda s: -(s.get("viewers") or 0))
            off = [{"login": l, "display": self.tw_names.get(l, l), "live": False} for l in self.tw_follow
                   if not tw["live"].get(l, {}).get("live")]
            return live + off
        if t == "Categorieën" and not tw["game"]:
            return tw["lists"].get("games") or []
        return tw["lists"].get(t) or []

    def tw_search(self):
        tw = self.tw
        q = tw["query"].strip()
        if not q:
            return
        tw["kbd"] = False
        api = self.tw_api()
        if api:
            tw["busy"] = f"Zoeken naar {q}…"
            self._bg(lambda: api.search(q), "tw-list:Zoeken")
        else:
            login = login_of(q)
            if not login:
                tw["error"] = "Typ de kanaalnaam zoals in de link: twitch.tv/kanaalnaam"
                return
            tw["error"] = ""
            tw["lists"]["Zoeken"] = [{"login": login, "display": login, "live": None, "title": "Kanaal openen"}]
            if ytdlp_available():
                self.tw_toolx().ask(op="live", logins=[login])

    def tw_follow_toggle(self, it):
        login = it.get("login")
        if not login or not it.get("display") and not it.get("name"):
            return
        if login in self.tw_follow:
            self.tw_follow.remove(login)
            self.flash("Niet meer gevolgd", it.get("display") or login, seconds=2.5)
        else:
            self.tw_follow.append(login)
            self.tw_names[login] = it.get("display") or login
            if it.get("live") is not None:
                self.tw["live"][login] = dict(it)
            self.flash("Gevolgd", f"{it.get('display') or login} staat nu bij Gevolgd", color=self.painter_accent(),
                       seconds=2.5)
        self._save_state()
        self.dirty = True

    # -- toetsen in de lijst --
    def tw_raw(self, name):
        if self.overlay != "twitch" or not self.tw["kbd"]:
            return False
        if name == "KEY_BACKSPACE":
            self.tw["query"] = self.tw["query"][:-1]
        elif name in ("KEY_ENTER", "KEY_KPENTER"):
            self.tw_search()
        elif name == "KEY_SPACE":
            self.tw["query"] += " "
        elif name.startswith("KEY_") and len(name) == 5 and name[4].isalnum():
            self.tw["query"] += name[4].lower()
        elif name == "KEY_MINUS":
            self.tw["query"] += "_"
        else:
            return False
        self.dirty = True
        return True

    def key_twitch(self, key):
        tw = self.tw
        if tw["kbd"]:
            return self.tw_key_kbd(key)
        items = self.tw_items()
        n = len(items)
        t = TW_TABS[tw["tab"]]
        if key in ("BACK", "HOME"):
            if t == "Categorieën" and tw["game"]:
                tw["game"] = None
                self.tw_tab(tw["tab"])
            else:
                self.close_overlay()
                if key == "BACK":
                    self.open_apps()
        elif key in ("REW", "FF", "CHUP", "CHDN"):
            self.tw_tab((tw["tab"] + (1 if key in ("FF", "CHDN") else -1)) % len(TW_TABS))
            return
        elif key == "LEFT":
            if tw["sel"] % TW_COLS == 0:
                self.tw_tab((tw["tab"] - 1) % len(TW_TABS))
            else:
                tw["sel"] -= 1
        elif key == "RIGHT":
            if not n or tw["sel"] % TW_COLS == TW_COLS - 1 or tw["sel"] == n - 1:
                self.tw_tab((tw["tab"] + 1) % len(TW_TABS))
            else:
                tw["sel"] += 1
        elif key == "UP":
            if tw["sel"] >= TW_COLS:
                tw["sel"] -= TW_COLS
        elif key == "DOWN":
            if tw["sel"] + TW_COLS < n:
                tw["sel"] += TW_COLS
            elif n and tw["sel"] // TW_COLS < (n - 1) // TW_COLS:
                tw["sel"] = n - 1
        elif key == "OK" and t == "Zoeken" and not n:
            tw["kbd"] = True
        elif key == "OK" and n:
            it = items[min(tw["sel"], n - 1)]
            if t == "Categorieën" and not tw["game"] and "art" in it:
                tw["game"] = it
                self.tw_tab(tw["tab"])
            elif it.get("live") is False:
                self.flash(f"{it.get('display') or it['login']} is nu niet live",
                           "Je krijgt een melding als het kanaal live gaat" if self.settings["tw_notify"] else "",
                           seconds=3)
            else:
                self.tw_play(it)
        elif key in ("FAV", "GREEN") and n:
            self.tw_follow_toggle(items[min(tw["sel"], n - 1)])
        elif key in ("SEARCH",):
            self.tw_tab(TW_TABS.index("Zoeken"))
            tw["kbd"] = True
        elif key in ("DELETE", "REC") and n and t == "Gevolgd":
            self.tw_follow_toggle(items[min(tw["sel"], n - 1)])
        elif key in ("VOLUP", "VOLDOWN", "MUTE"):
            self.key_volume(key)
        self.dirty = True

    def tw_key_kbd(self, key):
        tw = self.tw
        rows = self.kbd_rows("youtube")
        if key == "BACK":
            tw["kbd"] = False
            if not tw["query"]:
                self.tw_tab(0)
        elif key in ("UP", "DOWN", "LEFT", "RIGHT"):
            from .keyboards import move
            tw["ky"] = min(tw["ky"], len(rows) - 1)
            tw["kx"], tw["ky"] = move(rows, tw["kx"], tw["ky"], key)
        elif key == "OK":
            from .keyboards import at
            k = at(rows, tw["kx"], tw["ky"])
            if k in ("ZOEK", "OK"):
                self.tw_search()
            elif k == "←":
                tw["query"] = tw["query"][:-1]
            elif k == "WIS":
                tw["query"] = ""
            elif k == "SPATIE":
                tw["query"] += " "
            elif k:
                tw["query"] += k.lower()
        elif key.isdigit():
            tw["query"] += key
        self.dirty = True

    # -- kijken --
    def tw_play(self, it):
        login = it["login"]
        if not ytdlp_available():
            self.flash("Twitch is nog niet klaar", "Werk Wysevision bij via Instellingen → Updates")
            return
        h = int(self.settings["tw_quality"])
        rid = self.tw_toolx().ask(op="play", login=login, height=h)
        if rid is None:
            self.flash("Twitch is nog niet klaar", "Werk Wysevision bij via Instellingen → Updates")
            return
        self.tw_play_req = (rid, it)
        self.flash("Stream wordt geladen…", it.get("display") or login, color=self.painter_accent(), seconds=20)

    def tw_start(self, it, res):
        login = res["login"]
        self.tw_names.setdefault(login, res.get("display") or login)
        rec = {"uuid": "tw:" + login, "title": res.get("title") or it.get("title") or login, "duration": 0,
               "play_url": res["url"], "return_to": "twitch", "kind": "twitch", "login": login,
               "display": res.get("display") or it.get("display") or login,
               "game": it.get("game", ""), "viewers": res.get("viewers") or it.get("viewers") or 0,
               "started": res.get("started") or it.get("started") or 0,
               "quality": (f"{res['height']}p" + (str(int(res['fps'])) if res.get("fps") else ""))
               if res.get("height") else "",
               "mpv_opts": "cache-pause-initial=no,force-media-title=" + json.dumps(res.get("display") or login)}
        self.toast = None
        self.play_recording(rec)
        self.tw_msgs = []
        self.tw_chat_start(login)
        self.tw_apply_layout()
        self.until.pop("seekbar", None)
        self.show("twinfo", 6)

    def tw_chat_start(self, login):
        if self.tw_chat:
            self.tw_chat.stop()
        self.tw_chat = Chat(login, self.events) if self.settings["tw_chat"] else None

    def tw_apply_layout(self):
        rec = self.rec_play
        on = bool(rec and rec.get("kind") == "twitch" and self.tw_chat_on and self.settings["tw_chat"])
        # beeld linksboven (920×518 van 1280×720), chat rechts en informatie eronder
        self.player.video_box((0, 0, 360 / 1280, 202 / 720) if on else None)

    def tw_leave(self):
        if self.tw_chat:
            self.tw_chat.stop()
            self.tw_chat = None
        self.player.video_box(None)

    def key_tw_playing(self, key):
        """Toetsen tijdens een Twitch-stream; False = gewone afhandeling."""
        rec = self.rec_play
        if key in ("LEFT", "RIGHT"):
            self.tw_chat_on = not self.tw_chat_on
            if self.tw_chat_on and not self.tw_chat and self.settings["tw_chat"]:
                self.tw_chat_start(rec["login"])
            self.tw_apply_layout()
        elif key in ("UP", "DOWN", "CHUP", "CHDN"):
            live = [l for l in self.tw_follow if self.tw["live"].get(l, {}).get("live")]
            if rec["login"] in live and len(live) > 1:
                i = live.index(rec["login"]) + (1 if key in ("UP", "CHUP") else -1)
                nxt = live[i % len(live)]
                self.tw_play(dict(self.tw["live"][nxt], login=nxt))
            else:
                self.flash("Geen ander gevolgd kanaal live", seconds=2)
        elif key in ("FAV", "GREEN"):
            self.tw_follow_toggle({"login": rec["login"], "display": rec["display"], "live": True,
                                   "title": rec["title"], "viewers": rec["viewers"], "started": rec["started"]})
        elif key == "INFO":
            self.show("twinfo", 6)
        elif key in ("REW", "FF", "LIVE"):
            return True                                  # live: niet spoelen
        else:
            return False
        self.dirty = True
        return True

    # -- gebeurtenissen --
    def handle_twitch(self, kind, data):
        if kind == "tw":
            if data.get("op") == "live":
                self._tw_live_result(data.get("items") or [], None)
            elif data.get("op") == "play":
                req = self.tw_play_req
                if not req or req[0] != data.get("id"):
                    return True
                self.tw_play_req = None
                if data.get("ok"):
                    self.tw_start(req[1], data)
                else:
                    err = data.get("error", "")
                    self.flash("Stream starten lukte niet", "Kanaal is niet live" if "not currently live" in err
                               else err[:90], seconds=4)
            return True
        if kind == "tw-live-api":
            self._tw_live_result(data["items"], data["all"])
            return True
        if kind == "tw-live-api-error":
            self.tw["busy"] = ""
            self.tw["error"] = "Twitch-sleutel werkt niet: " + str(data)[:80]
            return True
        if kind.startswith("tw-list:"):
            name = kind.split(":", 1)[1]
            self.tw["lists"]["games" if name == "games" else name] = data
            self.tw["busy"], self.tw["error"] = "", ""
            self.dirty = True
            return True
        if kind.startswith("tw-list") and kind.endswith("-error"):
            self.tw["busy"] = ""
            self.tw["error"] = "Laden lukte niet: " + str(data)[:90]
            return True
        if kind == "tw-chat":
            login, name, rgb, text = data
            rec = self.rec_play
            if rec and rec.get("kind") == "twitch" and rec["login"] == login:
                self.tw_msgs = (self.tw_msgs + [(name, rgb, text)])[-CHAT_KEEP:]
                self.dirty = True
            return True
        if kind == "tw-pic":
            self.dirty = True
            return True
        return False

    def _tw_live_result(self, items, asked):
        tw = self.tw
        now = time.time()
        got = {it["login"]: it for it in items}
        before = {l: bool(tw["live"][l].get("live")) for l in self.tw_follow if l in tw["live"]}
        for l in (asked or [it["login"] for it in items]):
            it = got.get(l) or {"login": l, "live": False}
            if it.get("display"):
                self.tw_names[l] = it["display"]
            if it.get("live"):
                self.tw_seen[l] = now
            if l in self.tw_follow:
                tw["live"][l] = it
            # zoekresultaat zonder sleutel bijwerken
            for s in tw["lists"].get("Zoeken") or []:
                if s["login"] == l:
                    s.update({k: v for k, v in it.items() if k != "login"})
                    s.setdefault("display", l)
        if self.settings["tw_notify"]:
            # alleen melden als we het kanaal eerder offline zagen (niet bij de eerste controle)
            for l in self.tw_follow:
                if before.get(l) is False and tw["live"].get(l, {}).get("live"):
                    self.notice("twitch", f"{self.tw_names.get(l, l)} is live", clean(tw["live"][l].get("title", ""))[:80])
        tw["checked"] = now
        tw["busy"] = ""
        self._save_state()
        self.dirty = True

    # -- beeld --
    def _vm_twitch(self, t):
        tw = self.tw
        items = self.tw_items()
        name = TW_TABS[tw["tab"]]
        api = self.tw_api()
        cards = []
        sel = min(tw["sel"], max(0, len(items) - 1))
        top = max(0, (sel // TW_COLS - 1) * TW_COLS) if sel >= 2 * TW_COLS else 0
        for i, it in enumerate(items[top:top + 2 * TW_COLS], top):
            if "art" in it:
                cards.append({"kind": "game", "title": it["name"], "pic": it["art"], "sel": i == sel})
                continue
            login = it["login"]
            cards.append({"kind": "live" if it.get("live") else ("off" if it.get("live") is False else "unknown"),
                          "login": login, "name": it.get("display") or self.tw_names.get(login, login),
                          "title": clean(it.get("title")), "game": clean(it.get("game")),
                          "viewers": kfmt(it.get("viewers")) if it.get("viewers") else "",
                          "pic": (it.get("thumb") or "").replace("-1280x720.", "-440x248."), "sel": i == sel, "followed": login in self.tw_follow,
                          "seen": ago_nl(self.tw_seen.get(login), t) if not it.get("live") else ""})
        empty = ""
        if name == "Gevolgd" and not self.tw_follow:
            empty = "Je volgt nog geen kanalen. Ga naar Zoeken, typ een kanaalnaam en druk op groen."
        elif name in ("Populair", "Categorieën") and not api:
            empty = ("Voor Populair en Categorieën is een eigen Twitch-sleutel nodig. Zie de handleiding, "
                     "hoofdstuk YouTube en Twitch. Gevolgde kanalen werken zonder.")
        elif not items and not tw["busy"]:
            empty = "Niets gevonden."
        nlive = sum(1 for l in self.tw_follow if tw["live"].get(l, {}).get("live"))
        count = f"{nlive} live · {len(self.tw_follow) - nlive} offline" if name == "Gevolgd" and self.tw_follow else \
            (f"{sel + 1} / {len(items)}" if items else "")
        hint = ("◀ ▶ ▲ ▼  kiezen   ·   OK  kijken   ·   ● groen  volgen / ontvolgen   ·   ◀◀ ▶▶  tabblad   ·   Terug  sluiten"
                if name != "Categorieën" or tw["game"] else "OK  categorie openen   ·   ◀◀ ▶▶  tabblad   ·   Terug  sluiten")
        return {"tabs": TW_TABS, "tab": tw["tab"], "cards": cards, "busy": tw["busy"], "error": tw["error"],
                "empty": empty, "count": count, "hint": hint, "game": tw["game"]["name"] if tw["game"] else "",
                "kbd": tw["kbd"], "query": tw["query"], "kx": tw["kx"], "ky": tw["ky"],
                "keyboard": self.kbd_rows("youtube") if tw["kbd"] else None,
                "search_hint": "Kanaalnaam, zoals in twitch.tv/kanaalnaam" if not api else "Kanaal of streamer zoeken"}

    def _vm_twplay(self, t):
        rec = self.rec_play
        chat = self.tw_chat_on and self.settings["tw_chat"]
        return {"chat": [(n, c, m) for n, c, m in self.tw_msgs[-22:]] if chat else None,
                "name": rec["display"], "title": clean(rec["title"]), "game": rec.get("game", ""),
                "meta": "   ·   ".join(x for x in (rec.get("game"), (kfmt(rec["viewers"]) + " kijkers") if rec.get("viewers")
                                                   else "", ("live sinds " + since(rec["started"], t)) if rec.get("started")
                                                   else "", rec.get("quality")) if x),
                "info": bool(chat or self.visible("twinfo")),
                "followed": rec["login"] in self.tw_follow, "paused": bool(self.paused)}


def ago_nl(ts, now):
    if not ts:
        return ""
    d = now - ts
    if d < 3600:
        return "Laatst live: net nog"
    if d < 86400:
        return f"Laatst live: {int(d // 3600)} uur geleden"
    days = int(d // 86400)
    return "Laatst live: gisteren" if days == 1 else f"Laatst live: {days} dagen geleden"
