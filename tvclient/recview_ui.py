"""Tekenen van het tabblad Opnames (recview.py)."""
from . import ui as U
from .taal import tr

RED, GREEN, YELLOW, BLUE = (235, 80, 80, 255), (70, 190, 110, 255), (235, 190, 50, 255), (80, 130, 245, 255)
DOTS = {"rood": RED, "groen": GREEN, "geel": YELLOW, "blauw": BLUE}
LIST_Y = 146


class RecViewScreens:
    def _dot(self, cx, cy, r, color):
        s = self.S
        self.d.ellipse([s(cx - r), s(cy - r), s(cx + r), s(cy + r)], fill=color)

    def draw_opnames(self, r):
        self.rect(0, 0, 560, 720, U.PANEL)
        bar = r["bar"]
        if bar.get("folder") is not None:
            self.text(28, 32, "‹  " + bar["folder"], 26, 700, maxw=330)
            self.text(30, 74, bar["info"], 14, 500, U.TEXT2)
        else:
            self.text(28, 32, "Opnames", 26, 700)
            tx = 28
            for i, tab in enumerate(r["tabs"]):
                act = i == r["tab"]
                tw = self.width(tab, 14, 600) + 18
                if act:
                    self.rect(tx - 8, 68, tw, 28, U.ROW_SEL, r=8)
                self.text(tx + 1, 74, tab, 14, 600 if act else 400, self.accent if act else U.TEXT3)
                tx += tw + 6
        self._rv_disk(r.get("disk"))
        self._rv_filterbar(bar, r.get("kbd") is not None)
        y = LIST_Y
        for row in r["rows"]:
            y = self._rv_row(row, y)
        if r.get("more_above"):
            self.text(546, LIST_Y - 2, "▲", 10, 400, U.TEXT3, anchor="ra")
        if r.get("more_below"):
            self.text(546, 646, "▼", 10, 400, U.TEXT3, anchor="ra")
        if not r["rows"]:
            self.text(28, LIST_Y + 20, r["empty"], 16, 400, U.TEXT2, maxw=500)
        self.text(28, 660, r["hints"], 13, 400, U.TEXT3, maxw=510)
        x = 28
        for color, label, on in r["colors"]:
            self._dot(x + 6, 693, 6, DOTS[color])
            lab = ("✓ " if on else "") + label
            self.text(x + 18, 685, lab, 13, 600 if on else 400, U.TEXT if on else U.TEXT2)
            x += 18 + self.width(lab, 13, 600 if on else 400) + 20
        det = r.get("detail")
        if det:
            dx, w = 600, 632
            self.rect(dx, 40, w, 260, U.PANEL, r=16)
            self.text(dx + 24, 64, det["title"], 24, 600, maxw=w - 48)
            yy = 100
            if det.get("sub"):
                self.text(dx + 24, yy, det["sub"], 16, 500, U.TEXT2, maxw=w - 48)
                yy += 30
            self.wrap(dx + 24, yy, det.get("text", ""), 15, w - 48, 6)
        kb = r.get("kbd")
        if kb:
            self.rect(600, 320, 632, 330, U.PANEL, r=16)
            self.text(624, 340, "Zoeken in je opnames", 16, 600, U.TEXT2)
            self.draw_keys(624, 374, kb["rows"], kb["kx"], kb["ky"], 46, 46, 8,
                           labels={" ": "spatie", "WIS": "wis", "▸": "lijst", "⌫": "←"})

    def _rv_disk(self, disk):
        if not disk:
            return
        x, w = 392, 140
        self.rect(x, 30, w, 6, U.CELL, r=3)
        color = RED if disk["low"] else self.accent
        self.rect(x, 30, max(6, int(w * min(1.0, disk["used"]))), 6, color, r=3)
        label = f"{disk['free']} vrij" + (f" · ±{disk['hours']} uur" if disk.get("hours") else "")
        self.text(x + w, 42, label, 12, 600 if disk["low"] else 400, RED if disk["low"] else U.TEXT3, anchor="ra")

    def _rv_filterbar(self, bar, typing):
        y = 108
        if "query" in bar:
            self.rect(28, y - 4, 504, 30, U.CELL, r=8)
            if typing:
                self.outline(28, y - 4, 504, 30, r=8, color=self.accent, width=2)
            q = bar["query"]
            lab = self.width("Zoek:", 13, 600) + 10
            self.text(40, y + 2, "Zoek:", 13, 600, U.TEXT3)
            self.text(40 + lab, y + 1, q or "titel, aflevering of zender", 14, 600 if q else 400,
                      U.TEXT if q else U.TEXT3, maxw=440 - lab)
            if typing:
                cx = 40 + lab + (min(440 - lab, self.width(q, 14, 600)) if q else 0) + 2
                self.rect(cx, y, 2, 20, self.accent)
            return
        if "kinds" not in bar:
            return
        kinds, cur = bar["kinds"], bar["kind"]
        widths = [self.width(k, 13, 600) + 20 for k in kinds]
        start = 0                                   # past niet alles: schuiven tot de gekozen soort te zien is
        i = kinds.index(cur) if cur in kinds else 0
        while sum(widths[start:i + 1]) + 6 * (i - start) > 504 and start < i:
            start += 1
        x = 28
        for k, w in zip(kinds[start:], widths[start:]):
            if x + w > 532:
                break
            act = k == cur
            self.rect(x, y - 3, w, 26, self.accent if act else U.CELL, r=13)
            self.text(x + w / 2, y + 10, k, 13, 600, U.ON_ACCENT if act else U.TEXT2, anchor="mm")
            x += w + 6

    def _rv_row(self, row, y):
        if row["kind"] == "head":
            self.text(28, y + 12, tr(row["title"]).upper(), 12, 700, U.TEXT3)
            return y + 34
        h = 66
        if row["sel"]:
            self.rect(0, y, 560, h, U.ROW_SEL)
            self.rect(0, y, 4, h, RED if row["confirm"] else self.accent)
        seen = row.get("status") == "gezien"
        if row.get("status") == "nieuw":
            self._dot(15, y + 21, 4, self.accent)
        maxw = 440 if row["kind"] == "folder" else 500
        self.text(28, y + 10, row["title"], 17, 600, U.TEXT3 if seen else U.TEXT, maxw=maxw)
        if row["confirm"]:
            msg = (f"Hele map wissen ({row['count']})? Nog een keer om te bevestigen" if row["kind"] == "folder"
                   else "Nog een keer om te bevestigen")
            self.text(28, y + 34, msg, 14, 600, RED, maxw=500)
        else:
            self.text(28, y + 34, row["sub"], 14, 400, U.TEXT3 if seen else U.TEXT2, maxw=maxw)
        if row["kind"] == "folder":
            n = str(row["count"])
            bw = self.width(n, 13, 700) + 18
            self.rect(500 - bw, y + 20, bw, 24, U.CELL, r=12)
            self.text(500 - bw / 2, y + 32, n, 13, 700, U.TEXT2, anchor="mm")
            self.text(532, y + 32, "›", 22, 600, U.TEXT2, anchor="rm")
        if row.get("pct") is not None:
            self.bar(28, y + 57, 504, 3, row["pct"])
        return y + h + 2
