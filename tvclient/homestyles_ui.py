"""Tekenen van het startscherm in de stijlen Live en Rijen (zie homestyles.py)."""
from PIL import Image, ImageDraw

from . import ui as U
from .infobar_ui import long_day
from .taal import tr

LIVE_THUMB = (64, 184, 448, 252)          # x, y, b, h van het beeld in Live (homestyles.py zet het beeld daar)


def _left(n):
    return f"nog {n} min" if n is not None and n < 120 else (f"nog {n // 60} u {n % 60:02d}" if n else "")


class HomeStyleScreens:
    def _home_brand(self, x, y, size=44):
        m = self.brand_image("mark", self.S(size))
        self.img.alpha_composite(m, (self.S(x), self.S(y)))
        w = self.brand_image("word", self.S(size * 0.58))
        self.img.alpha_composite(w, (self.S(x + size * 1.25), self.S(y) + (m.height - w.height) // 2 - self.S(4)))

    def _home_hole(self, x, y, w, h, r=18):
        """Een gat in de laag, zodat het echte tv-beeld (in een kader gezet) erdoor te zien is."""
        hole = Image.new("RGBA", (self.S(w), self.S(h)), (0, 0, 0, 0))
        mask = Image.new("L", hole.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, hole.width - 1, hole.height - 1], radius=self.S(r), fill=255)
        self.img.paste(hole, (self.S(x), self.S(y)), mask)

    def _home_card(self, x, y, w, h, sel, r=16):
        self.rect(x, y, w, h, U.ROW_SEL if sel else U.CHIP, r=r)
        if sel:
            self.outline(x, y, w, h, r=r, color=self.accent, width=3)

    def _home_warn_line(self, warn, x, y, w, sel):
        """Compacte weerwaarschuwing: één regel."""
        from .weather import COLORS
        col = COLORS.get(warn["level"], COLORS[2])
        self.rect(x, y, w, 44, U.ROW_SEL if sel else U.CHIP, r=12)
        self.rect(x, y + 8, 5, 28, col, r=2.5)
        self.text(x + 22, y + 22, warn["title"], 15, 700, anchor="lm", maxw=w * 0.55)
        tail = "OK  details" if sel else (f"+ {warn['more']} andere" if warn.get("more") else warn.get("sub", ""))
        self.text(x + w - 18, y + 22, tail, 13, 600 if sel else 400, U.TEXT if sel else U.TEXT3, anchor="rm",
                  maxw=w * 0.4)
        if sel:
            self.outline(x, y, w, 44, r=12, color=self.accent, width=2)

    def _home_house_row(self, cards, x, y, w, sel_i, focus):
        n = min(4, len(cards))
        cw = (w - (n - 1) * 12) / max(1, n)
        start = max(0, min(sel_i - n + 1, len(cards) - n)) if focus else 0
        for j, c in enumerate(cards[start:start + n]):
            cx = x + j * (cw + 12)
            on = focus and start + j == sel_i
            self._home_card(cx, y, cw, 44, on, r=12)
            dot = self.accent if c["kind"] in ("tv", "rec", "youtube", "twitch") else U.TEXT3
            self.d.ellipse([self.S(cx + 14), self.S(y + 18), self.S(cx + 22), self.S(y + 26)], fill=dot)
            self.text(cx + 30, y + 22, f"{c['room']}  ·  {c['line']}", 13, 600, U.TEXT if on else U.TEXT2,
                      anchor="lm", maxw=cw - 44)

    # -- Live --------------------------------------------------------------------------------
    def draw_home_live(self, h, clock):
        self.rect(0, 0, 1280, 720, U.BG + (240,))
        self._home_brand(64, 36)
        if clock:
            self.text(1216, 34, clock, 30, 700, anchor="ra")
        self.text(1216, 76, long_day(h["day"]), 14, 500, U.TEXT2, anchor="ra")
        self.text(64, 106, h["greeting"], 36, 700)
        focus, cols = h["focus"], h["cols"]
        x, y, w, hh = LIVE_THUMB
        hero = h.get("hero")
        if hero and hero.get("boxed"):
            self._home_hole(x, y, w, hh)
        else:
            self.rect(x, y, w, hh, U.CHIP, r=18)
            if hero and not self.logo(hero["uuid"], x + w / 2 - 80, y + hh / 2 - 50, 160, 100):
                self.text(x + w / 2, y + hh / 2, hero["num"] or hero["name"], 48, 700, self.accent, anchor="mm")
            elif not hero:
                self._icon("TV", x + w / 2, y + hh / 2, U.TEXT3)
        if focus == "hero":
            self.outline(x - 4, y - 4, w + 8, hh + 8, r=21, color=self.accent, width=3)
        if hero:
            self.rect(x + 14, y + hh - 46, 120, 32, (10, 13, 19, 210), r=16)
            self.d.ellipse([self.S(x + 28), self.S(y + hh - 35), self.S(x + 38), self.S(y + hh - 25)],
                           fill=(255, 80, 90, 255))
            self.text(x + 46, y + hh - 30, "LIVE", 13, 700, (240, 244, 248, 255), anchor="lm")
            ix = x + w + 32
            iw = 1216 - ix
            self.text(ix, y + 4, "NU OP TV", 12, 700, self.accent)
            lx = ix
            if self.logo(hero["uuid"], ix, y + 26, 90, 54, align="left"):
                lx = ix + 104
            elif hero["num"]:
                self.text(ix, y + 24, hero["num"], 40, 700, self.accent)
                lx = ix + self.width(hero["num"], 40, 700) + 16
            self.text(lx, y + 30, hero["name"], 15, 600, U.TEXT2, maxw=iw - (lx - ix))
            now = hero.get("now")
            if now:
                self.text(lx, y + 50, now["title"], 28, 700, maxw=iw - (lx - ix))
                if now.get("pct") is not None:
                    self.rect(ix, y + 100, iw, 5, U.LINE, r=2.5)
                    self.rect(ix, y + 100, max(5, iw * max(0.0, min(1.0, now["pct"]))), 5, self.accent, r=2.5)
                    self.text(ix, y + 116, f"{now['time']}  ·  {_left(now.get('left'))}", 14, 600, U.TEXT2)
                else:
                    self.text(ix, y + 104, now["time"], 14, 600, U.TEXT2)
            else:
                self.text(lx, y + 52, "Geen programma-informatie", 22, 600, U.TEXT2, maxw=iw - (lx - ix))
            ny = y + 162
            if hero.get("next"):
                self.text(ix, ny, "STRAKS", 12, 700, U.TEXT3)
                self.text(ix, ny + 20, f"{hero['next']['time']}  {hero['next']['title']}", 17, 600, U.TEXT2, maxw=iw)
            if hero.get("after"):
                self.text(ix, ny + 46, f"{hero['after']['time']}  {hero['after']['title']}", 15, 500, U.TEXT3,
                          maxw=iw)
        # extra rijen: weer en in huis
        ey = 452
        if h.get("warn") and "warn" in h["rows"]:
            self._home_warn_line(h["warn"], 64, ey, 1152, focus == "warn")
            ey += 50
        if h.get("house") and "house" in h["rows"]:
            self._home_house_row(h["house"], 64, ey, 1152, cols.get("house", 0), focus == "house")
        # de acht knoppen als één rij
        ty, th = 552, 100
        n = len(h["tiles"])
        tw = (1152 - (n - 1) * 12) / n
        for i, (label, icon) in enumerate(zip(h["tiles"], h["icons"])):
            tx = 64 + i * (tw + 12)
            on = focus == "tiles" and cols.get("tiles", 0) == i
            self.rect(tx, ty, tw, th, U.TEXT if on else U.CHIP, r=18)
            self._icon(icon, tx + tw / 2, ty + 38, U.BG + (255,) if on else U.TEXT2)
            self.text(tx + tw / 2, ty + 82, label, 14, 700 if on else 600, U.BG + (255,) if on else U.TEXT2,
                      anchor="mm", maxw=tw - 12)
        hint = {"hero": "OK  verder kijken   ·   ▼  knoppen   ·   Terug  sluiten",
                "warn": "OK  alle waarschuwingen   ·   ▲ ▼  verder   ·   Terug  sluiten",
                "house": "OK  meekijken   ·   ◀ ▶  andere kamer   ·   Terug  sluiten"}.get(
            focus, "◀ ▶  kiezen   ·   ▲  nu op tv   ·   OK  openen   ·   Terug  sluiten")
        self.text(64, 686, hint, 13, 500, U.TEXT3)
        self.text(1216, 686, h.get("version", ""), 13, 400, U.TEXT3, anchor="ra")

    # -- Rijen ---------------------------------------------------------------------------------
    def draw_home_rijen(self, h, clock):
        self.rect(0, 0, 1280, 720, U.BG + (246,))
        focus, cols = h["focus"], h["cols"]
        m = self.brand_image("mark", self.S(36))
        self.img.alpha_composite(m, (self.S(64), self.S(30)))
        x = 120
        for i, label in enumerate(h["tiles"]):
            pw = self.width(label, 15, 600) + 30
            on = cols.get("nav", 0) == i
            if on and focus == "nav":
                self.rect(x, 30, pw, 38, U.TEXT, r=19)
            elif on:
                self.rect(x, 30, pw, 38, U.CHIP, r=19)
            self.text(x + pw / 2, 49, label, 15, 600, U.BG + (255,) if on and focus == "nav" else U.TEXT2,
                      anchor="mm")
            x += pw + 6
        if clock:
            self.text(1216, 49, clock, 20, 700, anchor="rm")
        # inhoud: rijen onder elkaar, zo geschoven dat de rij met de selectie in beeld is
        heights = {"warn": 64, "favs": 222, "recs": 176, "tips": 190, "apps": 112, "house": 96}
        content = [r for r in h["rows"] if r in heights]
        ys, y = {}, 96
        for r in content:
            ys[r] = y
            y += heights[r]
        off = 0
        if focus in ys and ys[focus] + heights[focus] > 668:
            need = ys[focus] + heights[focus] - 668
            # hele rijen wegschuiven, zodat er nooit een halve titel onder de knoppen staat
            off = min((ys[r] - 96 for r in content if ys[r] - 96 >= need), default=need)
        for r in content:
            ry = ys[r] - off
            if ry < 90 or ry + heights[r] > 690:
                continue                          # alleen hele rijen tekenen
            on = focus == r
            ci = cols.get(r, 0)
            if r == "warn":
                self._home_warn_line(h["warn"], 64, ry + 4, 1152, on)
            elif r == "favs":
                self._rij_title(h["favs_title"], ry)
                self._rij_favs(h["favs"], ry + 32, ci, on)
            elif r == "recs":
                self._rij_title(h["recs_title"], ry)
                self._rij_recs(h["recs"], ry + 32, ci, on)
            elif r == "tips":
                self._rij_title("Tips voor vanavond", ry)
                self.text(64 + self.width(tr("Tips voor vanavond"), 18, 700) + 18, ry + 3,
                          "uit de gids, op basis van wat je kijkt en opneemt", 13, 500, U.TEXT3, maxw=600)
                self._rij_tips(h["tips"], ry + 32, ci, on)
            elif r == "apps":
                self._rij_title("Apps", ry)
                n = len(h["apps"])
                aw = (1152 - (n - 1) * 14) / n
                for i, (label, _icon) in enumerate(h["apps"]):
                    ax = 64 + i * (aw + 14)
                    self._home_card(ax, ry + 32, aw, 64, on and i == ci, r=14)
                    self.text(ax + aw / 2, ry + 64, label, 16, 600, U.TEXT if on and i == ci else U.TEXT2,
                              anchor="mm", maxw=aw - 20)
            elif r == "house":
                self._rij_title("In huis", ry)
                self._home_house_row(h["house"], 64, ry + 32, 1152, ci, on)
        if off > 0:
            self.rect(0, 80, 1280, 16, U.BG + (246,))
        hint = {"nav": "◀ ▶  kiezen   ·   OK  openen   ·   ▼  rijen   ·   Terug  sluiten",
                "favs": "◀ ▶  zenders   ·   OK  kijken   ·   ▲ ▼  rijen",
                "recs": "◀ ▶  opnames   ·   OK  afspelen   ·   ▲ ▼  rijen",
                "tips": "◀ ▶  tips   ·   OK  kijken, of een herinnering als het nog moet beginnen   ·   "
                        "rood  opnemen   ·   ▲ ▼  rijen",
                "apps": "◀ ▶  apps   ·   OK  openen   ·   ▲ ▼  rijen",
                "warn": "OK  alle waarschuwingen   ·   ▲ ▼  rijen",
                "house": "OK  meekijken   ·   ◀ ▶  andere kamer   ·   ▲ ▼  rijen"}[focus]
        self.rect(0, 676, 1280, 44, U.BG + (246,))
        self.text(64, 694, hint, 13, 500, U.TEXT3)
        self.text(1216, 694, h.get("version", ""), 13, 400, U.TEXT3, anchor="ra")

    def _rij_title(self, title, y):
        self.text(64, y, title, 18, 700)

    def _rij_scroll(self, n, vis, sel):
        return max(0, min(sel - vis + 2, n - vis)) if n > vis else 0

    def _rij_favs(self, favs, y, sel, focus):
        cw, ch, gap, vis = 216, 122, 18, 5
        start = self._rij_scroll(len(favs), vis, sel) if focus else 0
        for j, c in enumerate(favs[start:start + vis]):
            i = start + j
            x = 64 + j * (cw + gap)
            on = focus and i == sel
            self._home_card(x, y, cw, ch, on, r=14)
            if not self.logo(c["uuid"], x + cw / 2 - 60, y + 18, 120, 64):
                self.text(x + cw / 2, y + 50, c["num"] or c["name"], 36, 700, self.accent, anchor="mm",
                          maxw=cw - 24)
            if c["live"]:
                self.rect(x + 10, y + 10, 54, 22, (10, 13, 19, 220), r=11)
                self.text(x + 37, y + 21, "LIVE", 11, 700, (255, 110, 120, 255), anchor="mm")
            if c["pct"] is not None:
                self.rect(x + 14, y + ch - 18, cw - 28, 4, U.LINE, r=2)
                self.rect(x + 14, y + ch - 18, max(4, (cw - 28) * max(0.0, min(1.0, c["pct"]))), 4, self.accent, r=2)
            self.text(x, y + ch + 10, c["title"] or c["name"], 15, 600, U.TEXT if on else U.TEXT2, maxw=cw)
            self.text(x, y + ch + 32, (c["name"] + ("  ·  " + _left(c["left"]) if c["left"] is not None else "")),
                      13, 500, U.TEXT3, maxw=cw)
        if len(favs) > start + vis:
            self.text(1228, y + ch / 2, "›", 26, 500, U.TEXT3, anchor="mm")
        if start > 0:
            self.text(52, y + ch / 2, "‹", 26, 500, U.TEXT3, anchor="mm")

    def _rij_tips(self, tips, y, sel, focus):
        cw, ch, gap, vis = 276, 132, 16, 4
        start = self._rij_scroll(len(tips), vis, sel) if focus else 0
        for j, r in enumerate(tips[start:start + vis]):
            i = start + j
            x = 64 + j * (cw + gap)
            on = focus and i == sel
            self._home_card(x, y, cw, ch, on, r=14)
            self.text(x + 20, y + 20, tr(r["when"]) + "  ·  " + r["chan"], 12, 600, U.TEXT3, maxw=cw - 70)
            if r["rec"]:
                self.d.ellipse([self.S(x + cw - 34), self.S(y + 18), self.S(x + cw - 22), self.S(y + 30)],
                               fill=(255, 110, 120, 255))
            elif r["remind"]:                         # herinnering: een open rondje in de accentkleur
                self.d.ellipse([self.S(x + cw - 34), self.S(y + 18), self.S(x + cw - 22), self.S(y + 30)],
                               outline=self.accent, width=max(1, self.S(2)))
            self.text(x + 20, y + 42, r["title"], 16, 700, U.TEXT if on else U.TEXT2, maxw=cw - 40)
            if r["sub"]:
                self.text(x + 20, y + 66, r["sub"], 13, 500, U.TEXT3, maxw=cw - 40)
            self.rect(x + 20, y + 96, cw - 40, 1, U.LINE)
            self.text(x + 20, y + 106, r["why"], 12, 500, self.accent, maxw=cw - 40)
        if len(tips) > start + vis:
            self.text(1228, y + ch / 2, "›", 26, 500, U.TEXT3, anchor="mm")
        if start > 0:
            self.text(52, y + ch / 2, "‹", 26, 500, U.TEXT3, anchor="mm")

    def _rij_recs(self, recs, y, sel, focus):
        cw, ch, gap, vis = 276, 118, 16, 4
        start = self._rij_scroll(len(recs), vis, sel) if focus else 0
        for j, r in enumerate(recs[start:start + vis]):
            i = start + j
            x = 64 + j * (cw + gap)
            on = focus and i == sel
            self._home_card(x, y, cw, ch, on, r=14)
            self.d.ellipse([self.S(x + 20), self.S(y + 22), self.S(x + 32), self.S(y + 34)], fill=(255, 110, 120, 255))
            self.text(x + 42, y + 28, r["when"], 12, 600, U.TEXT3, anchor="lm")
            self.text(x + 20, y + 46, r["title"], 16, 700, U.TEXT if on else U.TEXT2, maxw=cw - 40)
            if r["sub"]:
                self.text(x + 20, y + 70, r["sub"], 13, 500, U.TEXT3, maxw=cw - 40)
            if r["pct"] is not None:
                self.rect(x + 20, y + ch - 20, cw - 40, 4, U.LINE, r=2)
                self.rect(x + 20, y + ch - 20, max(4, (cw - 40) * max(0.0, min(1.0, r["pct"]))), 4, self.accent, r=2)
        if len(recs) > start + vis:
            self.text(1228, y + ch / 2, "›", 26, 500, U.TEXT3, anchor="mm")
