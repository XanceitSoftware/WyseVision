"""Tekenen van weerwaarschuwingen: de strook op het startscherm en het overzicht. Zie weather.py."""
import math

from . import ui as U
from .weather import COLORS

DARK = (20, 20, 24, 255)


class WeatherScreens:
    def _wx_icon(self, typ, cx, cy, k, col):
        """Klein icoon per soort weer, k = schaal (1 = 22 px breed)."""
        S, d = self.S, self.d
        lw = max(1, S(2.4 * k))
        if typ == 1:                                            # wind
            for dy, ln in ((-7, 16), (0, 22), (7, 12)):
                d.line([(S(cx - 11 * k), S(cy + dy * k)), (S(cx + (ln - 11) * k), S(cy + dy * k))], fill=col, width=lw)
        elif typ == 2:                                          # sneeuw en gladheid: sneeuwster
            for a in range(3):
                an = math.pi * a / 3
                dx, dy = math.cos(an) * 11 * k, math.sin(an) * 11 * k
                d.line([(S(cx - dx), S(cy - dy)), (S(cx + dx), S(cy + dy))], fill=col, width=lw)
        elif typ == 3:                                          # onweer: bliksem
            pts = [(1, -12), (-7, 2), (-1, 2), (-3, 12), (7, -3), (1, -3), (3, -12)]
            d.polygon([(S(cx + x * k), S(cy + y * k)) for x, y in pts], fill=col)
        elif typ == 4:                                          # mist
            for dy in (-7, 0, 7):
                d.line([(S(cx - 11 * k), S(cy + dy * k)), (S(cx + 11 * k), S(cy + dy * k))], fill=col, width=lw)
        elif typ == 5:                                          # hitte: zon
            r = 5 * k
            d.ellipse([S(cx - r), S(cy - r), S(cx + r), S(cy + r)], fill=col)
            for a in range(8):
                an = math.pi * a / 4
                d.line([(S(cx + math.cos(an) * 8 * k), S(cy + math.sin(an) * 8 * k)),
                        (S(cx + math.cos(an) * 12 * k), S(cy + math.sin(an) * 12 * k))], fill=col, width=lw)
        elif typ in (10, 12, 13):                               # regen: druppels
            for dx in (-7, 0, 7):
                d.ellipse([S(cx + dx * k - 3 * k), S(cy - 2 * k), S(cx + dx * k + 3 * k), S(cy + 6 * k)], fill=col)
                d.polygon([(S(cx + dx * k - 3 * k), S(cy + 1 * k)), (S(cx + dx * k), S(cy - 9 * k)),
                           (S(cx + dx * k + 3 * k), S(cy + 1 * k))], fill=col)
        else:                                                   # anders: uitroepteken
            d.rounded_rectangle([S(cx - 2 * k), S(cy - 11 * k), S(cx + 2 * k), S(cy + 4 * k)], radius=S(2 * k),
                                fill=col)
            d.ellipse([S(cx - 2.5 * k), S(cy + 7 * k), S(cx + 2.5 * k), S(cy + 12 * k)], fill=col)

    def draw_home_warn(self, w, x, y, wd, h, sel):
        col = COLORS.get(w["level"], COLORS[2])
        tint = (col[0] // 6 + 10, col[1] // 6 + 10, col[2] // 6 + 12, 255)
        self.rect(x, y, wd, h, tint, r=14)
        self.rect(x, y, 8, h, col, r=4)
        if sel:
            self.outline(x, y, wd, h, r=14, color=U.TEXT, width=3)
        self.rect(x + 24, y + (h - 32) / 2, 32, 32, col, r=9)
        self._wx_icon(w["type"], x + 40, y + h / 2, 0.7, DARK)
        right = "OK  details" if sel else (f"+ {w['more']} andere" if w["more"] else "")
        rw = self.width(right, 14, 600) + 24 if right else 0
        self.text(x + 72, y + 8, w["title"], 17, 700, maxw=wd - 92 - rw)
        self.text(x + 72, y + 32, w["sub"], 14, 400, U.TEXT2, maxw=wd - 92 - rw)
        if right:
            self.text(x + wd - 20, y + h / 2, right, 14, 600 if sel else 400, U.TEXT if sel else U.TEXT2,
                      anchor="rm")

    def draw_weather(self, v, clock):
        self.rect(0, 0, 1280, 720, U.BGA)
        self.text(96, 60, "Weerwaarschuwingen", 36, 700)
        self.text(96, 108, v["sub"], 16, 400, U.TEXT2, maxw=900)
        if clock:
            self.text(1184, 72, clock, 22, 600, U.TEXT2, anchor="ra")
        y = 160
        items = v["items"]
        if not items:
            self.text(96, y + 20, "Op dit moment zijn er geen waarschuwingen.", 20, 500, U.TEXT2)
        start = max(0, min(v["sel"], len(items) - 2))
        for i, it in enumerate(items[start:start + 3], start):
            col = COLORS.get(it["level"], COLORS[2])
            lines = self.wrap_lines(it["desc"], 16, 930, 4) if it["desc"] else []
            hgt = 92 + (30 if it["head"] else 0) + 26 * len(lines) + 10
            if y + hgt > 640:
                break
            self.rect(96, y, 1088, hgt, U.CELL, r=18)
            self.rect(96, y, 8, hgt, col, r=4)
            if i == v["sel"] and len(items) > 1:
                self.outline(96, y, 1088, hgt, r=18, color=U.BORDER, width=2)
            self.rect(128, y + 24, 56, 56, col, r=14)
            self._wx_icon(it["type"], 156, y + 52, 1.2, DARK)
            self.text(208, y + 24, it["code"].upper(), 13, 700, col)
            self.text(208, y + 42, it["what"], 26, 700, maxw=600)
            self.text(1160, y + 30, it["when"], 16, 600, U.TEXT2, anchor="ra", maxw=360)
            yy = y + 92
            if it["head"]:
                self.text(208, yy, it["head"], 17, 600, maxw=930)
                yy += 30
            for ln in lines:
                self.text(208, yy, ln, 16, 400, U.TEXT2)
                yy += 26
            y += hgt + 20
        note = "Bron: KNMI via MeteoAlarm. De Wyse kijkt elke 10 minuten. Verlopen waarschuwingen verdwijnen vanzelf."
        if v["demo"]:
            note = "Dit is een proefwaarschuwing: zo ziet het eruit als het KNMI waarschuwt."
        elif v["error"]:
            note = v["error"] + ". Ik probeer het over een paar minuten opnieuw."
        self.text(96, 652, note, 14, 400, U.TEXT3, maxw=1088)
        self.text(96, 688, ("▲ ▼  bladeren   ·   " if len(items) > 1 else "") + "Terug  naar het startscherm",
                  14, 400, U.TEXT3)
