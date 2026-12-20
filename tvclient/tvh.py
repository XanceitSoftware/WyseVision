"""Kleine client voor de HTTP/JSON-API van tvheadend."""
import json
import time
import urllib.parse

import requests
from requests.auth import HTTPBasicAuth, HTTPDigestAuth

RADIO_SERVICE_TYPES = {0x02, 0x07, 0x0A}   # DVB: digitale radio, FM-radio, advanced codec radio


def _re_escape(text):
    out = []
    for ch in text:
        out.append("\\" + ch if ch in ".^$*+?()[]{}|\\" else ch)
    return "".join(out)


class Channel:
    __slots__ = ("uuid", "name", "number", "tags", "radio", "icon", "services", "sources")

    def __init__(self, uuid, name, number, tags=(), radio=False, icon="", services=()):
        self.uuid = uuid
        self.name = name
        self.number = number
        self.tags = list(tags)
        self.radio = radio
        self.icon = icon            # pad of url van het logo
        self.services = list(services)
        self.sources = []           # netwerknamen, bijv. ["Ziggo", "IPTV"]


class Event:
    __slots__ = ("id", "channel", "start", "stop", "title", "subtitle",
                 "summary", "description", "episode", "genre", "image", "age", "year", "season", "epnum")

    def __init__(self, d):
        self.id = d.get("eventId")
        self.channel = d.get("channelUuid")
        self.start = int(d.get("start", 0))
        self.stop = int(d.get("stop", 0))
        self.title = d.get("title") or "Geen informatie"
        self.subtitle = d.get("subtitle") or ""
        self.summary = d.get("summary") or ""
        self.description = d.get("description") or ""
        self.episode = d.get("episodeOnscreen") or ""
        self.genre = d.get("genre") or []
        self.image = d.get("image") or ""
        self.age = int(d.get("ageRating") or 0)
        self.year = int(d.get("copyright_year") or d.get("first_aired_year") or 0)
        self.season = int(d.get("seasonNumber") or 0)
        self.epnum = int(d.get("episodeNumber") or 0)

    @property
    def text(self):
        return self.description or self.summary or self.subtitle


