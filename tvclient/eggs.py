"""Paaseitjes. Allemaal standaard uit; aanzetten in het geheime menu.

Het geheime menu: Instellingen → Systeem → Over deze Wyse, zeven keer snel OK op Versie,
of OK drie seconden vasthouden op Versie.

    Zapruis           sneeuw bij het zappen (zapruis.py)
    Kanaal 999        tik 9 9 9: het logo stuitert door het beeld; in een hoek is het feest
    Aftiteling        houd 0 vijf seconden vast: alle versies rollen als aftiteling voorbij
    Testbeeld         tik 0 0 0 0: een eigen testbeeld, ook om je beeld mee af te stellen
    Pixelmodus        ▲ ▲ ▼ ▼ ◀ ▶ ◀ ▶ OK: alles even blokkerig, nog eens om terug te gaan
    Seizoensgrapjes   5 december pepernoten, 27 april oranje, oudjaar aftellen en vuurwerk
"""
import math
import time
from datetime import datetime

from PIL import Image, ImageDraw

EGGS = [("zapruis", "Zapruis", "Sneeuw en ruis bij het overschakelen, zoals vroeger op een analoge tv"),
        ("egg_999", "Kanaal 999", "Tik 9 9 9: een verborgen zender met een stuiterend logo"),
        ("egg_credits", "Aftiteling", "Houd 0 vijf seconden vast: alle versies rollen voorbij"),
        ("egg_testcard", "Testbeeld", "Tik 0 0 0 0: een testbeeld, ook om je beeld af te stellen"),
        ("egg_pixel", "Pixelmodus", "▲ ▲ ▼ ▼ ◀ ▶ ◀ ▶ OK: alles even blokkerig"),
        ("egg_seasons", "Seizoensgrapjes", "Pepernoten op 5 december, oranje op 27 april, vuurwerk met oud en nieuw")]
KONAMI = ["UP", "UP", "DOWN", "DOWN", "LEFT", "RIGHT", "LEFT", "RIGHT", "OK"]
CREDITS_HOLD = 5.0
SECRET_HOLD = 3.0           # seconden OK vasthouden op Versie
CREDITS_SPEED = 46          # pixels per seconde
BOUNCE = (220, 110, 170, 115)   # breedte, hoogte, snelheid x, snelheid y van het logo op kanaal 999
COLORS = [(78, 205, 196), (255, 159, 67), (238, 82, 83), (95, 39, 205), (29, 209, 161), (254, 202, 87),
          (84, 160, 255), (255, 107, 129)]
ORANGE = (255, 128, 0, 255)


def tri(v, span):
    """Heen en weer tussen 0 en span; geeft (positie, aantal botsingen)."""
    n, r = divmod(v, span)
    return (r if int(n) % 2 == 0 else span - r), int(n)


def bounce_state(t, w=1280, h=720):
    bw, bh, vx, vy = BOUNCE
    x, nx = tri(t * vx, w - bw)
    y, ny = tri(t * vy, h - bh)
    corner = min(x, w - bw - x) < 4 and min(y, h - bh - y) < 4
    return x, y, nx + ny, corner


def season(now=None):
    """Welk seizoensgrapje nu: 'sint', 'koning', 'aftellen', 'vuurwerk' of None."""
    d = datetime.fromtimestamp(now or time.time())
    if d.month == 12 and d.day == 5:
        return "sint"
    if d.month == 4 and d.day == 27:
        return "koning"
    if d.month == 12 and d.day == 31 and d.hour == 23 and d.minute == 59:
        return "aftellen"
    if d.month == 1 and d.day == 1 and d.hour == 0 and d.minute < 2:
        return "vuurwerk"
    return None


