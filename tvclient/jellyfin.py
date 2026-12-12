"""Jellyfin: films en series van je eigen server.

Inloggen met Quick Connect (code op de tv, goedkeuren op je telefoon) of met naam en wachtwoord.
Afspelen via mpv, net als opnames. De Wyse vertelt Jellyfin wat hij zelf kan afspelen (H.264 en HEVC
8-bit tot 1080p); wat daarbuiten valt, zet de server om. De voortgang gaat terug naar Jellyfin, zodat je
op een ander apparaat verder kijkt waar je was.

Werkt met Jellyfin 10.9 en nieuwer; aanmelden gaat met de standaard Authorization-kop (MediaBrowser).
"""
import hashlib
import io
import json
import os
import queue
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .apps import mpv_quote
from .keyboards import at as kbd_at, move as kbd_move

TICKS = 10_000_000
CLIENT = "Wysevision"
PAGE = 120
DISCOVERY_PORT = 7359
VIDEO_LIBS = {"movies", "tvshows", "homevideos", "boxsets", "mixed", "musicvideos", None, ""}
FIELDS = "Overview,PrimaryImageAspectRatio,ChildCount,Genres"


def device_profile(max_bitrate=40_000_000):
    """Wat de Wyse 3040 zelf aankan. De rest zet de server om naar H.264 (HLS)."""
    return {
        "Name": "Wysevision (Dell Wyse 3040)",
        "MaxStreamingBitrate": max_bitrate,
        "MaxStaticBitrate": max_bitrate,
        "DirectPlayProfiles": [
            {"Type": "Video", "Container": "mkv,mp4,m4v,mov,ts,mpegts,m2ts,avi,webm,wmv,mpg,mpeg,ogv",
             "VideoCodec": "h264,hevc,mpeg2video,mpeg4,msmpeg4v3,vc1,vp8",
             "AudioCodec": "aac,mp3,mp2,ac3,eac3,dts,truehd,flac,opus,vorbis,alac,pcm_s16le,pcm_s24le"},
        ],
        "TranscodingProfiles": [
            {"Type": "Video", "Container": "ts", "VideoCodec": "h264", "AudioCodec": "aac,ac3,mp3",
             "Protocol": "hls", "Context": "Streaming", "MaxAudioChannels": "6", "BreakOnNonKeyFrames": True},
        ],
        "CodecProfiles": [
            {"Type": "Video", "Codec": "h264", "Conditions": [
                {"Condition": "LessThanEqual", "Property": "Width", "Value": "1920", "IsRequired": False},
                {"Condition": "LessThanEqual", "Property": "Height", "Value": "1080", "IsRequired": False},
                {"Condition": "LessThanEqual", "Property": "VideoBitDepth", "Value": "8", "IsRequired": False},
                {"Condition": "LessThanEqual", "Property": "VideoLevel", "Value": "51", "IsRequired": False}]},
            {"Type": "Video", "Codec": "hevc", "Conditions": [
                {"Condition": "LessThanEqual", "Property": "Width", "Value": "1920", "IsRequired": False},
                {"Condition": "LessThanEqual", "Property": "Height", "Value": "1080", "IsRequired": False},
                {"Condition": "LessThanEqual", "Property": "VideoBitDepth", "Value": "8", "IsRequired": True}]},
        ],
        "SubtitleProfiles": [
            {"Format": f, "Method": "External"} for f in ("srt", "subrip", "ass", "ssa", "vtt")
        ] + [{"Format": f, "Method": "Embed"} for f in ("srt", "subrip", "ass", "ssa", "pgssub", "dvdsub", "dvbsub", "vtt")],
    }


class JfError(Exception):
    def __init__(self, msg, code=0):
        super().__init__(msg)
        self.code = code


def clean_server(url):
    """'192.168.1.10' -> 'http://192.168.1.10:8096'. Met http(s):// erbij blijft het adres zoals het is
    (bijvoorbeeld achter een reverse proxy op poort 443)."""
    url = (url or "").strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
        if ":" not in url.split("://", 1)[1].split("/", 1)[0]:
            url = url.split("/", 3)
            url = "http://" + url[2] + ":8096" + ("/" + url[3] if len(url) > 3 else "")
    return url


def discover(timeout=2.0):
    """Jellyfin-servers op het netwerk zoeken (UDP 7359). [{"name", "address", "id"}]"""
    found = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(0.3)
        s.sendto(b"Who is JellyfinServer?", ("255.255.255.255", DISCOVERY_PORT))
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, _ = s.recvfrom(4096)
            except socket.timeout:
                continue
            try:
                d = json.loads(data)
            except ValueError:
                continue
            if d.get("Address"):
                found[d.get("Id") or d["Address"]] = {"name": d.get("Name") or "Jellyfin",
                                                      "address": d["Address"].rstrip("/"), "id": d.get("Id", "")}
    except OSError:
        pass
    finally:
        s.close()
    return list(found.values())


