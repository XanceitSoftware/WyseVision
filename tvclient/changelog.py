"""Wat is er nieuw: het overzicht van wijzigingen.txt, de melding na een update en "probeer het"."""
import os
import time
from datetime import date

from . import taal
from .settings import VERSION

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wijzigingen.txt")
OFFER_SECONDS = 25


def vkey(v):
    """'1.37.2' -> (1, 37, 2), voor vergelijken."""
    out = []
    for part in str(v or "").split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out)


def parse(text):
    """-> [{"version", "date", "big": [{"title", "where", "text"}], "small": [str]}], nieuwste eerst."""
    out, cur, last = [], None, None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#") and not line.startswith("##"):
            continue
        if line.startswith("## "):
            head = line[3:].split("·")
            cur = {"version": head[0].strip(), "date": head[1].strip() if len(head) > 1 else "", "big": [],
                   "small": []}
            out.append(cur)
            last = None
        elif cur is None:
            continue
        elif line.startswith("+ "):
            title, _, where = line[2:].partition("|")
            last = {"title": title.strip(), "where": where.strip(), "text": ""}
            cur["big"].append(last)
        elif line.startswith("- "):
            cur["small"].append(line[2:].strip())
            last = None
        elif raw.startswith((" ", "\t")) and last is not None:
            last["text"] = (last["text"] + " " + line.strip()).strip()
    out.sort(key=lambda v: vkey(v["version"]), reverse=True)
    return out


def load(path=FILE):
    try:
        with open(path, encoding="utf-8") as fh:
            return parse(fh.read())
    except OSError:
        return []


def nice_date(iso):
    """'2026-12-14' -> '14 december' in de taal van de menu's."""
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    lang = taal.language()
    months = taal.MONTHS.get(lang, taal.NL_MONTHS)
    return f"{d.day} {months[d.month - 1]}"


class WhatsNewMixin:
    wn = None            # het open overzicht
    wn_offer = 0         # tijdstip van de melding "OK  wat is er nieuw"
    wn_since = None      # vanaf welke versie de melding telt

    def changelog(self):
        if not hasattr(self, "_changelog"):
            self._changelog = load()
        return self._changelog

    def version_label(self):
        return VERSION

    def whatsnew_since(self, since):
        return [v for v in self.changelog() if since is None or vkey(v["version"]) > vkey(since)]

    def announce_update(self, since):
        """Na een update: een melding; OK opent het overzicht van wat er sinds `since` bij kwam."""
        new = self.whatsnew_since(since)
        if not new:
            self.flash(f"Wysevision is bijgewerkt naar versie {VERSION}", color=self.painter_accent(), seconds=5)
            return
        sub = "1 versie nieuw · OK  wat is er nieuw" if len(new) == 1 else \
            f"{len(new)} versies nieuw · OK  wat is er nieuw"
        self.notice("update", f"Bijgewerkt naar {VERSION}", sub, seconds=OFFER_SECONDS)
        self.wn_offer, self.wn_since = time.time(), since

    def wn_offer_open(self):
        return bool(self.wn_offer) and time.time() - self.wn_offer < OFFER_SECONDS

    def open_whatsnew(self, since=None, back=None):
        versions = self.whatsnew_since(since) or self.changelog()
        lines = []                       # alles wat je met ▲ ▼ kunt kiezen: de grote veranderingen
        for vi, v in enumerate(versions):
            for bi, b in enumerate(v["big"]):
                lines.append((vi, bi))
        self.wn = {"versions": versions, "lines": lines, "sel": 0, "back": back,
                   "since": since if self.whatsnew_since(since) else None}
        self.wn_offer = 0
        self.notices = [n for n in getattr(self, "notices", []) if n["kind"] != "update"]
        self.overlay = "whatsnew"
        self.dirty = True

    def key_whatsnew(self, key):
        wn = self.wn
        n = len(wn["lines"])
        if key in ("UP", "DOWN") and n:
            wn["sel"] = max(0, min(n - 1, wn["sel"] + (1 if key == "DOWN" else -1)))
        elif key in ("CHUP", "CHDN") and n:
            wn["sel"] = max(0, min(n - 1, wn["sel"] + (4 if key == "CHDN" else -4)))
        elif key == "OK" and n:
            vi, bi = wn["lines"][wn["sel"]]
            where = wn["versions"][vi]["big"][bi]["where"]
            if where in SCREENS:                       # geen instelling maar een scherm: daarheen
                self.wn = None
                getattr(self, SCREENS[where][1])()
                return
            sec, _, item = where.partition("/")
            self.open_settings()
            if not self.settings_goto(sec, item or None) and not self.settings_goto(sec):
                self.flash("Niet gevonden op deze Wyse", where.replace("/", " › "))
        elif key in ("BACK", "HOME", "MENU"):
            back = wn.get("back")
            self.wn = None
            if back == "settings":
                self.overlay = "settings"
            else:
                self.close_overlay()
        self.dirty = True

    def _vm_whatsnew(self):
        wn = self.wn
        vers = []
        sel = wn["lines"][wn["sel"]] if wn["lines"] else None
        for vi, v in enumerate(wn["versions"]):
            vers.append({"version": v["version"], "date": nice_date(v["date"]), "new": v["version"] == VERSION,
                         "big": [{"title": b["title"], "sel": (vi, bi) == sel} for bi, b in enumerate(v["big"])],
                         "small": list(v["small"])})
        side = None
        if sel:
            b = wn["versions"][sel[0]]["big"][sel[1]]
            where = " › ".join(_where_label(b["where"]))
            side = {"title": b["title"], "text": b["text"], "where": where,
                    "version": wn["versions"][sel[0]]["version"]}
        first = wn["versions"][-1]["version"] if wn["versions"] else ""
        sub = (f"Sinds je laatst keek: {first} tot en met {VERSION}" if wn["since"] and len(wn["versions"]) > 1
               else f"Nieuw in {VERSION}" if wn["since"] else f"Deze Wyse heeft versie {VERSION}")
        return {"versions": vers, "side": side, "sub": sub, "sel": wn["sel"], "count": len(wn["lines"])}


SCREENS = {"@opnames": ("Opnames", "open_recordings")}   # "probeer het" naar een scherm in plaats van een instelling


def _where_label(where):
    """'Weer/weather_area' -> ['Apps', 'Weer'] : tabblad en onderdeel zoals je ze ziet."""
    from .settingsview import TABS, MOVES
    if where in SCREENS:
        return [SCREENS[where][0]]
    sec, _, item = where.partition("/")
    if (sec, item) in MOVES:
        key, head = MOVES[(sec, item)]
        return [next(n for k, n, _s in TABS if k == key), head]
    for _k, name, secs in TABS:
        if sec in secs:
            return [name] if name == sec else [name, sec]
    return [sec]
