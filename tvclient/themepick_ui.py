"""Schermen om een thema te kiezen en een eigen thema te maken. Wordt aan Painter toegevoegd (zie ui.py)."""
from PIL import Image, ImageDraw

from . import ui as U

PV = (576, 140, 656, 369)          # voorbeeld: x, y, b, h (16:9)
KEYCOL = {"rood": (226, 54, 64, 255), "groen": (52, 168, 92, 255), "geel": (236, 190, 40, 255)}


def _a(rgb, a=255):
    return tuple(rgb[:3]) + (a,)


def _hex(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)


class ThemeScreens:
    # -- onderdelen ----------------------------------------------------------
    def _th_tv(self, w, h):
        """Zacht nagemaakt tv-beeld achter het voorbeeld: dan zie je hoe doorzichtige panelen uitpakken."""
        cache = self.__dict__.setdefault("_th_tvcache", {})
        if (w, h) not in cache:
            cache.clear()
            top, bottom = Image.new("RGB", (w, h), (40, 62, 122)), Image.new("RGB", (w, h), (214, 128, 84))
            img = Image.composite(bottom, top, Image.linear_gradient("L").resize((w, h)))
            d = ImageDraw.Draw(img)
            d.ellipse([w * 0.62, h * 0.30, w * 0.80, h * 0.62], fill=(255, 210, 140))
            d.polygon([(0, h * 0.75), (w * 0.3, h * 0.55), (w * 0.6, h * 0.72), (w, h * 0.58), (w, h), (0, h)],
                      fill=(30, 40, 52))
            d.polygon([(0, h * 0.88), (w * 0.45, h * 0.74), (w, h * 0.9), (w, h), (0, h)], fill=(16, 22, 30))
            cache[(w, h)] = img.convert("RGBA")
        return cache[(w, h)]

    def _th_preview_img(self, c, accent):
        """Gids en infobalk op ware grootte in de kleuren van het thema, daarna verkleind. Wordt onthouden."""
        pw, ph = self.S(PV[2]), self.S(PV[3])
        key = (tuple(sorted(c.items())), accent, pw, ph, self.font_key if hasattr(self, "font_key") else "")
        cache = self.__dict__.setdefault("_th_pvcache", {})
        if key in cache:
            return cache[key]
        acc = _hex(accent)
        full = self._th_tv(self.S(1280), self.S(720)).copy()
        layer = Image.new("RGBA", full.size, (0, 0, 0, 0))
        old = self.img, self.d
        self.img, self.d = layer, ImageDraw.Draw(layer, "RGBA")
        try:
            panel = _a(c["bg"], c["panel_alpha"])
            T, T2, T3 = _a(c["text"]), _a(c["text2"]), _a(c["text3"])
            self.rect(40, 32, 1200, 420, panel, r=22)
            self.text(72, 58, "Gids", 34, 700, T)
            self.text(1208, 66, "20:41", 26, 600, T2, anchor="ra")
            for i, tm in enumerate(("20:30", "21:00", "21:30", "22:00")):
                self.text(300 + i * 230, 118, tm, 20, 400, T3)
            self.rect(72, 146, 1136, 2, _a(c["line"]))
            chans = [("NPO 1", [("Journaal", 230), ("Flikken Maastricht", 460), ("Op1", 230)]),
                     ("NPO 2", [("Andere Tijden", 360), ("Brandpunt+", 560)]),
                     ("RTL 4", [("Beat the Champions", 420), ("RTL Nieuws", 500)]),
                     ("Omrop Fryslân", [("Hea!", 300), ("Noardernijs", 300), ("Doku", 320)])]
            y = 162
            for ci, (ch, progs) in enumerate(chans):
                self.rect(72, y, 200, 60, _a(c["chip"]), r=12)
                self.text(92, y + 30, ch, 22, 600, T, anchor="lm", maxw=170)
                x = 290
                for pi, (p, w) in enumerate(progs):
                    sel = ci == 0 and pi == 1
                    self.rect(x, y, w - 10, 60, acc if sel else _a(c["cell"]), r=12)
                    self.text(x + 18, y + 30, p, 22, 600 if sel else 400,
                              _a(c["on_accent"]) if sel else _a(c["cell_text"]), anchor="lm", maxw=w - 46)
                    x += w
                y += 70
            self.rect(40, 520, 1200, 168, panel, r=22)
            self.rect(72, 548, 96, 96, _a(c["chip"]), r=16)
            self.text(120, 596, "1", 44, 700, acc, anchor="mm")
            self.text(196, 552, "Flikken Maastricht", 36, 700, T)
            self.text(196, 602, "NPO 1  ·  20:35 – 21:30", 24, 400, T2)
            self.rect(196, 646, 640, 10, _a(c["line"]), r=5)
            self.rect(196, 646, 260, 10, acc, r=5)
            self.rect(1060, 552, 148, 44, acc, r=22)
            self.text(1134, 574, "HD", 24, 700, _a(c["on_accent"]), anchor="mm")
            self.text(1208, 646, "Straks: Op1", 22, 400, T3, anchor="ra")
        finally:
            self.img, self.d = old
        full = Image.alpha_composite(full, layer)
        small = full.resize((pw, ph), Image.BILINEAR, reducing_gap=2.0)
        mask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=self.S(16), fill=255)
        if len(cache) > 12:
            cache.clear()
        cache[key] = (small, mask)
        return cache[key]

    def _th_preview(self, c, accent, label):
        x, y, w, h = PV
        self.text(x, y - 28, label, 18, 600, U.TEXT2, maxw=w)
        small, mask = self._th_preview_img(c, accent)
        self.img.paste(small, (self.S(x), self.S(y)), mask)
        self.outline(x, y, w, h, r=16, color=U.BORDER)

    def _th_swatches(self, x, y, sw):
        for j, col in enumerate(sw):
            self.rect(x + j * 26, y, 22, 22, _hex(col), r=6)
            self.outline(x + j * 26, y, 22, 22, r=6, color=U.BORDER)

    def _th_dot(self, cx, cy, r, fill, ring=None):
        S = self.S
        if ring:
            self.d.ellipse([S(cx - r - 7), S(cy - r - 7), S(cx + r + 7), S(cy + r + 7)], outline=ring,
                           width=max(1, S(3)))
        self.d.ellipse([S(cx - r), S(cy - r), S(cx + r), S(cy + r)], fill=fill)

    def _th_hints(self, items):
        self.rect(0, 664, 1280, 1, U.LINE)
        x = 56
        for key, label in items:
            if key in KEYCOL:
                self._th_dot(x + 9, 692, 9, KEYCOL[key])
                kw = 18
            else:
                kw = self.width(key, 16, 600) + 20
                self.rect(x, 678, kw, 28, U.CHIP, r=8)
                self.outline(x, 678, kw, 28, r=8, color=U.BORDER)
                self.text(x + kw / 2, 692, key, 16, 600, U.TEXT, anchor="mm")
            self.text(x + kw + 10, 692, label, 17, 400, U.TEXT2, anchor="lm")
            x += kw + 10 + self.width(label, 17) + 30

    def _th_head(self, title, clock):
        self.rect(0, 0, 1280, 720, U.BGA)
        self.text(56, 40, "Instellingen  ›  Weergave", 18, 400, U.TEXT3)
        self.text(56, 66, title, 40, 700)
        if clock:
            self.text(1224, 52, clock, 22, 600, U.TEXT2, anchor="rm")

    # -- kiezer --------------------------------------------------------------
    def draw_themes(self, v, clock):
        self._th_head("Thema", clock)
        y = 140
        for it in v["items"]:
            if it["sel"]:
                self.rect(48, y, 470, 66, U.ROW_SEL, r=14)
                self.rect(48, y + 12, 5, 42, self.accent, r=3)
            if it.get("new"):
                self.text(72, y + 12, "+  " + it["name"], 22, 600 if it["sel"] else 400,
                          self.accent if it["sel"] else U.TEXT)
                self.text(72, y + 40, it["desc"], 15, 400, U.TEXT2 if it["sel"] else U.TEXT3, maxw=420)
            else:
                self.text(72, y + 12, it["name"], 22, 600 if it["sel"] else 400, maxw=280)
                self.text(72, y + 40, it["desc"], 15, 400, U.TEXT2 if it["sel"] else U.TEXT3, maxw=316)
                if it["current"]:
                    self.text(388, y + 33, "✓", 18, 700, self.accent, anchor="rm")
                self._th_swatches(404, y + 21, it["sw"])
            y += 72
        # schuifbalk
        n, top, H = v["count"], v["top"], 7 * 72 - 6
        if n > 7:
            self.rect(530, 140, 4, H, U.LINE, r=2)
            self.rect(530, 140 + H * top / n, 4, max(20, H * 7 / n), U.TEXT3, r=2)
        if v["new"]:
            x, y, w, h = PV
            self.rect(x, y, w, h, U.CELL, r=16)
            self.text(x + w / 2, y + h / 2 - 34, "Maak je eigen thema", 26, 700, anchor="mm")
            self.text(x + w / 2, y + h / 2 + 8, "Kies een kleur, hoe licht of donker, de accentkleur", 16, 400,
                      U.TEXT2, anchor="mm")
            self.text(x + w / 2, y + h / 2 + 34, "en hoe doorzichtig de panelen zijn. Druk op OK.", 16, 400,
                      U.TEXT2, anchor="mm")
        else:
            self._th_preview(v["pv"], v["accent"], "Voorbeeld: " + v["pv_name"])
            x, y = PV[0], PV[1] + PV[3] + 24
            self.text(x, y, "Accentkleur", 18, 600, U.TEXT2)
            ax = x + 4
            for a in v["accents"][:10]:
                cx, cy = ax + 22, y + 54
                self._th_dot(cx, cy, 18, _hex(a["c"]), ring=U.TEXT if a["sel"] else None)
                if a["own"]:
                    self.text(cx, cy + 40, "thema", 13, 400, U.TEXT3, anchor="mm")
                ax += 62
        if v["msg"]:
            self.text(1224, 108, v["msg"], 16, 600, U.TEXT2, anchor="ra")
        hints = [("▲▼", "Thema")]
        if not v["new"]:
            hints.append(("◀▶", "Accentkleur"))
        hints += [("OK", "Maken" if v["new"] else "Kiezen"), ("Terug", "Annuleren")]
        if v["custom"]:
            hints += [("groen", "Bewerken"), ("rood", "Verwijderen")]
        if not v["full"]:
            hints.append(("geel", "Nieuw" if not v["custom"] else "Kopie"))
        self._th_hints(hints)

    # -- eigen thema ---------------------------------------------------------
    def draw_themeedit(self, v, clock):
        self._th_head(v["title"], clock)
        y = 140
        for r in v["rows"]:
            sel = r["sel"]
            if r["field"] == "save":
                y += 10
                self.rect(48, y, 470, 56, self.accent if sel else U.CELL, r=14)
                self.text(283, y + 28, "Opslaan en gebruiken", 20, 700,
                          U.ON_ACCENT if sel else U.TEXT, anchor="mm")
                continue
            if sel:
                self.rect(48, y, 470, 62, U.ROW_SEL, r=14)
                self.rect(48, y + 12, 5, 38, self.accent, r=3)
            self.text(72, y + 31, r["label"], 19, 600 if sel else 400, U.TEXT if sel else U.TEXT2, anchor="lm")
            val = r["value"]
            if r["field"] == "accent":
                self._th_dot(472, y + 31, 11, _hex(v["accent"]))
                self.text(450, y + 31, val, 19, 600, anchor="rm", maxw=220)
            elif r["field"] == "name":
                self.text(496, y + 31, val, 19, 600, anchor="rm", maxw=260)
            else:
                self.text(496 if not sel else 470, y + 31, val, 19, 600, anchor="rm", maxw=240)
            if sel and r["field"] not in ("name", "accent"):
                self.text(496, y + 31, "›", 22, 600, U.TEXT3, anchor="rm")
                w = self.width(val, 19, 600)
                self.text(470 - w - 12, y + 31, "‹", 22, 600, U.TEXT3, anchor="rm")
            y += 66
        self._th_preview(v["pv"], v["accent"], "Voorbeeld: " + v["pv_name"])
        x, y = PV[0], PV[1] + PV[3] + 28
        self._th_swatches(x, y, v["sw"])
        self.text(x + 112, y + 11, "Alle andere kleuren rekent Wysevision zelf uit, zodat het leesbaar blijft",
                  15, 400, U.TEXT3, anchor="lm", maxw=PV[2] - 112)
        cur = next(r for r in v["rows"] if r["sel"])
        if cur["field"] == "name":
            hint = [("▲▼", "Kiezen"), ("OK", "Naam typen"), ("Terug", "Annuleren")]
        elif cur["field"] == "save":
            hint = [("▲▼", "Kiezen"), ("OK", "Opslaan"), ("Terug", "Annuleren")]
        else:
            hint = [("▲▼", "Kiezen"), ("◀▶", "Aanpassen"), ("OK", "Opslaan"), ("Terug", "Annuleren")]
        self._th_hints(hint)