class JfClient:
    def __init__(self, server, device_id, version, token="", user_id="", opener=None):
        self.server = clean_server(server)
        self.device_id, self.version = device_id, version
        self.token, self.user_id = token, user_id
        self.opener = opener or self._http

    # -- netwerk --------------------------------------------------------------------------------
    def auth_header(self):
        dev = socket.gethostname().replace('"', "")
        h = (f'MediaBrowser Client="{CLIENT}", Device="{dev}", DeviceId="{self.device_id}", '
             f'Version="{self.version}"')
        if self.token:
            h += f', Token="{self.token}"'
        return h

    def _http(self, method, url, body, headers):
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read() if e.fp else b""

    def call(self, method, path, params=None, body=None):
        url = self.server + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None and v != ""})
        headers = {"Authorization": self.auth_header(), "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        try:
            status, raw = self.opener(method, url, data, headers)
        except OSError as e:
            raise JfError("Server niet bereikbaar") from e
        if status == 401:
            raise JfError("Niet (meer) ingelogd", 401)
        if status >= 400:
            raise JfError(f"Server gaf fout {status}", status)
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except ValueError:
            return {}

    def get(self, path, **params):
        return self.call("GET", path, params)

    def post(self, path, body=None, **params):
        return self.call("POST", path, params, body if body is not None else {})

    # -- server en inloggen --------------------------------------------------------------------
    def info(self):
        d = self.get("/System/Info/Public")
        return {"name": d.get("ServerName") or "Jellyfin", "version": d.get("Version") or "", "id": d.get("Id", "")}

    def quick_connect_enabled(self):
        try:
            return bool(self.get("/QuickConnect/Enabled"))
        except JfError:
            return False

    def quick_connect_start(self):
        d = self.post("/QuickConnect/Initiate")
        return d["Secret"], d["Code"]

    def quick_connect_done(self, secret):
        return bool(self.get("/QuickConnect/Connect", secret=secret).get("Authenticated"))

    def quick_connect_login(self, secret):
        return self._login(self.post("/Users/AuthenticateWithQuickConnect", {"Secret": secret}))

    def login(self, user, password):
        try:
            return self._login(self.post("/Users/AuthenticateByName", {"Username": user, "Pw": password}))
        except JfError as e:
            if e.code in (400, 401):
                raise JfError("Naam of wachtwoord klopt niet", e.code) from e
            raise

    def _login(self, d):
        self.token = d["AccessToken"]
        self.user_id = d["User"]["Id"]
        return {"token": self.token, "user_id": self.user_id, "user": d["User"].get("Name", "")}

    def logout(self):
        try:
            self.post("/Sessions/Logout")
        except JfError:
            pass

    # -- bladeren ------------------------------------------------------------------------------
    def libraries(self):
        d = self.get("/UserViews", userId=self.user_id)
        return [it for it in d.get("Items", []) if it.get("CollectionType") in VIDEO_LIBS]

    def resume(self, limit=16):
        return self.get("/UserItems/Resume", userId=self.user_id, limit=limit, mediaTypes="Video",
                        fields=FIELDS, enableImageTypes="Primary,Backdrop,Thumb").get("Items", [])

    def next_up(self, limit=16):
        return self.get("/Shows/NextUp", userId=self.user_id, limit=limit, fields=FIELDS,
                        enableResumable="false").get("Items", [])

    def latest(self, parent_id, limit=16):
        d = self.get("/Items/Latest", userId=self.user_id, parentId=parent_id, limit=limit, fields=FIELDS,
                     groupItems="true")
        return d if isinstance(d, list) else d.get("Items", [])

    def items(self, parent_id, start=0, limit=PAGE, sort="SortName", order="Ascending", types=None):
        d = self.get("/Items", userId=self.user_id, parentId=parent_id, startIndex=start, limit=limit,
                     sortBy=sort, sortOrder=order, recursive="true",
                     includeItemTypes=types or "Movie,Series,Video,MusicVideo,BoxSet",
                     fields=FIELDS, collapseBoxSetItems="false")
        return d.get("Items", []), d.get("TotalRecordCount", 0)

    def children(self, parent_id):
        """Inhoud van een collectie (BoxSet) of map, niet recursief."""
        d = self.get("/Items", userId=self.user_id, parentId=parent_id, sortBy="ProductionYear,SortName",
                     fields=FIELDS)
        return d.get("Items", [])

    def seasons(self, series_id):
        return self.get(f"/Shows/{series_id}/Seasons", userId=self.user_id, fields=FIELDS).get("Items", [])

    def episodes(self, series_id, season_id):
        return self.get(f"/Shows/{series_id}/Episodes", userId=self.user_id, seasonId=season_id,
                        fields=FIELDS).get("Items", [])

    def item(self, item_id):
        return self.get(f"/Items/{item_id}", userId=self.user_id, fields=FIELDS)

    def search(self, text, limit=48):
        return self.get("/Items", userId=self.user_id, searchTerm=text, recursive="true", limit=limit,
                        includeItemTypes="Movie,Series,Episode,Video", fields=FIELDS).get("Items", [])

    def set_played(self, item_id, played):
        self.call("POST" if played else "DELETE", f"/UserPlayedItems/{item_id}", {"userId": self.user_id})

    def image_url(self, item_id, kind="Primary", width=400):
        return f"{self.server}/Items/{item_id}/Images/{kind}?maxWidth={width}&quality=85"

    # -- afspelen ------------------------------------------------------------------------------
    def playback(self, item_id, start_sec=0):
        """{"url", "method", "session", "source", "subs": [url], "duration"} voor mpv."""
        d = self.post(f"/Items/{item_id}/PlaybackInfo",
                      {"DeviceProfile": device_profile(), "UserId": self.user_id, "AutoOpenLiveStream": True,
                       "StartTimeTicks": int(start_sec * TICKS)},
                      userId=self.user_id)
        if d.get("ErrorCode"):
            raise JfError({"NotAllowed": "Afspelen niet toegestaan op deze server",
                           "NoCompatibleStream": "Geen afspeelbare versie gevonden"}.get(d["ErrorCode"], d["ErrorCode"]))
        sources = d.get("MediaSources") or []
        if not sources:
            raise JfError("Geen afspeelbare versie gevonden")
        src = sources[0]
        session = d.get("PlaySessionId", "")
        q = {"static": "true", "mediaSourceId": src["Id"], "playSessionId": session, "deviceId": self.device_id,
             "ApiKey": self.token}
        if src.get("SupportsDirectPlay") or src.get("SupportsDirectStream"):
            method = "DirectPlay" if src.get("SupportsDirectPlay") else "DirectStream"
            url = f"{self.server}/Videos/{item_id}/stream?" + urllib.parse.urlencode(q)
        elif src.get("TranscodingUrl"):
            method = "Transcode"
            url = self.server + src["TranscodingUrl"]
            if "apikey=" not in url.lower():
                url += ("&" if "?" in url else "?") + "ApiKey=" + urllib.parse.quote(self.token)
        else:
            raise JfError("Geen afspeelbare versie gevonden")
        subs = []
        for st in src.get("MediaStreams") or []:
            if st.get("Type") == "Subtitle" and st.get("DeliveryMethod") == "External" and st.get("DeliveryUrl"):
                u = self.server + st["DeliveryUrl"]
                if "apikey=" not in u.lower():
                    u += ("&" if "?" in u else "?") + "ApiKey=" + urllib.parse.quote(self.token)
                subs.append(u)
        return {"url": url, "method": method, "session": session, "source": src["Id"], "subs": subs,
                "duration": (src.get("RunTimeTicks") or 0) / TICKS}

    def report(self, what, item_id, play, pos, paused=False):
        body = {"ItemId": item_id, "MediaSourceId": play["source"], "PlaySessionId": play["session"],
                "PositionTicks": int(max(0, pos) * TICKS), "IsPaused": bool(paused), "CanSeek": True,
                "PlayMethod": play["method"]}
        path = {"start": "/Sessions/Playing", "progress": "/Sessions/Playing/Progress",
                "stop": "/Sessions/Playing/Stopped"}[what]
        if what == "progress":
            body["EventName"] = "pause" if paused else "timeupdate"
        self.post(path, body)
        if what == "stop" and play["method"] == "Transcode":
            try:
                self.call("DELETE", "/Videos/ActiveEncodings", {"deviceId": self.device_id,
                                                                "playSessionId": play["session"]})
            except JfError:
                pass


# ---------------------------------------------------------------- items voor het scherm
def norm(it):
    """Een Jellyfin-item in de vorm die de schermen gebruiken."""
    ud = it.get("UserData") or {}
    run = (it.get("RunTimeTicks") or 0) / TICKS
    resume = (ud.get("PlaybackPositionTicks") or 0) / TICKS
    tags = it.get("ImageTags") or {}
    typ = it.get("Type", "")
    out = {"id": it["Id"], "type": typ, "name": it.get("Name", ""), "series": it.get("SeriesName", ""),
           "series_id": it.get("SeriesId", ""), "season_id": it.get("SeasonId", ""),
           "season": it.get("ParentIndexNumber"), "episode": it.get("IndexNumber"),
           "year": it.get("ProductionYear"), "runtime": run, "resume": resume,
           "pct": (resume / run) if run and resume else (ud.get("PlayedPercentage") or 0) / 100 or None,
           "played": bool(ud.get("Played")), "unplayed": ud.get("UnplayedItemCount"),
           "overview": (it.get("Overview") or "").strip(), "rating": it.get("OfficialRating", ""),
           "stars": it.get("CommunityRating"), "kind": it.get("CollectionType", ""),
           "genres": it.get("Genres") or [], "count": it.get("ChildCount")}
    # breed beeld (16:9) en poster (2:3)
    if tags.get("Thumb"):
        out["wide"] = (it["Id"], "Thumb")
    elif it.get("BackdropImageTags"):
        out["wide"] = (it["Id"], "Backdrop")
    elif typ in ("Episode", "Video", "CollectionFolder", "UserView") and tags.get("Primary"):
        out["wide"] = (it["Id"], "Primary")
    elif it.get("ParentThumbItemId"):
        out["wide"] = (it["ParentThumbItemId"], "Thumb")
    elif it.get("ParentBackdropItemId"):
        out["wide"] = (it["ParentBackdropItemId"], "Backdrop")
    else:
        out["wide"] = (it["Id"], "Primary") if tags.get("Primary") else None
    if typ == "Episode" and it.get("SeriesId"):
        out["poster"] = (it["SeriesId"], "Primary")
    else:
        out["poster"] = (it["Id"], "Primary") if tags.get("Primary") else None
    out["backdrop"] = ((it["Id"], "Backdrop") if it.get("BackdropImageTags")
                       else (it["ParentBackdropItemId"], "Backdrop") if it.get("ParentBackdropItemId") else None)
    return out


def ep_label(it):
    if it["type"] != "Episode":
        return ""
    s, e = it.get("season"), it.get("episode")
    return f"S{s:02d}E{e:02d}" if s is not None and e is not None else ""


def runtime_label(sec):
    m = int(round(sec / 60))
    return f"{m // 60} u {m % 60:02d}" if m >= 60 else f"{m} min" if m else ""


def clock(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


class JfImages:
    """Plaatjes van de server: ophalen op de achtergrond, bewaren op de Wyse, passend maken."""

    def __init__(self, cache_dir, events, client_fn):
        self.dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.events, self.client_fn = events, client_fn
        self.mem, self.fitted, self.busy = {}, {}, set()
        self.todo = queue.Queue()
        for _ in range(2):
            threading.Thread(target=self._worker, daemon=True).start()

    @staticmethod
    def key(ref, width):
        return f"{ref[0]}-{ref[1]}-{width}"

    def _path(self, key):
        return os.path.join(self.dir, hashlib.sha1(key.encode()).hexdigest()[:20] + ".jpg")

    def _worker(self):
        from PIL import Image
        while True:
            ref, width, key = self.todo.get()
            try:
                cl = self.client_fn()
                status, data = cl.opener("GET", cl.image_url(ref[0], ref[1], width), None,
                                         {"Authorization": cl.auth_header()})
                if status >= 400:
                    raise OSError(status)
                img = Image.open(io.BytesIO(data)).convert("RGB")
                img.save(self._path(key), quality=85)
                self.events.put(("jf-img", key))
            except Exception:
                self.mem[key] = None
            finally:
                self.busy.discard(key)

    def get(self, ref, width, w, h):
        """Passend bijgesneden plaatje, of None als het (nog) niet binnen is."""
        if not ref:
            return None
        key = self.key(ref, width)
        fk = (key, w, h)
        if fk in self.fitted:
            return self.fitted[fk]
        img = self.mem.get(key)
        if img is None and key not in self.mem:
            path = self._path(key)
            if os.path.exists(path):
                from PIL import Image
                try:
                    img = self.mem[key] = Image.open(path).convert("RGB")
                    if len(self.mem) > 250:
                        self.mem.pop(next(iter(self.mem)))
                except OSError:
                    os.unlink(path)
            elif key not in self.busy:
                self.busy.add(key)
                self.todo.put((ref, width, key))
        if img is None:
            return None
        from PIL import Image
        sc = max(w / img.width, h / img.height)
        im = img.resize((max(1, round(img.width * sc)), max(1, round(img.height * sc))), Image.LANCZOS)
        left, top = (im.width - w) // 2, (im.height - h) // 2
        im = im.crop((left, top, left + w, top + h))
        if len(self.fitted) > 200:
            self.fitted.pop(next(iter(self.fitted)))
        self.fitted[fk] = im
        return im

    def prune(self, keep=1500):
        try:
            files = sorted((os.path.getmtime(os.path.join(self.dir, f)), f) for f in os.listdir(self.dir))
            for _, f in files[:-keep]:
                os.unlink(os.path.join(self.dir, f))
        except OSError:
            pass


# ---------------------------------------------------------------- de app
HOME_ROWS = 2          # rijen tegelijk in beeld op het startscherm
HOME_COLS = 5
GRID_COLS, GRID_ROWS = 7, 2
EP_ROWS = 4


class JellyfinMixin:
    def _init_jellyfin(self):
        self.jf = {"view": "home", "stack": [], "busy": "", "error": "", "rows": [], "row": 0, "col": {},
                   "grid": None, "series": None, "detail": None, "search": None, "login": None,
                   "kbd": False, "query": "", "kx": 0, "ky": 1}
        self.jf_play_info = None
        self.jf_images = None
        self._jf_client = None
        self.jf_last_report = 0

    # -- verbinding ----------------------------------------------------------------------------
    def jf_device_id(self):
        did = self.settings["jf_device_id"]
        if not did:
            try:
                seed = open("/etc/machine-id").read().strip()
            except OSError:
                seed = socket.gethostname() + str(time.time())
            did = "wysevision-" + hashlib.sha1(seed.encode()).hexdigest()[:16]
            self.change_setting("jf_device_id", did)
        return did

    def jf_client(self):
        st = self.settings
        key = (st["jf_server"], st["jf_token"], st["jf_user_id"])
        if self._jf_client is None or self._jf_key != key:
            from .settings import _read_version
            self._jf_client = JfClient(st["jf_server"], self.jf_device_id(), _read_version(), st["jf_token"],
                                       st["jf_user_id"], opener=getattr(self, "jf_opener", None))
            self._jf_key = key
        return self._jf_client

    def jf_logged_in(self):
        return bool(self.settings["jf_server"] and self.settings["jf_token"])

    def jf_bg(self, fn, kind):
        """Achtergrondwerk; bij 'niet meer ingelogd' terug naar inloggen."""
        def run():
            try:
                return fn()
            except JfError as e:
                return {"__error": str(e), "__code": e.code}
        self._bg(run, kind)

    # -- openen en schermen --------------------------------------------------------------------
    def _jf_show(self):
        """Het Jellyfin-scherm in beeld zetten, zonder verder iets te starten."""
        self.close_overlay()
        self.overlay = "jellyfin"
        if self.jf_images is None:
            self.jf_images = JfImages(os.path.expanduser("~/.cache/tvclient/jellyfin"), self.events, self.jf_client)
            self.jf_images.prune()
        if self.painter is not None:
            self.painter.jf_images = self.jf_images

    def open_jellyfin(self):
        self._jf_show()
        if not self.jf_logged_in():
            self.jf_open_login()
        else:
            j = self.jf
            if j["view"] == "login":
                j["view"] = "home"
            if not j["rows"] or j["view"] == "home":
                self.jf_load_home()
        self.dirty = True

    def jf_open_login(self):
        j = self.jf
        j.update(view="login", stack=[], error="")
        j["login"] = {"step": "server" if not self.settings["jf_server"] else "start", "found": None,
                      "sel": 0, "code": "", "secret": "", "qc": None, "msg": ""}
        if not self.settings["jf_server"]:
            self.jf_bg(lambda: discover(), "jf-found")
        else:
            self.jf_login_start()

    # -- invulvelden (setup.FIELDS) -------------------------------------------------------------
    def jf_field_back(self):
        self.open_jellyfin()

    def jf_after_server(self, url):
        self.change_setting("jf_token", "")
        self.jf.update(rows=[], stack=[])
        self.open_jellyfin()

    def jf_after_user(self, name):
        self.open_field_input("jf_pass")

    def jf_after_pass(self, password):
        self._jf_show()
        lg = self.jf.get("login") or {}
        self.jf["view"] = "login"
        self.jf["login"] = dict(lg, step="busy", msg="Inloggen…")
        cl, user = self.jf_client(), self.settings["jf_user"]
        self.jf_bg(lambda: cl.login(user, password), "jf-login-name")

    def jf_logout(self):
        if self.settings["jf_token"]:
            cl = self.jf_client()
            self._bg(cl.logout, "jf-report")
        for k in ("jf_token", "jf_user_id"):
            self.change_setting(k, "")
        self.jf.update(rows=[], view="home", stack=[])
        self.flash("Uitgelogd bij Jellyfin", seconds=2)

    def jf_login_start(self):
        """Server bekend: Quick Connect starten (of naar naam en wachtwoord als dat uit staat)."""
        lg = self.jf["login"]
        lg.update(step="busy", msg="Verbinden met de server…")
        cl = self.jf_client()

        def run():
            info = cl.info()
            if not cl.quick_connect_enabled():
                return {"info": info, "qc": False}
            secret, code = cl.quick_connect_start()
            return {"info": info, "qc": True, "secret": secret, "code": code}
        self.jf_bg(run, "jf-login")

    def jf_load_home(self):
        j = self.jf
        j["busy"] = "Laden…" if not j["rows"] else ""
        cl = self.jf_client()

        def run():
            libs = cl.libraries()
            rows = []
            res = [norm(i) for i in cl.resume()]
            if res:
                rows.append({"title": "Verder kijken", "items": res, "kind": "play"})
            nxt = [norm(i) for i in cl.next_up()]
            if nxt:
                rows.append({"title": "Volgende afleveringen", "items": nxt, "kind": "play"})
            rows.append({"title": "Bibliotheken", "items": [norm(i) for i in libs], "kind": "libs"})
            for lib in libs:
                try:
                    lat = [norm(i) for i in cl.latest(lib["Id"])]
                except JfError:
                    lat = []
                if lat:
                    rows.append({"title": "Nieuw in " + lib.get("Name", ""), "items": lat, "kind": "open"})
            return rows
        self.jf_bg(run, "jf-home")

    def handle_jellyfin(self, kind, data):
        if not kind.startswith("jf-"):
            return False
        j = self.jf
        if kind == "jf-img":
            if self.overlay == "jellyfin":
                self.dirty = True
            return True
        if kind.endswith("-error"):
            j["busy"] = ""
            j["error"] = "Er ging iets mis met Jellyfin"
            self.dirty = True
            return True
        if isinstance(data, dict) and "__error" in data:
            j["busy"] = ""
            if data["__code"] == 401 and kind != "jf-login-name":
                self.change_setting("jf_token", "")
                self.flash("Opnieuw inloggen bij Jellyfin", "De server kent deze Wyse niet meer", seconds=4)
                if self.overlay == "jellyfin":
                    self.jf_open_login()
            elif kind in ("jf-login", "jf-qc-check", "jf-qc-login", "jf-login-name"):
                lg = j.get("login") or {}
                lg.update(step="error", msg=data["__error"])
            elif kind == "jf-play":
                self.toast = None
                self.flash("Afspelen lukt niet", data["__error"], seconds=4)
            elif kind not in ("jf-report", "jf-played"):
                j["error"] = data["__error"]
            self.dirty = True
            return True
        getattr(self, "_jf_" + kind[3:].replace("-", "_"))(data)
        self.dirty = True
        return True

    # -- antwoorden van de achtergrond ---------------------------------------------------------
    def _jf_found(self, servers):
        lg = self.jf.get("login")
        if lg and lg["step"] == "server":
            lg["found"] = servers

    def _jf_login(self, d):
        lg = self.jf["login"]
        self.change_setting("jf_server_name", d["info"]["name"])
        if not d["qc"]:
            lg.update(step="name", msg="Quick Connect staat uit op je server. Log in met naam en wachtwoord.")
            return
        lg.update(step="qc", code=d["code"], secret=d["secret"], qc=time.time(), msg="")

    def _jf_qc_check(self, ok):
        lg = self.jf.get("login")
        if ok and lg and lg["step"] == "qc":
            cl = self.jf_client()
            secret = lg["secret"]
            lg["step"] = "busy"
            lg["msg"] = "Inloggen…"
            self.jf_bg(lambda: cl.quick_connect_login(secret), "jf-qc-login")

    def _jf_qc_login(self, d):
        self.jf_logged(d)

    def _jf_login_name(self, d):
        self.jf_logged(d)

    def jf_logged(self, d):
        self.change_setting("jf_token", d["token"])
        self.change_setting("jf_user_id", d["user_id"])
        self.change_setting("jf_user", d["user"])
        self.flash("Ingelogd bij Jellyfin", d["user"], color=self.painter_accent(), seconds=3)
        self.jf.update(view="home", stack=[], rows=[], login=None)
        if self.overlay == "jellyfin":
            self.jf_load_home()

    def _jf_home(self, rows):
        j = self.jf
        j["busy"], j["error"] = "", ""
        j["rows"] = rows
        j["row"] = min(j["row"], max(0, len(rows) - 1))

    def _jf_grid(self, d):
        g = self.jf.get("grid")
        if not g or g["id"] != d["id"]:
            return
        if d["start"] == 0:
            g["items"] = d["items"]
        else:
            g["items"] += d["items"]
        g["total"], g["loading"] = d["total"], False
        self.jf["busy"] = ""

    def _jf_series(self, d):
        s = self.jf.get("series")
        if not s or s["id"] != d["id"]:
            return
        if "seasons" in d:
            s["seasons"] = d["seasons"]
            want = d.get("want_season")
            s["season"] = next((i for i, x in enumerate(s["seasons"]) if x["id"] == want), 0)
            s["eps"] = d.get("eps")
            s["sel"] = next((i for i, e in enumerate(s["eps"] or []) if e["id"] == d.get("want_ep")), 0)
            if s["eps"] and not d.get("want_ep"):
                s["sel"] = next((i for i, e in enumerate(s["eps"]) if not e["played"]), 0)
        else:
            if s["seasons"] and s["seasons"][s["season"]]["id"] == d["season_id"]:
                s["eps"] = d["eps"]
                s["sel"] = next((i for i, e in enumerate(s["eps"]) if not e["played"]), 0)
        self.jf["busy"] = ""

    def _jf_search(self, d):
        sr = self.jf.get("search")
        if sr and sr["query"] == d["query"]:
            sr["items"], sr["busy"] = d["items"], False

    def _jf_play(self, d):
        it, info, from_start = d["item"], d["play"], d["from_start"]
        uuid = "jf:" + it["id"]
        if from_start or not it.get("resume"):
            self.resume.pop(uuid, None)
        else:
            self.resume[uuid] = int(it["resume"])
        title = it["name"] if it["type"] != "Episode" else f"{it['series']} · {ep_label(it)} {it['name']}".strip()
        opts = ["force-media-title=" + mpv_quote(title), "cache-pause-initial=no"]
        for s in info["subs"]:
            opts.append("sub-files-append=" + mpv_quote(s))
        rec = {"uuid": uuid, "title": title, "duration": info["duration"] or it.get("runtime") or 0,
               "play_url": info["url"], "mpv_opts": ",".join(opts), "kind": "jellyfin", "return_to": "jellyfin",
               "jf_item": it}
        self.jf_play_info = dict(info, item=it["id"])
        self.toast = None
        self.play_recording(rec)
        if info["method"] == "Transcode":
            self.flash("Jellyfin zet deze video om", "De Wyse kan het origineel niet zelf afspelen", seconds=3)
        cl = self.jf_client()
        start = 0 if from_start else it.get("resume") or 0
        play = self.jf_play_info
        self.jf_last_report = time.time()
        self.jf_bg(lambda: cl.report("start", it["id"], play, start), "jf-report")

    def _jf_report(self, _):
        pass

    def _jf_played(self, d):
        self.flash("Gemarkeerd als gezien" if d["played"] else "Gemarkeerd als niet gezien", seconds=2)
        for it in self.jf_visible_items():
            if it["id"] == d["id"]:
                it["played"] = d["played"]
                it["pct"] = None
                it["resume"] = 0

    # -- afspelen ------------------------------------------------------------------------------
    def jf_play(self, it, from_start=False):
        if it["type"] not in ("Movie", "Episode", "Video", "MusicVideo"):
            return self.jf_open(it)
        cl = self.jf_client()
        start = 0 if from_start else it.get("resume") or 0
        self.flash("Laden…", it["name"], color=self.painter_accent(), seconds=20)
        self.jf_bg(lambda: {"item": it, "play": cl.playback(it["id"], start), "from_start": from_start}, "jf-play")

    def jf_tick(self, t):
        rec = self.rec_play
        lg = self.jf.get("login")
        if lg and lg.get("step") == "qc" and self.overlay == "jellyfin" and t - lg.get("checked", 0) > 2:
            lg["checked"] = t
            if t - lg["qc"] > 600:                           # code verlopen: nieuwe
                self.jf_login_start()
            else:
                cl, secret = self.jf_client(), lg["secret"]
                self.jf_bg(lambda: cl.quick_connect_done(secret), "jf-qc-check")
        if rec and rec.get("kind") == "jellyfin" and self.jf_play_info and t - self.jf_last_report >= 10 \
                and self.pos is not None:
            self.jf_last_report = t
            cl, play, pos, paused = self.jf_client(), self.jf_play_info, self.pos, self.paused
            self.jf_bg(lambda: cl.report("progress", play["item"], play, pos, paused), "jf-report")

    def jf_stopped(self, rec, finished):
        """Uit stop_recording_playback: voortgang naar Jellyfin en de lijsten bijwerken."""
        play = self.jf_play_info
        self.jf_play_info = None
        if not play:
            return
        pos = (rec.get("duration") or self.duration or 0) if finished else (self.pos or 0)
        cl = self.jf_client()
        self.jf_bg(lambda: cl.report("stop", play["item"], play, pos), "jf-report")
        it = rec.get("jf_item")
        if it:
            if finished or (it.get("runtime") and pos > it["runtime"] * 0.9):
                it.update(played=True, resume=0, pct=None)
            else:
                it.update(resume=pos, pct=(pos / it["runtime"]) if it.get("runtime") else None)
        threading.Timer(1.5, lambda: self.events.put(("jf-refresh", None))).start()

    def _jf_refresh(self, _):
        if self.jf_logged_in():
            self.jf_load_home()
            s = self.jf.get("series")
            if s and s.get("seasons"):
                self.jf_load_season()

    # -- navigeren -----------------------------------------------------------------------------
    def jf_push(self, view):
        self.jf["stack"].append(self.jf["view"])
        self.jf["view"] = view

    def jf_back(self):
        j = self.jf
        if j["kbd"]:
            j["kbd"] = False
            if j["view"] == "search" and not (j.get("search") or {}).get("items"):
                self.jf_back()
            return
        if j["stack"]:
            j["view"] = j["stack"].pop()
        else:
            self.close_overlay()
            self.open_apps()

    def jf_open(self, it):
        """OK op een tegel: bibliotheek, serie, seizoen of collectie openen, film tonen."""
        t = it["type"]
        cl = self.jf_client()
        if t in ("CollectionFolder", "UserView", "Folder", "BoxSet"):
            self.jf["grid"] = {"id": it["id"], "title": it["name"], "items": [], "total": 0, "sel": 0, "top": 0,
                               "sort": "az", "loading": True, "box": t == "BoxSet"}
            self.jf_push("grid")
            self.jf["busy"] = "Laden…"
            self.jf_load_grid(0)
        elif t in ("Series", "Season", "Episode"):
            sid = it["id"] if t == "Series" else it["series_id"]
            want_season = it["id"] if t == "Season" else it.get("season_id")
            want_ep = it["id"] if t == "Episode" else None
            self.jf["series"] = {"id": sid, "title": it["series"] if t != "Series" else it["name"],
                                 "item": it if t == "Series" else None, "seasons": None, "season": 0, "eps": None,
                                 "sel": 0, "focus": "eps"}
            self.jf_push("series")
            self.jf["busy"] = "Laden…"

            def run():
                seasons = [norm(x) for x in cl.seasons(sid)]
                season = next((x for x in seasons if x["id"] == want_season), seasons[0] if seasons else None)
                eps = [norm(x) for x in cl.episodes(sid, season["id"])] if season else []
                return {"id": sid, "seasons": seasons, "eps": eps, "want_season": season and season["id"],
                        "want_ep": want_ep}
            self.jf_bg(run, "jf-series")
        else:
            self.jf["detail"] = {"item": it, "btn": 0}
            self.jf_push("detail")

    def jf_load_grid(self, start):
        g = self.jf["grid"]
        cl = self.jf_client()
        gid, sort, box = g["id"], g["sort"], g["box"]
        sort_by, order = {"az": ("SortName", "Ascending"), "new": ("DateCreated,SortName", "Descending"),
                          "year": ("ProductionYear,SortName", "Descending")}[sort]

        def run():
            if box:
                items = [norm(i) for i in cl.children(gid)]
                return {"id": gid, "start": 0, "items": items, "total": len(items)}
            items, total = cl.items(gid, start, PAGE, sort_by, order)
            return {"id": gid, "start": start, "items": [norm(i) for i in items], "total": total}
        g["loading"] = True
        self.jf_bg(run, "jf-grid")

    def jf_load_season(self):
        s = self.jf["series"]
        cl = self.jf_client()
        sid, season = s["id"], s["seasons"][s["season"]]
        s["eps"] = None
        self.jf_bg(lambda: {"id": sid, "season_id": season["id"],
                            "eps": [norm(x) for x in cl.episodes(sid, season["id"])]}, "jf-series")

    def jf_visible_items(self):
        j = self.jf
        out = [it for r in j["rows"] for it in r["items"]]
        if j.get("grid"):
            out += j["grid"]["items"]
        if j.get("series") and j["series"].get("eps"):
            out += j["series"]["eps"]
        if j.get("search") and j["search"].get("items"):
            out += j["search"]["items"]
        if j.get("detail"):
            out.append(j["detail"]["item"])
        return out

    def jf_toggle_played(self, it):
        cl = self.jf_client()
        new = not it["played"]
        self.jf_bg(lambda: (cl.set_played(it["id"], new), {"id": it["id"], "played": new})[1], "jf-played")

    def jf_open_search(self):
        self.jf["search"] = {"query": "", "items": [], "sel": 0, "busy": False}
        self.jf.update(kbd=True, query="", kx=0, ky=1)
        self.jf_push("search")

    def jf_run_search(self):
        j = self.jf
        q = j["query"].strip()
        if len(q) < 2:
            return
        j["kbd"] = False
        sr = j["search"]
        sr.update(query=q, items=[], sel=0, busy=True)
        cl = self.jf_client()
        self.jf_bg(lambda: {"query": q, "items": [norm(i) for i in cl.search(q)]}, "jf-search")

    def jf_raw(self, name):
        from .keys import TYPE_KEYS
        j = self.jf
        if self.overlay != "jellyfin" or not j["kbd"]:
            return False
        if name == "KEY_BACKSPACE":
            j["query"] = j["query"][:-1]
            return True
        if name in ("KEY_ENTER", "KEY_KPENTER") and j.get("typed"):
            self.jf_run_search()
            return True
        if name in TYPE_KEYS:
            j["typed"] = True
            j["query"] = (j["query"] + TYPE_KEYS[name].lower())[:60]
            return True
        return False

    def jf_phone_text(self, text, submit):
        j = self.jf
        if j["view"] != "search":
            self.jf_open_search()
        j["query"], j["kbd"] = text.lower()[:60], True
        if submit:
            self.jf_run_search()

    # -- toetsen -------------------------------------------------------------------------------
    def key_jellyfin(self, key):
        j = self.jf
        self.dirty = True
        if key in ("BACK", "HOME") and not j["kbd"]:
            if key == "HOME":
                self.close_overlay()
                return self.open_home()
            return self.jf_back()
        if j["kbd"]:
            return self.jf_key_kbd(key)
        if key == "SEARCH" and j["view"] != "login":
            return self.jf_open_search()
        handler = {"login": self.jf_key_login, "home": self.jf_key_home, "grid": self.jf_key_grid,
                   "series": self.jf_key_series, "detail": self.jf_key_detail, "search": self.jf_key_grid}
        handler[j["view"]](key)

    def jf_key_kbd(self, key):
        j = self.jf
        rows = self.kbd_rows("youtube")
        j["ky"] = min(j["ky"], len(rows) - 1)
        if key in ("UP", "DOWN", "LEFT", "RIGHT"):
            j["typed"] = False
            j["kx"], j["ky"] = kbd_move(rows, j["kx"], j["ky"], key)
        elif key == "OK":
            k = kbd_at(rows, j["kx"], j["ky"])
            if k == "SPATIE":
                j["query"] += " "
            elif k == "←":
                j["query"] = j["query"][:-1]
            elif k == "WIS":
                j["query"] = ""
            elif k == "ZOEK":
                self.jf_run_search()
            else:
                j["query"] = (j["query"] + k.lower())[:60]
        elif key.isdigit():
            j["query"] += key
        elif key in ("BACK", "HOME"):
            self.jf_back()

    def jf_key_login(self, key):
        lg = self.jf["login"]
        st = lg["step"]
        if st == "server":
            opts = (lg["found"] or []) + [None]
            if key in ("UP", "DOWN"):
                lg["sel"] = (lg["sel"] + (1 if key == "DOWN" else -1)) % len(opts)
            elif key == "OK":
                pick = opts[lg["sel"]]
                if pick is None:
                    self.open_field_input("jf_server")
                else:
                    self.change_setting("jf_server", pick["address"])
                    self.jf_login_start()
        elif st == "name":
            if key == "OK":
                self.open_field_input("jf_user")
        elif st in ("error", "qc"):
            if key == "OK":
                if st == "error" or lg.get("btn") == 1:
                    self.jf_login_start()
            elif key in ("LEFT", "RIGHT") and st == "qc":
                lg["btn"] = 1 - lg.get("btn", 0)
            elif key == "DOWN" and st == "qc":
                lg.update(step="name", msg="")
            if key == "UP" and st == "error":
                lg.update(step="server", found=None, sel=0)
                self.jf_bg(lambda: discover(), "jf-found")

    def jf_key_home(self, key):
        j = self.jf
        rows = j["rows"]
        if not rows:
            if key == "OK" and j["error"]:
                self.jf_load_home()
            return
        r = min(j["row"], len(rows) - 1)
        c = j["col"].get(r, 0)
        if key == "UP":
            j["row"] = max(0, r - 1)
        elif key == "DOWN":
            j["row"] = min(len(rows) - 1, r + 1)
        elif key in ("LEFT", "RIGHT"):
            n = len(rows[r]["items"])
            j["col"][r] = max(0, min(n - 1, c + (1 if key == "RIGHT" else -1)))
        elif key in ("CHUP", "CHDN"):
            n = len(rows[r]["items"])
            j["col"][r] = max(0, min(n - 1, c + (HOME_COLS if key == "CHDN" else -HOME_COLS)))
        elif key in ("OK", "INFO", "PLAYPAUSE") and rows[r]["items"]:
            it = rows[r]["items"][c]
            if key == "INFO" and it["type"] in ("Movie", "Episode", "Video", "Series"):
                self.jf["detail"] = {"item": it, "btn": 0}
                return self.jf_push("detail")
            if rows[r]["kind"] == "play" or key == "PLAYPAUSE":
                return self.jf_play(it)
            self.jf_open(it)
        elif key == "REC":                              # rood: opnieuw laden
            self.jf_load_home()

    def jf_grid_state(self):
        j = self.jf
        return j["grid"] if j["view"] == "grid" else j["search"]

    def jf_key_grid(self, key):
        g = self.jf_grid_state()
        items = g["items"] or []
        if not items:
            if key == "OK" and self.jf["view"] == "search":
                self.jf["kbd"] = True
            return
        n = len(items)
        s = g["sel"]
        step = {"LEFT": -1, "RIGHT": 1, "UP": -GRID_COLS, "DOWN": GRID_COLS,
                "CHUP": -GRID_COLS * GRID_ROWS, "CHDN": GRID_COLS * GRID_ROWS}.get(key)
        if step:
            s = max(0, min(n - 1, s + step))
            if key == "UP" and g["sel"] < GRID_COLS and self.jf["view"] == "search":
                self.jf["kbd"] = True
            g["sel"] = s
            if self.jf["view"] == "grid" and not g["loading"] and n < g["total"] and s >= n - GRID_COLS * 3:
                self.jf_load_grid(n)
        elif key in ("OK", "PLAYPAUSE"):
            it = items[s]
            if key == "PLAYPAUSE" or it["type"] == "Episode":
                return self.jf_play(it)
            self.jf_open(it)
        elif key == "INFO":
            self.jf["detail"] = {"item": items[s], "btn": 0}
            self.jf_push("detail")
        elif key == "JF_SORT" and self.jf["view"] == "grid" and not g["box"]:
            order = ["az", "new", "year"]
            g["sort"] = order[(order.index(g["sort"]) + 1) % 3]
            g.update(sel=0, top=0, items=[])
            self.jf_load_grid(0)

    def jf_key_series(self, key):
        s = self.jf["series"]
        if not s["seasons"]:
            return
        eps = s["eps"] or []
        if key in ("LEFT", "RIGHT"):
            ns = max(0, min(len(s["seasons"]) - 1, s["season"] + (1 if key == "RIGHT" else -1)))
            if ns != s["season"]:
                s["season"] = ns
                self.jf_load_season()
        elif key in ("UP", "DOWN") and eps:
            s["sel"] = max(0, min(len(eps) - 1, s["sel"] + (1 if key == "DOWN" else -1)))
        elif key in ("CHUP", "CHDN") and eps:
            s["sel"] = max(0, min(len(eps) - 1, s["sel"] + (EP_ROWS if key == "CHDN" else -EP_ROWS)))
        elif key in ("OK", "PLAYPAUSE") and eps:
            self.jf_play(eps[s["sel"]])
        elif key == "INFO" and eps:
            self.jf["detail"] = {"item": eps[s["sel"]], "btn": 0}
            self.jf_push("detail")
        elif key == "JF_PLAYED" and eps:
            self.jf_toggle_played(eps[s["sel"]])

    def jf_detail_buttons(self, it):
        if it["type"] == "Series":
            return [("open", "Afleveringen"), ("played", "Niet gezien" if it["played"] else "Alles gezien")]
        btns = []
        if it.get("resume"):
            btns += [("resume", "Verder vanaf " + clock(it["resume"])), ("start", "Vanaf het begin")]
        else:
            btns.append(("start", "Afspelen"))
        if it["type"] == "Episode":
            btns.append(("series", "Naar de serie"))
        btns.append(("played", "Niet gezien" if it["played"] else "Gezien"))
        return btns

    def jf_key_detail(self, key):
        d = self.jf["detail"]
        it = d["item"]
        btns = self.jf_detail_buttons(it)
        if key in ("LEFT", "RIGHT"):
            d["btn"] = max(0, min(len(btns) - 1, d["btn"] + (1 if key == "RIGHT" else -1)))
        elif key in ("OK", "PLAYPAUSE"):
            what = btns[min(d["btn"], len(btns) - 1)][0] if key == "OK" else ("resume" if it.get("resume") else "start")
            if what == "resume":
                self.jf_play(it)
            elif what == "start":
                self.jf_play(it, from_start=True)
            elif what in ("open", "series"):
                self.jf_open(it)
            elif what == "played":
                self.jf_toggle_played(it)
        elif key == "JF_PLAYED":
            self.jf_toggle_played(it)

    # -- beeldmodel ----------------------------------------------------------------------------
    def _vm_jellyfin(self):
        j = self.jf
        base = {"view": j["view"], "busy": j["busy"], "error": j["error"], "kbd": j["kbd"],
                "server": self.settings["jf_server_name"],
                "user": self.settings["jf_user"] if self.settings["jf_token"] else ""}
        if j["kbd"]:
            base.update(query=j["query"], keyboard=self.kbd_rows("youtube"), kx=j["kx"], ky=j["ky"])
        v = j["view"]
        if v == "login":
            lg = dict(j["login"] or {})
            lg["found"] = [(s["name"], s["address"]) for s in (lg.get("found") or [])] if lg.get("found") is not None else None
            lg.pop("secret", None)
            base["login"] = lg
            base["address"] = self.settings["jf_server"]
        elif v == "home":
            rows = []
            r0 = j["row"]
            top = max(0, min(r0 - 1, len(j["rows"]) - HOME_ROWS))
            for ri, row in enumerate(j["rows"][top:top + HOME_ROWS], start=top):
                c = j["col"].get(ri, 0)
                start = max(0, min(c - 2, len(row["items"]) - HOME_COLS))
                cards = [self._jf_card(it, ri == r0 and i == c, "wide")
                         for i, it in enumerate(row["items"][start:start + HOME_COLS], start=start)]
                rows.append({"title": row["title"], "cards": cards, "sel": ri == r0,
                             "pos": f"{c + 1} / {len(row['items'])}" if ri == r0 else "",
                             "more_l": start > 0, "more_r": start + HOME_COLS < len(row["items"])})
            base["rows"] = rows
            sel = self._jf_sel_item()
            base["focus"] = self._jf_detail_vm(sel, short=True) if sel else None
        elif v in ("grid", "search"):
            g = j["grid"] if v == "grid" else j["search"]
            n = len(g["items"] or [])
            per = GRID_COLS * GRID_ROWS
            row = g["sel"] // GRID_COLS
            top = max(0, min(row - 1, (n - 1) // GRID_COLS - GRID_ROWS + 1)) * GRID_COLS
            g["top"] = top
            base["grid"] = {"title": g.get("title") or ("Zoeken: " + g["query"] if g.get("query") else "Zoeken"),
                            "cards": [self._jf_card(it, i == g["sel"], "poster")
                                      for i, it in enumerate((g["items"] or [])[top:top + per], start=top)],
                            "count": f"{g['sel'] + 1} / {g.get('total') or n}" if n else "",
                            "sort": {"az": "A–Z", "new": "Nieuw toegevoegd", "year": "Jaar"}.get(g.get("sort", ""), ""),
                            "loading": bool(g.get("loading") or g.get("busy")), "box": g.get("box", False),
                            "empty": "Niets gevonden" if v == "search" and g.get("query") and not g.get("busy")
                            else ""}
            sel = (g["items"] or [None])[g["sel"]] if n else None
            base["focus"] = self._jf_detail_vm(sel, short=True) if sel else None
        elif v == "series":
            s = j["series"]
            eps = s["eps"] or []
            top = max(0, min(s["sel"] - 1, len(eps) - EP_ROWS))
            base["series"] = {
                "title": s["title"], "id": s["id"],
                "seasons": [x["name"] for x in (s["seasons"] or [])], "season": s["season"],
                "eps": [{"title": (f"{e['episode']}. " if e.get("episode") is not None else "") + e["name"],
                         "overview": e["overview"], "img": e.get("wide"), "runtime": runtime_label(e["runtime"]),
                         "pct": e["pct"], "played": e["played"], "sel": i == s["sel"]}
                        for i, e in enumerate(eps[top:top + EP_ROWS], start=top)],
                "count": f"{s['sel'] + 1} / {len(eps)}" if eps else "", "loading": s["eps"] is None,
                "backdrop": (s["id"], "Backdrop"), "poster": (s["id"], "Primary")}
        elif v == "detail":
            d = j["detail"]
            base["detail"] = self._jf_detail_vm(d["item"])
            base["detail"]["buttons"] = [lbl for _, lbl in self.jf_detail_buttons(d["item"])]
            base["detail"]["btn"] = d["btn"]
        return base

    def _jf_sel_item(self):
        j = self.jf
        if not j["rows"]:
            return None
        r = min(j["row"], len(j["rows"]) - 1)
        items = j["rows"][r]["items"]
        return items[min(j["col"].get(r, 0), len(items) - 1)] if items else None

    def _jf_card(self, it, sel, shape):
        sub = []
        if it["type"] == "Episode":
            title = it["series"] or it["name"]
            sub.append((ep_label(it) + " · " if ep_label(it) else "") + it["name"])
        else:
            title = it["name"]
            if it.get("year"):
                sub.append(str(it["year"]))
            if it["type"] == "Series" and it.get("unplayed"):
                sub.append(f"{it['unplayed']} nieuw")
            elif it.get("runtime"):
                sub.append(runtime_label(it["runtime"]))
        return {"title": title, "sub": " · ".join(sub), "img": it.get(shape) or it.get("wide") or it.get("poster"),
                "pct": it["pct"] if it.get("pct") and not it["played"] else None, "played": it["played"],
                "sel": sel, "lib": it["type"] in ("CollectionFolder", "UserView")}

    def _jf_detail_vm(self, it, short=False):
        meta = []
        if it.get("year"):
            meta.append(str(it["year"]))
        if it["type"] == "Episode" and ep_label(it):
            meta.append(ep_label(it))
        if it.get("runtime"):
            meta.append(runtime_label(it["runtime"]))
        if it.get("rating"):
            meta.append(it["rating"])
        if it.get("stars"):
            meta.append(f"★ {it['stars']:.1f}".replace(".", ","))
        if it.get("genres") and not short:
            meta.append(", ".join(it["genres"][:3]))
        title = it["name"] if it["type"] != "Episode" else it["series"]
        return {"title": title, "sub": it["name"] if it["type"] == "Episode" else "", "meta": " · ".join(meta),
                "overview": it["overview"], "img": it.get("backdrop") or it.get("wide"),
                "poster": it.get("poster"), "pct": it["pct"] if not it["played"] else None,
                "played": it["played"], "type": it["type"]}