class EggsMixin:
    egg_keys = None
    pixel_on = False
    egg_overlay_t = 0.0
    egg_corner_at = 0.0

    def egg(self, key):
        return bool(self.settings[key])

    # -- het geheime menu ----------------------------------------------------------------------
    def open_secret_menu(self):
        """Na zeven keer OK op Versie: het geheime menu (een eigen scherm in de instellingen)."""
        _m, tabs, _rows, _t = self.sv_build()
        rows = tabs[self.sv["tab"]][2] if tabs else []
        back = next((i for i, r in enumerate(rows) if r["kind"] == "row" and r["it"]["id"] == "sub:about"), 0)
        self.sv.update(back=back, sub="secret", row=0, top=0, focus="items")
        self.flash("Geheim menu", "Alles staat standaard uit", color=self.painter_accent(), seconds=3)
        self.dirty = True

    # -- triggers -------------------------------------------------------------------------------
    def egg_digits(self, digits):
        """Geeft True als het zendernummer een paaseitje was."""
        if digits == "999" and self.egg("egg_999"):
            self.open_egg("egg999")
            return True
        if digits == "0000" and self.egg("egg_testcard"):
            self.open_egg("testcard")
            return True
        return False

    def egg_key(self, key):
        """Geeft True als de toets de pixelcode afmaakte (dan doet OK verder niets)."""
        if not self.egg("egg_pixel"):
            self.egg_keys = None
            return False
        keys = (self.egg_keys or []) + [key]
        self.egg_keys = keys[-len(KONAMI):]
        if self.egg_keys == KONAMI:
            self.egg_keys = None
            self.pixel_on = not self.pixel_on
            self.flash("Pixelmodus aan" if self.pixel_on else "Pixelmodus uit",
                       "Nog eens de code om terug te gaan" if self.pixel_on else "", seconds=3)
            self.dirty = True
            return True
        return False

    def open_egg(self, name):
        self.close_overlay()
        self.overlay = name
        self.egg_overlay_t = time.time()
        self.egg_corner_at = 0.0
        self.egg_was_muted = getattr(self, "muted", False)
        if self.player and name in ("egg999", "testcard"):
            self.player.set("mute", True)        # een eigen "zender": het geluid van de echte even weg
        self.dirty = True

    def key_egg(self, key):
        if key in ("VOLUP", "VOLDOWN", "MUTE"):
            return self.key_volume(key)
        self.close_egg()

    def close_egg(self):
        if self.player and self.overlay in ("egg999", "testcard"):
            self.player.set("mute", bool(getattr(self, "egg_was_muted", False)))
        self.overlay = None
        self.dirty = True

    # houd 0 vast (via lang indrukken; zie longpress.py)
    def egg_hold_wanted(self, action):
        """Welk paaseitje wacht op vasthouden: 'credits' (0 vijf seconden), 'secret' (OK op Versie) of ''."""
        if self.keyreader is None:
            return ""                              # zonder evdev komt het loslaten niet binnen
        if action == "0" and self.egg("egg_credits") and self.overlay is None and not self.digits:
            return "credits"
        if action == "OK" and self.on_version_row():
            return "secret"
        return ""

    def on_version_row(self):
        if self.overlay != "settings" or self.sv.get("sub") != "about" or self.sv.get("focus") != "items":
            return False
        _m, _tabs, rows, _t = self.sv_build()
        r = rows[self.sv["row"]] if 0 <= self.sv["row"] < len(rows) else None
        return bool(r and r["kind"] == "row" and r["it"]["id"] == "info-Versie")

    # -- elke tik -------------------------------------------------------------------------------
    def eggs_tick(self, t):
        if self.overlay in ("egg999", "credits"):
            self.dirty = True
            if self.overlay == "egg999":
                _x, _y, _n, corner = bounce_state(t - self.egg_overlay_t)
                if corner and t - self.egg_corner_at > 5:
                    self.egg_corner_at = t
            if self.overlay == "credits" and t - self.egg_overlay_t > self._credits_len() / CREDITS_SPEED + 4:
                self.close_egg()
        if self.egg("egg_seasons"):
            s = season(t)
            if s in ("aftellen", "vuurwerk") and not self.overlay:
                self.dirty = True
            elif s == "sint" and self.overlay == "home":
                self.dirty = True

    # -- beeldmodel -----------------------------------------------------------------------------
    def eggs_vm(self, vm, t):
        if self.pixel_on and self.egg("egg_pixel"):
            vm["pixel"] = True
        if self.overlay == "egg999":
            x, y, n, _c = bounce_state(t - self.egg_overlay_t)
            vm["egg999"] = {"x": x, "y": y, "color": COLORS[n % len(COLORS)],
                            "party": t - self.egg_corner_at < 4 if self.egg_corner_at else False, "t": t}
        elif self.overlay == "testcard":
            vm["testcard"] = {"clock": time.strftime("%H:%M:%S", time.localtime(t)),
                              "name": self.settings["device_name"] or "wysevision"}
        elif self.overlay == "credits":
            vm["credits"] = {"lines": self._credits_lines(), "y": 720 - (t - self.egg_overlay_t) * CREDITS_SPEED}
        if self.egg("egg_seasons"):
            s = season(t)
            if s == "koning":
                vm["accent_today"] = ORANGE
            elif s == "sint" and vm.get("home"):
                vm["sint"] = t
            elif s in ("aftellen", "vuurwerk") and not self.overlay:
                vm["newyear"] = {"kind": s, "left": 60 - datetime.fromtimestamp(t).second, "t": t}

    def _credits_lines(self):
        from .settings import VERSION
        out = [("titel", "Wysevision"), ("klein", f"versie {VERSION}"), ("ruimte", ""),
               ("kop", "Met dank aan"), ("regel", "tvheadend · mpv · Debian · Python · Pillow"),
               ("ruimte", "")]
        for v in self.changelog():
            from .changelog import nice_date
            out.append(("kop", f"{v['version']}  ·  {nice_date(v['date'])}"))
            for b in v["big"]:
                out.append(("regel", b["title"]))
            for s in v["small"]:
                out.append(("klein", s))
            out.append(("ruimte", ""))
        out += [("ruimte", ""), ("titel", "Bedankt voor het kijken"), ("klein", "Terug  sluiten")]
        return out

    def _credits_len(self):
        return sum({"titel": 70, "kop": 46, "regel": 34, "klein": 28, "ruimte": 30}[k] for k, _ in
                   self._credits_lines()) + 720


