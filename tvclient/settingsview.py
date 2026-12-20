"""Instellingen in tabbladen.

build_menu (settings.py) blijft de bron: een lijst onderdelen met hun regels. Dit bestand legt daar
een indeling overheen: 9 tabbladen, kopjes per onderdeel, en drie lange groepen in een eigen scherm
(Toetsen aanpassen, Lang op …, Over deze Wyse). Er verdwijnt niets: een onderdeel dat hier niet
genoemd wordt, komt onderaan het tabblad Systeem (zie tests/test_tabbladen.py).

Oude namen blijven werken: set_sec / set_item wijzen een onderdeel en een regel daarin aan,
zoals open_settings_at("Weer") en de tests verwachten.
"""
import time

from . import settings as S

# tabblad: sleutel (ook het pictogram), naam, onderdelen uit build_menu
TABS = [
    ("uiterlijk", "Uiterlijk", ["Weergave", "Schermbeveiliging"]),
    ("beeld", "Beeld", ["Beeld"]),
    ("geluid", "Geluid", ["Geluid"]),
    ("kijken", "Tv kijken", ["Kijken", "Zenders & gids", "Programma-info"]),
    ("afstand", "Bediening", ["Afstandsbediening"]),
    ("apps", "Apps", ["YouTube", "Twitch", "Spotify", "AirPlay", "Jellyfin", "Cd-speler", "Weer"]),
    ("meldingen", "Meldingen", ["Meldingen", "ntfy"]),
    ("verbinding", "Verbinding", ["Tvheadend", "Netwerk", "Onderweg"]),
    ("systeem", "Systeem", ["Systeem", "Updates", "Paaseitjes"]),
]
# regels die beter in een ander tabblad passen: (onderdeel, id) -> (tabblad, kopje)
MOVES = {("Weergave", "signal"): ("kijken", "Signaal"),
         ("Weergave", "signal_pct"): ("kijken", "Signaal"),
         ("Weergave", "signal_warn"): ("kijken", "Signaal")}
# lange groepen in een eigen scherm
ABOUT_IDS = {"info-IP-adres", "info-Temperatuur", "info-Geheugen", "info-Aan sinds", "info-Versie"}
SUBPAGES = {
    "keys": ("Toetsen aanpassen", "Geef elke functie een andere toets van je afstandsbediening. Handig als een "
                                  "knop op jouw afstandsbediening iets anders stuurt dan verwacht.",
             lambda sec, it: sec == "Afstandsbediening" and it["kind"] == "learn"),
    "long": ("Lang op …", "Wat er gebeurt als je een toets een seconde vasthoudt, per toets.",
             lambda sec, it: sec == "Afstandsbediening" and it["id"].startswith("long-")),
    "about": ("Over deze Wyse", "Versie, netwerkadres, temperatuur, geheugen en hoe lang de Wyse al aan staat.",
              lambda sec, it: sec == "Systeem" and it["id"] in ABOUT_IDS),
    "secret": ("Paaseitjes", "Verborgen grapjes: zapruis, kanaal 999, aftiteling, testbeeld, pixelmodus en "
                             "seizoensgrapjes. Alles staat standaard uit.",
               lambda sec, it: sec == "Paaseitjes"),
}
HIDDEN = set()           # schermen zonder regel in een tabblad (Paaseitjes is sinds 1.49.2 gewoon zichtbaar)
AREA = 476          # hoogte voor regels (168 .. 644); in een eigen scherm (zonder tabbladen) 124 .. 644
AREA_SUB = 520
ROW_H, HEAD_H = 50, 34


def _subpage_of(sec, it):
    for key, (_t, _d, pred) in SUBPAGES.items():
        if pred(sec, it):
            return key
    return None


def is_toggle(it):
    """Een gewone aan/uit-keuze: als schakelaar tekenen (andere tweetallen, zoals Volledig/Eenvoudig, niet)."""
    return it["kind"] == "choice" and sorted(it["choices"], key=str) == sorted(S.ONOFF, key=str)


def value_label(it):
    if it["kind"] == "choice":
        return next((lbl for v, lbl in it["choices"] if v == it["value"]), str(it["value"]))
    return str(it.get("value", ""))


