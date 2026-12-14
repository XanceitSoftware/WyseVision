"""Weerwaarschuwingen van het KNMI, via MeteoAlarm, op het startscherm.

MeteoAlarm verzamelt de waarschuwingen van alle Europese weerdiensten; het KNMI levert de Nederlandse.
De feed voor Nederland (Atom, met CAP-velden) bevat per waarschuwing een gebied (provincie, Waddeneilanden of
IJsselmeergebied), de kleurcode, het soort weer, begin en eind, en een link naar het volledige CAP-bericht
met de Nederlandse uitleg. De Wyse haalt de hele lijst op en kiest zelf de gekozen provincie: er gaat
geen locatie het huis uit. Geen account of sleutel nodig.
"""
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

FEED = "https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-netherlands"
POLL = 10 * 60
WARN_SEL = 99             # home_sel van de strook op het startscherm
TIMEOUT = 15

AREAS = [("groningen", "Groningen"), ("friesland", "Friesland"), ("drenthe", "Drenthe"),
         ("overijssel", "Overijssel"), ("flevoland", "Flevoland"), ("gelderland", "Gelderland"),
         ("utrecht", "Utrecht"), ("noord-holland", "Noord-Holland"), ("zuid-holland", "Zuid-Holland"),
         ("zeeland", "Zeeland"), ("noord-brabant", "Noord-Brabant"), ("limburg", "Limburg"),
         ("waddeneilanden", "Waddeneilanden"), ("ijsselmeergebied", "IJsselmeergebied")]
ALIASES = {"friesland": ("friesland", "fryslan"), "ijsselmeergebied": ("ijsselmeergebied", "ijsselmeer")}

# MeteoAlarm-soorten (awareness_type) in gewone woorden
TYPES = {1: "Wind", 2: "Sneeuw en gladheid", 3: "Onweer", 4: "Mist", 5: "Hitte", 6: "Kou", 7: "Hoogwater aan de kust",
         8: "Natuurbrand", 9: "Lawines", 10: "Regen", 12: "Overstroming", 13: "Regen en overstroming"}
LEVELS = {2: "geel", 3: "oranje", 4: "rood"}
COLORS = {2: (240, 200, 40, 255), 3: (245, 140, 40, 255), 4: (225, 60, 60, 255)}
# tijden in gewone woorden, per taal (die komen niet uit teksten.txt: er zitten tijden tussen)
WORDS = {
    "nl": {"days": ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"],
           "today": "vandaag", "tomorrow": "morgen", "after": "overmorgen", "to": "tot", "now": "Nu tot",
           "from": "Vanaf"},
    "en": {"days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
           "today": "today", "tomorrow": "tomorrow", "after": "the day after tomorrow", "to": "to",
           "now": "Now until", "from": "From"},
    "de": {"days": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
           "today": "heute", "tomorrow": "morgen", "after": "übermorgen", "to": "bis", "now": "Jetzt bis",
           "from": "Ab"},
    "fy": {"days": ["moandei", "tiisdei", "woansdei", "tongersdei", "freed", "sneon", "snein"],
           "today": "hjoed", "tomorrow": "moarn", "after": "oermoarn", "to": "oant", "now": "No oant",
           "from": "Fan"},
}


def _words():
    try:
        from .taal import language
        return WORDS.get(language(), WORDS["nl"])
    except ImportError:
        return WORDS["nl"]


def _norm(s):
    s = (s or "").lower().replace("â", "a")
    return re.sub(r"[^a-z]", "", s)


def area_matches(area_desc, key):
    d = _norm(area_desc)
    return any(_norm(a) in d for a in ALIASES.get(key, (key,)))


def _tag(el, name):
    """Waarde van een kind-element, ongeacht de namespace (cap:, atom:)."""
    for c in el:
        if c.tag.split("}")[-1] == name:
            return (c.text or "").strip()
    return ""


def _num(s):
    m = re.match(r"\s*(\d+)", s or "")
    return int(m.group(1)) if m else 0


def parse_time(s):
    try:
        return datetime.fromisoformat(s.strip().replace("Z", "+00:00")).timestamp()
    except (ValueError, AttributeError):
        return None


