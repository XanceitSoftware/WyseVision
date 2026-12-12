"""Scherm van de cd-speler. Wordt aan Painter toegevoegd (zie onderaan ui.py)."""
from PIL import Image, ImageDraw

from . import ui as U

COVER = 360


class CdScreens:
    def _cd_cover(self, x, y, size):
        img = getattr(self, "cd_cover", None)
        if img is None:
            self.rect(x, y, size, size, U.CELL, r=18)
            cx, cy, r = x + size / 2, y + size / 2, size * 0.36
            self.d.ellipse([self.S(cx - r), self.S(cy - r), self.S(cx + r), self.S(cy + r)], fill=U.CHIP,
                           outline=U.LINE, width=max(1, self.S(2)))
            for k in (0.8, 0.62):
                rr = r * k
                self.d.ellipse([self.S(cx - rr), self.S(cy - rr), self.S(cx + rr), self.S(cy + rr)],
                               outline=U.LINE, width=max(1, self.S(1)))
            rh = r * 0.18
            self.d.ellipse([self.S(cx - rh), self.S(cy - rh), self.S(cx + rh), self.S(cy + rh)], fill=U.BGA)
            return
        key = (id(img), size, self.S(1))
        cache = self.__dict__.setdefault("_cd_fit", {})
        if key not in cache:
            cache.clear()
            s = self.S(size)
            im = img.resize((s, s), Image.LANCZOS)
            mask = Image.new("L", (s, s), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=self.S(18), fill=255)
            cache[key] = (im, mask)
        im, mask = cache[key]
        self.img.paste(im, (self.S(x), self.S(y)), mask)

    def _cd_state_icon(self, cx, cy, paused, col, size=12):
        """Pauze (twee balkjes) of afspelen (driehoek), getekend: niet elk lettertype heeft ❚❚."""
        h = size
        if paused:
            w = size * 0.32
            self.rect(cx - size * 0.42, cy - h / 2, w, h, col, r=1)
            self.rect(cx + size * 0.42 - w, cy - h / 2, w, h, col, r=1)
        else:
            S = self.S
            self.d.polygon([(S(cx - h * 0.4), S(cy - h / 2)), (S(cx - h * 0.4), S(cy + h / 2)),
                            (S(cx + h * 0.5), S(cy))], fill=col)

    def draw_cd(self, v, clock):
        self.rect(0, 0, 1280, 720, U.BGA)
        self._icon("RADIO", 98, 58, self.accent)
        self.text(144, 58, "Cd-speler", 28, 700, anchor="lm")
        if clock:
            self.text(1210, 58, clock, 22, 600, U.TEXT2, anchor="rm")
        st = v["status"]
        if st != "audio" or "tracks" not in v:
            msg = {"nodrive": ("Geen cd-speler gevonden", "Sluit een USB-cd- of dvd-speler aan op de Wyse."),
                   "none": ("Plaats een cd", "Zodra er een audio-cd in zit, verschijnen de nummers hier."),
                   "open": ("De lade is open", "Leg een cd erin en sluit de lade."),
                   "busy": ("Cd wordt gelezen…", ""),
                   "data": ("Dit is geen audio-cd", "Alleen muziek-cd's kunnen worden afgespeeld.")}.get(st, ("", ""))
            self._cd_cover(640 - 120, 170, 240)
            self.text(640, 470, msg[0], 26, 700, anchor="mm")
            if msg[1]:
                self.text(640, 510, msg[1], 16, 400, U.TEXT2, anchor="mm")
            hint = "Rood  uitwerpen   ·   Terug  sluiten" if st in ("data", "busy") else "Terug  sluiten"
            self.text(80, 684, hint, 13, 400, U.TEXT3)
            return
        x0, y0 = 80, 120
        self._cd_cover(x0, y0, COVER)
        # onder de hoes: wat er nu speelt
        y = y0 + COVER + 26
        if v["on"]:
            self._cd_state_icon(x0 + 8, y, v["paused"], self.accent, 14)
            self.text(x0 + 26, y, v["now"], 18, 700, anchor="lm", maxw=COVER - 26)
            self.bar(x0, y + 26, COVER, 6, v["pct"])
            self.text(x0, y + 50, v["pos"], 13, 500, U.TEXT3)
            self.text(x0 + COVER, y + 50, v["len"], 13, 500, U.TEXT3, anchor="ra")
        else:
            self.text(x0, y, "Druk op OK om af te spelen", 16, 600, U.TEXT2, maxw=COVER)
        chips = []
        if v["shuffle"]:
            chips.append("Willekeurig")
        if v["repeat"] != "uit":
            chips.append({"album": "Hele cd herhalen", "nummer": "Nummer herhalen"}[v["repeat"]])
        cx = x0
        for chip in chips:
            w = self.width(chip, 13, 600) + 22
            self.rect(cx, y + 74, w, 26, U.ROW_SEL, r=8)
            self.text(cx + w / 2, y + 87, chip, 13, 600, self.accent, anchor="mm")
            cx += w + 8
        # rechts: album en nummers
        rx, rw = 490, 720
        self.text(rx, y0 + 14, v["title"], 30, 700, maxw=rw)
        if v["artist"]:
            self.text(rx, y0 + 52, v["artist"], 19, 600, U.TEXT2, maxw=rw)
        meta = " · ".join(p for p in (v["year"], f"{v['count']} nummers", v["total"]) if p)
        self.text(rx, y0 + 84, meta, 14, 500, U.TEXT3, maxw=rw - 200)
        if v.get("lookup") == "zoeken":
            self.text(rx + rw, y0 + 84, "titels opzoeken…", 13, 500, U.TEXT3, anchor="rm")
        elif v.get("source"):
            self.text(rx + rw, y0 + 84, "titels: " + v["source"], 13, 500, U.TEXT3, anchor="rm")
        ty = y0 + 116
        for i, t in enumerate(v["tracks"]):
            yy = ty + i * 50
            if t["sel"]:
                self.rect(rx - 12, yy, rw + 24, 46, U.ROW_SEL, r=10)
                self.outline(rx - 12, yy, rw + 24, 46, r=10, color=self.accent, width=2)
            col = self.accent if t["playing"] else (U.TEXT if t["sel"] else U.TEXT2)
            if t["playing"]:
                self._cd_state_icon(rx + 16, yy + 23, v["paused"], col, 13)
            else:
                self.text(rx + 16, yy + 23, str(t["n"]), 15, 700, U.TEXT3, anchor="mm")
            if t["artist"]:
                self.text(rx + 44, yy + 15, t["title"], 16, 600, col, maxw=rw - 140)
                self.text(rx + 44, yy + 35, t["artist"], 12, 400, U.TEXT3, maxw=rw - 140)
            else:
                self.text(rx + 44, yy + 23, t["title"], 16, 600, col, anchor="lm", maxw=rw - 140)
            self.text(rx + rw, yy + 23, t["len"], 14, 500, U.TEXT3, anchor="rm")
        self.text(80, 684, "OK  afspelen of pauzeren   ·   ◀ ▶  vorige of volgende   ·   Rood  uitwerpen   ·   "
                  "Groen  willekeurig   ·   Geel  herhalen   ·   Terug  stoppen", 13, 400, U.TEXT3, maxw=1120)
