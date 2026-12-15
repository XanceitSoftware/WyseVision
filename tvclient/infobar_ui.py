"""Drie extra stijlen voor de infobalk (Instellingen → Uiterlijk → Stijl infobalk).

Klassiek staat in ui.draw_infobar; die kiest hier de andere stijlen. Elke stijl toont hetzelfde:
zender (logo of nummer en naam), nu en straks, voortgang, badges (beeld, geluid, talen, bron met
signaal), opname gepland en herinnering, en in de mini-gids de pijltjes en "Je kijkt: …".
"""
from PIL import Image

from . import ui as U

WHITE = (242, 245, 248, 255)
SOFT = (205, 212, 222, 255)
DIM = (150, 160, 172, 255)
TRACK = (255, 255, 255, 60)


class InfobarScreens:
    # -- hulpjes ------------------------------------------------------------------------
    def _ib_scrim(self, y0, alpha=225):
        """Het beeld onderaan geleidelijk donkerder, zodat witte tekst leesbaar is zonder kader."""
        cache = self.__dict__.setdefault("_scrims", {})
        key = (y0, alpha, self.s)
        img = cache.get(key)
        if img is None:
            h = self.H - self.S(y0)
            col = Image.new("L", (1, h))
            for i in range(h):
                t = i / max(1, h - 1)
                col.putpixel((0, i), int(alpha * min(1.0, t ** 0.85)))
            img = Image.new("RGBA", (self.W, h), (6, 8, 12, 0))
            img.putalpha(col.resize((self.W, h)))
            cache[key] = img
        self.img.alpha_composite(img, (0, self.H - img.height))

    def _ib_top_scrim(self, h=150, alpha=150):
        cache = self.__dict__.setdefault("_scrims", {})
        key = ("top", h, alpha, self.s)
        img = cache.get(key)
        if img is None:
            hh = self.S(h)
            col = Image.new("L", (1, hh))
            for i in range(hh):
                col.putpixel((0, i), int(alpha * (1 - i / max(1, hh - 1)) ** 1.3))
            img = Image.new("RGBA", (self.W, hh), (6, 8, 12, 0))
            img.putalpha(col.resize((self.W, hh)))
            cache[key] = img
        self.img.alpha_composite(img, (0, 0))

    def _ib_dark(self):
        """Lichte thema's: badges tijdelijk in donkere kleuren, want ze staan op donker beeld."""
        bg = U.BG
        light = (0.2126 * bg[0] + 0.7152 * bg[1] + 0.0722 * bg[2]) / 255 > 0.5
        if not light:
            return None
        saved = U.THEME_NAME
        U.apply_theme("nacht")
        return saved

    def _ib_chan(self, ib, x, y, size, color=WHITE, sub_color=SOFT):
        """Logo in een vierkant van `size`; zonder logo het nummer groot. Geeft de breedte terug."""
        if self.logo(ib.get("uuid"), x, y, size * 1.6, size):
            return size * 1.6
        if ib.get("num"):
            self.text(x, y + size / 2, ib["num"], int(size * 0.7), 700, self.accent, anchor="lm")
            return self.width(ib["num"], int(size * 0.7), 700)
        return 0

    def _ib_flags(self, ib, x, y, size=14):
        """● opname gepland / • herinnering achter elkaar; geeft de nieuwe x terug."""
        if ib.get("rec"):
            self.text(x, y, "● opname gepland", size, 600, U.REC)
            x += self.width("● opname gepland", size, 600) + 14
        if ib.get("remind"):
            self.text(x, y, "• herinnering", size, 600, self.accent)
            x += self.width("• herinnering", size, 600) + 14
        return x

    def _ib_arrows(self, ib, cx, cy, off=None):
        for side, ok in ((-1, ib.get("can_left")), (1, ib.get("can_right"))):
            col = self.accent if ok else (off or U.LINE)
            x = cx + (side + 1) * 10
            pts = [(x + 5 * side, cy), (x - 3 * side, cy - 7), (x - 3 * side, cy + 7)]
            self.d.polygon([(self.S(a), self.S(b)) for a, b in pts], fill=col)

    def _ib_hints(self, ib):
        if ib.get("browse"):
            return ("▲ ▼  zenders", "◀ ▶  programma's", ib.get("ok", "OK  kijken"))
        return ("OK  zenderlijst", "G  tv-gids", "S  instellingen")

    def _ib_next_word(self, ib):
        now = ib.get("now")
        return "Daarna" if ib.get("browse") and now and now.get("pct") is None else "Straks"

    def _ib_left(self, now):
        left = now.get("left")
        if left is None:
            return ""
        return f"nog {left} min" if left < 120 else f"nog {left // 60} u {left % 60:02d}"

    def _ib_line(self, x, y, w, pct, h=4, track=TRACK):
        self.rect(x, y, w, h, track, r=h / 2)
        if pct:
            self.rect(x, y, max(h, w * max(0.0, min(1.0, pct))), h, self.accent, r=h / 2)

    # -- Op het beeld: geen kader, tekst op een donker verloop ---------------------------
    def draw_infobar_beeld(self, ib, clock):
        self._ib_scrim(430)
        if clock:
            self.text(1216, 40, clock, 26, 600, WHITE, anchor="ra")
        x, y = 64, 548
        cw = self._ib_chan(ib, x, y, 64)
        tx = x + (cw + 28 if cw else 0)
        now, nxt = ib.get("now"), ib.get("next")
        has_logo = self.logo_exists(ib)
        head = "  ·  ".join(p for p in ((ib.get("num") if has_logo else ""), ib.get("name", "")) if p)
        label = ib.get("label", "NU") if now else ""
        hx = tx
        if label:
            self.text(hx, y + 2, label, 13, 700, self.accent)
            hx += self.width(label, 13, 700) + 12
        self.text(hx, y + 1, head, 15, 600, SOFT, maxw=360)
        hx += min(self.width(head, 15, 600), 360) + 14
        self._ib_flags(ib, hx, y + 1)
        if ib.get("browse") and not ib.get("watching") and ib.get("watching_name"):
            self.text(1216, 552, "Je kijkt: " + ib["watching_name"], 14, 500, SOFT, anchor="ra", maxw=330)
        lw = 640
        if now:
            self.text(tx, y + 24, now["title"], 34, 700, WHITE, maxw=lw - (44 if ib.get("browse") else 0))
            if ib.get("browse"):
                self._ib_arrows(ib, tx + lw - 26, y + 46, DIM)
            if now.get("pct") is not None:
                self._ib_line(tx, y + 80, lw, now["pct"])
                self.text(tx, y + 94, now.get("start", ""), 13, 600, DIM)
                self.text(tx + lw, y + 94, now.get("end", ""), 13, 600, DIM, anchor="ra")
                self.text(tx + lw / 2, y + 94, self._ib_left(now), 13, 700, self.accent, anchor="ma")
            else:
                self.text(tx, y + 88, now["time"], 15, 500, SOFT)
        else:
            self.text(tx, y + 24, "Geen programma-informatie", 30, 600, SOFT)
        rx = tx + lw + 48
        rw = 1216 - rx
        if nxt:
            self.text(rx, y + 30, f"{U.tr(self._ib_next_word(ib)).upper()}  {nxt['time']}", 11, 700, DIM)
            self.text(rx, y + 48, nxt["title"], 17, 600, SOFT, maxw=rw)
        saved = self._ib_dark()
        try:
            if not ib.get("browse"):
                badges = self.fit_badges(ib.get("badges", []), rw)
                self.draw_badges(1216, y + 86, badges, h=24)
        finally:
            if saved:
                U.apply_theme(saved)
        if ib.get("browse"):
            self.text(1216, y + 92, "   ·   ".join(self._ib_hints(ib)), 12, 500, DIM, anchor="ra")

    def logo_exists(self, ib):
        icons = getattr(self, "icons", None)
        if not (self.logos and icons and ib.get("uuid")):
            return False
        return icons.get(ib["uuid"], self.S(100), self.S(60)) is not None

    # -- Twee lagen: zender linksboven, programma onderaan --------------------------------
    def draw_infobar_lagen(self, ib, clock):
        self._ib_top_scrim()
        self._ib_scrim(500, 215)
        # boven: zender
        bx, by = 48, 32
        name = ib.get("name", "")
        sub = []
        if ib.get("num"):
            sub.append(ib["num"])
        src = next((b for b in ib.get("badges", []) if b[0] == "src"), None)
        if src and src[1]:
            sub.append(src[1])
        sub_s = "  ·  ".join(sub)
        nw = max(self.width(name, 20, 700), self.width(sub_s, 13, 600))
        has_logo = self.logo_exists(ib)
        lw = 77 if has_logo else 0
        w = min(520, 40 + lw + (12 if lw else 0) + nw)
        self.rect(bx, by, w, 72, (10, 13, 19, 190), r=18)
        if has_logo:
            self.logo(ib.get("uuid"), bx + 16, by + 12, lw, 48)
        tx = bx + 16 + (lw + 12 if lw else 0)
        self.text(tx, by + 14, name, 20, 700, WHITE, maxw=w - (tx - bx) - 16)
        if sub_s:
            self.text(tx, by + 42, sub_s, 13, 600, DIM, maxw=w - (tx - bx) - 16)
        if clock:
            self.text(1216, 40, clock, 26, 600, WHITE, anchor="ra")
        saved = self._ib_dark()
        try:
            if not ib.get("browse"):
                badges = [b for b in ib.get("badges", []) if b[0] != "src" or len(b) > 3]
                badges = self.fit_badges(badges, 560)
                self.draw_badges(1216, 80, badges, h=24)
        finally:
            if saved:
                U.apply_theme(saved)
        if ib.get("browse") and not ib.get("watching") and ib.get("watching_name"):
            self.text(1216, 84, "Je kijkt: " + ib["watching_name"], 14, 500, SOFT, anchor="ra", maxw=330)
        # onder: programma
        now, nxt = ib.get("now"), ib.get("next")
        x = 64
        label = ib.get("label", "NU") if now else ""
        lx = x
        if label:
            self.text(lx, 552, label, 13, 700, self.accent)
            lx += self.width(label, 13, 700) + 12
        self._ib_flags(ib, lx, 551)
        if now:
            self.text(x, 568, now["title"], 40, 700, WHITE, maxw=1152 - (60 if ib.get("browse") else 0) - 360)
            if ib.get("browse"):
                self._ib_arrows(ib, 1216 - 360 - 26, 594, DIM)
            info = now["time"] + (f"   ·   {self._ib_left(now)}" if now.get("pct") is not None else "")
            self.text(x, 624, info, 16, 600, SOFT)
            if now.get("pct") is not None:
                self._ib_line(x, 656, 1152, now["pct"], h=3)
        else:
            self.text(x, 568, "Geen programma-informatie", 34, 600, SOFT)
        if nxt:
            head = f"{U.tr(self._ib_next_word(ib))} {nxt['time']}"
            tw = min(self.width(nxt["title"], 16, 500), 520 - self.width(head, 16, 700) - 12)
            self.text(1216, 624, nxt["title"], 16, 500, DIM, anchor="ra", maxw=max(40, tw))
            self.text(1216 - max(40, tw) - 12, 624, head, 16, 700, SOFT, anchor="ra")
        if ib.get("browse"):
            self.text(1216, 588, "   ·   ".join(self._ib_hints(ib)), 12, 500, DIM, anchor="ra")

    # -- Tijdlijn: het vertrouwde paneel, met nu en straks op één lijn ---------------------
    def draw_infobar_tijdlijn(self, ib, clock):
        if clock:
            self.draw_clock(clock)
        x, y, w, h = 48, 720 - 40 - 156, 1184, 156
        self.rect(x, y, w, h, U.PANEL, r=18)
        if self.logo(ib.get("uuid"), x + 24, y + 22, 140, 72):
            label = (ib["num"] + "  " if ib["num"] else "") + ib["name"]
            self.text(x + 94, y + 122, label, 16, 600, maxw=148, anchor="mm")
        else:
            self.text(x + 28, y + 30, ib["num"], 60, 700, self.accent)
            self.text(x + 28, y + 104, ib["name"], 20, 600, maxw=140)
        self.rect(x + 186, y + 24, 1, h - 48, U.LINE)
        mx, mw = x + 218, 620
        now, nxt = ib.get("now"), ib.get("next")
        browse = ib.get("browse")
        label = ib.get("label", "NU") if now else ""
        lx = mx
        if label:
            self.text(lx, y + 22, label, 13, 700, self.accent)
            lx += self.width(label, 13, 700) + 12
        self._ib_flags(ib, lx, y + 21)
        if now:
            self.text(mx, y + 40, now["title"], 30, 600, maxw=mw - (40 if browse else 0))
            if browse:
                self._ib_arrows(ib, mx + mw - 26, y + 58)
        else:
            self.text(mx, y + 40, "Geen programma-informatie", 30, 600, U.TEXT2)
        # tijdlijn: het huidige programma (breed) en het volgende (smal)
        ty = y + 98
        if now and now.get("pct") is not None:
            nw = mw * 0.64
            self.rect(mx, ty, nw - 3, 6, U.LINE, r=3)
            kx = mx + (nw - 3) * max(0.0, min(1.0, now["pct"]))
            self.rect(mx, ty, max(6, kx - mx), 6, self.accent, r=3)
            self.rect(mx + nw + 3, ty, mw - nw - 3, 6, U.LINE[:3] + (110,), r=3)
            self.d.ellipse([self.S(kx - 7), self.S(ty - 4), self.S(kx + 7), self.S(ty + 10)], fill=U.TEXT)
            self.text(mx, ty + 16, now.get("start", ""), 13, 600, U.TEXT3)
            left = self._ib_left(now)
            lw = self.width(left, 13, 700)
            lpos = max(mx + 56, min(kx - lw / 2, mx + nw - lw - 8))
            self.text(lpos, ty + 16, left, 13, 700, U.TEXT)
            if nxt:
                self.text(mx + nw + 3, ty + 16, f"{nxt['time']}  {nxt['title']}", 13, 600, U.TEXT2,
                          maxw=mw - nw - 6)
        else:
            if now:
                self.text(mx, ty - 4, now["time"], 15, 400, U.TEXT2)
            if nxt:
                word = self._ib_next_word(ib)
                self.text(mx, ty + 16, f"{word} {nxt['time']}", 15, 600)
                off = self.width(f"{word} {nxt['time']}", 15, 600) + 12
                self.text(mx + off, ty + 16, nxt["title"], 15, 400, U.TEXT2, maxw=mw - off)
        room = (x + w - 28) - (mx + mw + 28)
        badges = list(ib.get("badges", []))
        if browse:
            if not ib.get("watching") and ib.get("watching_name"):
                self.text(x + w - 28, y + 30, "Je kijkt: " + ib["watching_name"], 14, 500, U.TEXT2, anchor="ra",
                          maxw=230)
        else:
            src = next((b for b in badges if b[0] == "src"), None)
            rest = [b for b in badges if b[0] != "src"]
            # twee rijtjes: beeld en geluid boven, talen, teletekst en bron eronder
            top = [b for b in rest if b[0] in ("video", "audio", "fps", "age", "away", "rec")]
            bottom = [b for b in rest if b not in top] + ([src] if src else [])
            self.draw_badges(x + w - 28, y + 22, self.fit_badges(top, room))
            self.draw_badges(x + w - 28, y + 56, self.fit_badges(bottom, room))
        hints = self._ib_hints(ib)
        self.text(x + w - 28, y + 120, "   ·   ".join(hints[:2]) if not browse else hints[-1], 13, 400, U.TEXT3,
                  anchor="ra")
