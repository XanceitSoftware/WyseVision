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


TT = {"blauw": (0, 0, 190, 255), "geel": (255, 255, 0, 255), "cyaan": (0, 255, 255, 255),
      "wit": (255, 255, 255, 255), "zwart": (0, 0, 0, 255), "groen": (0, 230, 0, 255),
      "rood": (255, 40, 40, 255), "grijs": (60, 60, 60, 255)}
PANEL = (12, 15, 22, 215)
CHIPC = (46, 52, 64, 240)      # dekkend: het beeld is een overlay, doorzichtig zou een gat maken


def badge_words(badges):
    """Badges als korte woorden, voor de stijlen zonder blokjes."""
    out = []
    for b in badges:
        k = b[0]
        if k == "video":
            out.append(f"{b[1]} {b[2]}".strip())
        elif k == "audio":
            out.append(b[2])
        elif k in ("langs", "fps", "away", "age", "aspect"):
            out.append(b[1])
        elif k == "subs":
            out.append(b[1] or "Ondertitels")
        elif k == "src":
            bars = "▮" * (b[3] if len(b) > 3 and b[3] else 0)
            out.append(f"{b[1]} {bars}".strip() if b[1] else bars)
        elif k == "txt":
            out.append("TXT")
        elif k == "ad":
            out.append("AD")
        elif k == "rec":
            out.append("REC")
    return [w for w in out if w]


def long_day(ts):
    """'dinsdag 15 december' (vertaald via teksten.txt, zoals de andere datums)."""
    import time as _t
    from .taal import NL_DAYS, NL_MONTHS
    lt = _t.localtime(ts)
    return f"{NL_DAYS[lt.tm_wday]} {lt.tm_mday} {NL_MONTHS[lt.tm_mon - 1]}"