class EggScreens:
    def draw_egg999(self, v):
        self.rect(0, 0, 1280, 720, (0, 0, 0, 255))
        bw, bh = BOUNCE[0], BOUNCE[1]
        col = v["color"] + (255,)
        self.rect(v["x"], v["y"], bw, bh, col, r=22)
        self.text(v["x"] + bw / 2, v["y"] + bh / 2 - 8, "Wysevision", 30, 700, (10, 12, 18, 255), anchor="mm")
        self.text(v["x"] + bw / 2, v["y"] + bh / 2 + 24, "kanaal 999", 14, 600, (10, 12, 18, 200), anchor="mm")
        if v["party"]:
            self._confetti(v["t"])
            self.text(640, 80, "HOEK!", 54, 700, (255, 255, 255, 255), anchor="mm")
        self.text(640, 690, "Elke toets: terug naar tv", 13, 500, (90, 90, 90, 255), anchor="mm")

    def _confetti(self, t):
        for i in range(70):
            a = (i * 137.5) % 360
            sp = 120 + (i * 37) % 200
            x = 640 + math.cos(math.radians(a)) * sp * (t % 4)
            y = 360 + math.sin(math.radians(a)) * sp * (t % 4) + 60 * (t % 4) ** 2
            col = COLORS[i % len(COLORS)] + (255,)
            self.rect(x, y, 8, 12, col, r=2)

    def draw_testcard(self, v):
        W, H = 1280, 720
        self.rect(0, 0, W, H, (128, 128, 128, 255))
        # raster
        for gx in range(0, W + 1, 80):
            self.rect(gx - 1, 0, 2, H, (230, 230, 230, 255))
        for gy in range(0, H + 1, 80):
            self.rect(0, gy - 1, W, 2, (230, 230, 230, 255))
        # kleurbalken
        bars = [(235, 235, 235), (235, 235, 16), (16, 235, 235), (16, 235, 16), (235, 16, 235), (235, 16, 16),
                (16, 16, 235), (16, 16, 16)]
        bw = 960 / len(bars)
        for i, c in enumerate(bars):
            self.rect(160 + i * bw, 200, bw, 160, c + (255,))
        # grijstrap
        for i in range(10):
            g = int(i * 255 / 9)
            self.rect(160 + i * 96, 360, 96, 70, (g, g, g, 255))
        # fijne lijnen (scherpte)
        for i, step in enumerate((2, 3, 4, 6)):
            x0 = 160 + i * 240
            for k in range(0, 240, step * 2):
                self.rect(x0 + k, 430, step, 70, (255, 255, 255, 255))
        # de grote cirkel en het midden
        d = self.d
        cx, cy, r = 640, 360, 300
        d.ellipse([self.S(cx - r), self.S(cy - r), self.S(cx + r), self.S(cy + r)], outline=(255, 255, 255, 255),
                  width=self.S(4))
        self.rect(440, 140, 400, 56, (16, 16, 16, 255))
        self.text(640, 168, "WYSEVISION", 30, 700, (255, 255, 255, 255), anchor="mm")
        self.rect(500, 520, 280, 60, (16, 16, 16, 255))
        self.text(640, 550, v["clock"], 30, 700, (255, 255, 255, 255), anchor="mm")
        self.rect(540, 590, 200, 32, (16, 16, 16, 255))
        self.text(640, 606, v["name"], 15, 600, (230, 230, 230, 255), anchor="mm", maxw=190)
        # hoekmarkeringen: zie je ze alle vier, dan valt er niets van je beeld af
        for (x, y) in ((8, 8), (W - 48, 8), (8, H - 48), (W - 48, H - 48)):
            self.rect(x, y, 40, 40, (255, 255, 255, 255))
            self.rect(x + 8, y + 8, 24, 24, (16, 16, 16, 255))
        self.text(640, 652, "Zie je alle vier de hoeken? Dan past het beeld · elke toets: terug", 14, 600,
                  (20, 20, 20, 255), anchor="mm")

    def draw_credits(self, v):
        self.rect(0, 0, 1280, 720, (0, 0, 0, 255))
        y = v["y"]
        sizes = {"titel": (44, 700, 70), "kop": (22, 700, 46), "regel": (19, 500, 34), "klein": (15, 400, 28),
                 "ruimte": (0, 0, 30)}
        for kind, txt in v["lines"]:
            size, weight, step = sizes[kind]
            if txt and -60 < y < 760:
                col = self.accent if kind == "kop" else ((255, 255, 255, 255) if kind != "klein" else
                                                         (150, 150, 150, 255))
                self.text(640, y, txt, size, weight, col, anchor="ma", maxw=1000)
            y += step

    def draw_sint(self, t):
        """Pepernoten die over de onderkant van het startscherm rollen."""
        for i in range(9):
            sp = 60 + (i * 23) % 70
            x = ((t * sp + i * 173) % 1500) - 110
            r = 9 + (i % 3) * 3
            y = 712 - r - abs(math.sin(t * 3 + i)) * 10
            self.d.ellipse([self.S(x - r), self.S(y - r), self.S(x + r), self.S(y + r)], fill=(150, 90, 40, 255))
            self.d.ellipse([self.S(x - r * 0.45), self.S(y - r * 0.55), self.S(x - r * 0.05), self.S(y - r * 0.15)],
                           fill=(190, 130, 70, 255))

    def draw_newyear(self, v):
        if v["kind"] == "aftellen":
            self.rect(540, 40, 200, 110, (10, 12, 18, 230), r=22)
            self.text(640, 72, "nog", 15, 600, (200, 200, 200, 255), anchor="mm")
            self.text(640, 112, str(v["left"]), 48, 700, (255, 220, 90, 255), anchor="mm")
            return
        t = v["t"]
        for b in range(6):                      # een paar pijlen tegelijk, elk op zijn eigen moment
            phase = (t * 0.6 + b * 0.37) % 1.0
            cx = 160 + (b * 233) % 960
            cy = 120 + (b * 97) % 260
            col = COLORS[(b + int(t * 0.6)) % len(COLORS)]
            rad = 30 + phase * 170
            alpha = int(255 * (1 - phase))
            for k in range(24):
                a = k * math.tau / 24
                x = cx + math.cos(a) * rad
                y = cy + math.sin(a) * rad + phase * phase * 60
                self.d.ellipse([self.S(x - 3), self.S(y - 3), self.S(x + 3), self.S(y + 3)], fill=col + (alpha,))
        self.text(640, 660, "Gelukkig nieuwjaar!", 34, 700, (255, 230, 120, 255), anchor="mm")


def pixelate(img, block=5):
    """Pixelmodus: alles even blokkerig."""
    w, h = img.size
    small = img.resize((max(1, w // block), max(1, h // block)), Image.NEAREST)
    return small.resize((w, h), Image.NEAREST)
