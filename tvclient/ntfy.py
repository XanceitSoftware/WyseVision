"""Meldingen van ntfy in beeld.

De Wyse luistert naar een of meer ntfy-topics (ntfy.sh of een eigen server) via de JSON-stroom
(GET <server>/<topic1,topic2>/json). Elk bericht wordt een melding op de tv:

  prioriteit 1-2   klein in de hoek, kort
  prioriteit 3     een gewone melding
  prioriteit 4-5   groot in beeld en blijft staan tot OK of Terug; bij 5 kan het beeld pauzeren

Een plaatje als bijlage (bijvoorbeeld een foto van de deurbelcamera) komt in de melding. Een link
(click of een 'view'-knop) opent met OK als het een stream is die mpv kan afspelen. Stille uren en een
minimale prioriteit tijdens het kijken houden het rustig; grote meldingen komen één voor één.
"""
import io
import json
import re
import threading
import time
import urllib.parse
import urllib.request

RECONNECT = (2, 5, 10, 30, 60)       # wachttijden na een verbroken verbinding
STICKY_MAX = 10 * 60                 # grote meldingen verdwijnen hoe dan ook na 10 minuten
SECONDS = {1: 4, 2: 4, 3: 8}
MAX_IMG = 6 * 1024 * 1024
QUIET = {"uit": None, "22-07": (22, 7), "23-07": (23, 7), "00-08": (0, 8)}
MEDIA_RE = re.compile(r"^(rtsp|rtsps|rtmp|rtmps|srt|udp|rtp)://|\.(m3u8|mpd|mp4|mkv|ts|webm|mjpe?g|mp3|aac)(\?|$)|"
                      r"mjpe?g|/video|/stream", re.I)
TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def parse_topics(text):
    """'deurbel, huis' -> ['deurbel', 'huis']; ongeldige namen vallen weg."""
    return [t for t in re.split(r"[\s,;]+", text or "") if TOPIC_RE.match(t)]


def clean_server(url):
    url = (url or "").strip().rstrip("/")
    if url and "://" not in url:
        url = "https://" + url
    return url


def in_quiet(quiet, now=None):
    span = QUIET.get(quiet)
    if not span:
        return False
    h = time.localtime(now or time.time()).tm_hour
    a, b = span
    return a <= h < b if a < b else (h >= a or h < b)