def build_tabs(menu, extra_top=None):
    """menu -> [(sleutel, naam, rijen)] met rijen {"kind": "head"} of {"kind": "row", "sec", "it"}.
    Ook de inhoud van de eigen schermen: subs[sleutel] = [rijen]."""
    secs = dict(menu)
    known = {s for _k, _n, ss in TABS for s in ss}
    tabs, subs = [], {k: [] for k in SUBPAGES}
    moved = {}
    for sec, items in menu:
        for it in items:
            if (sec, it["id"]) in MOVES:
                tab, head = MOVES[(sec, it["id"])]
                moved.setdefault(tab, []).append((head, sec, it))
    for key, name, ss in TABS:
        present = [s for s in ss if s in secs and secs[s]]
        if key == "systeem":
            present += [s for s, _ in menu if s not in known and secs[s]      # vangnet: niets verdwijnt
                        and not all(_subpage_of(s, it) in HIDDEN for it in secs[s])]
        rows = list((extra_top or {}).get(key, []))
        heads = len(present) > 1 or key in moved or rows
        for sec in present:
            if heads:
                rows.append({"kind": "head", "label": sec})
            opened = set()
            for it in secs[sec]:
                if (sec, it["id"]) in MOVES:
                    continue
                sub = _subpage_of(sec, it)
                if sub:
                    subs[sub].append({"kind": "row", "sec": sec, "it": it})
                    if sub not in opened and sub not in HIDDEN:
                        opened.add(sub)
                        rows.append({"kind": "row", "sec": sec, "it": {"id": "sub:" + sub, "kind": "open",
                                                                        "label": SUBPAGES[sub][0],
                                                                        "desc": SUBPAGES[sub][1], "sub": sub}})
                    continue
                rows.append({"kind": "row", "sec": sec, "it": it})
        last = None
        for head, sec, it in moved.get(key, []):
            if head != last:
                rows.append({"kind": "head", "label": head})
                last = head
            rows.append({"kind": "row", "sec": sec, "it": it})
        if any(r["kind"] == "row" for r in rows):
            tabs.append((key, name, rows))
    for sec, items in menu:                       # verborgen onderdelen: alleen in hun eigen scherm
        if sec not in known and items and all(_subpage_of(sec, it) in HIDDEN for it in items):
            for it in items:
                subs[_subpage_of(sec, it)].append({"kind": "row", "sec": sec, "it": it})
    # aantallen achter de regels die een eigen scherm openen
    for _k, _n, rows in tabs:
        for r in rows:
            it = r["it"] if r["kind"] == "row" else None
            if it and it["kind"] == "open" and it.get("sub"):
                n = len(subs[it["sub"]])
                it["value"] = {"keys": f"{n} toetsen", "long": f"{n} toetsen"}.get(it["sub"], "")
                if it["sub"] == "about":
                    it["value"] = next((value_label(x["it"]) for x in subs["about"]
                                        if x["it"]["id"] == "info-Versie"), "")
    return tabs, subs


