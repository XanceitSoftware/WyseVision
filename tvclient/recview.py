"""Opnames beter ordenen (1.50): series als map, Verder kijken bovenaan, nieuw/half/gezien,
sorteren, soorten uit het genre van de gids, vrije ruimte van de server en zoeken.

Dit geldt alleen voor het tabblad Opnames; Gepland, Series en Herinneringen blijven zoals ze waren.
Kleurtoetsen in Opnames: rood wissen, groen sorteren, geel alleen nieuw, blauw soort. De zoektoets
opent een toetsenbord; zoeken gebeurt meteen in de lijst, zonder de server.
"""
import json
import time

from .keyboards import at as kbd_at, move as kbd_move

SORTS = ["Nieuwste", "A–Z", "Zender", "Langste"]
KINDS = ["Alles", "Series", "Films", "Sport", "Nieuws", "Kinderen", "Muziek", "Overig"]
GENRE_KIND = {0x1: "Films", 0x2: "Nieuws", 0x4: "Sport", 0x5: "Kinderen", 0x6: "Muziek"}
STRIP_MAX = 3                     # Verder kijken: zoveel opnames bovenaan
HALF = (0.02, 0.95)               # daartussen telt een opname als half gezien
SEEN_AT = 0.9                     # zo ver gekeken (of tot het eind): gezien
LOW_DISK = (20e9, 0.05)           # minder vrij dan dit: het balkje wordt rood


def gb(n):
    return f"{n / 1e9:.0f} GB" if n >= 10e9 else f"{n / 1e9:.1f} GB".replace(".", ",")