class MoreInfobarScreens:
    # -- Compact: één pil linksonder ------------------------------------------------------
    def draw_infobar_compact(self, ib, clock):
        if clock:
            self.rect(1140, 28, 92, 40, PANEL, r=20)
            self.text(1186, 48, clock, 18, 600, WHITE, anchor="mm")
        now, nxt = ib.get("now"), ib.get("next")
        x, y, w, h = 48, 612, 600, 72
        self.rect(x, y, w, h, PANEL, r=36)
        has_logo = self.logo_exists(ib)
        if has_logo:
            self.logo(ib["uuid"], x + 14, y + 12, 76, 48)
            tx = x + 104
        else:
            self.rect(x + 12, y + 12, 48, 48, self.accent, r=24)
            self.text(x + 36, y + 36, ib.get("num") or "•", 18, 700, U.ON_ACCENT, anchor="mm", maxw=44)
            tx = x + 74
        right = x + w - 28
        nx = right
        if nxt:
            nt = f"{nxt['time']} ›"
            self.text(right, y + 36, nt, 14, 700, SOFT, anchor="rm")
            nx = right - self.width(nt, 14, 700) - 16
        if ib.get("browse"):
            self._ib_arrows(ib, nx - 26, y + 36, DIM)
            nx -= 36
        tw = nx - tx
        self.text(tx, y + 14, now["title"] if now else ib.get("name", ""), 20, 700, WHITE, maxw=tw)
        bits = [p for p in ((ib.get("num") + " " if ib.get("num") else "") + ib.get("name", ""),
                            self._ib_left(now) if now and now.get("pct") is not None else
                            (now["time"] if now else "")) if p]
        if ib.get("rec"):
            bits.append("● opname gepland")
        if ib.get("remind"):
            bits.append("• herinnering")
        self.text(tx, y + 40, "  ·  ".join(bits), 13, 600, DIM, maxw=tw)
        if now and now.get("pct") is not None:
            self._ib_line(tx, y + 60, tw, now["pct"], h=3)

    # -- Zijbalk: links, van boven tot onder ----------------------------------------------
    def _side_scrim(self, w=460, alpha=228):
        cache = self.__dict__.setdefault("_scrims", {})
        key = ("side", w, alpha, self.s)
        img = cache.get(key)
        if img is None:
            ww = self.S(w)
            row = Image.new("L", (ww, 1))
            for i in range(ww):
                t = 1 - i / max(1, ww - 1)
                row.putpixel((i, 0), int(alpha * min(1.0, t * 1.6) ** 0.9))
            img = Image.new("RGBA", (ww, self.H), (8, 10, 15, 0))
            img.putalpha(row.resize((ww, self.H)))
            cache[key] = img
        self.img.alpha_composite(img, (0, 0))

    def draw_infobar_zijbalk(self, ib, clock):
        import time as _t
        self._side_scrim()
        x, mw = 56, 330
        has_logo = self.logo_exists(ib)
        if has_logo:
            self.logo(ib["uuid"], x, 52, 112, 70, align="left")
            hy = 132
        else:
            self.text(x, 52, ib.get("num", ""), 52, 700, self.accent)
            hy = 120
        self.text(x, hy, ib.get("name", ""), 22, 700, WHITE, maxw=mw)
        src = next((b for b in ib.get("badges", []) if b[0] == "src"), None)
        sub = "  ·  ".join(p for p in (("Kanaal " + ib["num"]) if ib.get("num") else "",
                                        badge_words([src])[0] if src else "") if p)
        if sub:
            self.text(x, hy + 30, sub, 13, 600, DIM, maxw=mw)
        y = hy + 74
        if clock:
            self.text(x, y, clock, 46, 700, WHITE)
            self.text(x, y + 58, long_day(_t.time()), 14, 500, DIM)
        y += 110
        now, nxt, aft = ib.get("now"), ib.get("next"), ib.get("after")
        if now:
            self.text(x, y, f"{U.tr(ib.get('label', 'NU'))}  ·  {now['time']}", 12, 700, self.accent, maxw=mw)
            self.text(x, y + 20, now["title"], 26, 700, WHITE, maxw=mw - (40 if ib.get("browse") else 0))
            if ib.get("browse"):
                self._ib_arrows(ib, x + mw - 26, y + 38, DIM)
            yy = y + 62
            if now.get("pct") is not None:
                self._ib_line(x, yy, mw - 10, now["pct"])
                self.text(x, yy + 14, self._ib_left(now), 13, 700, SOFT)
                yy += 34
            fx = x
            if ib.get("rec") or ib.get("remind"):
                self._ib_flags(ib, fx, yy, 13)
                yy += 22
            y = yy + 30
        else:
            self.text(x, y, "Geen programma-informatie", 20, 600, SOFT, maxw=mw)
            y += 60
        for word, ev, big in ((self._ib_next_word(ib), nxt, True), ("Daarna", aft, False)):
            if not ev:
                continue
            self.text(x, y, f"{U.tr(word).upper()}  ·  {ev['time']}", 12, 700, DIM)
            self.text(x, y + 20, ev["title"], 18 if big else 16, 600 if big else 500, SOFT if big else DIM,
                      maxw=mw)
            y += 70 if big else 62
        if ib.get("browse"):
            if not ib.get("watching") and ib.get("watching_name"):
                self.text(x, 640, "Je kijkt: " + ib["watching_name"], 14, 500, SOFT, maxw=mw)
            self.text(x, 670, "   ·   ".join(self._ib_hints(ib)[:2]), 12, 500, DIM, maxw=mw)
            return
        words = badge_words(ib.get("badges", []))
        bx, by = x, max(y + 6, 600)
        for wd in words:
            ww = self.width(wd, 11, 700) + 18
            if bx + ww > x + mw:
                bx, by = x, by + 30
                if by > 680:
                    break
            self.rect(bx, by, ww, 22, CHIPC, r=6)
            self.text(bx + ww / 2, by + 11, wd, 11, 700, SOFT, anchor="mm")
            bx += ww + 6

    # -- Smalle rand: één regel helemaal onderaan -----------------------------------------
    def draw_infobar_rand(self, ib, clock):
        y, h = 676, 44
        self.rect(0, y, 1280, h, (8, 10, 15, 228))
        now, nxt = ib.get("now"), ib.get("next")
        if now and now.get("pct") is not None:
            self.rect(0, y, 1280 * max(0.0, min(1.0, now["pct"])), 2, self.accent)
        mid = y + h / 2
        x = 16
        if self.logo_exists(ib):
            self.logo(ib["uuid"], x, y + 6, 52, 32)
            x += 62
        head = " ".join(p for p in (ib.get("num", ""), ib.get("name", "")) if p)
        self.text(x, mid, head, 15, 700, SOFT, anchor="lm", maxw=160)
        x += min(self.width(head, 15, 700), 160) + 22
        right = 1264
        if clock:
            self.text(right, mid, clock, 16, 700, WHITE, anchor="rm")
            right -= self.width(clock, 16, 700) + 24
        if ib.get("browse"):
            tail = ib.get("ok", "OK  kijken")
            self.text(right, mid, tail, 13, 600, DIM, anchor="rm")
            right -= self.width(tail, 13, 600) + 24
        else:
            words = badge_words(self.fit_badges(ib.get("badges", []), 260))
            tail = "  ·  ".join(words[:4])
            if tail:
                self.text(right, mid, tail, 13, 600, DIM, anchor="rm", maxw=260)
                right -= min(self.width(tail, 13, 600), 260) + 24
        if not now:
            self.text(x, mid, "Geen programma-informatie", 16, 600, SOFT, anchor="lm", maxw=right - x)
            return
        lbl = ib.get("label", "NU") if ib.get("browse") else ""
        if lbl:
            self.text(x, mid, lbl, 12, 700, self.accent, anchor="lm")
            x += self.width(lbl, 12, 700) + 10
        avail = right - x
        tw = min(self.width(now["title"], 16, 700) + 4, avail * 0.45)
        self.text(x, mid, now["title"], 16, 700, WHITE, anchor="lm", maxw=tw)
        x += tw + 18
        info = now["time"] + (f"  ·  {self._ib_left(now)}" if now.get("pct") is not None else "")
        if ib.get("rec"):
            info += "  ·  ● opname gepland"
        if ib.get("remind"):
            info += "  ·  • herinnering"
        iw = min(self.width(info, 14, 500) + 4, right - x)
        self.text(x, mid, info, 14, 500, DIM, anchor="lm", maxw=iw)
        x += iw + 22
        if nxt and right - x > 120:
            self.text(x, mid, f"{U.tr(self._ib_next_word(ib))} {nxt['time']}  {nxt['title']}", 14, 500, DIM,
                      anchor="lm", maxw=right - x)

    # -- Kaarten: nu, straks en daarna naast elkaar ----------------------------------------
    def draw_infobar_kaarten(self, ib, clock):
        self._ib_scrim(460, 190)
        if clock:
            self.text(1216, 40, clock, 26, 600, WHITE, anchor="ra")
        x = 64
        if self.logo_exists(ib):
            self.logo(ib["uuid"], x, 532, 96, 60, align="left")
            ny = 600
        else:
            self.text(x, 528, ib.get("num", ""), 44, 700, self.accent)
            ny = 584
        self.text(x, ny, ib.get("name", ""), 18, 700, WHITE, maxw=220)
        if ib.get("browse"):
            if not ib.get("watching") and ib.get("watching_name"):
                self.text(x, ny + 28, "Je kijkt: " + ib["watching_name"], 13, 500, SOFT, maxw=220)
            self.text(x, ny + 52, ib.get("ok", "OK  kijken"), 12, 500, DIM, maxw=220)
        else:
            words = badge_words(self.fit_badges(ib.get("badges", []), 400))
            bx, by = x, ny + 30
            for wd in words:
                ww = self.width(wd, 11, 700) + 16
                if bx + ww > x + 228:
                    bx, by = x, by + 28
                    if by > 676:
                        break
                self.rect(bx, by, ww, 22, CHIPC, r=6)
                self.text(bx + ww / 2, by + 11, wd, 11, 700, SOFT, anchor="mm")
                bx += ww + 6
        now, nxt, aft = ib.get("now"), ib.get("next"), ib.get("after")
        cards = []
        if now:
            cards.append((ib.get("label", "NU"), now["title"], now["time"], now, True))
        else:
            cards.append(("", "Geen programma-informatie", "", None, True))
        if nxt:
            cards.append((self._ib_next_word(ib).upper(), nxt["title"], f"{nxt['time']} – {nxt.get('end', '')}",
                          None, False))
        if aft:
            cards.append(("DAARNA", aft["title"], f"{aft['time']} – {aft.get('end', '')}", None, False))
        cw, gap, cx = 292, 16, 320
        for i, (lbl, title, tm, ev, on) in enumerate(cards[:3]):
            x0 = cx + i * (cw + gap)
            self.rect(x0, 528, cw, 148, (18, 22, 30, 228) if on else (14, 17, 24, 200), r=16)
            if on:
                self.outline(x0, 528, cw, 148, r=16, color=self.accent, width=2)
            if lbl:
                self.text(x0 + 20, 546, U.tr(lbl).upper(), 12, 700, self.accent if on else DIM)
            lines = self.wrap_lines(title, 19, cw - 40, 2, 700)
            for li, ln in enumerate(lines):
                self.text(x0 + 20, 566 + li * 24, ln, 19, 700, WHITE if on else SOFT)
            ty = 566 + 24 * len(lines) + 8
            if tm:
                self.text(x0 + 20, ty, tm, 13, 500, DIM)
            if on and ev and ev.get("pct") is not None:
                self._ib_line(x0 + 20, 640, cw - 40, ev["pct"])
                self.text(x0 + cw - 20, 652, self._ib_left(ev), 12, 700, self.accent, anchor="ra")
            if on and (ib.get("rec") or ib.get("remind")):
                self._ib_flags(ib, x0 + 20, 650, 12)
            if on and ib.get("browse"):
                self._ib_arrows(ib, x0 + cw - 46, 550, DIM)

    # -- Teletekst: blokletters in de oude kleuren ------------------------------------------
    def draw_infobar_teletekst(self, ib, clock):
        import time as _t
        x, y, w = 40, 560, 1200
        self.rect(x, y, w, 120, TT["zwart"])
        self.rect(x, y, w, 34, TT["blauw"])
        head = " ".join(p for p in (ib.get("num", ""), ib.get("name", "")) if p)
        self.text(x + 16, y + 17, head, 20, 700, TT["geel"], anchor="lm", maxw=600)
        lt = _t.localtime()
        from .taal import NL_DAYS_SHORT, NL_MONTHS_SHORT
        stamp = f"{NL_DAYS_SHORT[lt.tm_wday]} {lt.tm_mday} {NL_MONTHS_SHORT[lt.tm_mon - 1]} {clock or ''}".strip()
        self.text(x + w - 16, y + 17, stamp, 20, 700, TT["wit"], anchor="rm")
        now, nxt = ib.get("now"), ib.get("next")
        if now:
            self.text(x + 16, y + 52, now.get("start") or now["time"][:5], 22, 700, TT["cyaan"], anchor="lm")
            self.text(x + 110, y + 52, now["title"], 22, 700, TT["wit"], anchor="lm", maxw=880)
            if ib.get("browse"):
                self._ib_arrows(ib, x + w - 50, y + 52, TT["grijs"])
            if now.get("pct") is not None:
                n = 40
                done = int(round(now["pct"] * n))
                for i in range(n):
                    self.rect(x + 110 + i * 18, y + 72, 14, 10, TT["groen"] if i < done else TT["grijs"])
                self.text(x + 110 + n * 18 + 16, y + 77, self._ib_left(now), 18, 700, TT["groen"], anchor="lm")
            else:
                self.text(x + 110, y + 77, now["time"], 18, 700, TT["groen"], anchor="lm")
        else:
            self.text(x + 110, y + 52, "Geen programma-informatie", 22, 700, TT["wit"], anchor="lm")
        if nxt:
            self.text(x + 16, y + 102, nxt["time"], 22, 700, TT["cyaan"], anchor="lm")
            self.text(x + 110, y + 102, nxt["title"], 22, 700, TT["geel"], anchor="lm", maxw=640)
        flags = []
        if ib.get("rec"):
            flags.append(("● opname gepland", TT["rood"]))
        if ib.get("remind"):
            flags.append(("• herinnering", TT["geel"]))
        if ib.get("browse"):
            flags.append((ib.get("ok", "OK  kijken"), TT["cyaan"]))
        else:
            flags.append((" ".join(w.upper() for w in badge_words(self.fit_badges(ib.get("badges", []), 300))[:4]),
                          TT["cyaan"]))
        rx = x + w - 16
        for txt, col in reversed(flags):
            if not txt:
                continue
            self.text(rx, y + 102, txt, 18, 700, col, anchor="rm", maxw=360)
            rx -= min(self.width(txt, 18, 700), 360) + 20


