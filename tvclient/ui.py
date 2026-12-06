"""Tekent de schermen als doorzichtige laag (BGRA) boven het beeld van mpv.

Alle maten staan in een 1280x720-raster en worden geschaald naar de
echte schermresolutie.
"""
import subprocess

from PIL import Image, ImageDraw, ImageFont

from .themes import get as _get_theme

WARN = (245, 165, 36, 255)
REC = (255, 122, 144, 255)
DARK = (8, 11, 16, 255)
THEME_NAME = "nacht"


def apply_theme(name):
    """Zet de kleuren van een thema. Tekenfuncties lezen deze namen bij elke aanroep."""
    global BG, BGA, PANEL, TEXT, TEXT2, TEXT3, LINE, ROW_SEL, CELL, CHIP, BORDER, CELL_TEXT, ON_ACCENT
    global THEME_NAME
    t = _get_theme(name)
    THEME_NAME = name
    a = lambda c: tuple(c) + (255,)  # noqa: E731
    BG = tuple(t["bg"])
    BGA = a(t["bg"])
    PANEL = tuple(t["bg"]) + (t["panel_alpha"],)
    TEXT, TEXT2, TEXT3 = a(t["text"]), a(t["text2"]), a(t["text3"])
    LINE, ROW_SEL, CELL, CHIP = a(t["line"]), a(t["row_sel"]), a(t["cell"]), a(t["chip"])
    BORDER, CELL_TEXT, ON_ACCENT = a(t["border"]), a(t["cell_text"]), a(t["on_accent"])


apply_theme("nacht")

# Live beeld in de gids (x, y, b, h in het 1280x720-raster)
GUIDE_PREVIEW = (40, 32, 384, 216)