def plain(text):
    """ntfy-berichten kunnen markdown bevatten; op tv alleen de tekst."""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text or "")
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_`#>]+", "", t)
    return re.sub(r"[ \t]+", " ", t).strip()


def link_of(msg):
    if msg.get("click"):
        return msg["click"]
    for a in msg.get("actions") or []:
        if a.get("action") == "view" and a.get("url"):
            return a["url"]
    return ""


def playable(url):
    return bool(url) and bool(MEDIA_RE.search(url))


class Listener(threading.Thread):
    """Eén langlopende verbinding met de ntfy-server; berichten gaan via put() naar de interface-thread."""

    def __init__(self, server, topics, token, put, opener=None):
        super().__init__(daemon=True)
        self.server, self.topics, self.token, self.put = server, topics, token, put
        self.opener = opener or urllib.request.urlopen
        self.stop_flag = threading.Event()
        self.since = None
        self.resp = None

    def url(self):
        q = {"since": self.since} if self.since else {}
        return f"{self.server}/{','.join(self.topics)}/json" + ("?" + urllib.parse.urlencode(q) if q else "")

    def request(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": "Wysevision"})
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        return req

    def run(self):
        fails = 0
        while not self.stop_flag.is_set():
            try:
                self.resp = self.opener(self.request(self.url()), timeout=90)
                self.put("ntfy-state", "ok")
                fails = 0
                for raw in self.resp:
                    if self.stop_flag.is_set():
                        return
                    try:
                        msg = json.loads(raw)
                    except ValueError:
                        continue
                    if msg.get("event") == "message":
                        self.since = msg.get("id") or self.since
                        self.put("ntfy-msg", msg)
            except Exception as e:
                if self.stop_flag.is_set():
                    return
                code = getattr(e, "code", None)
                self.put("ntfy-state", "auth" if code in (401, 403) else "down")
            wait = RECONNECT[min(fails, len(RECONNECT) - 1)]
            fails += 1
            self.stop_flag.wait(wait)

    def stop(self):
        self.stop_flag.set()
        try:
            if self.resp is not None:
                self.resp.close()
        except Exception:
            pass

    def fetch_image(self, url):
        with self.opener(self.request(url), timeout=15) as r:
            data = r.read(MAX_IMG + 1)
        if len(data) > MAX_IMG:
            raise ValueError("te groot")
        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        img.thumbnail((640, 640))
        return img


class NtfyMixin:
    def _init_ntfy(self):
        self.ntfy_listener = None
        self.ntfy_state = "uit"
        self.ntfy_cur = None          # de grote melding die nu in beeld staat
        self.ntfy_queue = []          # grote meldingen die nog moeten komen
        self.ntfy_imgs = {}           # bericht-id -> plaatje
        self.ntfy_paused_us = False

    # -- verbinding -----------------------------------------------------------------------------
    def ntfy_restart(self):
        if self.ntfy_listener:
            self.ntfy_listener.stop()
            self.ntfy_listener = None
        st = self.settings
        topics = parse_topics(st["ntfy_topics"])
        server = clean_server(st["ntfy_server"])
        if not (st["ntfy"] and topics and server):
            self.ntfy_state = "uit" if not st["ntfy"] else "onvolledig"
            return
        self.ntfy_state = "verbinden"
        self.ntfy_listener = Listener(server, topics, st["ntfy_token"].strip(),
                                      lambda kind, data: self.events.put((kind, data)),
                                      opener=getattr(self, "ntfy_opener", None))
        self.ntfy_listener.start()
        self.dirty = True

    def ntfy_set(self, key, value):
        self.change_setting(key, value)
        if key in ("ntfy", "ntfy_server", "ntfy_topics", "ntfy_token"):
            self.ntfy_restart()

    # -- binnenkomende berichten ---------------------------------------------------------------
    def handle_ntfy(self, kind, data):
        if kind == "ntfy-state":
            if self.ntfy_listener is not None:
                self.ntfy_state = data
                self.dirty = True
            return True
        if kind == "ntfy-msg":
            self.ntfy_message(data)
            return True
        if kind == "ntfy-img":
            mid, img = data
            self.ntfy_imgs[mid] = img
            if len(self.ntfy_imgs) > 12:
                for k in list(self.ntfy_imgs)[:-12]:
                    del self.ntfy_imgs[k]
            if self.painter is not None:
                self.painter.ntfy_imgs = self.ntfy_imgs
            self.dirty = True
            return True
        if kind == "ntfy-img-error":
            return True
        return False

    def ntfy_watching(self):
        return self.overlay is None and not self.standby and (self.rec_play or self.current)

    def ntfy_message(self, msg, now=None):
        now = now or time.time()
        prio = int(msg.get("priority") or 3)
        prio = min(5, max(1, prio))
        if self.standby or self.booting:
            return
        if in_quiet(self.settings["ntfy_quiet"], now) and prio < 5:
            return
        if self.ntfy_watching() and prio < int(self.settings["ntfy_min_watch"]):
            return
        mid = msg.get("id") or str(now)
        title = plain(msg.get("title")) or msg.get("topic") or "Melding"
        text = plain(msg.get("message"))
        if text == title:
            text = ""
        att = msg.get("attachment") or {}
        if (att.get("type") or "").startswith("image/") and att.get("url") and self.ntfy_listener is not None:
            if int(att.get("size") or 0) <= MAX_IMG:
                lst = self.ntfy_listener
                self._bg(lambda: (mid, lst.fetch_image(att["url"])), "ntfy-img")
        note = {"id": mid, "prio": prio, "title": title, "text": text, "topic": msg.get("topic") or "",
                "link": link_of(msg), "at": time.strftime("%H:%M", time.localtime(now)), "since": now}
        if prio >= 4:
            if self.ntfy_cur is None:
                self.ntfy_show(note, now)
            elif len(self.ntfy_queue) < 20:
                self.ntfy_queue.append(note)
        else:
            self.notice("ntfy", title, text.split("\n")[0], extra={"img": mid, "prio": prio},
                        seconds=SECONDS[prio])
        self.dirty = True

    def ntfy_show(self, note, now=None):
        note["since"] = now or time.time()
        self.ntfy_cur = note
        if note["prio"] == 5 and self.settings["ntfy_pause"] and not self.paused \
                and (self.rec_play or self.live_seekable()):
            self.paused = True
            self.player.set("pause", True)
            self.ntfy_paused_us = True
        self.dirty = True

    def ntfy_dismiss(self):
        self.ntfy_cur = None
        if self.ntfy_queue:
            self.ntfy_show(self.ntfy_queue.pop(0))
        self.dirty = True

    def ntfy_key(self, key):
        """OK opent de link (of sluit), Terug sluit. Andere toetsen werken gewoon door."""
        cur = self.ntfy_cur
        if cur is None or key not in ("OK", "BACK"):
            return False
        resume = self.ntfy_paused_us
        self.ntfy_paused_us = False
        self.ntfy_dismiss()
        if key == "OK" and cur["link"]:
            if playable(cur["link"]):
                self.close_overlay()
                self.play_recording({"uuid": "ntfy:" + cur["id"], "title": cur["title"], "duration": 0,
                                     "play_url": cur["link"], "kind": "ntfy"})
                return True
            self.flash("Deze link kan de Wyse niet openen", cur["link"][:70], seconds=4)
        if resume and self.paused and self.ntfy_cur is None:
            self.paused = False
            self.player.set("pause", False)
        return True

    def ntfy_tick(self, t):
        if not getattr(self, "_ntfy_started", False):
            self._ntfy_started = True                    # pas starten als de app helemaal draait
            self.ntfy_restart()
        cur = self.ntfy_cur
        if cur and t - cur["since"] > STICKY_MAX:
            self.ntfy_dismiss()

    def ntfy_test(self):
        """Laat zien hoe een melding eruitziet, zonder server."""
        self.ntfy_message({"id": "test-%d" % time.time(), "topic": "test", "priority": 4,
                           "title": "Testmelding",
                           "message": "Zo ziet een belangrijke melding van ntfy eruit. Druk op OK of Terug."})

    def _vm_ntfy(self):
        cur = self.ntfy_cur
        if cur is None:
            return None
        return {"id": cur["id"], "prio": cur["prio"], "title": cur["title"], "text": cur["text"],
                "topic": cur["topic"], "at": cur["at"], "link": bool(cur["link"]),
                "playable": playable(cur["link"]), "more": len(self.ntfy_queue)}