class GuideInfobarScreens:
    # -- Rond: de voortgang als ring om het logo ---------------------------------------------
    def draw_infobar_rond(self, ib, clock):
        self._ib_scrim(470, 205)
        if clock:
            self.text(1216, 40, clock, 26, 600, WHITE, anchor="ra")
        now, nxt = ib.get("now"), ib.get("next")
        cx, cy, r = 112, 612, 52
        box = [self.S(cx - r), self.S(cy - r), self.S(cx + r), self.S(cy + r)]
        self.d.ellipse(box, outline=(70, 78, 92, 255), width=self.S(5))
        if now and now.get("pct") is not None:
            self.d.arc(box, -90, -90 + 360 * max(0.0, min(1.0, now["pct"])), fill=self.accent, width=self.S(5))
        if self.logo_exists(ib):
            self.logo(ib["uuid"], cx - 36, cy - 23, 72, 46)
        else:
            self.text(cx, cy, ib.get("num") or "•", 30, 700, WHITE, anchor="mm", maxw=80)
        x = 188
        lbl = ib.get("label", "NU") if ib.get("browse") else ""
        head = "  ·  ".join(p for p in (ib.get("num", ""), ib.get("name", "")) if p)
        hx = x
        if lbl:
            self.text(hx, 566, lbl, 13, 700, self.accent)
            hx += self.width(lbl, 13, 700) + 12
        self.text(hx, 566, head, 14, 600, SOFT, maxw=420)
        hx += min(self.width(head, 14, 600), 420) + 14
        self._ib_flags(ib, hx, 566, 13)
        tw = 1216 - x - (300 if not ib.get("browse") else 340)
        if now:
            self.text(x, 586, now["title"], 32, 700, WHITE, maxw=tw)
            if ib.get("browse"):
                self._ib_arrows(ib, x + tw + 20, 606, DIM)
            lx = x
            first = self._ib_left(now) if now.get("pct") is not None else now["time"]
            self.text(lx, 632, first, 15, 700, self.accent if now.get("pct") is not None else SOFT)
            lx += self.width(first, 15, 700) + 14
            if nxt:
                rest = f"·   {U.tr(self._ib_next_word(ib))} {nxt['time']}  {nxt['title']}"
                self.text(lx, 632, rest, 15, 500, DIM, maxw=1216 - lx - 300)
        else:
            self.text(x, 586, "Geen programma-informatie", 28, 600, SOFT)
        if ib.get("browse"):
            if not ib.get("watching") and ib.get("watching_name"):
                self.text(1216, 590, "Je kijkt: " + ib["watching_name"], 14, 500, SOFT, anchor="ra", maxw=300)
            self.text(1216, 640, ib.get("ok", "OK  kijken"), 12, 500, DIM, anchor="ra")
            return
        saved = self._ib_dark()
        try:
            self.draw_badges(1216, 628, self.fit_badges(ib.get("badges", []), 290), h=24)
        finally:
            if saved:
                U.apply_theme(saved)

    # -- Gidsstrook: de zender met die ervoor en erna, twee uur gids ------------------------
    def draw_infobar_gidsstrook(self, ib, clock):
        import time as _t
        if clock:
            self.text(1216, 40, clock, 26, 600, WHITE, anchor="ra")
        st = ib.get("strip")
        if not st:
            return self.draw_infobar_rond(ib, clock)
        rows = st["rows"]
        rh, gap = 50, 12
        h = 56 + len(rows) * (rh + gap) + 6
        x, y, w = 40, 720 - 36 - h, 1200
        self.rect(x, y, w, h, (12, 15, 22, 230), r=20)
        gx0, gx1 = x + 220, x + w - 30
        t0, t1 = st["t0"], st["t1"]

        def tx(ts):
            return gx0 + (ts - t0) / (t1 - t0) * (gx1 - gx0)
        tt = t0 + 1800
        while tt < t1:
            self.text(tx(tt), y + 16, _t.strftime("%H:%M", _t.localtime(tt)), 12, 600, DIM, anchor="ma")
            tt += 1800
        hint = "▲ ▼  zenders   ·   " + ("◀ ▶  later" if ib.get("browse") else "OK  zenderlijst")
        self.text(x + 24, y + 16, hint, 12, 500, DIM, maxw=190)
        sel = st.get("sel")
        for i, r in enumerate(rows):
            ry = y + 44 + i * (rh + gap)
            if r["cur"]:
                self.rect(x + 12, ry - 5, w - 24, rh + 10, (34, 40, 52, 255), r=12)
            lx = x + 24
            if self.logos and self.logo(r["uuid"], lx, ry + 5, 64, 40):
                nx = lx + 74
            else:
                self.text(lx, ry + rh / 2, r["num"], 18, 700, self.accent if r["cur"] else SOFT, anchor="lm")
                nx = lx + 40
            self.text(nx, ry + rh / 2, r["name"], 15, 700 if r["cur"] else 500, WHITE if r["cur"] else SOFT,
                      anchor="lm", maxw=gx0 - nx - 12)
            if not r["events"]:
                self.text(gx0 + 14, ry + rh / 2, "Geen programma-informatie", 14, 500, DIM, anchor="lm")
            for e in r["events"]:
                xa, xb = max(gx0, tx(e["start"])), min(gx1, tx(e["stop"]))
                if xb - xa < 8:
                    continue
                live = e["start"] <= st["now"] < e["stop"]
                chosen = r["cur"] and ((sel is not None and e["start"] == sel) or (sel is None and live))
                col = (58, 70, 86, 255) if chosen else ((36, 46, 60, 255) if live else (26, 32, 42, 255))
                self.rect(xa + 2, ry, xb - xa - 4, rh, col, r=8)
                if chosen:
                    self.outline(xa + 2, ry, xb - xa - 4, rh, r=8, color=self.accent, width=2)
                if xb - xa > 40:
                    self.text(xa + 14, ry + rh / 2, e["title"], 15, 600 if live or chosen else 500,
                              WHITE if live or chosen else SOFT, anchor="lm", maxw=xb - xa - 28)
        nx = tx(st["now"])
        if gx0 <= nx <= gx1:
            self.rect(nx - 1, y + 36, 2, h - 44, self.accent)
        if ib.get("rec") or ib.get("remind"):
            self._ib_flags(ib, gx1 - 260, y + 16, 12)