class Tvheadend:
    def __init__(self, cfg):
        self.base = cfg["url"].rstrip("/")
        self.user = cfg.get("username") or ""
        self.password = cfg.get("password") or ""
        self.profile = cfg.get("profile") or "pass"
        self.htsp_port = int(cfg.get("htsp_port") or 9982)
        self.radio_source = ""      # hoe radio is herkend (voor Instellingen)
        self.session = requests.Session()
        if self.user:
            auth_type = (cfg.get("auth") or "digest").lower()
            cls = HTTPBasicAuth if auth_type == "basic" else HTTPDigestAuth
            self.session.auth = cls(self.user, self.password)

    # -- basis --------------------------------------------------------------
    def _get(self, path, **params):
        r = self.session.get(self.base + path, params=params, timeout=8)
        r.raise_for_status()
        return r.json()

    def _post(self, path, data):
        r = self.session.post(self.base + path, data=data, timeout=8)
        r.raise_for_status()
        return r.json() if r.content else {}

    # -- gegevens -----------------------------------------------------------
    def server_info(self):
        return self._get("/api/serverinfo")

    def tags(self):
        out = []
        for t in self._get("/api/channeltag/grid", limit=1000).get("entries", []):
            if t.get("enabled", True):
                out.append({"uuid": t.get("uuid"), "name": t.get("name") or "?"})
        out.sort(key=lambda t: t["name"].lower())
        return out

    def profiles(self):
        try:
            return [e.get("val") for e in self._get("/api/profile/list").get("entries", []) if e.get("val")]
        except Exception:
            return []

    def channels(self):
        """Zenders met tags, logo, radio-herkenning en bronnen (netwerken)."""
        tags = self.tags()
        radio_tags = {t["uuid"] for t in tags if "radio" in t["name"].lower()}
        services = {}
        try:
            data = self._get("/api/mpegts/service/grid", limit=100000)
            for s in data.get("entries", []):
                services[s.get("uuid")] = (s.get("network") or "", int(s.get("dvb_servicetype") or 0))
        except Exception:
            pass
        # De indeling van tvheadend zelf, via HTSP (net als Kodi's pvr.hts)
        htsp = None
        try:
            from .htsp import channel_types
            host = urllib.parse.urlsplit(self.base).hostname or "localhost"
            htsp = channel_types(host, self.htsp_port, self.user, self.password)
        except Exception:
            htsp = None
        self.radio_source = "tvheadend (HTSP)" if htsp else "servicetype en tags"
        out = []
        for c in self._get("/api/channel/grid", limit=10000).get("entries", []):
            if not c.get("enabled", True):
                continue
            svc = c.get("services") or []
            ctags = c.get("tags") or []
            types = {services[s][1] for s in svc if s in services}
            key = (c.get("name") or "?", int(c.get("number") or 0))
            if htsp and key in htsp and htsp[key] - {""}:
                # tvheadend zegt het zelf: alle services van deze zender zijn radio
                radio = htsp[key] - {""} <= {"Radio"} or bool(radio_tags.intersection(ctags))
            else:
                radio = bool(radio_tags.intersection(ctags)) or \
                    (bool(types) and types <= RADIO_SERVICE_TYPES)
            ch = Channel(c["uuid"], c.get("name") or "?", int(c.get("number") or 0),
                         ctags, radio, c.get("icon_public_url") or "", svc)
            ch.sources = sorted({services[s][0] for s in svc if s in services and services[s][0]})
            out.append(ch)
        out.sort(key=lambda c: (c.number == 0, c.number, c.name.lower()))
        return out, tags

    def epg(self, hours_ahead=12):
        """Alle programma's die nu lopen of binnen `hours_ahead` uur beginnen."""
        now = int(time.time())
        flt = json.dumps([
            {"type": "numeric", "field": "stop", "value": now - 3 * 3600, "comparison": "gt"},
            {"type": "numeric", "field": "start", "value": now + hours_ahead * 3600, "comparison": "lt"},
        ])
        data = self._get("/api/epg/events/grid", limit=50000, filter=flt, sort="start", dir="ASC")
        by_channel = {}
        for e in data.get("entries", []):
            ev = Event(e)
            by_channel.setdefault(ev.channel, []).append(ev)
        for evs in by_channel.values():
            evs.sort(key=lambda e: e.start)
        return by_channel

    def recordings_active(self):
        """Zenders waarop nu wordt opgenomen, en de event-id's die zijn ingepland."""
        rec_channels, planned = set(), set()
        data = self._get("/api/dvr/entry/grid_upcoming", limit=1000)
        for e in data.get("entries", []):
            if e.get("broadcast"):
                planned.add(e.get("broadcast"))
            if (e.get("sched_status") or "").startswith("recording"):
                rec_channels.add(e.get("channel"))
        return rec_channels, planned

    def record_event(self, event_id):
        return self._post("/api/dvr/entry/create_by_event", {"event_id": event_id, "config_uuid": ""})

    def active_source(self, channel_name):
        """Van welke bron (netwerk) tvheadend deze zender nu speelt."""
        data = self._get("/api/status/subscriptions")
        for s in data.get("entries", []):
            if s.get("channel") == channel_name and s.get("service"):
                return s["service"].split("/")[0].strip()
        return ""

    def signal_status(self, channel_name):
        """Abonnement en tuneringang van deze zender (voor de signaalsterkte). Zie sigmeter.py."""
        from .sigmeter import pick_input
        subs = self._get("/api/status/subscriptions").get("entries", [])
        inputs = self._get("/api/status/inputs").get("entries", [])
        sub, entry = pick_input(subs, inputs, channel_name)
        if sub is None:
            return None
        parts = [p.strip() for p in sub["service"].split("/")]
        return {"sub": sub, "input": entry, "net": parts[0] if parts else "",
                "mux": parts[1] if len(parts) > 2 else ""}

    # -- opnames -------------------------------------------------------------
    def recordings(self):
        """Afgeronde opnames, nieuwste eerst."""
        out = []
        for e in self._get("/api/dvr/entry/grid_finished", limit=2000).get("entries", []):
            out.append({
                "uuid": e.get("uuid"),
                "title": e.get("disp_title") or "Opname",
                "subtitle": e.get("disp_subtitle") or "",
                "text": e.get("disp_description") or e.get("disp_extratext") or e.get("disp_summary") or "",
                "channel": e.get("channelname") or "",
                "start": int(e.get("start_real") or e.get("start") or 0),
                "stop": int(e.get("stop_real") or e.get("stop") or 0),
                "duration": int(e.get("duration") or 0),
                "size": int(e.get("filesize") or 0),
                "url": e.get("url") or f"dvrfile/{e.get('uuid')}",
                "status": e.get("status") or "",
                "genre": e.get("genre") or [],                    # voor de soorten (Films, Sport, …)
                "seen": int(e.get("playcount") or 0) > 0,         # gezien, als de server dat bijhoudt
            })
        out.sort(key=lambda r: r["start"], reverse=True)
        return out

    def upcoming(self):
        out = []
        for e in self._get("/api/dvr/entry/grid_upcoming", limit=1000).get("entries", []):
            out.append({"uuid": e.get("uuid"), "title": e.get("disp_title") or "Opname",
                        "subtitle": e.get("disp_subtitle") or "", "channel": e.get("channelname") or "",
                        "start": int(e.get("start") or 0), "stop": int(e.get("stop") or 0),
                        "recording": (e.get("sched_status") or "").startswith("recording"),
                        "text": e.get("disp_description") or ""})
        out.sort(key=lambda r: r["start"])
        return out

    def autorecs(self):
        out = []
        for e in self._get("/api/dvr/autorec/grid", limit=1000).get("entries", []):
            out.append({"uuid": e.get("uuid"), "title": e.get("name") or e.get("title") or "Serie",
                        "channel": e.get("channel") or "", "enabled": e.get("enabled", True),
                        "text": "Neemt alle afleveringen op" + (" (uit)" if not e.get("enabled", True) else "")})
        return out

    def delete_node(self, uuid):
        """Wist een opname, een geplande opname of een serie-opname."""
        return self._post("/api/idnode/delete", {"uuid": uuid})

    def stop_recording(self, uuid):
        return self._post("/api/dvr/entry/stop", {"uuid": uuid})

    def record_series(self, event):
        """Serie-opname via de serielink uit de EPG, anders op titel en zender."""
        try:
            res = self._post("/api/dvr/autorec/create_by_series", {"event_id": event.id, "config_uuid": ""})
            if res is not None and not res.get("error"):
                return "serie"
        except Exception:
            pass
        conf = {"enabled": True, "name": event.title, "title": "^" + _re_escape(event.title) + "$",
                "channel": event.channel, "comment": "Wysevision"}
        self._post("/api/dvr/autorec/create", {"conf": json.dumps(conf)})
        return "titel"

    def record_manual(self, channel_uuid, title, start, stop):
        """Eenmalige opname op tijd (ook voor zenders zonder gids)."""
        conf = {"enabled": True, "channel": channel_uuid, "start": int(start), "stop": int(stop),
                "title": {"dut": title, "eng": title}, "comment": "Wysevision · handmatig"}
        return self._post("/api/dvr/entry/create", {"conf": json.dumps(conf)})

    def record_timer(self, channel_uuid, title, start_hm, stop_hm, weekdays):
        """Herhalende tijdopname: elke gekozen weekdag (1 = maandag) van start tot stop."""
        conf = {"enabled": True, "name": title, "title": title + " %F", "channel": channel_uuid,
                "start": start_hm, "stop": stop_hm, "weekdays": list(weekdays),
                "comment": "Wysevision · handmatig"}
        return self._post("/api/dvr/timerec/create", {"conf": json.dumps(conf)})

    def timerecs(self):
        out = []
        names = {1: "ma", 2: "di", 3: "wo", 4: "do", 5: "vr", 6: "za", 7: "zo"}
        for e in self._get("/api/dvr/timerec/grid", limit=1000).get("entries", []):
            days = sorted(int(d) for d in (e.get("weekdays") or []))
            when = ("elke dag" if days == [1, 2, 3, 4, 5, 6, 7] else "werkdagen" if days == [1, 2, 3, 4, 5]
                    else "weekend" if days == [6, 7] else ", ".join(names.get(d, "?") for d in days))
            out.append({"uuid": e.get("uuid"), "title": e.get("name") or e.get("title") or "Tijdopname",
                        "channel": e.get("channel") or "", "enabled": e.get("enabled", True),
                        "text": f"Neemt {when} op van {e.get('start', '')} tot {e.get('stop', '')}"
                                + (" (uit)" if not e.get("enabled", True) else "")})
        return out

    def cutpoints(self, rec):
        """Reclameblokken van een opname (via HTSP), of [] als de server ze niet kent."""
        from .htsp import dvr_cutpoints
        host = urllib.parse.urlsplit(self.base).hostname or "localhost"
        return dvr_cutpoints(host, self.htsp_port, self.user, self.password,
                             rec.get("uuid") or "", rec.get("title") or "", rec.get("start") or 0)

    def recording_url(self, rec):
        return f"{self._with_auth(self.base)}/{rec['url'].lstrip('/')}"

    # -- zoeken --------------------------------------------------------------
    def search(self, text, limit=80):
        data = self._get("/api/epg/events/grid", limit=limit, title=text, fulltext=0,
                         sort="start", dir="ASC")
        return [Event(e) for e in data.get("entries", []) if int(e.get("stop", 0)) > time.time()]

    # -- urls ---------------------------------------------------------------
    def _with_auth(self, base):
        if not self.user:
            return base
        p = urllib.parse.urlsplit(base)
        cred = urllib.parse.quote(self.user, safe="") + ":" + urllib.parse.quote(self.password, safe="")
        return urllib.parse.urlunsplit((p.scheme, cred + "@" + p.netloc, p.path, "", ""))

    def stream_url(self, channel, profile=None):
        prof = urllib.parse.quote(profile or self.profile)
        return f"{self._with_auth(self.base)}/stream/channel/{channel.uuid}?profile={prof}"

    def service_url(self, service_uuid, profile=None):
        """Eén bepaalde bron van een zender (bijv. de kabel- of juist de IPTV-versie)."""
        prof = urllib.parse.quote(profile or self.profile)
        return f"{self._with_auth(self.base)}/stream/service/{service_uuid}?profile={prof}"

    def fetch_icon(self, icon):
        """Haalt de bytes van een zenderlogo (pad van tvheadend of volledige url)."""
        if icon.startswith(("http://", "https://")):
            r = requests.get(icon, timeout=8)
        else:
            r = self.session.get(self.base + "/" + icon.lstrip("/"), timeout=8)
        r.raise_for_status()
        return r.content