def parse_feed(text):
    """De Atom-feed van MeteoAlarm -> lijst met waarschuwingen."""
    root = ET.fromstring(text)
    out = []
    for e in root:
        if e.tag.split("}")[-1] != "entry":
            continue
        level = _num(_tag(e, "awareness_level"))
        typ = _num(_tag(e, "awareness_type"))
        link = ""
        for c in e:
            if c.tag.split("}")[-1] == "link" and c.get("href"):
                link = c.get("href")
        out.append({
            "id": _tag(e, "identifier") or _tag(e, "id") or link,
            "area": _tag(e, "areaDesc"), "level": level, "type": typ,
            "type_name": TYPES.get(typ, _tag(e, "event") or "Weer"),
            "onset": parse_time(_tag(e, "onset") or _tag(e, "effective")),
            "expires": parse_time(_tag(e, "expires")),
            "status": _tag(e, "message_type"), "link": link, "title": _tag(e, "title"),
        })
    return out


def parse_cap(text):
    """Het volledige CAP-bericht -> kop en uitleg, liefst in het Nederlands."""
    root = ET.fromstring(text)
    infos = [i for i in root.iter() if i.tag.split("}")[-1] == "info"]
    best = None
    for i in infos:
        lang = _tag(i, "language").lower()
        if lang.startswith("nl"):
            best = i
            break
        best = best or i
    if best is None:
        return {}
    return {"headline": _tag(best, "headline"), "description": _tag(best, "description"),
            "event": _tag(best, "event"), "instruction": _tag(best, "instruction")}


def relevant(warnings, area, min_level, now):
    """Wat er nu (of straks) geldt voor dit gebied, vanaf dit niveau; zwaarste en eerste bovenaan."""
    out = [w for w in warnings
           if area and area_matches(w["area"], area) and w["level"] >= min_level and w["level"] in LEVELS
           and (w["expires"] is None or w["expires"] > now) and (w["status"] or "").lower() != "cancel"]
    seen, uniq = set(), []
    for w in sorted(out, key=lambda w: (-w["level"], w["onset"] or 0)):
        key = (w["type"], w["level"], w["onset"], w["expires"])
        if key not in seen:                           # zelfde waarschuwing in twee talen of twee keer
            seen.add(key)
            uniq.append(w)
    return uniq


def _day(ts, now):
    w = _words()
    a, b = datetime.fromtimestamp(ts).date(), datetime.fromtimestamp(now).date()
    diff = (a - b).days
    if diff == 0:
        return w["today"]
    if diff == 1:
        return w["tomorrow"]
    if diff == 2:
        return w["after"]
    return w["days"][a.weekday()]


def when(onset, expires, now):
    """'Morgen 06:00 tot 14:00', 'Nu tot vandaag 18:00', 'Vandaag 22:00 tot morgen 09:00'."""
    hm = lambda ts: datetime.fromtimestamp(ts).strftime("%H:%M")  # noqa: E731
    w = _words()
    cap = lambda s: s[:1].upper() + s[1:]  # noqa: E731
    if expires is None:
        return f"{w['from']} {_day(onset, now)} {hm(onset)}" if onset else ""
    end_day = _day(expires, now)
    if onset is None or onset <= now:
        return f"{w['now']} {end_day} {hm(expires)}"
    start_day = _day(onset, now)
    if start_day == end_day:
        return f"{cap(start_day)} {hm(onset)} {w['to']} {hm(expires)}"
    return f"{cap(start_day)} {hm(onset)} {w['to']} {end_day} {hm(expires)}"


def fetch(url, opener=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Wysevision"})
    with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT) as r:
        return r.read().decode("utf-8", "replace")


def sample(now):
    """Proefwaarschuwing (verzonnen), om te zien hoe het eruitziet."""
    return [
        {"id": "proef-1", "area": "", "level": 3, "type": 1, "type_name": "Wind",
         "onset": now + 9 * 3600, "expires": now + 17 * 3600, "status": "", "link": "", "title": "",
         "headline": "Zware windstoten van 90 tot 110 km/u",
         "description": "Dit is een proefwaarschuwing, geen echte. Zo ziet een waarschuwing van het KNMI eruit: "
                        "wat er komt, wanneer, en de uitleg."},
        {"id": "proef-2", "area": "", "level": 2, "type": 2, "type_name": "Sneeuw en gladheid",
         "onset": now + 2 * 3600, "expires": now + 13 * 3600, "status": "", "link": "", "title": "",
         "headline": "Plaatselijk glad", "description": "Ook dit is een proefwaarschuwing."},
    ]