class RecViewMixin:
    def _init_recview(self, saved):
        self.rv = {"folder": None, "sort": saved.get("rec_sort", 0) % len(SORTS),
                   "unseen": bool(saved.get("rec_unseen", False)), "kind": "Alles", "query": "",
                   "kbd": False, "kx": 0, "ky": 1, "back_sel": 0}
        self.rec_seen = saved.get("rec_seen", {})          # uuid → wanneer je hem uitkeek

    def _recview_state(self):
        return {"rec_sort": self.rv["sort"], "rec_unseen": self.rv["unseen"],
                "rec_seen": dict(list(self.rec_seen.items())[-2000:])}

    # -- toestand van één opname -----------------------------------------------------------
    def rec_pct(self, r):
        pos, dur = self.resume.get(r["uuid"]), r.get("duration") or 0
        return pos / dur if pos and dur else None

    def rec_status(self, r):
        """'gezien', 'half' of 'nieuw'."""
        if r["uuid"] in self.rec_seen or r.get("seen"):
            return "gezien"
        pct = self.rec_pct(r)
        if pct is not None and pct > HALF[0]:
            return "half"
        return "nieuw"

    def rec_mark_seen(self, rec, pos=None, dur=None):
        """Na het afspelen: tot (bijna) het eind gekeken → gezien, ook op de server als die dat kent."""
        uuid = rec.get("uuid")
        if not uuid or rec.get("kind"):
            return                                       # alleen opnames van tvheadend
        dur = dur or rec.get("duration") or 0
        if pos is not None and not (dur and pos >= dur * SEEN_AT):
            return
        self.rec_seen[uuid] = int(time.time())
        tvh = self.tvh

        def tell():
            try:
                tvh._post("/api/idnode/save", {"node": json.dumps({"uuid": uuid, "playcount": 1})})
            except Exception:
                pass                                     # oudere tvheadend: alleen op deze Wyse
        self._bg(tell, "rec-seen")

    @staticmethod
    def rec_kind(r, series_titles):
        if r["title"] in series_titles:
            return "Series"
        for g in r.get("genre") or []:
            try:
                k = GENRE_KIND.get((int(g) >> 4) & 0xF)
            except (TypeError, ValueError):
                k = None
            if k:
                return k
        return "Overig"

    # -- de lijst ---------------------------------------------------------------------------
    def _rv_filtered(self):
        done = self.rec_data.get("done")
        if done is None:
            return None, set()
        counts = {}
        for r in done:
            counts[r["title"]] = counts.get(r["title"], 0) + 1
        series = {t for t, n in counts.items() if n >= 2}
        q = self.rv["query"].strip().lower()
        out = []
        for r in done:
            if q and not any(q in (r.get(f) or "").lower() for f in ("title", "subtitle", "text", "channel")):
                continue
            if self.rv["unseen"] and self.rec_status(r) == "gezien":
                continue
            if self.rv["kind"] != "Alles" and self.rec_kind(r, series) != self.rv["kind"]:
                continue
            out.append(r)
        return out, series

    def rv_kinds(self):
        done = self.rec_data.get("done") or []
        counts = {}
        for r in done:
            counts[r["title"]] = counts.get(r["title"], 0) + 1
        series = {t for t, n in counts.items() if n >= 2}
        have = {self.rec_kind(r, series) for r in done}
        return [k for k in KINDS if k == "Alles" or k in have]

    def _rv_sortkey(self, mode):
        if mode == "A–Z":
            return lambda e: (e["title"].casefold(), -e["start"])
        if mode == "Zender":
            return lambda e: ((e.get("channel") or "").casefold(), -e["start"])
        if mode == "Langste":
            return lambda e: -(e.get("duration") or 0)
        return lambda e: -e["start"]

    def rv_items(self):
        """Wat het tabblad Opnames toont: kopjes, mappen en opnames."""
        recs, series = self._rv_filtered()
        if recs is None:
            return None
        mode = SORTS[self.rv["sort"]]
        key = self._rv_sortkey(mode)
        folder = self.rv["folder"]
        if folder is not None:
            eps = [r for r in recs if r["title"] == folder]
            return sorted(eps, key=key if mode != "A–Z" else (lambda e: (e.get("subtitle") or "").casefold()))
        groups = {}
        for r in recs:
            groups.setdefault(r["title"], []).append(r)
        entries = []
        for title, eps in groups.items():
            if title in series:                          # twee of meer opnames met deze titel: een map
                eps = sorted(eps, key=lambda e: -e["start"])
                entries.append({"kind": "folder", "uuid": "map:" + title, "title": title, "items": eps,
                                "start": eps[0]["start"], "channel": eps[0].get("channel", ""),
                                "duration": sum(e.get("duration") or 0 for e in eps),
                                "n_new": sum(1 for e in eps if self.rec_status(e) == "nieuw"),
                                "total": sum(1 for r in self.rec_data["done"] if r["title"] == title)})
            else:
                entries += eps
        entries.sort(key=key)
        strip = []
        if not self.rv["query"] and self.rv["kind"] == "Alles":
            half = [r for r in recs if self.rec_status(r) == "half" and (self.rec_pct(r) or 0) < HALF[1]]
            strip = sorted(half, key=lambda r: -r["start"])[:STRIP_MAX]
        if not strip:
            return entries
        return ([{"kind": "head", "title": "Verder kijken"}] + [dict(r, strip=True) for r in strip]
                + [{"kind": "head", "title": "Alle opnames"}] + entries)

    # -- vrije ruimte -----------------------------------------------------------------------
    def rv_disk(self):
        disk = self.rec_data.get("disk") or ((getattr(self, "_nsnap", None) or {}).get("disk"))
        if not disk or not disk[1]:
            return None
        free, total = disk
        done = self.rec_data.get("done") or []
        size = sum(r.get("size") or 0 for r in done)
        secs = sum(r.get("duration") or 0 for r in done)
        hours = round(free / (size / secs) / 3600) if size > 1e8 and secs > 600 else None
        low = free < LOW_DISK[0] or free < total * LOW_DISK[1]
        return {"free": gb(free), "used": 1 - free / total, "hours": hours, "low": low}

    # -- toetsen ----------------------------------------------------------------------------
    def rv_select(self, items, sel, step):
        """Volgende kiesbare regel (kopjes overslaan)."""
        n = len(items)
        idx = [i for i, it in enumerate(items) if it.get("kind") != "head"]
        if not idx:
            return 0
        if abs(step) == 1:
            if sel not in idx:                       # op een kopje: de eerstvolgende opname in die richting
                nxt = [i for i in idx if (i > sel if step > 0 else i < sel)]
                return (nxt[0] if step > 0 else nxt[-1]) if nxt else idx[0]
            pos = idx.index(sel)
            return idx[(pos + step) % len(idx)]
        target = max(0, min(n - 1, sel + step))
        return min(idx, key=lambda i: (abs(i - target), i))

    def rv_first(self, items):
        return next((i for i, it in enumerate(items or []) if it.get("kind") != "head"), 0)

    def rv_reset(self):
        self.rec_sel = self.rv_first(self.rec_items())
        self.rec_confirm = None

    def rv_key(self, key):
        """Toetsen die alleen in het tabblad Opnames iets doen. True = afgehandeld."""
        rv = self.rv
        if rv["kbd"]:
            return self.rv_key_kbd(key)
        if key == "SEARCH":
            rv.update(kbd=True, kx=0, ky=1)
            return True
        if key == "REC_SORT":
            rv["sort"] = (rv["sort"] + 1) % len(SORTS)
            self.flash("Sorteren: " + SORTS[rv["sort"]], seconds=1.5)
        elif key == "REC_UNSEEN":
            rv["unseen"] = not rv["unseen"]
            self.flash("Alleen nog niet gezien" if rv["unseen"] else "Alle opnames", seconds=1.5)
        elif key == "REC_KIND":
            kinds = self.rv_kinds()
            cur = kinds.index(rv["kind"]) if rv["kind"] in kinds else 0
            rv["kind"] = kinds[(cur + 1) % len(kinds)]
            rv["folder"] = None
        elif key in ("BACK", "LEFT") and rv["folder"] is not None:
            rv["folder"] = None
            items = self.rec_items() or []
            self.rec_sel = min(rv["back_sel"], max(0, len(items) - 1))
            self.rec_confirm = None
            return True
        elif key == "BACK" and rv["query"]:
            rv["query"] = ""
        elif key == "RIGHT" and rv["folder"] is not None:
            return True
        elif key == "OK":
            items = self.rec_items() or []
            it = items[self.rec_sel] if 0 <= self.rec_sel < len(items) else None
            if not it or it.get("kind") != "folder":
                return False
            rv["back_sel"] = self.rec_sel
            rv["folder"] = it["title"]
            self.rec_sel, self.rec_confirm = 0, None
            return True
        else:
            return False
        self._save_state()
        self.rv_reset()
        return True

    def rv_key_kbd(self, key):
        rv = self.rv
        rows = self.kbd_rows("search")
        rv["ky"] = min(rv["ky"], len(rows) - 1)
        if key in ("UP", "DOWN", "LEFT", "RIGHT"):
            rv["kx"], rv["ky"] = kbd_move(rows, rv["kx"], rv["ky"], key)
        elif key == "OK":
            self.rv_type(kbd_at(rows, rv["kx"], rv["ky"]))
        elif key.isdigit():
            self.rv_type(key)
        elif key in ("BACK", "SEARCH"):
            rv["kbd"] = False
            self.rv_reset()
        return True

    def rv_type(self, ch):
        rv = self.rv
        if ch == "⌫":
            rv["query"] = rv["query"][:-1]
        elif ch == "WIS":
            rv["query"] = ""
        elif ch == "▸":
            rv["kbd"] = False
        elif len(rv["query"]) < 30:
            rv["query"] += ch.lower()
        rv["folder"] = None
        self.rv_reset()
        self.dirty = True

    def rv_phone_text(self, text, submit):
        self.rv["query"] = text.lower()[:30]
        self.rv["folder"] = None
        if submit:
            self.rv["kbd"] = False
        self.rv_reset()

    def rv_raw(self, name):
        """Een echt toetsenbord typt mee als het zoekveld open staat."""
        from .keys import TYPE_KEYS
        if self.overlay != "recordings" or not self.rv["kbd"]:
            return False
        if name == "KEY_BACKSPACE":
            self.rv_type("⌫")
            return True
        if name in ("KEY_ENTER", "KEY_KPENTER"):
            self.rv_type("▸")
            return True
        if name in TYPE_KEYS:
            self.rv_type(TYPE_KEYS[name])
            return True
        return False

    def rv_delete_folder(self, it):
        eps = list(it["items"])
        done = self.rec_data.get("done") or []
        for e in eps:
            if e in done:
                done.remove(e)
            self.resume.pop(e["uuid"], None)
        self.rv["folder"] = None
        self.rv_reset()
        n = len(eps)
        self.flash(f"{n} opname gewist" if n == 1 else f"{n} opnames gewist", it["title"])
        tvh = self.tvh

        def wipe():
            for e in eps:
                tvh.delete_node(e["uuid"])
        self._bg(wipe, "deleted")

    # -- beeld ------------------------------------------------------------------------------
    def rv_rows(self, items, t, day_label, hm):
        rows = []
        for i, it in enumerate(items):
            kind = it.get("kind") or "rec"
            if kind == "head":
                rows.append({"kind": "head", "title": it["title"]})
                continue
            conf = bool(self.rec_confirm and self.rec_confirm[0] == it["uuid"])
            if kind == "folder":
                n, new = len(it["items"]), it["n_new"]
                sub = f"{n} afleveringen" if n != 1 else "1 aflevering"
                if new:
                    sub += f" · {new} nieuw"
                sub += f" · {day_label(it['start'], t)} {hm(it['start'])}"
                rows.append({"kind": "folder", "title": it["title"], "sub": sub, "sel": i == self.rec_sel,
                             "status": "nieuw" if new else "gezien" if all(
                                 self.rec_status(e) == "gezien" for e in it["items"]) else "",
                             "confirm": conf, "count": n})
                continue
            st = self.rec_status(it)
            pct = self.rec_pct(it) if st == "half" else None
            in_folder = self.rv["folder"] is not None
            title = (it.get("subtitle") or f"{day_label(it['start'], t)} {hm(it['start'])}") if in_folder \
                else it["title"] + (" – " + it["subtitle"] if it.get("subtitle") else "")
            sub = []
            if it.get("strip") and pct is not None and it.get("duration"):
                left = round(it["duration"] * (1 - pct) / 60)
                sub.append(f"nog {left} min")
            else:
                sub.append(f"{day_label(it['start'], t)} {hm(it['start'])}")
            if it.get("channel"):
                sub.append(it["channel"])
            if it.get("duration") and not it.get("strip"):
                sub.append(f"{round(it['duration'] / 60)} min")
            if st == "gezien":
                sub.insert(0, "✓ gezien")
            rows.append({"kind": "rec", "title": title, "sub": " · ".join(sub), "pct": pct, "status": st,
                         "sel": i == self.rec_sel, "live": False, "confirm": conf})
        return rows

    def rv_vm(self, t, items, day_label, hm):
        rv = self.rv
        folder = rv["folder"]
        detail = None
        it = items[self.rec_sel] if items and 0 <= self.rec_sel < len(items) else None
        if it and it.get("kind") == "folder":
            hrs = round(it["duration"] / 3600, 1)
            dur = (f"{hrs:.1f}".replace(".", ",").replace(",0", "") + " uur") if hrs >= 1 else \
                f"{round(it['duration'] / 60)} min"
            newest = it["items"][0]
            name = newest.get("subtitle") or f"{day_label(newest['start'], t)} {hm(newest['start'])}"
            detail = {"title": it["title"], "sub": f"{len(it['items'])} afleveringen · samen {dur} · nieuwste: {name}",
                      "text": newest.get("text") or ""}
        elif it and it.get("kind") != "head":
            detail = {"title": it["title"], "sub": it.get("subtitle", ""), "text": it.get("text", "")}
        kinds = self.rv_kinds()
        if folder is not None:
            n = sum(1 for r in (self.rec_data.get("done") or []) if r["title"] == folder)
            bar = {"folder": folder, "info": f"{n} afleveringen"}
        else:
            bar = {"kinds": kinds, "kind": rv["kind"]}
        if rv["query"] or rv["kbd"]:
            bar["query"] = rv["query"]
        bar["sort"] = SORTS[rv["sort"]]
        bar["unseen"] = rv["unseen"]
        if items == [] and (rv["query"] or rv["unseen"] or rv["kind"] != "Alles"):
            empty = "Niets gevonden" if rv["query"] else "Geen opnames die je nog niet hebt gezien" \
                if rv["unseen"] else "Geen opnames van deze soort"
        else:
            empty = None
        return {"rows": self.rv_rows(items or [], t, day_label, hm), "detail": detail, "bar": bar,
                "disk": self.rv_disk(), "empty_override": empty,
                "kbd": ({"rows": self.kbd_rows("search"), "kx": rv["kx"], "ky": rv["ky"]}
                        if rv["kbd"] else None),
                "colors": [("rood", "wissen", False), ("groen", SORTS[rv["sort"]], False),
                           ("geel", "alleen nieuw", rv["unseen"]), ("blauw", "soort", False)]}