class SettingsViewMixin:
    def _init_settingsview(self):
        self.sv = {"tab": 0, "focus": "tabs", "row": 0, "top": 0, "sub": None, "back": None}

    # -- de huidige weergave ----------------------------------------------------------
    def sv_extra_top(self):
        return {"systeem": [{"kind": "row", "sec": "Systeem",
                             "it": {"id": "whatsnew", "kind": "open", "label": "Wat is er nieuw",
                                    "desc": "Alle versies van Wysevision, de nieuwste bovenaan, met wat er "
                                            "veranderd is en waar je het vindt.",
                                    "value": self.version_label()}}]}

    def sv_build(self):
        menu = self.menu()
        tabs, subs = build_tabs(menu, self.sv_extra_top())
        self.sv["tab"] = max(0, min(self.sv["tab"], len(tabs) - 1))
        if self.sv["sub"]:
            title = SUBPAGES[self.sv["sub"]][0]
            rows = subs[self.sv["sub"]]
        else:
            title, rows = None, tabs[self.sv["tab"]][2] if tabs else []
        return menu, tabs, rows, title

    def _sv_selectable(self, rows):
        return [i for i, r in enumerate(rows) if r["kind"] == "row"]

    def _sv_fix(self, rows):
        sel = self._sv_selectable(rows)
        if not sel:
            self.sv["row"] = 0
            return
        if self.sv["row"] not in sel:
            self.sv["row"] = min(sel, key=lambda i: abs(i - self.sv["row"]))
        self._sv_scroll(rows)

    def _sv_scroll(self, rows):
        """Bovenste rij zo kiezen dat de gekozen rij (en het kopje erboven) helemaal in beeld is."""
        h = [HEAD_H if r["kind"] == "head" else ROW_H for r in rows]
        row = self.sv["row"]
        want_top = row - 1 if row > 0 and rows[row - 1]["kind"] == "head" else row
        top = min(self.sv["top"], want_top)
        area = AREA_SUB if self.sv["sub"] else AREA
        while sum(h[top:row + 1]) > area and top < row:
            top += 1
        self.sv["top"] = max(0, top)

    # -- oude namen: onderdeel en regel ------------------------------------------------
    @property
    def set_focus(self):
        return "items" if self.sv["focus"] == "items" else "sections"

    @set_focus.setter
    def set_focus(self, v):
        self.sv["focus"] = "items" if v == "items" else "tabs"
        if v == "items":
            _m, _t, rows, _ti = self.sv_build()
            self._sv_fix(rows)

    @property
    def set_sec(self):
        menu, _tabs, rows, _t = self.sv_build()
        names = [m[0] for m in menu]
        r = rows[self.sv["row"]] if 0 <= self.sv["row"] < len(rows) else None
        if r is None or r["kind"] != "row":
            r = next((x for x in rows if x["kind"] == "row"), None)
        return names.index(r["sec"]) if r and r["sec"] in names else 0

    @set_sec.setter
    def set_sec(self, idx):
        menu = self.menu()
        if 0 <= idx < len(menu):
            self.settings_goto(menu[idx][0])

    @property
    def set_item(self):
        menu, _tabs, rows, _t = self.sv_build()
        r = rows[self.sv["row"]] if 0 <= self.sv["row"] < len(rows) else None
        if not r or r["kind"] != "row":
            return 0
        items = dict(menu).get(r["sec"], [])
        return next((i for i, it in enumerate(items) if it["id"] == r["it"]["id"]), 0)

    @set_item.setter
    def set_item(self, i):
        menu = self.menu()
        sec = menu[self.set_sec][0] if menu else None
        items = dict(menu).get(sec, [])
        if 0 <= i < len(items):
            self.settings_goto(sec, items[i]["id"])

    @property
    def set_top(self):
        return self.sv["top"]

    @set_top.setter
    def set_top(self, v):
        self.sv["top"] = v

    def _sv_top_for(self, rows):
        """Na een sprong: de gekozen regel bovenaan (met zijn kopje), maar zonder lege ruimte onderaan."""
        h = [HEAD_H if r["kind"] == "head" else ROW_H for r in rows]
        row = self.sv["row"]
        start = row - 1 if row > 0 and rows[row - 1]["kind"] == "head" else row
        area = AREA_SUB if self.sv["sub"] else AREA
        last = len(rows)
        while last > 0 and sum(h[last - 1:]) <= area:
            last -= 1
        self.sv["top"] = max(0, min(start, last))

    def settings_goto(self, sec, item_id=None):
        """Naar een onderdeel (en eventueel een regel daarin), ook als die in een eigen scherm staat."""
        if self.overlay != "settings":
            self.open_settings()
        menu = self.menu()
        tabs, subs = build_tabs(menu, self.sv_extra_top())

        def find(rows):
            for i, r in enumerate(rows):
                if r["kind"] == "row" and r["sec"] == sec and (item_id is None or r["it"]["id"] == item_id):
                    return i
            return None
        for ti, (_k, _n, rows) in enumerate(tabs):
            i = find(rows)
            if i is not None:
                self.sv.update(tab=ti, sub=None, focus="items", row=i, top=0)
                self._sv_top_for(rows)
                return True
        for key, rows in subs.items():
            i = find(rows)
            if i is not None:
                ti = next((n for n, (_k, _nm, rr) in enumerate(tabs)
                           if any(r["kind"] == "row" and r["it"].get("sub") == key for r in rr)), len(tabs) - 1)
                back = next((n for n, r in enumerate(tabs[ti][2]) if r["kind"] == "row" and r["it"].get("sub") == key),
                            0)                    # verborgen scherm: terug naar het begin van het tabblad
                self.sv.update(tab=ti, sub=key, focus="items", row=i, top=0, back=back)
                self._sv_top_for(rows)
                return True
        return False

    # -- openen en toetsen ------------------------------------------------------------
    def open_settings(self):
        if self.boxed and self.player:
            self.player.video_box(None)
            self.boxed = False
        self.overlay = "settings"
        self.until.pop("infobar", None)
        self.sv.update(focus="tabs", row=0, top=0, sub=None)
        self.refresh_server()

    def menu(self):
        return S.build_menu(self)

    def key_settings(self, key):
        _menu, tabs, rows, _title = self.sv_build()
        sv = self.sv
        if sv["focus"] == "tabs" and not sv["sub"]:
            if key in ("LEFT", "RIGHT") and tabs:
                sv["tab"] = (sv["tab"] + (1 if key == "RIGHT" else -1)) % len(tabs)
                sv["row"] = sv["top"] = 0
            elif key in ("DOWN", "OK") and rows:
                sv["focus"] = "items"
                sv["row"], sv["top"] = 0, 0
                self._sv_fix(rows)
            elif key in ("BACK", "MENU"):
                self.close_overlay()
            return
        self._sv_fix(rows)
        sel = self._sv_selectable(rows)
        if not sel:
            sv["focus"] = "tabs"
            return
        r = rows[sv["row"]]
        it = r["it"]
        pos = sel.index(sv["row"])
        if key in ("UP", "DOWN", "CHUP", "CHDN"):
            step = {"UP": -1, "DOWN": 1, "CHUP": -6, "CHDN": 6}[key]
            if key == "UP" and pos == 0 and not sv["sub"]:
                sv["focus"] = "tabs"
            else:
                sv["row"] = sel[max(0, min(len(sel) - 1, pos + step))]
            self.confirm = None
        elif key in ("LEFT", "RIGHT") and it["kind"] == "choice":
            self._step_choice(it, 1 if key == "RIGHT" else -1)
        elif key == "LEFT" and not sv["sub"]:
            sv["focus"] = "tabs"
        elif key == "OK":
            self._settings_ok(it)
        elif key in ("BACK", "MENU"):
            self.confirm = None
            if sv["sub"]:
                sv.update(sub=None, row=sv["back"] or 0, top=0)
                _m, _t, rows, _ti = self.sv_build()
            else:
                sv["focus"] = "tabs"
        _m, _t, rows, _ti = self.sv_build()
        if sv["focus"] == "items":
            self._sv_fix(rows)

    def _settings_ok(self, it):
        from .app import CONFIRM, is_list_choice
        if it["kind"] == "open":
            if it["id"] == "whatsnew":
                return self.open_whatsnew(back="settings")
            self.sv.update(back=self.sv["row"], sub=it["sub"], row=0, top=0)
            _m, _t, rows, _ti = self.sv_build()
            self._sv_fix(rows)
        elif it["id"] == "info-Versie":
            self.version_egg()                         # er zit iets verstopt…
        elif it["id"] == "language":
            self.open_language_picker()
        elif it["kind"] == "choice" and is_list_choice(it["id"]):
            self.open_choice_picker(it)
        elif it["kind"] == "choice":
            self._step_choice(it, 1)
        elif it["kind"] == "learn":
            self.learning = it["action"]
            self.learn_until = time.time() + 10
        elif it["kind"] == "action":
            if it["id"] in CONFIRM and (not self.confirm or self.confirm[0] != it["id"]
                                        or time.time() - self.confirm[1] > 4):
                self.confirm = (it["id"], time.time())
                return
            self.confirm = None
            it["on_ok"]()

    # -- beeldmodel -------------------------------------------------------------------
    def _vm_settings(self):
        _menu, tabs, rows, title = self.sv_build()
        sv = self.sv
        if sv["focus"] == "items" or sv["sub"]:
            self._sv_fix(rows)
        out, cur = [], None
        for i, r in enumerate(rows):
            if r["kind"] == "head":
                out.append({"kind": "head", "label": r["label"]})
                continue
            it = r["it"]
            label = it["label"]
            if sv["sub"] == "keys" and label.startswith("Toets: "):
                label = label[len("Toets: "):]          # in Toetsen aanpassen is "Toets:" dubbel
            row = {"kind": it["kind"], "label": label, "value": value_label(it),
                   "toggle": bool(it["value"]) if is_toggle(it) else None,
                   "sel": i == sv["row"] and (sv["focus"] == "items" or bool(sv["sub"])), "busy": False}
            if it["kind"] == "learn" and self.learning == it.get("action"):
                row["value"], row["busy"] = "Druk nu op een toets…", True
            elif it["kind"] == "action" and self.confirm and self.confirm[0] == it["id"]:
                row["value"], row["busy"] = "Nog een keer OK", True
            out.append(row)
            if row["sel"]:
                cur = (r, row)
        side = None
        if cur:
            r, row = cur
            it = r["it"]
            facts = []
            if it["kind"] == "choice":
                facts.append(("Nu", row["value"]))
                d = S.DEFAULTS.get(it["id"], None)
                if d is not None and not row["toggle"]:
                    facts.append(("Standaard", next((lbl for v, lbl in it["choices"] if v == d), str(d))))
            elif it["kind"] in ("info", "learn") and row["value"]:
                facts.append(("Nu", row["value"]))
            side = {"title": it["label"], "desc": it.get("desc", ""), "facts": facts}
        elif not sv["sub"] and tabs:
            names = [x["label"] for x in rows if x["kind"] == "head"]
            side = {"title": tabs[sv["tab"]][1], "desc": " · ".join(names) if names else "",
                    "facts": [], "tab": True}
        return {"tabs": [(k, n) for k, n, _r in tabs], "tab": sv["tab"], "focus": sv["focus"],
                "sub": title, "rows": out, "top": sv["top"], "side": side}