class WeatherMixin:
    def _init_weather(self):
        self.wx_all = []          # alle waarschuwingen uit de feed
        self.wx_details = {}      # id -> kop en uitleg uit het CAP-bericht
        self.wx_next = 0.0
        self.wx_busy = False
        self.wx_updated = None
        self.wx_error = ""
        self.wx_demo_until = 0.0
        self.wx_sel = 0

    def weather_on(self):
        return bool(self.settings["weather_area"])

    def weather_tick(self, t):
        if not self.weather_on() or self.wx_busy or t < self.wx_next or self.standby:
            return
        self.wx_busy = True
        self.wx_next = t + POLL
        self._bg(lambda: fetch(FEED), "weather")

    def handle_weather(self, kind, data):
        if kind == "weather":
            self.wx_busy = False
            try:
                self.wx_all = parse_feed(data)
                self.wx_updated = time.time()
                self.wx_error = ""
            except ET.ParseError:
                self.wx_error = "De waarschuwingen konden niet gelezen worden"
                return True
            for w in self.weather_now():                      # uitleg ophalen voor wat ons aangaat
                if w["link"] and w["id"] not in self.wx_details:
                    self.wx_details[w["id"]] = {}
                    link, wid = w["link"], w["id"]
                    self._bg(lambda link=link, wid=wid: (wid, parse_cap(fetch(link))), "weather-detail")
            self.dirty = True
            return True
        if kind == "weather-error":
            self.wx_busy = False
            self.wx_error = "MeteoAlarm is nu niet bereikbaar"
            self.wx_next = time.time() + 120                  # straks nog eens
            return True
        if kind == "weather-detail":
            wid, det = data
            self.wx_details[wid] = det or {}
            self.dirty = True
            return True
        if kind == "weather-detail-error":
            return True
        return False

    def weather_now(self, t=None):
        t = time.time() if t is None else t
        if t < self.wx_demo_until:
            return sample(self.wx_demo_until - 120)
        min_level = {"geel": 2, "oranje": 3, "rood": 4}.get(self.settings["weather_min"], 2)
        return relevant(self.wx_all, self.settings["weather_area"], min_level, t)

    def weather_demo(self):
        """Instellingen: Proefwaarschuwing tonen (2 minuten op het startscherm)."""
        self.wx_demo_until = time.time() + 120
        self.open_home()
        self.home_sel = WARN_SEL

    def _wx_area_name(self):
        return dict(AREAS).get(self.settings["weather_area"], "")

    def _wx_text(self, w):
        det = w.get("headline") and w or self.wx_details.get(w["id"], {})
        return det.get("headline") or "", det.get("description") or ""

    def _vm_home_warn(self, t):
        ws = self.weather_now(t)
        if not self.weather_on() and t >= self.wx_demo_until or not ws:
            return None
        w = ws[0]
        head, _ = self._wx_text(w)
        area = self._wx_area_name() or "jouw provincie"
        title = f"Code {LEVELS[w['level']]} voor {area}: {w['type_name'].lower()}"
        sub = " · ".join(x for x in (when(w["onset"], w["expires"], t), head) if x)
        return {"level": w["level"], "type": w["type"], "title": title, "sub": sub, "more": len(ws) - 1,
                "demo": t < self.wx_demo_until}

    # -- overzicht --
    def open_weather(self):
        self.close_overlay()
        self.overlay = "weather"
        self.wx_sel = 0
        self.dirty = True

    def key_weather(self, key):
        n = len(self.weather_now())
        if key == "UP":
            self.wx_sel = max(0, self.wx_sel - 1)
        elif key == "DOWN":
            self.wx_sel = min(max(0, n - 1), self.wx_sel + 1)
        elif key in ("BACK", "OK", "HOME"):
            self.open_home()
            self.home_sel = WARN_SEL if self.weather_now() else 0
        self.dirty = True

    def _vm_weather(self, t):
        items = []
        for w in self.weather_now(t):
            head, desc = self._wx_text(w)
            items.append({"level": w["level"], "type": w["type"], "code": "Code " + LEVELS[w["level"]],
                          "what": w["type_name"], "when": when(w["onset"], w["expires"], t),
                          "head": head, "desc": desc})
        upd = datetime.fromtimestamp(self.wx_updated).strftime("%H:%M") if self.wx_updated else ""
        sub = " · ".join(x for x in (self._wx_area_name(), "van het KNMI",
                                      ("bijgewerkt " + upd) if upd else "") if x)
        return {"items": items, "sel": min(self.wx_sel, max(0, len(items) - 1)), "sub": sub,
                "error": self.wx_error, "demo": t < self.wx_demo_until}