def hex_rgba(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def _find_font(style):
    try:
        path = subprocess.run(["fc-match", "-f", "%{file}", f"Inter:style={style}"],
                              capture_output=True, text=True, timeout=3).stdout.strip()
        if path and "Inter" in path:
            return path
    except Exception:
        pass
    bold = style in ("Bold", "SemiBold")
    return "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else "")


class Painter:
    WEIGHTS = {400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold"}

    def __init__(self, width, height, accent="#4fd1c5", icons=None):
        self.W, self.H = width, height
        self.s = width / 1280.0
        self.accent = hex_rgba(accent)
        self.icons = icons
        self._paths = {w: _find_font(n) for w, n in self.WEIGHTS.items()}
        self._fonts = {}
        self.logos = True
        self.numbers = True

    def set_size(self, width, height):
        """Tekenformaat wisselen (bijv. 720p tekenen en de GPU laten schalen)."""
        if (width, height) != (self.W, self.H):
            self.W, self.H = width, height
            self.s = width / 1280.0
            self._fonts = {}
            self.__dict__.pop("_fitcache", None)
            self.__dict__.pop("_widthcache", None)
            self.__dict__.pop("_wrapcache", None)
            self.__dict__.pop("_brand", None)
            self.__dict__.pop("_mono", None)
            if self.icons is not None and hasattr(self.icons, "fitted"):
                self.icons.fitted.clear()

    # -- basis --------------------------------------------------------------
    def font(self, size, weight=400):
        key = (size, weight)
        if key not in self._fonts:
            self._fonts[key] = ImageFont.truetype(self._paths[weight], max(6, round(size * self.s)))
        return self._fonts[key]

    def S(self, v):
        return round(v * self.s)

    def rect(self, x, y, w, h, fill, r=0):
        box = [self.S(x), self.S(y), self.S(x + w) - 1, self.S(y + h) - 1]
        if r:
            self.d.rounded_rectangle(box, radius=self.S(r), fill=fill)
        else:
            self.d.rectangle(box, fill=fill)

    def outline(self, x, y, w, h, r=6, color=None, width=1):
        color = color or BORDER
        self.d.rounded_rectangle([self.S(x), self.S(y), self.S(x + w), self.S(y + h)],
                                 radius=self.S(r), outline=color, width=max(1, self.S(width)))

    def fit(self, text, size, weight, maxw):
        """Tekst inkorten met … tot hij past. Uitkomsten worden onthouden."""
        if maxw is None:
            return text
        key = (text, size, weight, maxw, self.W)
        cache = self.__dict__.setdefault("_fitcache", {})
        hit = cache.get(key)
        if hit is not None:
            return hit
        f = self.font(size, weight)
        limit = self.S(maxw)
        if f.getlength(text) <= limit:
            out = text
        else:
            lo, hi = 0, len(text)          # binair zoeken naar de langste beginreeks die past
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if f.getlength(text[:mid].rstrip() + "…") <= limit:
                    lo = mid
                else:
                    hi = mid - 1
            out = text[:lo].rstrip() + "…"
        if len(cache) > 6000:
            cache.clear()
        cache[key] = out
        return out

    def text(self, x, y, s, size, weight=400, fill=None, maxw=None, anchor="la"):
        fill = fill or TEXT
        s = self.fit(str(s), size, weight, maxw)
        self.d.text((self.S(x), self.S(y)), s, font=self.font(size, weight), fill=fill, anchor=anchor)

    def width(self, s, size, weight=400):
        key = (str(s), size, weight, self.W)
        cache = self.__dict__.setdefault("_widthcache", {})
        if key not in cache:
            if len(cache) > 6000:
                cache.clear()
            cache[key] = self.font(size, weight).getlength(str(s)) / self.s
        return cache[key]

    def wrap(self, x, y, s, size, maxw, lines, weight=400, fill=None, lh=1.5):
        fill = fill or TEXT2
        key = (s, size, maxw, lines, weight, self.W)
        cache = self.__dict__.setdefault("_wrapcache", {})
        out = cache.get(key)
        if out is None:
            f = self.font(size, weight)
            words, out, cur = (s or "").split(), [], ""
            for w in words:
                t = (cur + " " + w).strip()
                if f.getlength(t) <= self.S(maxw):
                    cur = t
                else:
                    out.append(cur)
                    cur = w
                    if len(out) == lines:
                        break
            if cur and len(out) < lines:
                out.append(cur)
            if len(out) == lines and len(" ".join(out)) < len(" ".join(words)):
                out[-1] = self.fit(out[-1] + " …………", size, weight, maxw)
            if len(cache) > 2000:
                cache.clear()
            cache[key] = out
        for i, line in enumerate(out):
            self.text(x, y + i * size * lh, line, size, weight, fill)
        return len(out)

    def bar(self, x, y, w, h, frac, color=None):
        self.rect(x, y, w, h, LINE, r=h / 2)
        frac = max(0.0, min(1.0, frac))
        if frac > 0:
            self.rect(x, y, max(h, w * frac), h, color or self.accent, r=h / 2)

    def logo(self, uuid, x, y, w, h, align="center"):
        """Tekent een zenderlogo in het kader. Geeft False als er (nog) geen logo is."""
        if not (self.logos and self.icons and uuid):
            return False
        img = self.icons.get(uuid, self.S(w), self.S(h))
        if img is None:
            return False
        px = self.S(x) + (0 if align == "left" else (self.S(w) - img.width) // (1 if align == "right" else 2))
        py = self.S(y) + (self.S(h) - img.height) // 2
        self.img.alpha_composite(img, (max(0, px), max(0, py)))
        return True

    def logo_or_badge(self, uuid, name, x, y, w, h):
        """Logo, of anders een rustig vlakje met de eerste letters van de naam."""
        if self.logo(uuid, x, y, w, h):
            return
        self.rect(x, y, w, h, CHIP, r=6)
        short = "".join(p[0] for p in name.split()[:3]).upper() or "?"
        self.text(x + w / 2, y + h / 2, short, 13, 700, TEXT3, anchor="mm", maxw=w - 6)

    # -- hoofdroutine -------------------------------------------------------
    def render(self, vm):
        """vm: dict met de onderdelen die zichtbaar zijn. Geeft None als er niets te tekenen is."""
        parts = ("setup", "standby", "boot", "radio", "guide", "settings", "list", "infobar", "clock_only",
                 "digits", "volume", "toast", "rec", "seekbar", "delay", "home", "recordings",
                 "search", "teletext", "power", "apps", "youtube")
        if not any(vm.get(k) for k in parts):
            return None
        self.logos = vm.get("logos", True)
        self.numbers = vm.get("numbers", True)
        self.img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img, "RGBA")
        clock = vm.get("clock", "")
        if vm.get("standby"):
            self.draw_standby(vm["standby"], clock)
            return self.img
        if vm.get("setup"):
            self.draw_setup(vm["setup"])
            if vm.get("volume"):
                self.draw_volume(vm["volume"])
            return self.img
        if vm.get("boot"):
            self.draw_boot(vm["boot"])
            if vm.get("toast"):
                self.draw_toast(vm["toast"])
            return self.img
        if vm.get("radio"):
            self.draw_radio(vm["radio"], clock)
        if vm.get("guide"):
            self.draw_guide(vm["guide"], clock)
        if vm.get("settings"):
            self.draw_settings(vm["settings"], clock)
        if vm.get("list"):
            self.draw_list(vm["list"])
        if vm.get("home"):
            self.draw_home(vm["home"], clock)
        if vm.get("recordings"):
            self.draw_recordings(vm["recordings"])
        if vm.get("search"):
            self.draw_search(vm["search"], clock)
        if vm.get("teletext"):
            self.draw_teletext(vm["teletext"])
        if vm.get("apps"):
            self.draw_apps(vm["apps"], clock)
        if vm.get("youtube"):
            self.draw_youtube(vm["youtube"], clock)
        if vm.get("power"):
            self.draw_power(vm["power"])
        if vm.get("seekbar"):
            self.draw_seekbar(vm["seekbar"], clock)
        elif vm.get("delay"):
            self.draw_delay(vm["delay"])
        if vm.get("infobar"):
            self.draw_infobar(vm["infobar"], clock)
        elif vm.get("clock_only"):
            self.draw_clock(clock)
        if vm.get("rec"):
            self.draw_rec(vm["rec"])
        if vm.get("digits"):
            self.draw_digits(vm["digits"])
        if vm.get("volume"):
            self.draw_volume(vm["volume"])
        if vm.get("toast"):
            self.draw_toast(vm["toast"])
        return self.img

    # -- schermen -----------------------------------------------------------
    def draw_clock(self, clock):
        w = self.width(clock, 22, 600) + 32
        self.rect(1280 - 48 - w, 32, w, 44, PANEL, r=10)
        self.text(1280 - 48 - w / 2, 54, clock, 22, 600, anchor="mm")

    def draw_infobar(self, ib, clock):
        if clock:
            self.draw_clock(clock)
        x, y, w, h = 48, 720 - 40 - 156, 1184, 156
        self.rect(x, y, w, h, PANEL, r=18)
        # zender: logo, of anders een groot nummer
        if self.logo(ib.get("uuid"), x + 24, y + 22, 140, 72):
            label = (ib["num"] + "  " if ib["num"] else "") + ib["name"]
            self.text(x + 94, y + 122, label, 16, 600, maxw=148, anchor="mm")
        else:
            self.text(x + 28, y + 30, ib["num"], 60, 700, self.accent)
            self.text(x + 28, y + 104, ib["name"], 20, 600, maxw=140)
        self.rect(x + 186, y + 24, 1, h - 48, LINE)
        mx, mw = x + 218, 680
        now, nxt = ib.get("now"), ib.get("next")
        if now:
            self.text(mx, y + 24, "NU", 13, 600, self.accent)
            self.text(mx + 34, y + 23, now["time"], 15, 400, TEXT2)
            self.text(mx, y + 46, now["title"], 30, 600, maxw=mw)
            self.bar(mx, y + 92, mw, 6, now["pct"])
        else:
            self.text(mx, y + 46, "Geen programma-informatie", 30, 600, TEXT2)
        if nxt:
            self.text(mx, y + 112, "Straks " + nxt["time"], 16, 600)
            off = self.width("Straks " + nxt["time"], 16, 600) + 14
            self.text(mx + off, y + 112, nxt["title"], 16, 400, TEXT2, maxw=mw - off)
        bx = x + w - 28
        for b in reversed(ib.get("badges", [])):
            accent = b.startswith("@")
            b = b.lstrip("@")
            bw = self.width(b, 13, 600) + 22
            bx -= bw
            self.outline(bx, y + 24, bw, 26, color=self.accent if accent else BORDER)
            self.text(bx + bw / 2, y + 37, b, 13, 600, self.accent if accent else TEXT, anchor="mm")
            bx -= 8
        for i, hint in enumerate(("OK  zenderlijst", "G  tv-gids", "S  instellingen")):
            self.text(x + w - 28, y + 76 + i * 22, hint, 13, 400, TEXT3, anchor="ra")

    def draw_radio(self, r, clock):
        self.rect(0, 0, 1280, 720, BGA)
        self.text(64, 52, "RADIO", 14, 700, self.accent)
        if clock:
            self.text(1216, 44, clock, 26, 600, anchor="ra")
        if not r.get("name"):
            self.text(640, 360, "Geen radiozenders gevonden", 24, 600, TEXT2, anchor="mm")
            return
        # logo-vlak
        self.rect(96, 190, 340, 240, CHIP, r=24)
        if not self.logo(r.get("uuid"), 126, 220, 280, 180):
            self.text(266, 310, r["num"] or r["name"][:2], 84, 700, self.accent, anchor="mm")
        x, w = 496, 690
        self.text(x, 196, (r["num"] + "  ·  " if r["num"] and self.numbers else "") + r["name"], 22, 600, TEXT2,
                  maxw=w)
        now, nxt = r.get("now"), r.get("next")
        if now:
            n = self.wrap(x, 236, now["title"], 40, w, 2, 600, TEXT, lh=1.2)
            y = 236 + n * 48 + 14
            self.text(x, y, "NU", 13, 600, self.accent)
            self.text(x + 34, y - 1, now["time"], 15, 400, TEXT2)
            self.bar(x, y + 28, w, 6, now["pct"])
            y += 52
        else:
            self.text(x, 236, "Geen programma-informatie", 34, 600, TEXT2)
            y = 300
        if nxt:
            self.text(x, y, "Straks " + nxt["time"], 16, 600)
            off = self.width("Straks " + nxt["time"], 16, 600) + 14
            self.text(x + off, y, nxt["title"], 16, 400, TEXT2, maxw=w - off)
            y += 36
        if r.get("playing"):
            self.rect(x, y + 6, w, 54, CHIP, r=12)
            self.text(x + 18, y + 33, "NU TE HOREN", 12, 700, self.accent, anchor="lm")
            off = self.width("NU TE HOREN", 12, 700) + 32
            self.text(x + off, y + 33, r["playing"], 17, 500, maxw=w - off - 18, anchor="lm")
        if r.get("source"):
            self.text(x, 470, r["source"], 13, 400, TEXT3)
        if r.get("list_open"):
            return
        hints = "▲ ▼  zender   ·   OK  lijst   ·   G  radiogids   ·   T  naar tv   ·   S  instellingen"
        self.text(640, 670, hints, 14, 400, TEXT3, anchor="mm")

    def draw_list(self, ls):
        self.rect(0, 0, 460, 720, PANEL)
        self.text(28, 32, ls.get("title", "Zenders"), 26, 700)
        # tabbladen; bij veel tags schuift de rij mee met het actieve tabblad
        tabs, active = ls["tabs"], ls["tab_index"]
        widths = [self.width(t, 14, 600) + 18 for t in tabs]
        start = 0
        while sum(widths[start:active + 1]) > 404 and start < active:
            start += 1
        tx = 28
        for i in range(start, len(tabs)):
            if tx + widths[i] > 440:
                self.text(tx, 74, "›", 14, 600, TEXT3)
                break
            act = i == active
            if act:
                self.rect(tx - 8, 68, widths[i], 28, ROW_SEL, r=8)
            self.text(tx + 1, 74, tabs[i], 14, 600 if act else 400, self.accent if act else TEXT3)
            tx += widths[i] + 6
        y = 110
        numw = max([self.width(r["num"], 18, 700) for r in ls["rows"]] + [20]) + 14
        any_logo = self.logos and self.icons is not None
        for row in ls["rows"]:
            sel = row.get("sel")
            if sel:
                self.rect(0, y, 460, 66, ROW_SEL)
                self.rect(0, y, 4, 66, self.accent)
            tx = 28
            if self.numbers:
                self.text(28, y + 33, row["num"], 18, 700, self.accent if sel else TEXT3, anchor="lm")
                tx = 28 + numw
            if any_logo:
                self.logo_or_badge(row.get("uuid"), row["name"], tx, y + 13, 58, 40)
                tx += 72
            name = ("★ " if row.get("fav") else "") + row["name"]
            self.text(tx, y + 10, name, 17, 600, maxw=360 - tx)
            self.text(432, y + 12, row.get("time", ""), 13, 400, TEXT3, anchor="ra")
            self.text(tx, y + 33, row.get("now", ""), 14, 400, TEXT2, maxw=432 - tx)
            if row.get("pct") is not None:
                self.bar(tx, y + 56, 432 - tx, 3, row["pct"])
            y += 68
        if not ls["rows"]:
            self.text(28, 130, ls.get("empty", "Geen zenders in deze lijst"), 16, 400, TEXT2)
        self.text(28, 720 - 36, "▲ ▼ kiezen · OK kijken · ◀ ▶ lijst · F favoriet", 13, 400, TEXT3)
        det = ls.get("detail")
        if det and not ls.get("radio"):
            x, w, h = 1280 - 48 - 520, 520, 138
            y = 720 - 40 - h
            self.rect(x, y, w, h, PANEL, r=16)
            self.text(x + 24, y + 22, det["label"].upper(), 13, 600, self.accent, maxw=w - 48)
            self.text(x + 24, y + 44, det["title"], 24, 600, maxw=w - 48)
            self.wrap(x + 24, y + 80, det.get("text", ""), 15, w - 48, 2)

    def draw_guide(self, g, clock):
        self.rect(0, 0, 1280, 720, BGA)
        px, py, pw, ph = GUIDE_PREVIEW
        if g.get("radio"):
            self.rect(px, py, pw, ph, CHIP, r=12)
            if not self.logo(g.get("uuid"), px + 60, py + 40, pw - 120, ph - 80):
                self.text(px + pw / 2, py + ph / 2, "RADIO", 28, 700, self.accent, anchor="mm")
        else:   # gat voor het live beeld
            mask = Image.new("L", (self.S(pw), self.S(ph)), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, self.S(pw) - 1, self.S(ph) - 1],
                                                   radius=self.S(12), fill=255)
            self.img.paste((0, 0, 0, 0), (self.S(px), self.S(py)), mask)
        dx = px + pw + 32
        self.text(dx, 38, g["label"].upper(), 13, 600, self.accent, maxw=520)
        self.text(1240, 34, g["date"] + (" · " + clock if clock else ""), 20, 500, TEXT2, anchor="ra")
        self.text(dx, 62, g["title"], 34, 600, maxw=1240 - dx)
        self.wrap(dx, 112, g.get("text", ""), 16, 1240 - dx, 3)
        hx = dx
        for hint in g.get("hints", []):
            self.text(hx, 222, hint, 13, 400, TEXT3)
            hx += self.width(hint, 13) + 22
        for color, label in g.get("legend", []):
            self.d.ellipse([self.S(hx), self.S(225), self.S(hx + 10), self.S(235)], fill=color)
            self.text(hx + 16, 222, label, 13, 400, TEXT3)
            hx += self.width(label, 13) + 34
        gx, gw, top = 220, 1020, 270
        for i, t in enumerate(g["times"]):
            self.text(gx + i * gw / len(g["times"]), top, t, 13, 400, TEXT3)
        y = top + 26
        numw = max([self.width(r["num"], 16, 700) for r in g["rows"]] + [16]) + 12
        for row in g["rows"]:
            sel = row.get("sel")
            self.rect(40, y, 176, 50, ROW_SEL if sel else CHIP, r=8)
            cx = 52
            if self.numbers:
                self.text(52, y + 25, row["num"], 16, 700, self.accent if sel else TEXT3, anchor="lm")
                cx = 52 + numw
            if not self.logo(row.get("uuid"), cx, y + 8, 206 - cx, 34, align="left"):
                self.text(cx, y + 25, row["name"], 15, 600, maxw=206 - cx, anchor="lm")
            for p in row["progs"]:
                x0 = gx + max(0.0, p["x0"]) * gw
                x1 = gx + min(1.0, p["x1"]) * gw - 4
                if x1 - x0 < 6:
                    continue
                fill = self.accent if p.get("sel") else CELL
                self.rect(x0, y, x1 - x0, 50, fill, r=8)
                if p.get("remind"):
                    self.rect(x0, y + 8, 4, 34, (90, 200, 110, 255), r=2)
                fg = ON_ACCENT if p.get("sel") else CELL_TEXT
                title = ("● " if p.get("rec") else "") + p["title"]
                if x1 - x0 > 30:
                    self.text(x0 + 12, y + 25, title, 14, 600 if p.get("sel") else 500, fg,
                              maxw=x1 - x0 - 24, anchor="lm")
            if not row["progs"]:
                self.rect(gx, y, gw - 4, 50, CHIP, r=8)
                self.text(gx + 12, y + 25, "Geen gids-informatie", 14, 400, TEXT3, anchor="lm")
            y += 54
        if not g["rows"]:
            self.text(640, top + 80, "Geen zenders", 18, 500, TEXT2, anchor="mm")
        elif g.get("now_frac") is not None and 0 <= g["now_frac"] <= 1:
            nx = gx + g["now_frac"] * gw
            self.rect(nx - 1, top + 22, 2, y - top - 26, self.accent)

    def draw_settings(self, st, clock):
        self.rect(0, 0, 1280, 720, BG + (248,))
        self.text(64, 48, "Instellingen", 34, 700)
        if clock:
            self.text(1216, 56, clock, 22, 600, TEXT2, anchor="ra")
        # secties
        y = 128
        for i, name in enumerate(st["sections"]):
            sel = i == st["sec"]
            if sel:
                self.rect(48, y, 300, 50, ROW_SEL if st["focus"] == "sections" else CHIP, r=10)
                if st["focus"] == "sections":
                    self.rect(48, y, 4, 50, self.accent)
            self.text(72, y + 25, name, 18, 600 if sel else 500,
                      TEXT if sel else TEXT2, anchor="lm")
            y += 56
        # items
        x, w = 388, 844
        items, top = st["items"], st["top"]
        y = 128
        for i, it in enumerate(items[top:top + 8], start=top):
            sel = i == st["item"] and st["focus"] == "items"
            if sel:
                self.rect(x, y, w, 62, ROW_SEL, r=10)
                self.rect(x, y, 4, 62, self.accent)
            muted = it["kind"] == "info"
            if it.get("desc"):
                self.text(x + 24, y + 11, it["label"], 18, 600, TEXT2 if muted else TEXT, maxw=430)
                self.text(x + 24, y + 37, it["desc"], 13, 400, TEXT3, maxw=440)
            else:
                self.text(x + 24, y + 31, it["label"], 18, 600, TEXT2 if muted else TEXT, maxw=430, anchor="lm")
            val = it.get("value_label", "")
            vcol = self.accent if (sel or it.get("busy")) and not muted else (TEXT2 if muted else TEXT)
            if it["kind"] == "choice" and sel:
                self.text(x + w - 24, y + 31, "▶", 13, 600, self.accent, anchor="rm")
                vw = self.width(val, 16, 600)
                self.text(x + w - 44, y + 31, val, 16, 600, vcol, anchor="rm", maxw=330)
                self.text(x + w - 56 - min(vw, 330), y + 31, "◀", 13, 600, self.accent, anchor="rm")
            else:
                self.text(x + w - 24, y + 31, val, 16, 500 if muted else 600, vcol, anchor="rm", maxw=360)
            y += 66
        if len(items) > 8:
            self.text(x + w - 24, 128 + 8 * 66 + 2, f"{st['item'] + 1} / {len(items)}", 13, 400, TEXT3, anchor="ra")
        hints = ("▲ ▼  kiezen   ·   ◀ ▶  wijzigen   ·   OK  uitvoeren   ·   Terug  vorige"
                 if st["focus"] == "items" else "▲ ▼  onderdeel   ·   OK / ▶  openen   ·   Terug  sluiten")
        self.text(64, 680, hints, 14, 400, TEXT3)

    def draw_standby(self, sb, clock):
        self.rect(0, 0, 1280, 720, (0, 0, 0, 255))
        self.text(640, 330, clock, 96, 600, (90, 102, 118, 255), anchor="mm")
        self.text(640, 410, sb.get("text", "Stand-by"), 18, 500, (90, 102, 118, 255), anchor="mm")

    def draw_digits(self, dg):
        digits = dg["digits"]
        n = max(3, len(digits))
        w = n * 44 + (n - 1) * 6 + 44
        x, y = 1280 - 48 - w, 40
        self.rect(x, y, w, 118, PANEL, r=16)
        for i in range(n):
            cx = x + 22 + i * 50
            if i < len(digits):
                self.rect(cx, y + 16, 44, 64, ROW_SEL, r=8)
                self.text(cx + 22, y + 48, digits[i], 42, 700, self.accent, anchor="mm")
            else:
                self.outline(cx, y + 16, 44, 64, r=8, width=2)
        self.text(x + w - 22, y + 90, dg.get("name") or "Onbekende zender", 15, 600,
                  TEXT if dg.get("name") else TEXT3, anchor="ra", maxw=w - 44)

    def draw_volume(self, v):
        x, y, w, h = 1280 - 48 - 64, 200, 64, 300
        self.rect(x, y, w, h, PANEL, r=32)
        val = 0 if v.get("muted") else int(v["value"])
        self.text(x + 32, y + 28, "–" if v.get("muted") else str(val), 18, 700, anchor="mm")
        bx, by, bh = x + 28, y + 50, h - 110
        self.rect(bx, by, 8, bh, LINE, r=4)
        f = val / 100.0
        if f > 0:
            self.rect(bx, by + bh * (1 - f), 8, bh * f, self.accent, r=4)
        cx, cy, k = x + 32, y + h - 34, self.s
        col = TEXT3 if v.get("muted") else TEXT2
        pts = [(cx - 9, cy - 4), (cx - 4, cy - 4), (cx + 2, cy - 9), (cx + 2, cy + 9), (cx - 4, cy + 4), (cx - 9, cy + 4)]
        self.d.polygon([(px * k, py * k) for px, py in pts], fill=col)
        lw = max(1, self.S(2))
        if v.get("muted"):
            self.d.line([((cx + 6) * k, (cy - 5) * k), ((cx + 14) * k, (cy + 5) * k)], fill=col, width=lw)
            self.d.line([((cx + 14) * k, (cy - 5) * k), ((cx + 6) * k, (cy + 5) * k)], fill=col, width=lw)
        else:
            self.d.arc([(cx + 1) * k, (cy - 8) * k, (cx + 13) * k, (cy + 8) * k], -60, 60, fill=col, width=lw)

    def draw_toast(self, t):
        w, h = 620, 76
        x, y = (1280 - w) / 2, 720 - 48 - h
        self.rect(x, y, w, h, BG + (240,), r=14)
        self.d.ellipse([self.S(x + 22), self.S(y + 32), self.S(x + 34), self.S(y + 44)], fill=t.get("color") or WARN)
        if t.get("sub"):
            self.text(x + 50, y + 18, t["title"], 17, 600, maxw=w - 80)
            self.text(x + 50, y + 44, t["sub"], 14, 400, TEXT2, maxw=w - 80)
        else:
            self.text(x + 50, y + h / 2, t["title"], 17, 600, maxw=w - 80, anchor="lm")

    def draw_rec(self, text):
        lw = self.width("OPNAME", 12, 700) + 16
        w = lw + self.width(text, 14) + 42
        self.rect(48, 40, w, 42, PANEL, r=10)
        self.rect(64, 51, lw, 20, REC, r=5)
        self.text(64 + lw / 2, 61, "OPNAME", 12, 700, DARK, anchor="mm")
        self.text(64 + lw + 12, 61, text, 14, 400, TEXT2, anchor="lm")


TTX_COLORS = [(0, 0, 0, 255), (255, 40, 40, 255), (40, 220, 40, 255), (255, 235, 40, 255),
              (50, 80, 255, 255), (255, 50, 255, 255), (40, 230, 240, 255), (255, 255, 255, 255)]


def _find_mono():
    try:
        path = subprocess.run(["fc-match", "-f", "%{file}", "DejaVu Sans Mono:style=Bold"],
                              capture_output=True, text=True, timeout=3).stdout.strip()
        if path:
            return path
    except Exception:
        pass
    return "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


class ExtraScreens:
    """Tekenfuncties voor de schermen uit versie 1.2 (mixin voor Painter)."""

    boot_logo_path = "/etc/tvclient/bootlogo.png"     # eigen logo, als dat er is

    def brand_image(self, kind, size):
        """Logo in de huidige thema- en accentkleur (gecachet)."""
        from . import brand
        key = (kind, size, self.accent, TEXT)
        cache = self.__dict__.setdefault("_brand", {})
        if key not in cache:
            if kind == "mark":
                cache[key] = brand.mark(size, self.accent)
            elif kind == "word":
                cache[key] = brand.wordmark(size, self.accent, TEXT)
            else:
                img = brand.lockup(self.accent, TEXT)
                k = size / img.width
                cache[key] = img.resize((int(size), max(1, int(img.height * k))), Image.LANCZOS)
        return cache[key]

    def draw_boot(self, b):
        self.rect(0, 0, 1280, 720, BGA)
        img = None
        if not hasattr(self, "_custom_logo"):
            try:
                self._custom_logo = Image.open(self.boot_logo_path).convert("RGBA")
            except OSError:
                self._custom_logo = None
        lw = self.S(420)
        if self._custom_logo is not None:
            k = lw / self._custom_logo.width
            img = self._custom_logo.resize((lw, max(1, int(self._custom_logo.height * k))), Image.LANCZOS)
        else:
            img = self.brand_image("lockup", lw)
        self.img.alpha_composite(img, ((self.W - img.width) // 2, (self.H - img.height) // 2 - self.S(30)))
        self.text(640, 560, b.get("text", ""), 16, 500, TEXT3, anchor="mm")

    def draw_setup(self, su):
        self.rect(0, 0, 1280, 720, BGA)
        m = self.brand_image("mark", self.S(46))
        self.img.alpha_composite(m, (self.S(80), self.S(56)))
        w = self.brand_image("word", self.S(26))
        self.img.alpha_composite(w, (self.S(140), self.S(56) + (m.height - w.height) // 2 - self.S(4)))
        y = 150
        if su["first"] and su["step"] == "scan":
            self.text(80, y, "Welkom", 40, 700)
            self.text(80, y + 56, "We koppelen Wysevision aan je tvheadend-server. Daarna kun je meteen kijken.",
                      17, 400, TEXT2, maxw=1100)
            y += 110
        self.text(80, y, su["title"], 26, 700)
        self.text(80, y + 38, su["text"], 16, 400, TEXT2, maxw=1100)
        y += 82
        if su["step"] == "scan":
            if not su["items"]:
                # wachtanimatie: drie puntjes
                phase = int(__import__("time").time() * 3) % 3
                for i in range(3):
                    col = self.accent if i == phase else BORDER
                    self.d.ellipse([self.S(80 + i * 26), self.S(y + 8), self.S(94 + i * 26), self.S(y + 22)], fill=col)
            for i, it in enumerate(su["items"]):
                sel = i == su["sel"]
                self.rect(80, y, 720, 58, ROW_SEL if sel else CHIP, r=12)
                if sel:
                    self.rect(80, y, 4, 58, self.accent)
                self.text(104, y + 29, it["label"], 18, 600, anchor="lm", maxw=400)
                if it["sub"]:
                    self.text(780, y + 29, it["sub"], 14, 500, self.accent if sel else TEXT3, anchor="rm", maxw=280)
                y += 66
            hints = "▲ ▼  kiezen   ·   OK  verbinden"
        else:
            self.rect(80, y, 720, 60, CHIP, r=12)
            self.outline(80, y, 720, 60, r=12, color=self.accent, width=2)
            self.text(102, y + 30, su["input"], 22, 600, anchor="lm", maxw=660)
            cx = 102 + min(660, self.width(su["input"], 22, 600)) + 3
            self.rect(cx, y + 15, 2, 30, self.accent)
            y += 84
            kw, kh, gap = 64, 52, 8
            for ry, row in enumerate(su["keyboard"]):
                x = 80
                for rx, key in enumerate(row):
                    wdt = kw if len(key) == 1 else kw * 1.5 + gap / 2
                    sel = rx == su["kx"] and ry == su["ky"]
                    active = key == "⇧" and su.get("shift")
                    self.rect(x, y, wdt, kh, self.accent if sel else (ROW_SEL if active else CELL), r=10)
                    label = {"⇧": "Aa", "←": "←", "WIS": "wis", "KLAAR": "klaar"}.get(key, key)
                    self.text(x + wdt / 2, y + kh / 2, label, 18 if len(label) == 1 else 15, 700,
                              ON_ACCENT if sel else TEXT, anchor="mm")
                    x += wdt + gap
                y += kh + gap
            hints = "Pijltjes en OK om te typen, of typ op een toetsenbord   ·   Terug  vorige stap"
        if su["msg"]:
            self.text(80, 640, su["msg"], 16, 600, WARN if not su["busy"] else self.accent, maxw=1100)
        self.text(80, 684, hints, 14, 400, TEXT3)

    def draw_power(self, pw):
        self.rect(0, 0, 1280, 720, BG + (200,))
        w, rowh = 560, 72
        h = 110 + rowh * len(pw["items"])
        x, y = (1280 - w) / 2, (720 - h) / 2
        self.rect(x, y, w, h, BGA, r=20)
        self.outline(x, y, w, h, r=20, color=BORDER)
        self._icon("POWER", x + 52, y + 50, self.accent)
        self.text(x + 92, y + 50, "Aan/uit", 26, 700, anchor="lm")
        yy = y + 96
        for i, (label, desc) in enumerate(pw["items"]):
            sel = i == pw["sel"]
            self.rect(x + 20, yy, w - 40, rowh - 8, ROW_SEL if sel else CHIP, r=12)
            if sel:
                self.rect(x + 20, yy, 4, rowh - 8, self.accent)
            if desc:
                self.text(x + 44, yy + 12, label, 18, 600)
                self.text(x + 44, yy + 38, desc, 13, 400, TEXT3, maxw=w - 90)
            else:
                self.text(x + 44, yy + (rowh - 8) / 2, label, 18, 600, anchor="lm")
            yy += rowh

    def draw_seekbar(self, sb, clock):
        if clock:
            self.draw_clock(clock)
        x, w, h = 48, 1184, 110
        y = 720 - 40 - h
        self.rect(x, y, w, h, PANEL, r=18)
        # pauze/afspeel-icoon
        cx, cy, k = x + 52, y + h / 2, self.s
        if sb["paused"]:
            self.rect(cx - 12, cy - 16, 8, 32, TEXT, r=2)
            self.rect(cx + 4, cy - 16, 8, 32, TEXT, r=2)
        else:
            self.d.polygon([((cx - 10) * k, (cy - 16) * k), ((cx + 14) * k, cy * k), ((cx - 10) * k, (cy + 16) * k)],
                           fill=TEXT)
        bx, bw = x + 100, w - 300
        if sb["mode"] == "rec":
            frac = (sb["pos"] / sb["dur"]) if sb["dur"] else 0
            self.text(bx, y + 22, sb["title"], 18, 600, maxw=bw)
            self.bar(bx, y + 62, bw, 8, frac)
            self.text(bx, y + 80, sb["left"], 14, 500, TEXT2)
            self.text(bx + bw, y + 80, sb["right"], 14, 500, TEXT2, anchor="ra")
            self.text(x + w - 28, y + 34, "◀ ▶  30 s", 13, 400, TEXT3, anchor="ra")
            self.text(x + w - 28, y + 56, "▲ ▼  10 min", 13, 400, TEXT3, anchor="ra")
            self.text(x + w - 28, y + 78, "Terug  stoppen", 13, 400, TEXT3, anchor="ra")
            return
        frac = max(0.0, min(1.0, sb["frac"]))
        live = sb["label"] == "LIVE"
        self.text(bx, y + 22, "Gepauzeerd" if sb["paused"] else ("Live" if live else "Uitgesteld kijken"),
                  18, 600)
        self.rect(bx, y + 62, bw, 8, LINE, r=4)
        self.rect(bx, y + 62, max(8, bw * frac), 8, self.accent, r=4)
        self.d.ellipse([self.S(bx + bw * frac - 9), self.S(y + 57), self.S(bx + bw * frac + 9), self.S(y + 75)],
                       fill=TEXT)
        self.text(bx, y + 80, sb["left"], 14, 500, TEXT3)
        self.text(bx + bw, y + 80, sb["right"], 14, 500, TEXT3, anchor="ra")
        lw = self.width(sb["label"], 15, 700) + 24
        self.rect(bx + bw - lw, y + 18, lw, 28, self.accent if live else BORDER, r=8)
        self.text(bx + bw - lw / 2, y + 32, sb["label"], 15, 700, ON_ACCENT if live else TEXT, anchor="mm")
        self.text(x + w - 28, y + 34, "◀ ▶  30 s", 13, 400, TEXT3, anchor="ra")
        self.text(x + w - 28, y + 56, "Pauze  hervat", 13, 400, TEXT3, anchor="ra")
        self.text(x + w - 28, y + 78, "Stop  naar live", 13, 400, TEXT3, anchor="ra")

    def draw_delay(self, label):
        w = self.width(label, 13, 700) + 28
        self.rect(48, 40, w, 34, PANEL, r=10)
        self.text(48 + w / 2, 57, label, 13, 700, self.accent, anchor="mm")

    def _icon(self, kind, cx, cy, color):
        k, lw = self.s, max(2, self.S(3))
        P = lambda x, y: (x * k, y * k)  # noqa: E731
        d = self.d
        if kind == "TV":
            d.rounded_rectangle([P(cx - 28, cy - 20), P(cx + 28, cy + 16)], radius=self.S(5), outline=color, width=lw)
            d.line([P(cx - 12, cy + 24), P(cx + 12, cy + 24)], fill=color, width=lw)
        elif kind == "RADIO":
            d.rounded_rectangle([P(cx - 28, cy - 14), P(cx + 28, cy + 22)], radius=self.S(5), outline=color, width=lw)
            d.ellipse([P(cx + 2, cy - 4), P(cx + 20, cy + 14)], outline=color, width=lw)
            d.line([P(cx - 20, cy - 14), P(cx + 10, cy - 28)], fill=color, width=lw)
            d.line([P(cx - 20, cy), P(cx - 6, cy)], fill=color, width=lw)
            d.line([P(cx - 20, cy + 9), P(cx - 6, cy + 9)], fill=color, width=lw)
        elif kind == "GUIDE":
            for i in range(3):
                d.line([P(cx - 28, cy - 16 + i * 16), P(cx - 12, cy - 16 + i * 16)], fill=color, width=lw)
                d.line([P(cx - 4, cy - 16 + i * 16), P(cx + 28, cy - 16 + i * 16)], fill=color, width=lw)
        elif kind == "RECORDINGS":
            d.ellipse([P(cx - 24, cy - 24), P(cx + 24, cy + 24)], outline=color, width=lw)
            d.ellipse([P(cx - 9, cy - 9), P(cx + 9, cy + 9)], fill=(255, 122, 144, 255))
        elif kind == "SEARCH":
            d.ellipse([P(cx - 22, cy - 22), P(cx + 8, cy + 8)], outline=color, width=lw)
            d.line([P(cx + 5, cy + 5), P(cx + 22, cy + 22)], fill=color, width=lw + 1)
        elif kind == "TELETEXT":
            d.rounded_rectangle([P(cx - 28, cy - 22), P(cx + 28, cy + 22)], radius=self.S(4), outline=color, width=lw)
            for i, wdt in enumerate((40, 30, 36)):
                d.line([P(cx - 18, cy - 10 + i * 10), P(cx - 18 + wdt, cy - 10 + i * 10)], fill=color, width=lw - 1)
        elif kind == "MENU":
            d.ellipse([P(cx - 12, cy - 12), P(cx + 12, cy + 12)], outline=color, width=lw)
            import math
            for i in range(8):
                a = i * math.pi / 4
                d.line([P(cx + 17 * math.cos(a), cy + 17 * math.sin(a)), P(cx + 25 * math.cos(a), cy + 25 * math.sin(a))],
                       fill=color, width=lw + 1)
        elif kind == "APPS":
            for dx in (-1, 1):
                for dy in (-1, 1):
                    x, y = cx + dx * 13, cy + dy * 13
                    d.rounded_rectangle([P(x - 10, y - 10), P(x + 10, y + 10)], radius=self.S(4),
                                        outline=color, width=lw)
        elif kind == "PLAY":
            d.rounded_rectangle([P(cx - 30, cy - 22), P(cx + 30, cy + 22)], radius=self.S(11), outline=color, width=lw)
            d.polygon([P(cx - 8, cy - 11), P(cx - 8, cy + 11), P(cx + 13, cy)], fill=color)
        elif kind in ("STANDBY", "POWER"):
            d.arc([P(cx - 22, cy - 20), P(cx + 22, cy + 24)], 300, 240, fill=color, width=lw)
            d.line([P(cx, cy - 26), P(cx, cy + 2)], fill=color, width=lw)

    def draw_home(self, h, clock):
        self.rect(0, 0, 1280, 720, BG + (228,))
        m = self.brand_image("mark", self.S(52))
        self.img.alpha_composite(m, (self.S(96), self.S(88)))
        w = self.brand_image("word", self.S(30))
        self.img.alpha_composite(w, (self.S(162), self.S(88) + (m.height - w.height) // 2 - self.S(5)))
        if clock:
            self.text(1184, 104, clock, 22, 600, TEXT2, anchor="ra")
        if h.get("now"):
            self.text(96, 156, "Nu op tv: " + h["now"], 16, 400, TEXT2, maxw=900)
        tw, th, gap = 254, 170, 22
        x0 = (1280 - (4 * tw + 3 * gap)) / 2
        for i, (label, icon) in enumerate(zip(h["tiles"], h["icons"])):
            x = x0 + (i % 4) * (tw + gap)
            y = 220 + (i // 4) * (th + gap)
            sel = i == h["sel"]
            self.rect(x, y, tw, th, ROW_SEL if sel else CHIP, r=18)
            if sel:
                self.outline(x, y, tw, th, r=18, color=self.accent, width=3)
            self._icon(icon, x + tw / 2, y + 66, self.accent if sel else TEXT2)
            self.text(x + tw / 2, y + 132, label, 18, 600, TEXT if sel else TEXT2, anchor="mm")
        self.text(96, 680, "◀ ▶ ▲ ▼  kiezen   ·   OK  openen   ·   Terug  sluiten", 14, 400, TEXT3)
        self.text(1184, 680, h.get("version", ""), 13, 400, TEXT3, anchor="ra")

    def draw_recordings(self, r):
        self.rect(0, 0, 560, 720, PANEL)
        self.text(28, 32, "Opnames", 26, 700)
        tx = 28
        for i, tab in enumerate(r["tabs"]):
            act = i == r["tab"]
            tw = self.width(tab, 14, 600) + 18
            if act:
                self.rect(tx - 8, 68, tw, 28, ROW_SEL, r=8)
            self.text(tx + 1, 74, tab, 14, 600 if act else 400, self.accent if act else TEXT3)
            tx += tw + 6
        y = 110
        for row in r["rows"]:
            if row["sel"]:
                self.rect(0, y, 560, 66, ROW_SEL)
                self.rect(0, y, 4, 66, (255, 122, 144, 255) if row["confirm"] else self.accent)
            title = ("● " if row.get("live") else "") + row["title"]
            self.text(28, y + 10, title, 17, 600, (255, 122, 144, 255) if row.get("live") else TEXT, maxw=500)
            if row["confirm"]:
                self.text(28, y + 34, "Nog een keer om te bevestigen", 14, 600, (255, 122, 144, 255))
            else:
                self.text(28, y + 34, row["sub"], 14, 400, TEXT2, maxw=500)
            if row.get("pct") is not None:
                self.bar(28, y + 57, 504, 3, row["pct"])
            y += 68
        if not r["rows"]:
            self.text(28, 130, r["empty"], 16, 400, TEXT2, maxw=500)
        self.text(28, 684, "◀ ▶  tabblad   ·   " + r["hints"], 13, 400, TEXT3, maxw=510)
        det = r.get("detail")
        if det:
            x, w = 600, 632
            self.rect(x, 40, w, 260, PANEL, r=16)
            self.text(x + 24, 64, det["title"], 24, 600, maxw=w - 48)
            yy = 100
            if det.get("sub"):
                self.text(x + 24, yy, det["sub"], 16, 500, TEXT2, maxw=w - 48)
                yy += 30
            self.wrap(x + 24, yy, det.get("text", ""), 15, w - 48, 6)

    def draw_search(self, sr, clock):
        self.rect(0, 0, 1280, 720, BG + (245,))
        self.text(64, 48, "Zoeken", 34, 700)
        if clock:
            self.text(1216, 56, clock, 22, 600, TEXT2, anchor="ra")
        # invoerveld
        self.rect(64, 110, 440, 56, CHIP, r=12)
        self.outline(64, 110, 440, 56, r=12, color=self.accent if sr["focus"] == "kbd" else LINE, width=2)
        self.text(84, 138, sr["text"], 22, 600, TEXT, anchor="lm", maxw=390)
        cx = 84 + min(390, self.width(sr["text"], 22, 600)) + 3
        if sr["focus"] == "kbd":
            self.rect(cx, 124, 2, 28, self.accent)
        # toetsenbord
        kw, kh, gap = 56, 52, 8
        for ry, row in enumerate(sr["keyboard"]):
            for rx, key in enumerate(row):
                x, y = 64 + rx * (kw + gap), 190 + ry * (kh + gap)
                wdt = kw
                if ry == len(sr["keyboard"]) - 1 and rx >= 1:     # brede toetsen onderaan
                    widths = [kw, kw * 2 + gap, kw, kw * 1.5, kw * 1.5]
                    x = 64 + sum(widths[:rx]) + gap * rx
                    wdt = widths[rx]
                sel = sr["focus"] == "kbd" and rx == sr["kx"] and ry == sr["ky"]
                self.rect(x, y, wdt, kh, self.accent if sel else CELL, r=10)
                label = {" ": "spatie", "WIS": "wis", "▸": "lijst →", "⌫": "←"}.get(key, key)
                self.text(x + wdt / 2, y + kh / 2, label, 18 if len(label) == 1 else 14, 700 if len(label) == 1 else 600,
                          ON_ACCENT if sel else TEXT, anchor="mm")
        # resultaten
        x, w = 560, 672
        self.text(x, 122, sr["status"], 15, 500, TEXT2)
        y = 160
        for row in sr["rows"]:
            if row["sel"]:
                self.rect(x - 12, y - 4, w + 12, 62, ROW_SEL, r=10)
                self.rect(x - 12, y - 4, 4, 62, self.accent)
            lx = x + 4
            if self.logo(row.get("uuid"), lx, y + 6, 60, 40):
                lx += 74
            mark = ("● " if row["rec"] else "") + ("• " if row["remind"] else "")
            self.text(lx, y + 4, mark + row["title"], 17, 600, maxw=x + w - lx - 150)
            self.text(lx, y + 30, row["channel"], 14, 400, TEXT2, maxw=x + w - lx - 150)
            when = "NU" if row["now"] else row["when"]
            self.text(x + w - 12, y + 6, when, 14, 600, self.accent if row["now"] else TEXT2, anchor="ra")
            y += 64
        self.text(64, 680, sr["hint"], 14, 400, TEXT3)

    def _ttx_glyph(self, char, col, w, h):
        """Teken in klassieke teletekstvorm: uitgerekt tot de hele cel."""
        key = (char, col, w, h)
        img = self._mono.get(key)
        if img is None:
            base = self._mono.get("font") or self._mono.setdefault("font", ImageFont.truetype(self._mono_path, 40))
            gw, gh = 24, 46
            tmp = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
            ImageDraw.Draw(tmp).text((gw / 2, gh / 2 + 1), char, font=base, fill=col, anchor="mm")
            img = self._mono[key] = tmp.resize((w, h), Image.LANCZOS)
        return img

    def draw_teletext(self, tt):
        mix = tt.get("mix")
        if not mix:
            self.rect(0, 0, 1280, 720, (0, 0, 0, 255))
        cw, ch = 22.0, 26.4
        x0, y0 = (1280 - 40 * cw) / 2, (720 - 25 * ch) / 2 + 4
        rows = tt.get("rows")
        if not rows:
            self.text(x0 + 8, y0 + ch / 2, "P" + tt["label"], 22, 700, TEXT, anchor="lm")
            self.text(640, 360, tt.get("status", ""), 20, 600, TEXT2, anchor="mm")
            return
        if not hasattr(self, "_mono"):
            self._mono = {}
            self._mono_path = _find_mono()
        S = self.S
        pw, ph = S(cw), S(ch)
        for r, cells in enumerate(rows):
            if cells is None:
                continue
            y = y0 + r * ch
            for c, (char, fg, bg, mos, sep, dh) in enumerate(cells):
                x = x0 + c * cw
                hh = ch * 2 if dh else ch
                if bg or not mix:
                    self.d.rectangle([S(x), S(y), S(x + cw) - 1, S(y + hh) - 1], fill=TTX_COLORS[bg])
                col = TTX_COLORS[fg]
                if mos is not None:
                    sw, sh = cw / 2, hh / 3
                    for bit in range(6):
                        if mos & (1 << bit):
                            bx = x + (bit % 2) * sw
                            by = y + (bit // 2) * sh
                            g = 2 if sep else 0
                            self.d.rectangle([S(bx + g), S(by + g), S(bx + sw) - 1, S(by + sh) - 1], fill=col)
                elif char != " ":
                    img = self._ttx_glyph(char, col, pw, ph * (2 if dh else 1))
                    self.img.alpha_composite(img, (S(x), S(y)))
        if tt.get("subs"):
            self.text(x0 + 40 * cw, y0 + 25 * ch + 2, "Subpagina " + tt["subs"] + "  ◀ ▶", 12, 500, TEXT3, anchor="ra")



class AppScreens:
    """Tekenfuncties voor Apps en YouTube (mixin voor Painter)."""

    thumbs = None

    def draw_apps(self, a, clock):
        self.rect(0, 0, 1280, 720, BG + (235,))
        self.text(96, 92, "Apps", 34, 700)
        if clock:
            self.text(1184, 104, clock, 22, 600, TEXT2, anchor="ra")
        tw, th, gap = 254, 170, 22
        for i, (label, icon, desc) in enumerate(a["apps"]):
            x = 96 + (i % 4) * (tw + gap)
            y = 200 + (i // 4) * (th + 70)
            sel = i == a["sel"]
            self.rect(x, y, tw, th, ROW_SEL if sel else CHIP, r=18)
            if sel:
                self.outline(x, y, tw, th, r=18, color=self.accent, width=3)
            self._icon(icon, x + tw / 2, y + 66, self.accent if sel else TEXT2)
            self.text(x + tw / 2, y + 132, label, 18, 600, TEXT if sel else TEXT2, anchor="mm")
            if sel and desc:
                self.text(x, y + th + 18, desc, 15, 400, TEXT2, maxw=600)
        self.text(96, 680, "◀ ▶  kiezen   ·   OK  openen   ·   Terug  startmenu", 14, 400, TEXT3)

    def _yt_thumb(self, vid, x, y, w, h):
        img = self.thumbs.get(vid, self.S(w), self.S(h)) if (self.thumbs and vid) else None
        if img is None:
            self.rect(x, y, w, h, CELL, r=10)
            self._icon("PLAY", x + w / 2, y + h / 2, TEXT3)
            return
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=self.S(10), fill=255)
        self.img.paste(img, (self.S(x), self.S(y)), mask)

    def draw_youtube(self, y, clock):
        self.rect(0, 0, 1280, 720, BGA)
        self._icon("PLAY", 98, 58, self.accent)
        self.text(144, 58, y["title"], 28, 700, anchor="lm", maxw=700)
        if clock:
            self.text(1210, 58, clock, 22, 600, TEXT2, anchor="rm")
        tx = 70
        for i, tab in enumerate(y["tabs"]):
            act = i == y["tab"]
            tw = self.width(tab, 15, 600) + 22
            if act:
                self.rect(tx - 10, 96, tw, 32, ROW_SEL, r=9)
            self.text(tx + 1, 112, tab, 15, 600 if act else 400, self.accent if act else TEXT3, anchor="lm")
            tx += tw + 8
        if y["count"]:
            self.text(1210, 112, f"{y['sel'] + 1} / {y['count']}", 14, 500, TEXT3, anchor="rm")
        cw, gap, th = 270, 20, 152
        for i, c in enumerate(y["cards"]):
            x = 70 + (i % 4) * (cw + gap)
            yy = 150 + (i // 4) * (th + 100)
            if c["sel"]:
                self.rect(x - 8, yy - 8, cw + 16, th + 96, ROW_SEL, r=14)
                self.outline(x - 8, yy - 8, cw + 16, th + 96, r=14, color=self.accent, width=3)
            if c["channel"]:
                self.rect(x, yy, cw, th, CELL, r=10)
                r = 44
                self.d.ellipse([self.S(x + cw / 2 - r), self.S(yy + th / 2 - r),
                                self.S(x + cw / 2 + r), self.S(yy + th / 2 + r)], fill=self.accent)
                self.text(x + cw / 2, yy + th / 2, (c["title"][:1] or "?").upper(), 36, 700, ON_ACCENT, anchor="mm")
            else:
                self._yt_thumb(c["id"], x, yy, cw, th)
                if c["duration"]:
                    dw = self.width(c["duration"], 13, 700) + 14
                    self.rect(x + cw - dw - 8, yy + th - 30, dw, 22, (0, 0, 0, 200), r=6)
                    self.text(x + cw - 8 - dw / 2, yy + th - 19, c["duration"], 13, 700, (255, 255, 255, 255), anchor="mm")
                if c["pct"] is not None:
                    self.bar(x + 6, yy + th - 6, cw - 12, 4, c["pct"])
            title_lines = 2
            self.wrap(x, yy + th + 8, c["title"], 15, cw, title_lines, weight=600, fill=TEXT if c["sel"] else TEXT2, lh=1.35)
            meta = ("★ " if c["followed"] and not c["channel"] else "") + c["meta"]
            self.text(x, yy + th + 62, meta, 13, 400, TEXT3, maxw=cw)
        if y["busy"]:
            self.text(640, 400, y["busy"], 18, 500, TEXT2, anchor="mm")
        elif y["error"]:
            self.text(640, 400, y["error"], 17, 500, (255, 122, 144, 255), anchor="mm", maxw=1100)
        elif not y["cards"] and not y["kbd"]:
            self.text(640, 400, y["empty"], 17, 400, TEXT2, anchor="mm", maxw=1100)
        if y["kbd"]:
            self._yt_keyboard(y)
        else:
            self.text(70, 684, y["hint"], 13, 400, TEXT3, maxw=1140)

    def _yt_keyboard(self, y):
        kw, kh, gap = 64, 52, 8
        rows = y["keyboard"]
        w = 10 * kw + 9 * gap + 64
        x0 = (1280 - w) / 2
        h = 92 + len(rows) * (kh + gap) + 40
        y0 = 150
        self.rect(0, 140, 1280, 580, BGA)
        self.rect(x0, y0, w, h, CHIP, r=18)
        self.rect(x0 + 32, y0 + 24, w - 64, 52, CELL, r=12)
        self.outline(x0 + 32, y0 + 24, w - 64, 52, r=12, color=self.accent, width=2)
        q = y["query"] or ""
        self.text(x0 + 50, y0 + 50, q or "Zoek op YouTube", 22, 600, TEXT if q else TEXT3, anchor="lm", maxw=w - 110)
        if q:
            cx = x0 + 50 + min(w - 110, self.width(q, 22, 600)) + 3
            self.rect(cx, y0 + 36, 2, 28, self.accent)
        for ry, row in enumerate(rows):
            yy = y0 + 92 + ry * (kh + gap)
            if len(row) == 10:
                widths = [kw] * 10
            else:
                total = 10 * kw + 9 * gap
                widths = [(total - gap * (len(row) - 1)) / len(row)] * len(row)
            xx = x0 + 32
            for rx, key in enumerate(row):
                sel = rx == y["kx"] and ry == y["ky"]
                self.rect(xx, yy, widths[rx], kh, self.accent if sel else CELL, r=10)
                label = {"SPATIE": "spatie", "WIS": "wis alles", "ZOEK": "zoeken", "←": "← wis"}.get(key, key)
                self.text(xx + widths[rx] / 2, yy + kh / 2, label, 18 if len(label) == 1 else 15,
                          700 if len(label) == 1 else 600, ON_ACCENT if sel else TEXT, anchor="mm")
                xx += widths[rx] + gap
        self.text(640, y0 + h + 24, "Kies letters met de pijltjes en OK, of typ op een toetsenbord   ·   Terug  sluiten",
                  13, 400, TEXT3, anchor="mm")

for _cls in (ExtraScreens, AppScreens):
    for _name, _val in list(vars(_cls).items()):
        if not _name.startswith("__"):
            setattr(Painter, _name, _val)


def to_bgra_premultiplied(img):
    """mpv verwacht voorvermenigvuldigde BGRA-pixels; Pillow doet dat in C."""
    pre = img.convert("RGBa")
    try:
        return pre.tobytes("raw", "BGRa")
    except (ValueError, OSError):  # oudere Pillow zonder deze omzetter
        r, g, b, a = pre.split()
        return Image.merge("RGBA", (b, g, r, a)).tobytes()
