"""Tekent de schermen als doorzichtige laag (BGRA) boven het beeld van mpv.

Alle maten staan in een 1280x720-raster en worden geschaald naar de
echte schermresolutie.
"""
import math
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont

from .taal import tr

from .themes import get as _get_theme

WARN = (245, 165, 36, 255)
REC = (255, 122, 144, 255)
SIGNAL_WEAK = (236, 190, 60, 255)    # geel: matig signaal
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
        self._bold = {}
        self._cmap = None
        self.font_key = "inter"
        self._fonts = {}
        self.logos = True
        self.numbers = True
        self.use_logo_accent = True

    def set_size(self, width, height):
        """Tekenformaat wisselen (bijv. 720p tekenen en de GPU laten schalen)."""
        if (width, height) != (self.W, self.H):
            self.W, self.H = width, height
            self.s = width / 1280.0
            self._fonts = {}
            self.__dict__.pop("_maskcache", None)
            self.__dict__.pop("_fitcache", None)
            self.__dict__.pop("_widthcache", None)
            self.__dict__.pop("_wrapcache", None)
            self.__dict__.pop("_brand", None)
            self.__dict__.pop("_mono", None)
            if self.icons is not None and hasattr(self.icons, "fitted"):
                self.icons.fitted.clear()

    def set_font(self, key):
        """Ander lettertype voor alle menu's (zie fonts.py). Onbekend of niet gevonden: Inter."""
        from .fonts import resolve
        res = resolve(key) if key and key != "inter" else None
        if res:
            self._paths = {w: res[w][0] for w in self.WEIGHTS}
            self._bold = {w: res[w][1] for w in self.WEIGHTS if res[w][1]}
        else:
            self._paths = {w: _find_font(n) for w, n in self.WEIGHTS.items()}
            self._bold = {}
            key = "inter"
        self.font_key = key
        self._cmap = None
        if key != "inter":
            try:   # welke tekens heeft dit lettertype? De rest (▲ ▼ ◀ ▶ ● ✓) komt uit Inter
                from fontTools.ttLib import TTFont
                self._cmap = set(TTFont(self._paths[400], lazy=True, fontNumber=0)["cmap"].getBestCmap())
            except Exception:
                self._cmap = None
        self._fonts = {}
        for c in ("_fitcache", "_widthcache", "_wrapcache", "_maskcache"):
            self.__dict__.pop(c, None)
        return key

    # -- basis --------------------------------------------------------------
    def font(self, size, weight=400, fallback=False):
        key = (size, weight, fallback)
        if key not in self._fonts:
            path = _find_font(self.WEIGHTS[weight]) if fallback else self._paths[weight]
            if fallback:
                f = ImageFont.truetype(path, max(6, round(size * self.s)))
                self._fonts[key] = f
                return f
            f = ImageFont.truetype(self._paths[weight], max(6, round(size * self.s)))
            if "[" in os.path.basename(self._paths[weight]):     # variabel lettertype: gewicht instellen
                try:
                    axes = f.get_variation_axes()
                    vals = [weight if (a.get("name") in (b"Weight", "Weight")) else a.get("default", 100)
                            for a in axes]
                    f.set_variation_by_axes(vals)
                except Exception:
                    pass
            self._fonts[key] = f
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

    def runs(self, s, size, weight):
        """Tekst opdelen in stukken per lettertype: tekens die het gekozen lettertype mist uit Inter."""
        cm = self._cmap
        if not cm or all(ord(ch) in cm for ch in s):
            return [(self.font(size, weight), s)]
        out, cur, cur_fb = [], "", None
        for ch in s:
            fb = ord(ch) not in cm and not ch.isspace()
            if cur and fb != cur_fb:
                out.append((self.font(size, weight, cur_fb), cur))
                cur = ""
            cur += ch
            cur_fb = fb
        if cur:
            out.append((self.font(size, weight, cur_fb), cur))
        return out

    def length(self, s, size, weight):
        """Breedte in pixels, rekening houdend met tekens uit het reservelettertype."""
        return sum(f.getlength(t) for f, t in self.runs(s, size, weight))

    def fit(self, text, size, weight, maxw):
        """Tekst inkorten met … tot hij past. Uitkomsten worden onthouden."""
        if maxw is None:
            return text
        key = (text, size, weight, maxw, self.W)
        cache = self.__dict__.setdefault("_fitcache", {})
        hit = cache.get(key)
        if hit is not None:
            return hit
        limit = self.S(maxw)
        if self.length(text, size, weight) <= limit:
            out = text
        else:
            lo, hi = 0, len(text)          # binair zoeken naar de langste beginreeks die past
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if self.length(text[:mid].rstrip() + "…", size, weight) <= limit:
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
        s = self.fit(tr(str(s)), size, weight, maxw)
        if not s:
            return
        # Tekst door FreeType laten tekenen is op de Atom het duurste van een beeld; dezelfde
        # teksten komen steeds terug (zendernamen, tijden), dus de maskers worden bewaard.
        key = (s, size, weight, anchor, self.W)
        cache = self.__dict__.setdefault("_maskcache", {})
        hit = cache.get(key)
        bold = self._bold.get(weight)
        # ontbrekend dik gewicht: de letter een pixel naar rechts nog eens zetten (houdt de vormen open)
        shift = int(size * self.s * bold + 0.35) if bold else 0
        try:
            if hit is None:
                parts = self.runs(s, size, weight)
                if len(parts) == 1:
                    hit = [(parts[0][0].getmask2(s, "L", anchor=anchor), 0)]
                else:
                    total = sum(f.getlength(t) for f, t in parts)
                    h = anchor[0]
                    x0 = -total if h == "r" else (-total / 2 if h == "m" else 0)
                    hit = []
                    for f, t in parts:
                        mask, off = f.getmask2(t, "L", anchor="l" + anchor[1])
                        hit.append(((mask, (off[0] + round(x0), off[1])), 0))
                        x0 += f.getlength(t)
                if len(cache) > 3000:
                    cache.clear()
                cache[key] = hit
            ink = self.d._getink(fill)[0]
            for (mask, off), _ in hit:
                for dx in range(shift + 1):
                    self.d.draw.draw_bitmap((self.S(x) + off[0] + dx, self.S(y) + off[1]), mask, ink)
        except Exception:  # andere Pillow-versie: gewoon de normale weg
            self.d.text((self.S(x), self.S(y)), s, font=self.font(size, weight), fill=fill, anchor=anchor)

    def width(self, s, size, weight=400):
        s = tr(str(s))
        key = (s, size, weight, self.W)
        cache = self.__dict__.setdefault("_widthcache", {})
        if key not in cache:
            if len(cache) > 6000:
                cache.clear()
            cache[key] = self.length(str(s), size, weight) / self.s
        return cache[key]

    def wrap(self, x, y, s, size, maxw, lines, weight=400, fill=None, lh=1.5):
        fill = fill or TEXT2
        out = self.wrap_lines(s, size, maxw, lines, weight)
        for i, line in enumerate(out):
            self.text(x, y + i * size * lh, line, size, weight, fill)
        return len(out)

    def wrap_lines(self, s, size, maxw, lines, weight=400):
        """De regels waarin wrap() de tekst zou zetten, zonder te tekenen."""
        s = tr(s or "")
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
        return out

    def bar(self, x, y, w, h, frac, color=None):
        self.rect(x, y, w, h, LINE, r=h / 2)
        frac = max(0.0, min(1.0, frac))
        if frac > 0:
            self.rect(x, y, max(h, w * frac), h, color or self.accent, r=h / 2)

    def logo_accent(self, uuid):
        """Accentkleur uit het zenderlogo, leesbaar gemaakt voor het thema; None als het logo geen kleur heeft."""
        if not (self.use_logo_accent and self.icons and uuid):
            return None
        key = (uuid, BG)
        cache = self.__dict__.setdefault("_logoacc", {})
        if key not in cache:
            img = self.icons.get(uuid, 120, 80)
            if img is None:
                return None                      # logo nog niet binnen: later opnieuw
            import colorsys
            from .radio import ambient_color
            col = ambient_color(img)
            if col:
                h, l, sat = colorsys.rgb_to_hls(*(c / 255 for c in col))
                dark = sum(BG) < 384
                l = max(l, 0.58) if dark else min(l, 0.42)
                sat = max(sat, 0.55)
                col = tuple(int(c * 255) for c in colorsys.hls_to_rgb(h, l, sat)) + (255,)
            if len(cache) > 300:
                cache.clear()
            cache[key] = col
        return cache[key]

    def with_accent(self, color, fn, *args):
        """Tekenfunctie uitvoeren met tijdelijk een andere accentkleur."""
        if not color:
            return fn(*args)
        old = self.accent
        self.accent = color
        try:
            return fn(*args)
        finally:
            self.accent = old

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
        img = self._render(vm)
        top = 104
        if img is not None and vm.get("ntfy"):
            top = self.draw_ntfy(vm["ntfy"]) + 16  # kleine meldingen eronder, niet erachter
        if img is not None and vm.get("notices"):
            self.draw_notices(vm["notices"], top)  # meldingen altijd bovenop
        return img

    def _render(self, vm):
        parts = ("setup", "standby", "boot", "radio", "guide", "settings", "list", "infobar", "clock_only",
                 "digits", "volume", "toast", "rec", "seekbar", "delay", "home", "recordings",
                 "search", "teletext", "power", "apps", "youtube", "wifi", "notices", "quick", "pinfo", "spotify", "airplay", "iradio", "mrec", "evpop", "twitch", "twplay", "tslogin",
                 "keytest", "remotewiz", "picker", "phoneqr", "keyconfirm", "ntfy", "jellyfin", "cd",
                 "themes", "themeedit", "screensaver", "signal", "weather")
        if not any(vm.get(k) for k in parts):
            return None
        self.logos = vm.get("logos", True)
        self.numbers = vm.get("numbers", True)
        self.use_logo_accent = vm.get("logo_accent", True)
        self.img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img, "RGBA")
        clock = vm.get("clock", "")
        if vm.get("standby"):
            self.draw_standby(vm["standby"], clock)
            return self.img
        if vm.get("screensaver"):
            self.draw_screensaver(vm["screensaver"])
            if vm.get("volume"):
                self.draw_volume(vm["volume"])
            return self.img
        if vm.get("wifi"):
            self.draw_wifi(vm["wifi"], clock)
            if vm.get("toast"):
                self.draw_toast(vm["toast"], up=bool(vm.get("seekbar")))
            return self.img
        if vm.get("setup"):
            self.draw_setup(vm["setup"])
            if vm.get("volume"):
                self.draw_volume(vm["volume"])
            return self.img
        if vm.get("boot"):
            self.draw_boot(vm["boot"])
            if vm.get("toast"):
                self.draw_toast(vm["toast"], up=bool(vm.get("seekbar")))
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
        if vm.get("spotify"):
            self.draw_spotify(vm["spotify"], clock)
        if vm.get("airplay"):
            self.draw_spotify(vm["airplay"], clock)
        if vm.get("iradio"):
            self.draw_iradio(vm["iradio"], clock)
        if vm.get("pinfo"):
            self.draw_pinfo(vm["pinfo"], clock)
        if vm.get("quick"):
            self.draw_quick(vm["quick"])
        if vm.get("signal"):
            self.draw_signal(vm["signal"])
        if vm.get("weather"):
            self.draw_weather(vm["weather"], clock)
        if vm.get("mrec"):
            self.draw_mrec(vm["mrec"])
        if vm.get("apps"):
            self.draw_apps(vm["apps"], clock)
        if vm.get("youtube"):
            self.draw_youtube(vm["youtube"], clock)
        if vm.get("jellyfin"):
            self.draw_jellyfin(vm["jellyfin"], clock)
        if vm.get("cd"):
            self.draw_cd(vm["cd"], clock)
        if vm.get("themes"):
            self.draw_themes(vm["themes"], clock)
        if vm.get("themeedit"):
            self.draw_themeedit(vm["themeedit"], clock)
        if vm.get("twitch"):
            self.draw_twitch(vm["twitch"], clock)
        if vm.get("twplay"):
            self.draw_twplay(vm["twplay"])
        if vm.get("tslogin"):
            self.draw_tslogin(vm["tslogin"])
        if vm.get("power"):
            self.draw_power(vm["power"])
        if vm.get("keytest"):
            self.draw_keytest(vm["keytest"])
        if vm.get("remotewiz"):
            self.draw_remotewiz(vm["remotewiz"])
        if vm.get("picker"):
            self.draw_picker(vm["picker"])
        if vm.get("phoneqr"):
            self.draw_phoneqr(vm["phoneqr"])
        if vm.get("seekbar"):
            self.draw_seekbar(vm["seekbar"], clock)
        elif vm.get("delay"):
            self.draw_delay(vm["delay"])
        if vm.get("infobar"):
            self.with_accent(self.logo_accent(vm["infobar"].get("uuid")), self.draw_infobar, vm["infobar"], clock)
        elif vm.get("clock_only"):
            self.draw_clock(clock)
        if vm.get("rec"):
            self.draw_rec(vm["rec"])
        if vm.get("digits"):
            self.draw_digits(vm["digits"])
        if vm.get("volume"):
            self.draw_volume(vm["volume"])
        if vm.get("evpop"):
            self.draw_evpop(vm["evpop"])
        if vm.get("toast"):
            self.draw_toast(vm["toast"], up=bool(vm.get("seekbar")))
        if vm.get("keyconfirm"):
            self.draw_keyconfirm(vm["keyconfirm"])
        return self.img

    # -- afstandsbediening ----------------------------------------------------
    def _panel(self, w, h, title, sub=""):
        self.rect(0, 0, 1280, 720, BG + (235,))
        x, y = (1280 - w) / 2, (720 - h) / 2
        self.rect(x, y, w, h, BGA, r=20)
        self.outline(x, y, w, h, r=20, color=BORDER)
        self.text(x + 44, y + 40, title, 26, 700)
        if sub:
            self.text(x + 44, y + 78, sub, 15, 400, TEXT2, maxw=w - 88)
        return x, y

    def draw_keytest(self, v):
        w, h = 900, 500
        x, y = self._panel(w, h, "Wat doet deze knop?", "Druk op een knop van je afstandsbediening. Er gebeurt verder niets.")
        bx, by, bw, bh = x + 44, y + 120, w - 88, 230
        self.rect(bx, by, bw, bh, CHIP, r=16)
        if not v.get("key"):
            self.text(bx + bw / 2, by + bh / 2 - 14, "Wacht op een knop…", 24, 600, TEXT2, anchor="mm")
            self.text(bx + bw / 2, by + bh / 2 + 20, "Werkt er geen enkele knop? Kies dan Afstandsbediening instellen.",
                      15, 400, TEXT3, anchor="mm")
        else:
            kw = max(120, self.width(v["key"], 30, 700) + 48)
            self.rect(bx + 28, by + 28, kw, 64, self.accent, r=14)
            self.text(bx + 28 + kw / 2, by + 60, v["key"], 30, 700, ON_ACCENT, anchor="mm")
            self.text(bx + 28 + kw + 24, by + 44, v["action"], 28, 700)
            self.text(bx + 28 + kw + 24, by + 78, v.get("source", ""), 15, 500, TEXT2)
            yy = by + 122
            rows = [("Apparaat", v.get("dev") or "–")]
            if v.get("long"):
                rows.append(("Lang indrukken", v["long"]))
            for lbl, val in rows:
                self.text(bx + 28, yy, lbl, 15, 500, TEXT3)
                self.text(bx + 200, yy, val, 15, 600, maxw=bw - 230)
                yy += 30
            if v.get("holding"):
                self.rect(bx, by + bh - 8, bw, 8, LINE, r=4)
                self.rect(bx, by + bh - 8, max(8, bw * v["hold_frac"]), 8, self.accent, r=4)
        if v.get("hist"):
            self.text(x + 44, y + 380, "Eerder: " + "  ·  ".join(v["hist"]), 14, 500, TEXT3, maxw=w - 88)
        if v.get("dropped"):
            self.text(x + 44, y + 404, v["dropped"], 14, 600, WARN, maxw=w - 88)
        self.text(x + 44, y + h - 56, "Houd OK vast: functie van de vorige knop wijzigen", 15, 600, TEXT2)
        self.text(x + 44, y + h - 32, "Houd Terug vast: stoppen", 15, 600, TEXT2)

    REMOTE_BUTTONS = {
        # functie: (x, y, breedte, hoogte, tekst) binnen een afstandsbediening van 170 x 470
        "STANDBY": (104, 22, 48, 30, "Aan"), "MUTE": (18, 22, 48, 30, "Stil"),
        "UP": (65, 120, 40, 34, "▲"), "DOWN": (65, 214, 40, 34, "▼"), "LEFT": (18, 167, 40, 34, "◀"),
        "RIGHT": (112, 167, 40, 34, "▶"), "OK": (62, 162, 46, 46, "OK"),
        "BACK": (18, 262, 56, 30, "Terug"), "INFO": (96, 262, 56, 30, "Info"),
        "VOLUP": (18, 310, 56, 34, "Vol +"), "VOLDOWN": (18, 350, 56, 34, "Vol −"),
        "CHUP": (96, 310, 56, 34, "Zen +"), "CHDN": (96, 350, 56, 34, "Zen −"),
        "GUIDE": (18, 66, 56, 30, "Gids"), "REC": (96, 66, 56, 30, "●"),
    }

    def draw_remote(self, x, y, active, have):
        self.rect(x, y, 170, 470, CHIP, r=40)
        self.outline(x, y, 170, 470, r=40, color=BORDER, width=2)
        self.d.ellipse([self.S(x + 12), self.S(y + 112), self.S(x + 158), self.S(y + 258)], fill=PANEL)
        for act, (bx, by, bw, bh, txt) in self.REMOTE_BUTTONS.items():
            on = act == active
            fill = self.accent if on else (ROW_SEL if act in have else BGA)
            if act == "OK" or act in ("UP", "DOWN", "LEFT", "RIGHT"):
                self.d.ellipse([self.S(x + bx), self.S(y + by), self.S(x + bx + bw), self.S(y + by + bh)], fill=fill)
            else:
                self.rect(x + bx, y + by, bw, bh, fill, r=8)
            col = ON_ACCENT if on else (REC if act == "REC" else TEXT2)
            self.text(x + bx + bw / 2, y + by + bh / 2, txt, 12 if len(txt) > 2 else 15, 700, col, anchor="mm")
        for i in range(9):                         # cijfers onderin, alleen als vorm
            cx, cy = x + 36 + (i % 3) * 49, y + 400 + (i // 3) * 20
            self.rect(cx - 16, cy - 7, 32, 14, BGA, r=5)

    def draw_remotewiz(self, v):
        w, h = 1000, 560
        x, y = self._panel(w, h, "Afstandsbediening instellen")
        tx, tw = x + 44, w - 88 - 230
        self.draw_remote(x + w - 44 - 170, y + 60, v.get("action"), set(v.get("have", [])))
        if v["done"]:
            self.text(tx, y + 92, "Klaar! Dit heb je ingesteld:", 19, 600)
            yy = y + 128
            for i, (lbl, key) in enumerate(v.get("got", [])[:14]):
                col, row = i % 2, i // 2
                self.text(tx + col * 330, yy + row * 30, lbl, 15, 500, TEXT2)
                self.text(tx + col * 330 + 150, yy + row * 30, key, 15, 700)
            if v.get("skipped"):
                self.text(tx, y + h - 120, "Overgeslagen (blijft zoals het was): " + ", ".join(v["skipped"]), 14, 500,
                          TEXT3, maxw=tw)
            self.text(tx, y + h - 76, "OK  opslaan", 17, 700, self.accent)
            self.text(tx + 200, y + h - 76, "Terug  niet opslaan", 17, 600, TEXT2)
            return
        if v["step"] < 0:
            lines = [v["reason"]] if v.get("reason") else []
            lines += ["We lopen samen de belangrijkste knoppen langs. Druk telkens op de knop die",
                      "Wysevision vraagt. Heeft je afstandsbediening die knop niet, wacht dan even:",
                      "na tien seconden gaat hij vanzelf door naar de volgende."]
            yy = y + 110
            for ln in lines:
                self.text(tx, yy, ln, 17, 500, TEXT2 if ln != v.get("reason") else self.accent, maxw=tw)
                yy += 32
            self.rect(tx, y + h - 150, tw, 64, self.accent, r=14)
            self.text(tx + tw / 2, y + h - 118, "Druk op een knop om te beginnen", 20, 700, ON_ACCENT, anchor="mm")
            self.text(tx, y + h - 56, "Terug  annuleren", 15, 600, TEXT2)
            return
        self.text(tx, y + 92, f"Knop {v['step'] + 1} van {v['total']}", 15, 600, TEXT3)
        self.text(tx, y + 150, "Druk op de knop voor", 22, 500, TEXT2)
        self.text(tx, y + 200, v["label"], 46, 700, self.accent, maxw=tw)
        if v.get("msg"):
            self.text(tx, y + 270, v["msg"], 17, 600, WARN, maxw=tw)
        self.text(tx, y + h - 120, f"Geen knop hiervoor? Over {v['left']} s gaat hij vanzelf verder.", 15, 500,
                  TEXT3, maxw=tw)
        self.rect(tx, y + h - 88, tw, 8, LINE, r=4)
        self.rect(tx, y + h - 88, max(8, tw * v["frac"]), 8, self.accent, r=4)
        dots = v["total"]
        for i in range(dots):
            col = self.accent if i < v["step"] else (TEXT if i == v["step"] else LINE)
            self.d.ellipse([self.S(tx + i * 22), self.S(y + h - 56), self.S(tx + i * 22 + 10), self.S(y + h - 46)],
                           fill=col)

    def draw_picker(self, v):
        rows = max(2, min(8, len(v["items"])))     # het venster groeit mee met het aantal keuzes
        rowh = 54
        w, h = 760, 150 + rows * rowh
        x, y = self._panel(w, h, v["title"], v.get("sub", ""))
        items, sel = v["items"], v["sel"]
        top = max(0, min(sel - rows // 2, len(items) - rows))
        yy = y + 112
        for i in range(top, min(len(items), top + rows)):
            label, desc = items[i]
            on = i == sel
            self.rect(x + 20, yy, w - 40, rowh - 6, ROW_SEL if on else CHIP, r=10)
            if on:
                self.rect(x + 20, yy, 4, rowh - 6, self.accent)
            fonts = v.get("fonts")
            if fonts:                                   # lettertype kiezen: de naam in die letter zelf
                self._label_in_font(fonts[i], x + 44, yy + (rowh - 6) / 2, label, 21)
            else:
                self.text(x + 44, yy + (rowh - 6) / 2, label, 17, 600, anchor="lm", maxw=300)
            if desc:
                self.text(x + w - 44, yy + (rowh - 6) / 2, desc, 13, 400, TEXT3, anchor="rm", maxw=360)
            yy += rowh
        if len(items) > rows:
            self.text(x + w - 44, y + 52, f"{sel + 1} / {len(items)}", 13, 500, TEXT3, anchor="ra")

    def _label_in_font(self, key, x, y, s, size):
        """Eén regel in een ander lettertype, zonder het menu-lettertype te wisselen (dat leegt alle caches)."""
        cache = self.__dict__.setdefault("_pickfonts", {})
        f = cache.get((key, size, self.s))
        if f is None:
            from .fonts import resolve
            res = resolve(key) if key and key != "inter" else None
            path = res[600][0] if res else _find_font(self.WEIGHTS[600])
            try:
                f = ImageFont.truetype(path, self.S(size))
            except (OSError, TypeError):
                f = self.font(size, 600)
            cache[(key, size, self.s)] = f
        self.d.text((self.S(x), self.S(y)), s, font=f, fill=TEXT, anchor="lm")

    def draw_phoneqr(self, v):
        w, h = 900, 470
        x, y = self._panel(w, h, "Telefoon als afstandsbediening")
        qs = 300
        qx, qy = x + w - 44 - qs, y + 110
        qr = getattr(self, "phone_qr", None)
        if qr is not None:
            self.img.paste(qr.resize((self.S(qs), self.S(qs)), Image.NEAREST), (self.S(qx), self.S(qy)))
        else:
            self.rect(qx, qy, qs, qs, CHIP, r=12)
            self.text(qx + qs / 2, qy + qs / 2, "QR niet beschikbaar", 16, 500, TEXT2, anchor="mm")
        tx, tw = x + 44, w - qs - 44 * 3
        steps = ["Zet je telefoon op hetzelfde wifi-netwerk als de Wyse.",
                 "Scan de code met de camera van je telefoon.",
                 "Open de pagina. Bewaar hem op je beginscherm, dan heb je hem altijd bij de hand.",
                 "Klaar: knoppen, zenders kiezen en typen in zoekschermen."]
        yy = y + 112
        for i, step in enumerate(steps, 1):
            self.rect(tx, yy, 30, 30, self.accent, r=15)
            self.text(tx + 15, yy + 15, str(i), 15, 700, ON_ACCENT, anchor="mm")
            for n, line in enumerate(self._wrap_lines(step, 17, tw - 46, 2)):
                self.text(tx + 46, yy + 4 + n * 22, line, 17, 500)
            yy += 66
        self.text(tx, y + h - 76, "Adres zonder koppelcode:", 13, 500, TEXT3)
        self.text(tx, y + h - 56, v["url"], 14, 600, TEXT2, maxw=tw)
        self.text(x + w - 44, y + h - 40, "OK  klaar", 14, 400, TEXT3, anchor="ra")

    def draw_keyconfirm(self, v):
        w, h = 700, 250 if v.get("orphan") else 210
        x, y = (1280 - w) / 2, (720 - h) / 2
        self.rect(0, 0, 1280, 720, BG + (160,))
        self.rect(x, y, w, h, BGA, r=18)
        self.outline(x, y, w, h, r=18, color=WARN, width=2)
        self.text(x + 36, y + 36, f"{v['key']} doet al iets", 24, 700)
        self.text(x + 36, y + 80, f"Nu: {v['old']}.  Vervangen door: {v['new']}?", 17, 500, TEXT2, maxw=w - 72)
        yy = y + 116
        if v.get("orphan"):
            self.text(x + 36, yy, f"Let op: ‘{v['orphan']}’ heeft daarna geen knop meer.", 16, 600, WARN, maxw=w - 72)
            yy += 40
        self.text(x + 36, y + h - 44, "OK  vervangen", 16, 700, self.accent)
        self.text(x + 220, y + h - 44, "Terug  laten zoals het is", 16, 600, TEXT2)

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
        browse = ib.get("browse")
        if now:
            label = ib.get("label", "NU")
            if label:
                self.text(mx, y + 24, label, 13, 600, self.accent)
            lx = mx + (self.width(label, 13, 600) + 12 if label else 0)
            self.text(lx, y + 23, now["time"], 15, 400, TEXT2)
            tx = lx + self.width(now["time"], 15, 400) + 14
            if ib.get("rec"):
                self.text(tx, y + 23, "● opname gepland", 15, 600, REC)
                tx += self.width("● opname gepland", 15, 600) + 14
            if ib.get("remind"):
                self.text(tx, y + 23, "• herinnering", 15, 600, self.accent)
            tmaxw = mw - (40 if browse else 0)
            self.text(mx, y + 46, now["title"], 30, 600, maxw=tmaxw)
            if now.get("pct") is not None:
                self.bar(mx, y + 92, mw, 6, now["pct"])
            elif browse:
                self.rect(mx, y + 94, mw, 2, LINE)
            if browse:
                # pijltjes: kan ik nog terug of verder in de tijd?
                for side, ok in ((-1, ib.get("can_left")), (1, ib.get("can_right"))):
                    col = self.accent if ok else LINE
                    cx = mx + mw - 26 + (side + 1) * 10
                    cy = y + 64
                    pts = [(cx + 5 * side, cy), (cx - 3 * side, cy - 7), (cx - 3 * side, cy + 7)]
                    self.d.polygon([(self.S(a), self.S(b)) for a, b in pts], fill=col)
        else:
            self.text(mx, y + 46, "Geen programma-informatie", 30, 600, TEXT2)
        if nxt:
            word = "Daarna " if browse and now and now.get("pct") is None else "Straks "
            self.text(mx, y + 112, word + nxt["time"], 16, 600)
            off = self.width(word + nxt["time"], 16, 600) + 14
            self.text(mx + off, y + 112, nxt["title"], 16, 400, TEXT2, maxw=mw - off)
        # badges: past niet alles, dan vallen de minst belangrijke weg
        badges = list(ib.get("badges", []))
        order = ["aspect", "txt", "langs", "ad", "rec", "src", "subs", "audio", "video", "age", "away"]
        room = (x + w - 28) - (mx + 200)
        while badges and sum(self._badge_width(b) + 8 for b in badges) > room:
            badges.remove(min(badges, key=lambda b: order.index(b[0]) if b[0] in order else -1))
        if browse:
            if not ib.get("watching") and ib.get("watching_name"):
                self.text(x + w - 28, y + 30, "Je kijkt: " + ib["watching_name"], 14, 500, TEXT2, anchor="ra",
                          maxw=330)
            hints = ("▲ ▼  zenders", "◀ ▶  programma's", ib.get("ok", "OK  kijken"))
        else:
            self.draw_badges(x + w - 28, y + 22, badges)
            hints = ("OK  zenderlijst", "G  tv-gids", "S  instellingen")
        for i, hint in enumerate(hints):
            self.text(x + w - 28, y + 76 + i * 22, hint, 13, 400, TEXT3, anchor="ra")

    # -- badges (HD, 1080, stereo, ondertitels, bron) ---------------------------
    def _badge_icon(self, kind, x, y, color):
        """Klein icoon (ca. 18x14) met linkerbovenhoek op x, y."""
        d, S = self.d, self.S
        lw = max(1, S(2))
        P = lambda a, b: (S(x + a), S(y + b))  # noqa: E731
        if kind in ("mono", "stereo", "surround-spk"):
            d.rectangle([P(0, 5), P(4, 10)], fill=color)
            d.polygon([P(4, 5), P(9, 1), P(9, 14), P(4, 10)], fill=color)
            if kind != "mono":
                d.arc([P(7, 3), P(14, 12)], 300, 60, fill=color, width=lw)
            if kind == "stereo":
                d.arc([P(9, 0), P(18, 15)], 300, 60, fill=color, width=lw)
        elif kind == "surround":
            import math
            for i in range(5):
                a = math.pi * (0.95 + i * 0.275)
                cx, cy = 9 + 8 * math.cos(a), 9 + 7 * math.sin(a)
                d.ellipse([P(cx - 2, cy - 2), P(cx + 2, cy + 2)], fill=color)
            d.ellipse([P(6, 7), P(12, 13)], outline=color, width=lw)
        elif kind == "subs":
            d.rounded_rectangle([P(0, 1), P(18, 14)], radius=S(3), outline=color, width=lw)
            d.line([P(4, 7), P(9, 7)], fill=color, width=lw)
            d.line([P(11, 7), P(14, 7)], fill=color, width=lw)
            d.line([P(4, 10.5), P(14, 10.5)], fill=color, width=lw)
        elif kind == "langs":
            d.rounded_rectangle([P(0, 0), P(16, 11)], radius=S(3), outline=color, width=lw)
            d.polygon([P(4, 11), P(4, 15), P(8, 11)], fill=color)
        elif kind == "cable":
            d.ellipse([P(1, 1), P(13, 13)], outline=color, width=lw)
            d.ellipse([P(5.5, 5.5), P(8.5, 8.5)], fill=color)
            d.line([P(13, 7), P(18, 7)], fill=color, width=lw)
        elif kind == "ip":
            d.ellipse([P(1, 0), P(15, 14)], outline=color, width=lw)
            d.ellipse([P(5, 0), P(11, 14)], outline=color, width=max(1, S(1.5)))
            d.line([P(1, 7), P(15, 7)], fill=color, width=max(1, S(1.5)))
        elif kind == "rec":
            d.ellipse([P(2, 2), P(13, 13)], fill=REC)
        elif kind == "aspect":
            w_ = 18 if self._asp_wide else 13
            d.rectangle([P((18 - w_) / 2, 2), P((18 + w_) / 2, 13)], outline=color, width=lw)
        elif kind == "txt":
            d.rectangle([P(1, 0), P(15, 15)], outline=color, width=lw)
            for i, wd in enumerate((9, 6, 8)):
                d.line([P(4, 4 + i * 3.5), P(4 + wd, 4 + i * 3.5)], fill=color, width=max(1, S(1.5)))
        elif kind == "ad":
            d.ellipse([P(0, 4), P(10, 11)], outline=color, width=lw)          # oog
            d.ellipse([P(3.5, 6), P(6.5, 9)], fill=color)
            d.arc([P(8, 2), P(15, 13)], 300, 60, fill=color, width=lw)         # geluid
            d.arc([P(10, 0), P(19, 15)], 300, 60, fill=color, width=lw)

    def _badge_width(self, b):
        k = b[0]
        if k == "video":
            return self.width(b[1], 13, 700) + 16 + self.width(b[2], 13, 600) + 14
        if k == "audio":
            extra = (self.width(b[3], 11, 600) + 8) if b[3] else 0
            return 10 + 25 + self.width(b[2], 13, 600) + extra + 12
        if k in ("subs", "langs"):
            return 10 + 25 + (self.width(b[1], 13, 600) + 4 if b[1] else 0) + 8
        if k == "src":
            w = 10 + 22 + (self.width(b[1], 13, 600) if b[1] else -6) + 12
            if len(b) > 3:                                  # signaalsterkte: streepjes (en percentage)
                w += 6 + 22 + (5 + self.width(f"{b[4]}%", 12, 600) if b[4] is not None else -4)
            return w
        if k == "rec":
            return 10 + 16 + self.width("REC", 13, 700) + 12
        if k in ("fps", "away", "age"):
            return self.width(b[1], 13, 700 if k in ("away", "age") else 600) + 20
        if k == "aspect":
            return 10 + 25 + self.width(b[1], 13, 600) + 10
        if k == "txt":
            return 10 + 22 + self.width("TXT", 13, 600) + 10
        if k == "ad":
            return 10 + 25 + self.width("AD", 13, 700) + 10
        return 0

    def draw_badges(self, right, y, badges, h=28):
        """Badges rechts uitgelijnd tekenen; geeft de linkerrand terug."""
        bx = right
        for b in reversed(badges):
            bw = self._badge_width(b)
            if not bw:
                continue
            bx -= bw
            k = b[0]
            mid = y + h / 2
            if k == "video":
                lw = self.width(b[1], 13, 700) + 16
                self.rect(bx, y, bw, h, TEXT, r=6)
                self.rect(bx + lw, y + 2, bw - lw - 2, h - 4, PANEL[:3] + (255,), r=5)
                self.text(bx + lw / 2, mid, b[1], 13, 700, PANEL[:3] + (255,), anchor="mm")
                self.text(bx + lw + (bw - lw) / 2 - 1, mid, b[2], 13, 600, TEXT, anchor="mm")
            elif k == "fps":
                self.outline(bx, y, bw, h, r=6, color=BORDER)
                self.text(bx + bw / 2, mid, b[1], 13, 600, TEXT, anchor="mm")
            elif k == "away":
                self.outline(bx, y, bw, h, r=6, color=self.accent)
                self.text(bx + bw / 2, mid, b[1], 13, 700, self.accent, anchor="mm")
            elif k == "age":                  # leeftijd: wit vlak met donkere cijfers, valt op zonder te schreeuwen
                self.rect(bx, y, bw, h, TEXT, r=6)
                self.text(bx + bw / 2, mid, b[1], 13, 700, PANEL[:3] + (255,), anchor="mm")
            elif k in ("aspect", "txt", "ad"):
                self.outline(bx, y, bw, h, r=6, color=BORDER)
                self._asp_wide = k == "aspect" and b[2] > 1.5
                self._badge_icon(k, bx + 9, mid - 7.5, TEXT)
                label = {"aspect": b[1] if k == "aspect" else "", "txt": "TXT", "ad": "AD"}[k]
                self.text(bx + 10 + (22 if k == "txt" else 25), mid, label, 13, 700 if k == "ad" else 600, TEXT,
                          anchor="lm")
            elif k == "rec":
                self.outline(bx, y, bw, h, r=6, color=REC)
                self._badge_icon("rec", bx + 8, mid - 7.5, REC)
                self.text(bx + 26, mid, "REC", 13, 700, REC, anchor="lm")
            else:
                col = self.accent if k == "src" else TEXT
                if k == "src" and len(b) > 3 and b[3] <= 2:     # matig of zwak signaal: geel of rood
                    col = SIGNAL_WEAK if b[3] == 2 else REC
                self.outline(bx, y, bw, h, r=6, color=col if k == "src" else BORDER)
                icon = {"audio": b[1] if k == "audio" else "", "subs": "subs", "langs": "langs",
                        "src": b[2] if k == "src" else ""}[k]
                self._badge_icon(icon, bx + 9, mid - 7.5, col)
                tx = bx + 10 + (22 if k == "src" else 25)
                label = b[2] if k == "audio" else b[1]
                if label:
                    self.text(tx, mid, label, 13, 600, col, anchor="lm")
                if k == "audio" and b[3]:
                    cx = tx + self.width(label, 13, 600) + 6
                    self.text(cx, mid + 1, b[3], 11, 600, TEXT3, anchor="lm")
                if k == "src" and len(b) > 3:
                    sx = tx + (self.width(label, 13, 600) + 6 if label else 0)
                    self.signal_bars(sx, mid + 7, b[3], col)
                    if b[4] is not None:
                        self.text(sx + 27, mid, f"{b[4]}%", 12, 600, col, anchor="lm")
            bx -= 8
        return bx

    def _ambient_bg(self, color):
        """Zachte kleurgloed op de achtergrond, op basis van hoesje of logo (gecachet)."""
        key = (color, BG, self.W, self.H)
        cache = self.__dict__.setdefault("_ambient", {})
        if key not in cache:
            dark = sum(BG) < 384
            small = Image.new("RGBA", (64, 36), BGA)
            sd = ImageDraw.Draw(small)
            a1, a2 = (110, 60) if dark else (70, 40)
            sd.ellipse([-26, -30, 34, 30], fill=color + (a1,))
            sd.ellipse([36, 14, 90, 60], fill=color + (a2,))
            from PIL import ImageFilter
            small = small.filter(ImageFilter.GaussianBlur(9))
            if len(cache) > 6:
                cache.clear()
            cache[key] = small.resize((self.W, self.H), Image.BICUBIC)
        self.img.alpha_composite(cache[key])

    def _radio_color(self, r):
        key = ("c", r.get("cover"), r.get("uuid"))
        cache = self.__dict__.setdefault("_radiocol", {})
        if key not in cache:
            from .radio import ambient_color
            img = None
            if r.get("cover") and getattr(self, "covers", None):
                img = self.covers.image(r["cover"])
            if img is None and self.icons and r.get("uuid"):
                img = self.icons.get(r["uuid"], 120, 80)
            col = ambient_color(img) if img is not None else None
            if len(cache) > 100:
                cache.clear()
            cache[key] = col or tuple(self.accent[:3])
        return cache[key]

    def draw_radio(self, r, clock):
        self.rect(0, 0, 1280, 720, BGA)
        if not r.get("name"):
            self.text(640, 360, "Geen radiozenders gevonden", 24, 600, TEXT2, anchor="mm")
            return
        col = self._radio_color(r)
        self._ambient_bg(col)
        dark = sum(BG) < 384
        # alles hieronder dekkend tekenen: halfdoorzichtig over de gloed laat het mpv-beeld doorschijnen
        mixc = lambda a, b, t: tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3)) + (255,)  # noqa: E731
        base = mixc(BG, col, 0.18 if dark else 0.12)
        pill = "INTERNETRADIO" if r.get("internet") else "RADIO"
        tw = self.width(pill, 13, 700) + 24
        self.rect(64, 40, tw, 28, col + (255,), r=14)
        lum = (col[0] * 299 + col[1] * 587 + col[2] * 114) / 1000
        self.text(64 + tw / 2, 54, pill, 13, 700, (12, 14, 18, 255) if lum > 140 else (255, 255, 255, 255),
                  anchor="mm")
        if r.get("fav"):
            self.text(64 + tw + 14, 54, "★ favoriet", 13, 600, TEXT2, anchor="lm")
        if clock:
            self.text(1216, 54, clock, 26, 600, anchor="rm")
        # hoesje of zendervlak
        ax, ay, asz = 96, 112, 380
        self.rect(ax + 6, ay + 10, asz, asz, mixc(base, (0, 0, 0), 0.45 if dark else 0.12), r=26)
        cover = None
        if r.get("cover") and getattr(self, "covers", None):
            cover = self.covers.get(r["cover"], self.S(asz))
        if cover is not None:
            mask = Image.new("L", cover.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, cover.width - 1, cover.height - 1],
                                                   radius=self.S(22), fill=255)
            self.img.paste(cover, (self.S(ax), self.S(ay)), mask)
        else:
            self.rect(ax, ay, asz, asz, mixc(col, (0, 0, 0) if dark else (255, 255, 255), 0.55 if dark else 0.6), r=22)
            if not self.logo(r.get("uuid"), ax + 40, ay + 80, asz - 80, asz - 160):
                short = "".join(p[0] for p in r["name"].split()[:3]).upper()
                self.text(ax + asz / 2, ay + asz / 2, short, 90, 700, col + (255,), anchor="mm")
        # rechterkolom
        x, w = 540, 644
        y = 124
        if cover is not None and self.logo(r.get("uuid"), x, y - 4, 96, 44, align="left"):
            nx = x + 112
        else:
            nx = x
        label = (r["num"] + "  ·  " if r["num"] and self.numbers else "") + r["name"]
        self.text(nx, y + 18, label, 20, 600, TEXT2, maxw=x + w - nx, anchor="lm")
        now, nxt, song = r.get("now"), r.get("next"), r.get("song")
        y = 190
        if song:
            self.text(x, y, "NU TE HOREN", 13, 700, col + (255,) if lum > 60 else self.accent)
            n = self.wrap(x, y + 26, song[1], 44, w, 2, 700, TEXT, lh=1.15)
            y += 26 + n * 51 + 6
            self.text(x, y, song[0], 24, 500, TEXT2, maxw=w)
            y += 58
            if not now and r.get("subtitle"):
                self.rect(x, y, w, 1, LINE)
                y += 18
                self.text(x, y, r["subtitle"], 15, 500, TEXT3, maxw=w)
                y += 34
            if now:
                self.rect(x, y, w, 1, LINE)
                y += 18
                self.text(x, y, now["title"], 17, 600, maxw=w - 150)
                self.text(x + w, y, now["time"], 14, 500, TEXT3, anchor="ra")
                self.bar(x, y + 30, w, 4, now["pct"], col + (255,))
                y += 48
        elif now:
            self.text(x, y, "NU OP DE RADIO", 13, 700, col + (255,) if lum > 60 else self.accent)
            n = self.wrap(x, y + 26, now["title"], 44, w, 2, 700, TEXT, lh=1.15)
            y += 26 + n * 51 + 10
            self.text(x, y, now["time"], 17, 500, TEXT2)
            self.bar(x, y + 32, w, 5, now["pct"], col + (255,))
            y += 56
            if r.get("playing"):
                self.text(x, y, r["playing"], 17, 500, TEXT2, maxw=w)
                y += 34
        else:
            if r.get("internet"):
                self.text(x, y, "LIVE  ·  INTERNETRADIO", 13, 700, col + (255,) if lum > 60 else self.accent)
            n = self.wrap(x, y + 26, r["name"], 44, w, 2, 700, TEXT, lh=1.15)
            y += 26 + n * 51 + 10
            if r.get("subtitle"):
                self.text(x, y, r["subtitle"], 16, 500, TEXT3, maxw=w)
                y += 34
            if r.get("playing") and r["playing"] != r.get("dls"):
                self.text(x, y, r["playing"], 18, 500, TEXT2, maxw=w)
                y += 36
        if r.get("dls") and y < 470:
            # radiotekst (DLS/RDS): berichten van de zender zelf, zoals de presentator of een actie
            self.text(x, y + 4, "RADIOTEKST", 10, 700, TEXT3)
            n = self.wrap(x + 92, y, r["dls"], 15, w - 92, 2, 500, TEXT2, lh=1.35)
            y += max(1, n) * 21 + 16
        if nxt and y < 470:
            self.text(x, y, "Straks " + nxt["time"], 15, 600, TEXT2)
            off = self.width("Straks " + nxt["time"], 15, 600) + 12
            self.text(x + off, y, nxt["title"], 15, 400, TEXT3, maxw=w - off)
            y += 32
        hist = r.get("history") or []
        if hist and y < 440:
            y += 8
            self.text(x, y, "EERDER GEDRAAID", 11, 700, TEXT3)
            y += 22
            for tm, txt in hist:
                if y > 486:
                    break
                self.text(x, y, tm, 14, 500, TEXT3)
                self.text(x + 56, y, txt, 14, 400, TEXT2, maxw=w - 56)
                y += 24
        # zenderstrook
        strip = r.get("strip") or []
        if strip and not r.get("list_open"):
            tw_, th_, gap = 128, 72, 14
            sx = (1280 - (len(strip) * tw_ + (len(strip) - 1) * gap)) / 2
            sy = 548
            for i, c in enumerate(strip):
                xx = sx + i * (tw_ + gap)
                if c["cur"]:
                    self.rect(xx - 4, sy - 4, tw_ + 8, th_ + 8, col + (255,), r=16)
                    self.rect(xx, sy, tw_, th_, BGA, r=12)
                else:
                    self.rect(xx, sy, tw_, th_, mixc(base, (0, 0, 0) if dark else (255, 255, 255), 0.3), r=12)
                if not self.logo(c["uuid"], xx + 12, sy + 10, tw_ - 24, th_ - 20):
                    self.text(xx + tw_ / 2, sy + th_ / 2, c["name"], 13, 600, TEXT if c["cur"] else TEXT3,
                              anchor="mm", maxw=tw_ - 16)
        if r.get("list_open"):
            return
        hints = "▲ ▼  zender   ·   OK  lijst   ·   G  radiogids   ·   T  naar tv"
        if r.get("internet"):
            hints = "▲ ▼  volgende zender   ·   OK  alle zenders   ·   ● groen  favoriet   ·   T  naar tv"
        elif r.get("source"):
            hints += "   ·   via " + r["source"]
        self.text(640, 676, hints, 13, 400, TEXT3, anchor="mm")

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
            acc = (self.logo_accent(row.get("uuid")) or self.accent) if sel else self.accent
            if sel:
                self.rect(0, y, 460, 66, ROW_SEL)
                self.rect(0, y, 4, 66, acc)
            tx = 28
            if self.numbers:
                self.text(28, y + 33, row["num"], 18, 700, acc if sel else TEXT3, anchor="lm")
                tx = 28 + numw
            if any_logo:
                self.logo_or_badge(row.get("uuid"), row["name"], tx, y + 13, 58, 40)
                tx += 72
            name = ("★ " if row.get("fav") else "") + row["name"]
            self.text(tx, y + 10, name, 17, 600, maxw=360 - tx)
            self.text(432, y + 12, row.get("time", ""), 13, 400, TEXT3, anchor="ra")
            self.text(tx, y + 33, row.get("now", ""), 14, 400, TEXT2, maxw=432 - tx)
            if row.get("pct") is not None:
                self.bar(tx, y + 56, 432 - tx, 3, row["pct"], acc if sel else None)
            y += 68
        if not ls["rows"]:
            self.text(28, 130, ls.get("empty", "Geen zenders in deze lijst"), 16, 400, TEXT2)
        self.text(28, 720 - 36, "▲ ▼ kiezen · OK kijken · ◀ ▶ lijst · F favoriet", 13, 400, TEXT3)
        det = ls.get("detail")
        if det and not ls.get("radio"):
            x, w, h = 1280 - 48 - 520, 520, 138
            y = 720 - 40 - h
            self.rect(x, y, w, h, PANEL, r=16)
            sel_row = next((r for r in ls["rows"] if r.get("sel")), {})
            self.text(x + 24, y + 22, det["label"].upper(), 13, 600,
                      self.logo_accent(sel_row.get("uuid")) or self.accent, maxw=w - 48)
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
        # secties: zoveel als past (ruimte 128..656), met kleinere regels als het er veel zijn,
        # en meeschuiven als het er echt te veel worden
        secs = st["sections"]
        room = 528
        rh = max(38, min(56, room // max(1, len(secs))))
        fit = room // rh
        first = 0
        if len(secs) > fit:
            first = min(max(0, st["sec"] - fit // 2), len(secs) - fit)
        fs = 18 if rh >= 50 else 16
        y = 128
        for i in range(first, min(len(secs), first + fit)):
            name = secs[i]
            sel = i == st["sec"]
            if sel:
                self.rect(48, y, 300, rh - 6, ROW_SEL if st["focus"] == "sections" else CHIP, r=10)
                if st["focus"] == "sections":
                    self.rect(48, y, 4, rh - 6, self.accent)
            self.text(72, y + (rh - 6) / 2, name, fs, 600 if sel else 500,
                      TEXT if sel else TEXT2, anchor="lm")
            y += rh
        if first > 0:
            self.text(198, 118, "▲", 11, 600, TEXT3, anchor="mm")
        if first + fit < len(secs):
            self.text(198, 128 + fit * rh + 2, "▼", 11, 600, TEXT3, anchor="mm")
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

    def draw_toast(self, t, up=False):
        w, h = 620, 76
        x, y = (1280 - w) / 2, 720 - 48 - h
        if up:                                  # tijdbalk in beeld: melding erboven, niet eroverheen
            y = 720 - 40 - 110 - 16 - h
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
        if su["first"] and su["step"] in ("lang", "scan", "restore"):
            self.text(80, y, "Welkom", 40, 700)
            self.text(80, y + 56, "We koppelen Wysevision aan je tvheadend-server. Daarna kun je meteen kijken.",
                      17, 400, TEXT2, maxw=1100)
            y += 110
        self.text(80, y, su["title"], 26, 700)
        self.text(80, y + 38, su["text"], 16, 400, TEXT2, maxw=1100)
        y += 82
        if su["step"] in ("scan", "room", "lang", "restore"):
            if not su["items"]:
                # wachtanimatie: drie puntjes
                phase = int(__import__("time").time() * 3) % 3
                for i in range(3):
                    col = self.accent if i == phase else BORDER
                    self.d.ellipse([self.S(80 + i * 26), self.S(y + 8), self.S(94 + i * 26), self.S(y + 22)], fill=col)
            items = su["items"]
            fit = max(3, int((650 - y) // 66))
            first = 0
            if len(items) > fit:                     # lange lijst: meeschuiven met de selectie
                first = min(max(0, su["sel"] - fit // 2), len(items) - fit)
                if first > 0:
                    self.text(440, y - 12, "▲", 12, 400, TEXT3, anchor="mm")
                if first + fit < len(items):
                    self.text(440, y + fit * 66 - 2, "▼", 12, 400, TEXT3, anchor="mm")
            for i, it in list(enumerate(items))[first:first + fit]:
                sel = i == su["sel"]
                self.rect(80, y, 720, 58, ROW_SEL if sel else CHIP, r=12)
                if sel:
                    self.rect(80, y, 4, 58, self.accent)
                self.text(104, y + 29, it["label"], 18, 600, anchor="lm", maxw=400)
                if it["sub"]:
                    self.text(780, y + 29, it["sub"], 14, 500, self.accent if sel else TEXT3, anchor="rm", maxw=280)
                y += 66
            hints = "▲ ▼  kiezen   ·   OK  " + ("verbinden" if su["step"] == "scan" else "bevestigen")
        else:
            self.rect(80, y, 720, 60, CHIP, r=12)
            self.outline(80, y, 720, 60, r=12, color=self.accent, width=2)
            self.text(102, y + 30, su["input"], 22, 600, anchor="lm", maxw=660)
            cx = 102 + min(660, self.width(su["input"], 22, 600)) + 3
            self.rect(cx, y + 15, 2, 30, self.accent)
            y += 84
            kh = 48 if len(su["keyboard"]) <= 5 else 42          # met speciale tekens één rij extra
            y = self.draw_keys(80, y, su["keyboard"], su["kx"], su["ky"], 64, kh, 8,
                               labels={"⇧": "Aa", "#+=": "#+=", "ABC": "abc", "SPATIE": "spatie", "WIS": "wis",
                                       "KLAAR": "klaar"},
                               active=("⇧",) if su.get("shift") else ())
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
            for a, b in sb.get("ads") or []:              # reclameblokken (als de server ze kent)
                a, b = max(0.0, min(1.0, a)), max(0.0, min(1.0, b))
                self.rect(bx + bw * a, y + 60, max(3, bw * (b - a)), 12, WARN, r=3)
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
        cards = h.get("house") or []
        warn = h.get("warn")
        tw, th, gap = 254, (142 if cards else 170), 22
        ty = 200 if cards else 220
        if warn and cards:                             # weerwaarschuwing én andere kamers: iets compacter
            th, ty = 124, 190
        x0 = (1280 - (4 * tw + 3 * gap)) / 2
        for i, (label, icon) in enumerate(zip(h["tiles"], h["icons"])):
            x = x0 + (i % 4) * (tw + gap)
            y = ty + (i // 4) * (th + gap)
            sel = i == h["sel"]
            self.rect(x, y, tw, th, ROW_SEL if sel else CHIP, r=18)
            if sel:
                self.outline(x, y, tw, th, r=18, color=self.accent, width=3)
            self._icon(icon, x + tw / 2, y + th * 0.39, self.accent if sel else TEXT2)
            self.text(x + tw / 2, y + th * 0.78, label, 18, 600, TEXT if sel else TEXT2, anchor="mm")
        if cards:                                      # in de andere kamers
            sy = ty + 2 * th + gap + 34
            self.text(x0, sy - 20, "In huis", 13, 700, TEXT3)
            cw, ch_ = tw, 84
            for i, c in enumerate(cards[:4]):
                x = x0 + i * (tw + gap)
                sel = h["sel"] == 8 + i
                self.rect(x, sy, cw, ch_, ROW_SEL if sel else CHIP, r=12)
                if sel:
                    self.outline(x, sy, cw, ch_, r=12, color=self.accent, width=3)
                dot = self.accent if c["kind"] in ("tv", "rec", "youtube", "twitch") else TEXT3
                self.d.ellipse([self.S(x + 16), self.S(sy + 17), self.S(x + 24), self.S(sy + 25)], fill=dot)
                self.text(x + 32, sy + 21, c["room"], 14, 700, TEXT if sel else TEXT2, anchor="lm", maxw=cw - 46)
                self.text(x + 16, sy + 46, c["line"], 13, 600, TEXT2 if sel else TEXT3, anchor="lm", maxw=cw - 30)
                if c["sub"]:
                    self.text(x + 16, sy + 66, c["sub"], 12, 400, TEXT3, anchor="lm", maxw=cw - 30)
        if warn:
            wy = (ty + 2 * th + gap + 34 + 84 + 14) if cards else (ty + 2 * th + gap + 22)
            self.draw_home_warn(warn, x0, wy, 4 * tw + 3 * gap, 56, h["sel"] == 99)
        hint = "◀ ▶ ▲ ▼  kiezen   ·   OK  openen   ·   Terug  sluiten"
        if h["sel"] == 99:
            hint = "OK  alle waarschuwingen   ·   ▲  terug naar de tegels   ·   Terug  sluiten"
        elif h["sel"] >= 8:
            hint = "OK  meekijken   ·   ◀ ▶  andere kamer   ·   Terug  sluiten"
        self.text(96, 694 if cards else 680, hint, 14, 400, TEXT3)
        self.text(1184, 694 if cards else 680, h.get("version", ""), 13, 400, TEXT3, anchor="ra")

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
        self.rect(64, 110, 454, 56, CHIP, r=12)
        self.outline(64, 110, 454, 56, r=12, color=self.accent if sr["focus"] == "kbd" else LINE, width=2)
        self.text(84, 138, sr["text"], 22, 600, TEXT, anchor="lm", maxw=390)
        cx = 84 + min(390, self.width(sr["text"], 22, 600)) + 3
        if sr["focus"] == "kbd":
            self.rect(cx, 124, 2, 28, self.accent)
        # toetsenbord
        self.draw_keys(64, 190, sr["keyboard"], sr["kx"], sr["ky"], 40, 50, 6, focus=sr["focus"] == "kbd",
                       labels={" ": "spatie", "WIS": "wis", "▸": "lijst →", "⌫": "←"})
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

    def draw_keys(self, x, y, rows, kx, ky, kw, kh, gap, focus=True, labels=None, active=()):
        """Schermtoetsenbord; lettertoetsen even breed, kortere rijen in het midden."""
        from .keyboards import spans
        u = kw + gap
        labels = labels or {}
        for ry, (row, sp) in enumerate(zip(rows, spans(rows))):
            yy = y + ry * (kh + gap)
            for rx, (key, (a, b)) in enumerate(zip(row, sp)):
                xx, wdt = x + a * u, (b - a) * u - gap
                sel = focus and rx == min(kx, len(row) - 1) and ry == ky
                bg = self.accent if sel else (ROW_SEL if key in active else CELL)
                self.rect(xx, yy, wdt, kh, bg, r=10)
                label = labels.get(key, key)
                single = len(label) == 1
                self.text(xx + wdt / 2, yy + kh / 2, label, 18 if single else 14, 700 if single else 600,
                          ON_ACCENT if sel else TEXT, anchor="mm")
        return y + len(rows) * (kh + gap)

    def _signal(self, x, y, pct, color):
        """Vier oplopende streepjes voor de signaalsterkte."""
        bars = 1 + (pct >= 35) + (pct >= 55) + (pct >= 75)
        for i in range(4):
            h = 6 + i * 5
            self.rect(x + i * 8, y + 22 - h, 5, h, color if i < bars else LINE, r=2)

    def draw_wifi(self, wf, clock):
        self.rect(0, 0, 1280, 720, BGA)
        if clock:
            self.text(1200, 64, clock, 22, 600, TEXT2, anchor="ra")
        x, w = 80, 760
        if wf["step"] == "pass":
            self.text(x, 60, "Wachtwoord", 34, 700)
            self.text(x, 112, "voor " + wf["ssid"], 18, 500, TEXT2, maxw=1000)
            self.rect(x, 150, 720, 60, CHIP, r=12)
            self.outline(x, 150, 720, 60, r=12, color=self.accent, width=2)
            self.text(x + 22, 180, wf["text"] or "", 22, 600, anchor="lm", maxw=660)
            cx = x + 22 + min(660, self.width(wf["text"], 22, 600)) + 3
            self.rect(cx, 165, 2, 30, self.accent)
            self.draw_keys(x, 234, wf["keyboard"], wf["kx"], wf["ky"], 64, 50, 8,
                           labels={"⇧": "Aa", "#+=": "#+=", "ABC": "abc", "SPATIE": "spatie", "WIS": "wis",
                                   "VERBIND": "verbinden"},
                           active=("⇧",) if wf.get("shift") else ())
            if wf["msg"]:
                self.text(x, 600, wf["msg"], 17, 600, self.accent if wf["busy"] else WARN, maxw=1100)
            self.text(x, 680, "Pijltjes en OK om te typen, of typ op een toetsenbord   ·   Terug  andere netwerken",
                      14, 400, TEXT3)
            return
        self.text(x, 60, "Wifi", 34, 700)
        if wf.get("status"):
            self.text(x, 112, "Nu: " + wf["status"], 17, 500, TEXT2, maxw=1000)
        y = 160
        for row in wf.get("rows", []):
            sel = row["sel"]
            self.rect(x, y, w, 58, ROW_SEL if sel else CHIP, r=12)
            if sel:
                self.rect(x, y, 4, 58, self.accent)
            lx = x + 24
            if row["signal"] is not None:
                self._signal(lx, y + 17, row["signal"], self.accent if row.get("in_use") or sel else TEXT2)
                lx += 50
            label = ("🔒 " if False else "") + row["label"]
            self.text(lx, y + 29, label, 18, 600 if sel or row.get("in_use") else 500, anchor="lm", maxw=420)
            right = x + w - 24
            if row.get("lock"):
                # slotje
                self.rect(right - 14, y + 25, 14, 13, TEXT3, r=2)
                self.d.arc([self.S(right - 12), self.S(y + 18), self.S(right - 2), self.S(y + 32)], 180, 360,
                           fill=TEXT3, width=max(1, self.S(2)))
                right -= 28
            if row.get("band"):
                self.text(right, y + 29, row["band"], 13, 500, TEXT3, anchor="rm")
                right -= self.width(row["band"], 13, 500) + 18
            if row["sub"]:
                self.text(right, y + 29, row["sub"], 14, 600, self.accent if row.get("in_use") else TEXT2,
                          anchor="rm")
            y += 66
        if wf["msg"]:
            self.text(x, 640, wf["msg"], 16, 600, self.accent if wf["busy"] else WARN, maxw=1100)
        self.text(x, 684, wf.get("hint", ""), 14, 400, TEXT3)

    def draw_tslogin(self, v):
        self.rect(0, 0, 1280, 720, BG + (235,))
        w, h = 900, 470
        x, y = (1280 - w) / 2, (720 - h) / 2
        self.rect(x, y, w, h, BGA, r=20)
        self.outline(x, y, w, h, r=20, color=BORDER)
        self.text(x + 44, y + 40, "Onderweg kijken: koppelen met Tailscale", 26, 700)
        qs = 300
        qx, qy = x + w - 44 - qs, y + 110
        qr = getattr(self, "ts_qr", None) if v["qr"] else None
        if qr is not None:
            img = qr.resize((self.S(qs), self.S(qs)), Image.NEAREST)
            self.img.paste(img, (self.S(qx), self.S(qy)))
        else:
            self.rect(qx, qy, qs, qs, CHIP, r=12)
            self.text(qx + qs / 2, qy + qs / 2, "even geduld…" if not v["url"] else "QR niet beschikbaar",
                      16, 500, TEXT2, anchor="mm")
        tx, tw = x + 44, w - qs - 44 * 3
        steps = ["Scan de code met de camera van je telefoon.",
                 "Log in bij Tailscale, of maak een gratis account.",
                 "Keur dit apparaat goed. De rest gaat vanzelf.",
                 "Gebruik hetzelfde account op je tvheadend-server."]
        yy = y + 112
        for i, step in enumerate(steps, 1):
            self.rect(tx, yy, 30, 30, self.accent, r=15)
            self.text(tx + 15, yy + 15, str(i), 15, 700, ON_ACCENT, anchor="mm")
            for n, line in enumerate(self._wrap_lines(step, 17, tw - 46, 2)):
                self.text(tx + 46, yy + 4 + n * 22, line, 17, 500)
            yy += 66
        if v["url"]:
            self.text(tx, y + h - 96, "Of open op een computer:", 13, 500, TEXT3)
            self.text(tx, y + h - 76, v["url"], 14, 600, TEXT2, maxw=tw)
        self.text(x + 44, y + h - 40, v["msg"], 16, 600, self.accent, maxw=w - 400)
        self.text(x + w - 44, y + h - 40, "OK  klaar" if v["done"] else "Terug  annuleren", 14, 400, TEXT3,
                  anchor="ra")

    NOTICE_KINDS = {
        "rec": ("OPNAME GESTART", "rec"), "done": ("OPNAME KLAAR", "ok"), "series": ("NIEUWE AFLEVERING", "ok"),
        "warn": ("OPNAME KLAAR · MET HAPERINGEN", "warn"), "fail": ("OPNAME MISLUKT", "rec"),
        "disk": ("SCHIJFRUIMTE", "warn"), "server": ("SERVER", "warn"), "server-ok": ("SERVER", "ok"),
        "spotify": ("SPOTIFY", "ok"), "airplay": ("AIRPLAY", "ok"), "signal": ("SIGNAAL", "warn"), "sound": ("GELUID", "ok"), "twitch": ("TWITCH · LIVE", "ok"), "ntfy": ("MELDING", "ok"),
    }

    def _notice_glyph(self, kind, cx, cy, col, scale=1.0):
        d, S = self.d, self.S
        P = lambda a, b: (S(cx + a * scale), S(cy + b * scale))  # noqa: E731
        lw = max(1, S(2.5 * scale))
        if kind == "ntfy":                                                  # belletje
            d.pieslice([P(-7, -8), P(7, 6)], 180, 360, fill=col)
            d.rectangle([P(-7, -1), P(7, 4)], fill=col)
            d.rounded_rectangle([P(-9, 3), P(9, 6)], radius=S(1.5 * scale), fill=col)
            d.ellipse([P(-2.5, 6), P(2.5, 10)], fill=col)
            return
        if kind == "rec":
            d.ellipse([P(-6, -6), P(6, 6)], fill=col)
        elif kind in ("done", "server-ok"):
            d.line([P(-6, 0), P(-2, 5), P(7, -5)], fill=col, width=lw, joint="curve")
        elif kind == "fail":
            d.line([P(-5, -5), P(5, 5)], fill=col, width=lw)
            d.line([P(-5, 5), P(5, -5)], fill=col, width=lw)
        elif kind == "series":
            for i, dy in enumerate((-5, 0, 5)):
                d.rounded_rectangle([P(-7 + i * 2, dy - 1.5), P(7, dy + 1.5)], radius=S(1), fill=col)
        elif kind == "disk":
            d.rounded_rectangle([P(-8, -5), P(8, 5)], radius=S(2), outline=col, width=lw)
            d.ellipse([P(2.5, -1.5), P(5.5, 1.5)], fill=col)
        elif kind == "server":
            d.rounded_rectangle([P(-7, -4), P(7, 4)], radius=S(2), outline=col, width=lw)
            d.line([P(-8, 8), P(8, -8)], fill=col, width=lw)
        elif kind == "twitch":
            d.rounded_rectangle([P(-8, -6), P(8, 6)], radius=S(2), outline=col, width=lw)
            d.polygon([P(-2, -3), P(-2, 3), P(3, 0)], fill=col)
        elif kind == "airplay":
            for r in (5, 9):
                d.arc([P(-r, -r - 2), P(r, r - 2)], 200, 340, fill=col, width=lw)
            d.polygon([P(0, 1), P(6, 8), P(-6, 8)], fill=col)
        elif kind == "sound":
            d.rectangle([P(-9, -3), P(-4, 3)], fill=col)
            d.polygon([P(-4, -3), P(2, -9), P(2, 9), P(-4, 3)], fill=col)
            d.arc([P(0, -6), P(10, 6)], 300, 60, fill=col, width=lw)
        elif kind == "signal":
            for i in range(4):
                bh = 4 + i * 4
                d.rounded_rectangle([P(-9 + i * 5, 8 - bh), P(-6 + i * 5, 8)], radius=S(1),
                                    fill=col if i < 2 else None, outline=col, width=max(1, S(1)))
        elif kind == "spotify":
            for r in (3, 7, 11):
                d.arc([P(-6 - r, -r), P(-6 + r, r)], 300, 60, fill=col, width=lw)
        else:
            d.polygon([P(0, -7), P(7, 6), P(-7, 6)], outline=col, width=lw)
            d.line([P(0, -2), P(0, 2)], fill=col, width=lw)

    def _thumb(self, pic, x, y, w, h, r):
        """Plaatje bijgesneden tot het vak vult, met ronde hoeken."""
        W, H = self.S(w), self.S(h)
        sc = max(W / pic.width, H / pic.height)
        im = pic.resize((max(1, int(pic.width * sc)), max(1, int(pic.height * sc))), Image.LANCZOS)
        left, top = (im.width - W) // 2, (im.height - H) // 2
        im = im.crop((left, top, left + W, top + H))
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], radius=self.S(r), fill=255)
        self.img.paste(im, (self.S(x), self.S(y)), mask)

    def draw_ntfy(self, n):
        """Grote melding (prioriteit 4 en 5): bovenin het midden, blijft staan tot OK of Terug."""
        pic = (getattr(self, "ntfy_imgs", None) or {}).get(n["id"])
        urgent = n["prio"] >= 5
        col = REC if urgent else self.accent
        solid = lambda c, t: tuple(int(BG[i] * (1 - t) + c[i] * t) for i in range(3)) + (255,)  # noqa: E731
        w = 900 if pic is not None else 720
        x = (1280 - w) // 2
        pad = 30
        iw, ih = (300, 225) if pic is not None else (0, 0)
        tw = w - 2 * pad - (iw + 26 if pic is not None else 0)
        lines = self.wrap_lines(n["text"], 17, tw, 5) if n["text"] else []
        h = max(pad + 30 + 44 + len(lines) * 26 + 58 + pad - 10, ih + 2 * pad if pic is not None else 0)
        y = 72
        self.rect(0, 0, 1280, 720, (0, 0, 0, 90))
        self.rect(x, y + 6, w, h, (0, 0, 0, 90), r=26)
        self.rect(x, y, w, h, solid(col, 0.12), r=26)
        tx = x + pad + 6
        self.d.ellipse([self.S(tx), self.S(y + pad - 2), self.S(tx + 28), self.S(y + pad + 26)], fill=col)
        self._notice_glyph("ntfy", tx + 14, y + pad + 11, (255, 255, 255, 255) if urgent else ON_ACCENT, 0.95)
        label = ("DRINGEND" if urgent else "MELDING") + (f" · {n['topic'].upper()}" if n["topic"] else "")
        self.text(tx + 40, y + pad + 4, label, 13, 700, col, maxw=tw - 90)
        self.text(x + w - pad - (iw + 26 if pic is not None else 0), y + pad + 4, n["at"], 13, 500, TEXT3,
                  anchor="ra")
        self.text(tx, y + pad + 40, n["title"], 28, 700, maxw=tw)
        if lines:
            self.wrap(tx, y + pad + 84, n["text"], 17, tw, 5, lh=26 / 17)
        hint = ("OK  live beeld" if n["playable"] else "OK  link openen") if n["link"] else "OK  sluiten"
        hint += "   ·   Terug  sluiten"
        if n["more"]:
            hint += f"   ·   nog {n['more']}"
        self.text(tx, y + h - pad - 6, hint, 14, 500, TEXT3, maxw=tw)
        if pic is not None:
            self._thumb(pic, x + w - pad - iw, y + pad, iw, ih, 16)
        return y + h

    def draw_notices(self, notes, top=104):
        w, h, gap = 470, 96, 12
        x, y = 1280 - 48 - w, top
        for kind, title, sub, at, uuid, *rest in notes:
            extra = dict(rest[0]) if rest else {}
            label, tone = self.NOTICE_KINDS.get(kind, ("MELDING", "ok"))
            col = {"rec": REC, "warn": WARN}.get(tone, self.accent)
            solid = lambda c, t: tuple(int(BG[i] * (1 - t) + c[i] * t) for i in range(3)) + (255,)  # noqa: E731
            # kaart met schaduw en gekleurde rand links
            self.rect(x, y + 4, w, h, (0, 0, 0, 55), r=20)
            self.rect(x, y, w, h, solid(col, 0.10), r=20)
            # tegel: zenderlogo met klein statusrondje, of een groot statusicoon
            tx, ty, ts = x + 22, y + 18, 60
            pic = (getattr(self, "ntfy_imgs", None) or {}).get(extra.get("img")) if extra.get("img") else None
            if pic is not None:
                self._thumb(pic, tx, ty, ts, ts, 14)
            elif uuid and self.icons and self.icons.get(uuid, 52, 40) is not None:
                self.rect(tx, ty, ts, ts, solid(col, 0.20), r=14)
                self.logo(uuid, tx + 6, ty + 10, ts - 12, ts - 20)
                bx, by = tx + ts - 4, ty + ts - 4
                self.d.ellipse([self.S(bx - 13), self.S(by - 13), self.S(bx + 13), self.S(by + 13)],
                               fill=solid(col, 0.10))
                self.d.ellipse([self.S(bx - 10), self.S(by - 10), self.S(bx + 10), self.S(by + 10)], fill=col)
                self._notice_glyph(kind, bx, by, ON_ACCENT if tone == "ok" else (255, 255, 255, 255), 0.7)
            else:
                self.rect(tx, ty, ts, ts, col, r=14)
                self._notice_glyph(kind, tx + ts / 2, ty + ts / 2, ON_ACCENT if tone == "ok" else (255, 255, 255, 255),
                                   1.4)
            cx = tx + ts + 18
            mw = x + w - 22 - cx
            dark = sum(BG) < 384
            lcol = col if dark else tuple(int(col[i] * 0.7 + TEXT[i] * 0.3) for i in range(3)) + (255,)
            self.text(cx, y + 17, label, 11, 700, lcol, maxw=mw - 50)
            self.text(x + w - 22, y + 17, at, 12, 500, TEXT3, anchor="ra")
            self.text(cx, y + 34, title, 19, 700, maxw=mw)
            if sub:
                self.text(cx, y + 64, sub, 14, 400, TEXT2, maxw=mw)
            y += h + gap

    def _qm_icon(self, key, cx, cy, col, bg=None):
        d, S = self.d, self.S
        P = lambda a, b: (S(cx + a), S(cy + b))  # noqa: E731
        lw = max(1, S(2))
        if key == "audio":
            d.rectangle([P(-8, -3), P(-4, 3)], fill=col)
            d.polygon([P(-4, -3), P(1, -8), P(1, 8), P(-4, 3)], fill=col)
            d.arc([P(0, -6), P(8, 6)], 300, 60, fill=col, width=lw)
        elif key == "subs":
            d.rounded_rectangle([P(-10, -7), P(10, 7)], radius=S(3), outline=col, width=lw)
            d.line([P(-5, 0), P(1, 0)], fill=col, width=lw)
            d.line([P(-5, 3.5), P(5, 3.5)], fill=col, width=lw)
        elif key == "aspect":
            d.rectangle([P(-10, -6), P(10, 6)], outline=col, width=lw)
            d.line([P(-6, -2), P(-6, 2)], fill=col, width=lw)
            d.line([P(6, -2), P(6, 2)], fill=col, width=lw)
        elif key == "sleep":
            d.ellipse([P(-8, -8), P(8, 8)], fill=col)                       # maantje
            d.ellipse([P(-3, -12), P(11, 2)], fill=bg or BG + (255,))
        elif key == "rec":
            d.ellipse([P(-7, -7), P(7, 7)], fill=REC)
        elif key == "output":
            d.rectangle([P(-9, -3), P(-4, 3)], fill=col)
            d.polygon([P(-4, -3), P(2, -8), P(2, 8), P(-4, 3)], fill=col)
            d.rounded_rectangle([P(5, -4), P(11, 4)], radius=S(1), outline=col, width=max(1, S(2)))
        elif key == "signal":
            for i in range(4):
                bh = 5 + i * 4
                d.rounded_rectangle([P(-8 + i * 5, 8 - bh), P(-5 + i * 5, 8)], radius=S(1), fill=col)
        elif key == "fav":
            pts = []
            for k in range(10):
                r = 9 if k % 2 == 0 else 4
                a = -math.pi / 2 + k * math.pi / 5
                pts.append(P(r * math.cos(a), r * math.sin(a)))
            d.polygon(pts, fill=col)

    def draw_quick(self, q):
        w = 470
        x = 1280 - w
        for i in range(16):                       # zachte schaduw naar links
            self.rect(x - 64 + i * 4, 0, 4, 720, (0, 0, 0, int(8 + i * 7)))
        self.rect(x, 0, w, 720, BG + (248,))
        if self.logo(q.get("uuid"), x + 36, 44, 96, 44, align="left"):
            tx = x + 146
        else:
            tx = x + 36
        self.text(tx, 50, q["name"], 15, 600, TEXT2, maxw=x + w - 36 - tx)
        if q.get("now"):
            self.text(tx, 70, q["now"], 15, 400, TEXT3, maxw=x + w - 36 - tx)
        self.text(x + 36, 116, "Opties", 30, 700)
        n = len(q["rows"])
        y, h = 172, (66 if n <= 6 else 58 if n == 7 else 50)
        oy = (h - 66) / 2
        sel_row = None
        for r in q["rows"]:
            s = r["sel"]
            if s:
                sel_row = r
                self.rect(x + 20, y, w - 40, h, ROW_SEL, r=14)
                self.outline(x + 20, y, w - 40, h, r=14, color=self.accent, width=2)
            col = self.accent if s else TEXT3
            if r["key"] == "fav" and r["fav"]:
                col = self.accent
            self._qm_icon(r["key"], x + 52, y + h / 2, col, ROW_SEL if s else BG + (255,))
            self.text(x + 80, y + 14 + oy, r["label"], 13, 500, TEXT3)
            vw = min(250, self.width(r["value"], 18, 700))
            self.text(x + 80, y + 34 + oy, r["value"], 18, 700 if s else 600, TEXT if s else TEXT2, maxw=250)
            if r["hint"]:
                self.text(x + 80 + vw + 12, y + 37 + oy, r["hint"], 12, 400, TEXT3, maxw=w - 150 - vw)
            if s and len(r["choices"]) > 1:
                for side in (-1, 1):
                    ax = x + w - 48 + (side + 1) * 7 - 7
                    pts = [(ax + 5 * side, y + h / 2), (ax - 3 * side, y + h / 2 - 7), (ax - 3 * side, y + h / 2 + 7)]
                    self.d.polygon([(self.S(a), self.S(b)) for a, b in pts], fill=self.accent)
            y += h + (8 if h == 66 else 6 if h == 58 else 5)
        self.rect(x + 36, y + 6, w - 72, 1, LINE)
        if sel_row and len(sel_row["choices"]) > 1:
            cx, cy = x + 36, y + 24
            for i, c in enumerate(sel_row["choices"]):
                cw = min(200, self.width(c, 14, 600) + 28)
                if cx + cw > x + w - 30:            # past niet meer op deze regel
                    cx, cy = x + 36, cy + 42
                    if cy > 640:
                        break
                cur = i == sel_row["ci"]
                self.rect(cx, cy, cw, 34, self.accent if cur else CHIP, r=17)
                self.text(cx + cw / 2, cy + 17, c, 14, 600, ON_ACCENT if cur else TEXT2, anchor="mm", maxw=cw - 16)
                cx += cw + 8
        elif sel_row and sel_row["key"] in ("rec", "fav", "signal"):
            msg = {"rec": "OK om op te nemen" if not sel_row["rec_on"] else "Dit programma wordt al opgenomen",
                   "fav": "OK om weg te halen uit favorieten" if sel_row["fav"] else "OK om toe te voegen",
                   "signal": "OK om sterkte, kwaliteit en fouten te zien"}
            self.text(x + 36, y + 32, msg[sel_row["key"]], 14, 500, TEXT2)
        self.text(x + 36, 684, "▲ ▼  kiezen   ·   ◀ ▶  wisselen   ·   Opties / Terug  sluiten", 13, 400, TEXT3)

    def draw_evpop(self, p):
        # dimmen bovenop het scherm eronder (rect zou de pixels vervangen in plaats van mengen)
        self.img.alpha_composite(Image.new("RGBA", self.img.size, (0, 0, 0, 150)))
        w, rowh = 600, 66
        h = 150 + rowh * len(p["items"]) + 52
        x, y = (1280 - w) / 2, (720 - h) / 2
        self.rect(x, y, w, h, BGA, r=22)
        self.outline(x, y, w, h, r=22, color=BORDER)
        tx = x + 32
        if self.logo(p.get("uuid"), x + 32, y + 30, 96, 44, align="left"):
            tx = x + 144
        if p.get("live"):
            self.rect(x + w - 92, y + 34, 60, 24, REC, r=12)
            self.text(x + w - 62, y + 46, "NU", 12, 700, ON_ACCENT, anchor="mm")
        self.text(tx, y + 36, p["title"], 24, 700, maxw=x + w - (130 if p.get("live") else 40) - tx)
        self.text(tx, y + 72, p["sub"], 15, 500, TEXT2, maxw=x + w - 40 - tx)
        self.rect(x + 32, y + 110, w - 64, 1, LINE)
        yy = y + 126
        for it in p["items"]:
            sel = it["sel"]
            self.rect(x + 18, yy, w - 36, rowh - 8, ROW_SEL if sel else BGA, r=14)
            if sel:
                self.outline(x + 18, yy, w - 36, rowh - 8, r=14, color=self.accent, width=2)
            dot = REC if it["key"] in ("rec", "series") else self.accent
            cy = yy + (rowh - 8) / 2
            if it["key"] in ("rec", "series", "remind", "watch", "info"):
                r = 6
                fill = dot if (sel or it["on"]) else TEXT3
                if it["key"] == "info":
                    self.text(x + 48, cy, "i", 16, 700, fill, anchor="mm")
                elif it["key"] == "watch":
                    pts = [(x + 44, cy - 7), (x + 44, cy + 7), (x + 55, cy)]
                    self.d.polygon([(self.S(a), self.S(b)) for a, b in pts], fill=fill)
                elif it["key"] == "remind":
                    self.d.ellipse([self.S(x + 42), self.S(cy - 7), self.S(x + 56), self.S(cy + 7)],
                                   outline=fill, width=max(1, int(self.S(2))))
                    self.rect(x + 48, cy - 4, 2, 5, fill)
                else:
                    self.d.ellipse([self.S(x + 49 - r), self.S(cy - r), self.S(x + 49 + r), self.S(cy + r)], fill=fill)
                    if it["key"] == "series":
                        self.d.ellipse([self.S(x + 49 + r - 1), self.S(cy - r), self.S(x + 49 + 3 * r - 1),
                                        self.S(cy + r)], outline=fill, width=max(1, int(self.S(2))))
            self.text(x + 78, yy + 14, it["label"] + ("  ✓" if it["on"] else ""), 18, 700 if sel else 600,
                      TEXT if sel else TEXT2)
            self.text(x + 78, yy + 38, it["desc"], 13, 400, TEXT3, maxw=w - 120)
            yy += rowh
        self.text(x + w / 2, y + h - 30, "▲ ▼  kiezen   ·   OK  uitvoeren   ·   Terug  sluiten", 13, 400,
                  TEXT3, anchor="mm")

    def draw_mrec(self, m):
        w = 520
        x = 1280 - w
        for i in range(16):                       # zachte schaduw naar links
            self.rect(x - 64 + i * 4, 0, 4, 720, (0, 0, 0, int(8 + i * 7)))
        self.rect(x, 0, w, 720, BG + (250,))
        self.d.ellipse([self.S(x + 36), self.S(48), self.S(x + 52), self.S(64)], fill=REC)
        self.text(x + 62, 56, "OPNEMEN", 13, 700, REC, anchor="lm")
        self.text(x + 36, 100, "Handmatig opnemen", 30, 700)
        y, h = 150, 62
        for r in m["rows"]:
            s = r["sel"]
            if r["key"] == "go":
                y += 10
                self.rect(x + 20, y, w - 40, 58, REC if s else CHIP, r=29)
                self.text(x + w / 2, y + 29, "●  " + r["value"], 18, 700, ON_ACCENT if s else TEXT2, anchor="mm")
                y += 58 + 8
                continue
            if s:
                self.rect(x + 20, y, w - 40, h, ROW_SEL, r=14)
                self.outline(x + 20, y, w - 40, h, r=14, color=self.accent, width=2)
            tx = x + 40
            if r["key"] == "chan" and r.get("uuid") and self.logo(r["uuid"], x + 40, y + 12, 76, 38, align="left"):
                tx = x + 130
            self.text(tx, y + 13, r["label"], 13, 500, TEXT3)
            self.text(tx, y + 33, r["value"], 20 if r["key"] in ("start", "stop") else 18,
                      700 if s else 600, TEXT if s else TEXT2, maxw=w - (tx - x) - 120)
            if r["hint"]:
                self.text(x + w - 80, y + h / 2, r["hint"], 13, 500, TEXT3, anchor="rm")
            if s:
                for side in (-1, 1):
                    ax = x + w - 48 + (side + 1) * 7 - 7
                    pts = [(ax + 5 * side, y + h / 2), (ax - 3 * side, y + h / 2 - 7), (ax - 3 * side, y + h / 2 + 7)]
                    self.d.polygon([(self.S(a), self.S(b)) for a, b in pts], fill=self.accent)
            y += h + 8
        y += 14
        self.rect(x + 36, y, w - 72, 1, LINE)
        self.text(x + 36, y + 22, m["summary"], 16, 600, TEXT2)
        if m.get("past"):
            self.text(x + 36, y + 48, "Die tijd is al voorbij", 14, 600, WARN)
        elif m.get("prog"):
            self.text(x + 36, y + 48, "Volgens de gids: " + m["prog"], 14, 400, TEXT3, maxw=w - 72)
        if m.get("hint"):
            self.text(x + 36, 652, m["hint"], 13, 400, TEXT3, maxw=w - 72)
        self.text(x + 36, 684, "▲ ▼  kiezen   ·   ◀ ▶  wijzigen   ·   Terug  annuleren", 13, 400, TEXT3)

    def draw_pinfo(self, p, clock):
        self.rect(0, 0, 1280, 720, BGA)
        self._ambient_bg(self._radio_color({"uuid": p["uuid"]}))     # gloed in de kleur van de zender
        img = (getattr(self, "pi_imgs", None) or {}).get(p["img"]) if p.get("img") else None
        x, w = 96, 700 if img is not None else 1000
        # zender
        if self.logo(p["uuid"], x, 50, 96, 44, align="left"):
            tx = x + 112
        else:
            tx = x
        label = (p["num"] + "  " if p["num"] and self.numbers else "") + p["channel"]
        self.text(tx, 72, label, 17, 600, TEXT2, anchor="lm")
        if clock:
            self.text(1184, 72, clock, 22, 600, TEXT2, anchor="rm")
        # titel
        y = 118
        n = self.wrap(x, y, p["title"], 40, w, 2, 700, TEXT, lh=1.15)
        y += n * 47 + 8
        sub = " · ".join(v for v in (p["episode"], p["subtitle"]) if v)
        if sub:
            self.text(x, y, sub, 19, 500, TEXT2, maxw=w)
            y += 34
        # labels
        cx = x
        for tag in p["tags"]:
            tw = self.width(tag, 13, 600) + 22
            self.rect(cx, y + 2, tw, 26, CHIP, r=13)
            self.text(cx + tw / 2, y + 15, tag, 13, 600, TEXT2, anchor="mm")
            cx += tw + 8
        if p["planned"]:
            tw = self.width("● opname gepland", 13, 600) + 22
            self.outline(cx, y + 2, tw, 26, r=13, color=REC)
            self.text(cx + tw / 2, y + 15, "● opname gepland", 13, 600, REC, anchor="mm")
            cx += tw + 8
        if p["remind"]:
            tw = self.width("herinnering", 13, 600) + 22
            self.outline(cx, y + 2, tw, 26, r=13, color=self.accent)
            self.text(cx + tw / 2, y + 15, "herinnering", 13, 600, self.accent, anchor="mm")
        if p["tags"] or p["planned"] or p["remind"]:
            y += 44
        # tijd en voortgang
        if p["live"]:
            self.text(x, y, "NU", 13, 700, self.accent)
            self.text(x + 34, y - 1, p["time"], 16, 500, TEXT2)
            self.text(x + w, y - 1, p["left"], 14, 500, TEXT3, anchor="ra")
            self.bar(x, y + 28, w, 5, p["pct"])
            y += 52
        else:
            self.text(x, y - 1, p["time"], 16, 500, TEXT2)
            y += 38
        # beschrijving
        if p["text"]:
            lines = max(2, min(9, int((560 - y) // 28)))
            n = self.wrap(x, y, p["text"], 18, w, lines, 400, TEXT2, lh=1.5)
            y += n * 27 + 18
        else:
            self.text(x, y, "Geen beschrijving beschikbaar", 17, 400, TEXT3)
            y += 44
        if p["repeats"] and y < 560:
            self.text(x, y, "OOK TE ZIEN", 11, 700, TEXT3)
            y += 22
            for r in p["repeats"]:
                if y > 590:
                    break
                self.text(x, y, r, 15, 500, TEXT2, maxw=w)
                y += 24
        # knoppen
        bx, by = x, 628
        for i, b in enumerate(p["buttons"]):
            dot = b.startswith(("Opnemen", "Opname"))
            bw = self.width(b, 16, 600) + 44 + (16 if dot else 0)
            sel = i == p["btn"]
            if sel:
                self.rect(bx, by, bw, 46, self.accent, r=23)
            else:
                self.outline(bx, by, bw, 46, r=23, color=BORDER, width=2)
            col = ON_ACCENT if sel else TEXT
            if dot:
                self.d.ellipse([self.S(bx + 18), self.S(by + 18), self.S(bx + 28), self.S(by + 28)],
                               fill=ON_ACCENT if sel else REC)
                self.text(bx + 38, by + 23, b, 16, 600, col, anchor="lm")
            else:
                self.text(bx + bw / 2, by + 23, b, 16, 600, col, anchor="mm")
            bx += bw + 12
        self.text(1184, 652, "◀ ▶  kiezen · OK · Info/Terug  sluiten", 13, 400, TEXT3, anchor="rm")
        # beeld van het programma
        if img is not None:
            iw, ih = 360, 480
            k = min(self.S(iw) / img.width, self.S(ih) / img.height)
            pic = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)
            px = self.S(1184) - pic.width
            py = self.S(118)
            mask = Image.new("L", pic.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, pic.width - 1, pic.height - 1], radius=self.S(16), fill=255)
            self.img.paste(pic, (px, py), mask)
            if p.get("tmdb"):
                self.text(1184, 118 + pic.height / self.s + 18, "Plaatje en tekst: TMDB", 12, 400, TEXT3, anchor="rm")

    def draw_spotify(self, sp, clock):
        import colorsys
        self.rect(0, 0, 1280, 720, BGA)
        cover = (getattr(self, "sp_covers", None) or {}).get(sp["cover"]) if sp["cover"] else None
        key = ("sp", sp["cover"])
        cache = self.__dict__.setdefault("_radiocol", {})
        if key not in cache:
            from .radio import ambient_color
            cache[key] = (ambient_color(cover) if cover is not None else None) or tuple(self.accent[:3])
        col = cache[key]
        self._ambient_bg(col)
        dark = sum(BG) < 384
        h, l, sat = colorsys.rgb_to_hls(*(v / 255 for v in col))
        lift = tuple(int(v * 255) for v in colorsys.hls_to_rgb(h, max(l, 0.62) if dark else min(l, 0.40),
                                                                 max(sat, 0.5))) + (255,)
        # bovenbalk
        lum = (col[0] * 299 + col[1] * 587 + col[2] * 114) / 1000
        label = sp.get("label") or "SPOTIFY CONNECT"
        tw = self.width(label, 13, 700) + 52
        self.rect(64, 40, tw, 30, col + (255,), r=15)
        tc = (12, 14, 18, 255) if lum > 140 else (255, 255, 255, 255)
        if label == "AIRPLAY":                    # cirkels met een driehoekje eronder
            for r in (5, 10):
                self.d.arc([self.S(84 - r), self.S(52 - r), self.S(84 + r), self.S(52 + r)], 200, 340, fill=tc,
                           width=max(1, self.S(2)))
            self.d.polygon([(self.S(84), self.S(54)), (self.S(91), self.S(63)), (self.S(77), self.S(63))], fill=tc)
        else:
            for r in (4, 8, 12):
                self.d.arc([self.S(82 - r), self.S(55 - r), self.S(82 + r), self.S(55 + r)], 300, 60, fill=tc,
                           width=max(1, self.S(2)))
        self.text(100, 55, label, 13, 700, tc, anchor="lm")
        if sp["context"]:
            self.text(64 + tw + 16, 55, "uit " + sp["context"], 15, 500, TEXT2, anchor="lm", maxw=700)
        elif sp.get("from"):
            self.text(64 + tw + 16, 55, "Speelt vanaf " + sp["from"], 15, 500, TEXT2, anchor="lm", maxw=700)
        if clock:
            self.text(1216, 55, clock, 26, 600, anchor="rm")
        # hoes
        ax, ay, asz = 96, 112, 400
        self.rect(ax + 6, ay + 12, asz, asz, (0, 0, 0, 255) if dark else (200, 190, 180, 255), r=26)
        if cover is not None:
            c = cover.resize((self.S(asz), self.S(asz)), Image.LANCZOS)
            mask = Image.new("L", c.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, c.width - 1, c.height - 1], radius=self.S(22), fill=255)
            self.img.paste(c, (self.S(ax), self.S(ay)), mask)
        else:
            self.rect(ax, ay, asz, asz, CHIP, r=22)
            for r in (30, 60, 90):
                self.d.arc([self.S(ax + asz / 2 - 40 - r), self.S(ay + asz / 2 - r),
                            self.S(ax + asz / 2 - 40 + r), self.S(ay + asz / 2 + r)], 300, 60,
                           fill=lift, width=self.S(8))
        # tekst
        x, w = 560, 624
        self.text(x, 150, "GEPAUZEERD" if sp["paused"] else (sp.get("now") or "NU OP SPOTIFY"), 13, 700, lift)
        n = self.wrap(x, 176, sp["name"], 44, w, 2, 700, TEXT, lh=1.15)
        y = 176 + n * 51 + 8
        self.text(x, y, sp["artists"], 26, 600, TEXT2, maxw=w)
        if sp["album"]:
            self.text(x, y + 40, "Album · " + sp["album"] + (f" ({sp['year']})" if sp["year"] else ""), 16, 400,
                      TEXT3, maxw=w)
        y += 104
        # tijdbalk
        self.rect(x, y, w, 6, LINE, r=3)
        self.rect(x, y, max(6, w * sp["pct"]), 6, lift, r=3)
        kx = x + w * sp["pct"]
        self.d.ellipse([self.S(kx - 8), self.S(y - 5), self.S(kx + 8), self.S(y + 11)], fill=TEXT)
        self.text(x, y + 20, sp["pos"], 14, 500, TEXT3)
        self.text(x + w, y + 20, sp["dur"], 14, 500, TEXT3, anchor="ra")
        # knoppen
        cy, cxm = y + 92, x + 150

        def tri(cx, cyy, sz, flip=False):
            sg = -1 if flip else 1
            return [(self.S(cx - sz * sg), self.S(cyy - sz)), (self.S(cx - sz * sg), self.S(cyy + sz)),
                    (self.S(cx + sz * sg), self.S(cyy))]
        self.d.polygon(tri(cxm - 110, cy, 11, True), fill=TEXT2)
        self.rect(cxm - 128, cy - 11, 4, 22, TEXT2)
        self.d.ellipse([self.S(cxm - 38), self.S(cy - 38), self.S(cxm + 38), self.S(cy + 38)], fill=TEXT)
        if sp["paused"]:
            self.d.polygon(tri(cxm + 3, cy, 14), fill=BG + (255,))
        else:
            self.rect(cxm - 11, cy - 14, 7, 28, BG + (255,))
            self.rect(cxm + 4, cy - 14, 7, 28, BG + (255,))
        self.d.polygon(tri(cxm + 110, cy, 11), fill=TEXT2)
        self.rect(cxm + 124, cy - 11, 4, 22, TEXT2)
        for dx, lab in ((-116, "◀"), (0, "OK"), (116, "▶")):
            self.text(cxm + dx, cy + 52, lab, 12, 600, TEXT3, anchor="mm")
        if sp["next"]:
            self.text(x + 330, cy - 22, "HIERNA", 11, 700, TEXT3)
            self.text(x + 330, cy, sp["next"]["name"], 16, 600, TEXT2, maxw=290)
            self.text(x + 330, cy + 22, sp["next"]["artists"], 14, 400, TEXT3, maxw=290)
        hint = ("Pauze en volgende doe je op je iPhone   ·   Terug  naar tv   ·   Volume werkt gewoon"
                if sp.get("remote") is False else
                "OK  pauze   ·   ◀ ▶  vorige / volgende   ·   Terug  naar tv   ·   Volume werkt gewoon")
        self.text(640, 676, hint, 13, 400, TEXT3, anchor="mm")

    def draw_iradio(self, r, clock):
        self.rect(0, 0, 1280, 720, BGA)
        self.text(72, 56, r["title"], 30, 700, anchor="lm", maxw=900)
        if clock:
            self.text(1208, 56, clock, 22, 600, TEXT2, anchor="rm")
        tx = 72
        for i, tab in enumerate(r["tabs"]):
            act = i == r["tab"]
            self.text(tx, 116, tab, 16, 600 if act else 500, TEXT if act else TEXT3)
            tw = self.width(tab, 16, 600)
            if act:
                self.rect(tx, 144, tw, 3, self.accent, r=1)
            tx += tw + 36
        self.rect(72, 154, 1136, 1, LINE)
        if r["count"]:
            self.text(1208, 124, f"{r['count']} zender{'s' if r['count'] != 1 else ''}" if not
                      (r["cards"] and r["cards"][0]["genre"]) else f"{r['count']} genres", 13, 500, TEXT3, anchor="ra")
        cw, ch, gx, gy = 208, 196, 24, 24
        for i, c in enumerate(r["cards"]):
            x = 72 + (i % 5) * (cw + gx)
            y = 182 + (i // 5) * (ch + gy)
            if c["sel"]:
                self.outline(x - 6, y - 6, cw + 12, ch + 12, r=20, color=self.accent, width=3)
            if c["genre"]:
                self.rect(x, y, cw, 128, CHIP, r=14)
                self.text(x + cw / 2, y + 64, c["name"], 22, 700, TEXT, anchor="mm", maxw=cw - 24)
            else:
                drawn = False
                if c["logo"]:
                    self.rect(x, y, cw, 128, (255, 255, 255, 255) if sum(BG) < 384 else CHIP, r=14)
                    drawn = self.logo(c["logo"], x + 20, y + 14, cw - 40, 100)
                if not drawn:
                    h = (sum(ord(ch_) for ch_ in c["name"]) % 360) / 360
                    import colorsys
                    rgb = tuple(int(v * 255) for v in colorsys.hls_to_rgb(h, 0.42, 0.5))
                    self.rect(x, y, cw, 128, rgb + (255,), r=14)
                    ini = "".join(w_[0] for w_ in c["name"].split()[:2] if w_[0].isalnum()).upper() or "?"
                    self.text(x + cw / 2, y + 64, ini, 40, 700, (255, 255, 255, 235), anchor="mm")
                if c["fav"]:
                    self.d.ellipse([self.S(x + cw - 34), self.S(y + 8), self.S(x + cw - 8), self.S(y + 34)],
                                   fill=(0, 0, 0, 120))
                    self.text(x + cw - 21, y + 21, "★", 14, 700, (255, 220, 120, 255), anchor="mm")
                if c.get("playing"):
                    self.d.ellipse([self.S(x + 10), self.S(y + 10), self.S(x + 22), self.S(y + 22)], fill=REC)
            self.text(x, y + 142, c["name"], 16, 700 if c["sel"] else 600, TEXT if c["sel"] else TEXT2,
                      maxw=cw - (8 if c["genre"] else 0))
            self.text(x, y + 166, c["sub"], 13, 400, TEXT3, maxw=cw - (52 if c["br"] else 0))
            if c["br"]:
                self.text(x + cw, y + 166, c["br"], 12, 600, TEXT3, anchor="ra")
        if r["busy"]:
            self.text(640, 400, r["busy"], 18, 500, TEXT2, anchor="mm")
        elif r["error"]:
            self.text(640, 400, r["error"], 17, 500, WARN, anchor="mm", maxw=1100)
        elif not r["cards"] and not r["kbd"]:
            self.text(640, 400, r["empty"], 17, 400, TEXT2, anchor="mm", maxw=1100)
        if r["kbd"]:
            self._yt_keyboard({"keyboard": r["keyboard"], "kx": r["kx"], "ky": r["ky"], "query": r["query"],
                               "placeholder": "Zoek een zender"})
            return
        by = 628
        self.rect(72, by - 12, 1136, 1, LINE)
        now = r.get("now")
        if now:
            if not self.logo(now["logo"], 72, by + 8, 52, 52):
                self.rect(72, by + 8, 52, 52, CHIP, r=10)
            self.d.ellipse([self.S(140), self.S(by + 14), self.S(150), self.S(by + 24)], fill=REC)
            self.text(158, by + 19, "LIVE  ·  " + now["name"], 12, 700, TEXT3, anchor="lm", maxw=500)
            self.text(140, by + 44, now["text"] or "Internetradio", 18, 600, anchor="lm", maxw=560)
            hint = "OK  afspelen   ·   ● groen  favoriet   ·   ▶▶  nu speelt"
        else:
            hint = "OK  afspelen   ·   ● groen  favoriet   ·   ● blauw  zoeken   ·   ◀ ▶  tabblad"
        self.text(1208, by + 34, hint, 13, 400, TEXT3, anchor="rm")

    # -- Twitch ------------------------------------------------------------------
    def _tw_pic(self, url, x, y, w, h, r=10):
        pics = getattr(self, "tw_pics", None)
        path = pics.get(url) if (pics and url) else None
        if not path:
            return False
        cache = self.__dict__.setdefault("_twpic", {})
        key = (path, self.S(w), self.S(h))
        img = cache.get(key)
        if img is None:
            try:
                img = Image.open(path).convert("RGB")
            except OSError:
                return False
            iw, ih = img.size
            tw, th = self.S(w), self.S(h)
            sc = max(tw / iw, th / ih)
            img = img.resize((max(1, round(iw * sc)), max(1, round(ih * sc))))
            l, t = (img.width - tw) // 2, (img.height - th) // 2
            img = img.crop((l, t, l + tw, t + th)).convert("RGBA")
            if len(cache) > 60:
                cache.clear()
            cache[key] = img
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=self.S(r), fill=255)
        self.img.paste(img, (self.S(x), self.S(y)), mask)
        return True

    def _tw_avatar(self, x, y, r, name, col):
        self.d.ellipse([self.S(x - r), self.S(y - r), self.S(x + r), self.S(y + r)], fill=col)
        self.text(x, y, (name[:1] or "?").upper(), int(r * 0.9), 700, ON_ACCENT, anchor="mm")

    def _tw_live(self, x, y):
        self.rect(x, y, 44, 20, REC, r=5)
        self.text(x + 22, y + 10, "LIVE", 11, 700, (255, 255, 255, 255), anchor="mm")

    def draw_twitch(self, v, clock):
        self.rect(0, 0, 1280, 720, BGA)
        self.rect(70, 40, 36, 36, self.accent, r=8)
        self._icon("PLAY", 88, 58, ON_ACCENT)
        self.text(120, 58, "Twitch" + ("  ·  " + v["game"] if v["game"] else ""), 28, 700, anchor="lm", maxw=900)
        if clock:
            self.text(1210, 58, clock, 22, 600, TEXT2, anchor="rm")
        tx = 70
        for i, tab in enumerate(v["tabs"]):
            act = i == v["tab"]
            tw = self.width(tab, 15, 600) + 22
            if act:
                self.rect(tx - 10, 96, tw, 32, ROW_SEL, r=9)
            self.text(tx + 1, 112, tab, 15, 600 if act else 400, self.accent if act else TEXT3, anchor="lm")
            tx += tw + 8
        if v["count"]:
            self.text(1210, 112, v["count"], 14, 500, TEXT3, anchor="rm")
        cw, gap, th = 270, 20, 152
        live = [c for c in v["cards"] if c["kind"] in ("live", "unknown", "game")]
        off = [c for c in v["cards"] if c["kind"] == "off"]
        yy0 = 150
        for i, c in enumerate(live):
            x = 70 + (i % 4) * (cw + gap)
            yy = yy0 + (i // 4) * (th + 112)
            if c["sel"]:
                self.rect(x - 8, yy - 8, cw + 16, th + 104, ROW_SEL, r=14)
                self.outline(x - 8, yy - 8, cw + 16, th + 104, r=14, color=self.accent, width=3)
            if c["kind"] == "game":
                if not self._tw_pic(c["pic"], x + (cw - 114) / 2, yy, 114, th):
                    self.rect(x, yy, cw, th, CELL, r=10)
                self.wrap(x, yy + th + 10, c["title"], 15, cw, 2, weight=600, fill=TEXT if c["sel"] else TEXT2, lh=1.3)
                continue
            if not self._tw_pic(c["pic"], x, yy, cw, th):
                self.rect(x, yy, cw, th, CELL, r=10)
                self._icon("PLAY", x + cw / 2, yy + th / 2, TEXT3)
            if c["kind"] == "live":
                self._tw_live(x + 8, yy + 8)
            if c["viewers"]:
                label = c["viewers"] + " kijkers"
                vw = self.width(label, 12, 600) + 14
                self.rect(x + 8, yy + th - 28, vw, 20, (0, 0, 0, 190), r=5)
                self.text(x + 15, yy + th - 18, label, 12, 600, (255, 255, 255, 255), anchor="lm")
            self._tw_avatar(x + 16, yy + th + 26, 15, c["name"], self.accent)
            self.wrap(x + 40, yy + th + 12, c["title"] or c["name"], 14, cw - 40, 2, weight=600,
                      fill=TEXT if c["sel"] else TEXT2, lh=1.3)
            self.text(x + 40, yy + th + 56, ("★ " if c["followed"] else "") + c["name"], 13, 500, TEXT2, maxw=cw - 40)
            if c["game"]:
                self.text(x + 40, yy + th + 74, c["game"], 12, 400, TEXT3, maxw=cw - 40)
        if off:
            oy = yy0 + ((len(live) + 3) // 4) * (th + 112) if live else yy0
            self.text(70, oy, "Offline", 16, 700, TEXT2)
            for i, c in enumerate(off[:8]):
                x = 70 + (i % 4) * (cw + gap)
                y = oy + 26 + (i // 4) * 76
                self.rect(x, y, cw, 64, ROW_SEL if c["sel"] else CHIP, r=12)
                if c["sel"]:
                    self.outline(x, y, cw, 64, r=12, color=self.accent, width=3)
                self._tw_avatar(x + 34, y + 32, 18, c["name"], (90, 96, 110, 255))
                self.text(x + 64, y + 22, c["name"], 15, 600, TEXT if c["sel"] else TEXT2, maxw=cw - 74)
                self.text(x + 64, y + 42, c["seen"] or "Offline", 12, 400, TEXT3, maxw=cw - 74)
        if v["busy"]:
            self.text(640, 400, v["busy"], 18, 500, TEXT2, anchor="mm")
        elif v["error"]:
            self.text(640, 400, v["error"], 17, 500, (255, 122, 144, 255), anchor="mm", maxw=1100)
        elif v["empty"] and not v["cards"] and not v["kbd"]:
            self.wrap(240, 360, v["empty"], 17, 800, 3, weight=400, fill=TEXT2, lh=1.4)
        if v["kbd"]:
            self._yt_keyboard({"keyboard": v["keyboard"], "kx": v["kx"], "ky": v["ky"], "query": v["query"],
                               "placeholder": v["search_hint"]})
        else:
            self.text(70, 684, v["hint"], 13, 400, TEXT3, maxw=1140)

    def draw_twplay(self, v):
        chat = v["chat"] is not None
        if chat:
            self.rect(920, 0, 360, 720, (16, 18, 26, 250))
            self.rect(920, 0, 1, 720, (40, 44, 58, 255))
            self.text(940, 30, "Chat", 16, 700)
            self.text(1260, 32, "alleen lezen", 12, 500, TEXT3, anchor="rm")
            # nieuwste onderaan; van onder naar boven vullen tot de ruimte op is
            y, lines = 650, []
            for name, col, text in reversed(v["chat"]):
                nw = self.width(name + ":", 13, 700) + 6
                rows = self._wrap_lines(text, 13, 320 - nw, 3)
                h = 20 * len(rows) + 8
                if y - h < 52:
                    break
                y -= h
                lines.append((y, name, col, nw, rows))
            for y, name, col, nw, rows in lines:
                self.text(940, y, name + ":", 13, 700, tuple(col) + (255,))
                for j, r in enumerate(rows):
                    self.text(940 + (nw if j == 0 else 0), y + j * 20, r, 13, 400, TEXT)
            if not v["chat"]:
                self.text(1100, 360, "Chat wordt geladen…", 13, 400, TEXT3, anchor="mm")
            self.rect(932, 668, 336, 36, CHIP, r=10)
            self.text(948, 686, "Meelezen zonder account · ◀ ▶ verbergt de chat", 12, 400, TEXT3, anchor="lm")
        if v["info"]:
            if chat:
                self.rect(0, 518, 920, 202, (10, 12, 18, 250))
                y0, w = 518, 880
            else:
                self.rect(0, 560, 1280, 160, (8, 11, 16, 220))
                y0, w = 560, 1240
            self._tw_avatar(44, y0 + 48, 22, v["name"], self.accent)
            nw = self.width(v["name"], 18, 700)
            self.text(78, y0 + 34, v["name"], 18, 700)
            self._tw_live(78 + nw + 12, y0 + 25)
            if v["followed"]:
                self.text(78 + nw + 66, y0 + 35, "★ gevolgd", 12, 500, TEXT3)
            self.text(78, y0 + 60, v["title"], 14, 500, TEXT2, maxw=w - 78)
            self.text(78, y0 + 84, v["meta"], 13, 400, TEXT3, maxw=w - 78)
            hint = ("OK  pauze   ·   ◀ ▶  chat " + ("uit" if chat else "aan") + "   ·   ▲ ▼  ander live kanaal   ·   "
                    "● groen  " + ("ontvolgen" if v["followed"] else "volgen") + "   ·   Terug  lijst")
            self.text(24, 684 if chat else 700, hint, 13, 400, TEXT3, maxw=w)
        if v["paused"]:
            self.rect(380, 230, 160, 56, (0, 0, 0, 170), r=14)
            self.text(460, 258, "Gepauzeerd", 16, 600, (255, 255, 255, 255), anchor="mm")

    def _wrap_lines(self, text, size, maxw, maxlines):
        words, rows, cur = tr(text or "").split(), [], ""
        for wd in words:
            t = (cur + " " + wd).strip()
            if self.width(t, size, 400) <= maxw or not cur:
                cur = t
            else:
                rows.append(cur)
                cur = wd
                if len(rows) == maxlines:
                    break
        if cur and len(rows) < maxlines:
            rows.append(cur)
        return [self.fit(r, size, 400, maxw) for r in rows] or [""]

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
        self.text(x0 + 50, y0 + 50, q or y.get("placeholder", "Zoek op YouTube"), 22, 600, TEXT if q else TEXT3, anchor="lm", maxw=w - 110)
        if q:
            cx = x0 + 50 + min(w - 110, self.width(q, 22, 600)) + 3
            self.rect(cx, y0 + 36, 2, 28, self.accent)
        self.draw_keys(x0 + 32, y0 + 92, rows, y["kx"], y["ky"], kw, kh, gap,
                       labels={"SPATIE": "spatie", "WIS": "wis alles", "ZOEK": "zoeken", "←": "← wis"})
        self.text(640, y0 + h + 24, "Kies letters met de pijltjes en OK, of typ op een toetsenbord   ·   Terug  sluiten",
                  13, 400, TEXT3, anchor="mm")

from .jellyfin_ui import JfScreens  # noqa: E402
from .cd_ui import CdScreens  # noqa: E402
from .themepick_ui import ThemeScreens  # noqa: E402
from .screensaver_ui import ScreensaverScreens  # noqa: E402
from .sigmeter_ui import SignalScreens  # noqa: E402
from .weather_ui import WeatherScreens  # noqa: E402

for _cls in (ExtraScreens, AppScreens, JfScreens, CdScreens, ThemeScreens, ScreensaverScreens, SignalScreens,
             WeatherScreens):
    for _name, _val in list(vars(_cls).items()):
        if not _name.startswith("__"):
            setattr(Painter, _name, _val)


def to_bgra_premultiplied(img):
    """mpv verwacht voorvermenigvuldigde BGRA-pixels; Pillow doet dat in C."""
    try:
        # de BGRa-omzetter vermenigvuldigt zelf voor: scheelt een hele kopie van het beeld
        return img.tobytes("raw", "BGRa")
    except (ValueError, OSError):  # oudere Pillow zonder deze omzetter
        pre = img.convert("RGBa")
        r, g, b, a = pre.split()
        return Image.merge("RGBA", (b, g, r, a)).tobytes()
