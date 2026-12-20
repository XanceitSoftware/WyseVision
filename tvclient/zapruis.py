"""Zapruis: een paar tellen sneeuw bij het overschakelen, zoals vroeger op een analoge tv.

Staat standaard uit en is verstopt: druk in Instellingen → Systeem → Over deze Wyse zeven keer
snel op OK bij Versie. Dan gaat de zapruis aan en verschijnt de regel Zapruis bij Uiterlijk,
zodat je hem daar weer uit kunt zetten. Nog eens zeven keer zet hem ook weer uit.

Het tekenen kost bijna niets: een paar beelden sneeuw worden één keer gemaakt en daarna alleen
nog over het beeld gelegd.
"""
import os
import time

from PIL import Image, ImageDraw

SECONDS = 0.8          # zo lang sneeuwt het minstens na een zapbeurt
MAX_WAIT = 3.0         # en hooguit zo lang, als het beeld er nog niet is
FPS = 20
FRAMES = 6
EGG_PRESSES = 7
EGG_GAP = 1.5          # seconden tussen twee drukken


def noise_frame(w, h, seed_shift=0, grain=3):
    """Eén beeld sneeuw: grijze korrels, wat lichtere strepen en een donkere band die door het beeld rolt."""
    sw, sh = max(1, w // grain), max(1, h // grain)
    img = Image.frombytes("L", (sw, sh), os.urandom(sw * sh))
    img = img.point(lambda v: 40 + v * 170 // 255)            # niet te fel: grijs, geen wit
    d = ImageDraw.Draw(img)
    rnd = os.urandom(8)
    for i in range(4):                                         # een paar lichtere strepen
        y = rnd[i] * sh // 256
        d.line([(0, y), (sw, y)], fill=200 + rnd[i + 4] % 40)
    band = (seed_shift * sh // FRAMES) % sh                    # de rollende band
    for k in range(max(2, sh // 10)):
        y = (band + k) % sh
        d.line([(0, y), (sw, y)], fill=25)
    img = img.resize((w, h), Image.NEAREST)
    return Image.merge("RGBA", (img, img, img, Image.new("L", (w, h), 255)))


class ZapruisMixin:
    zr_until = 0.0
    zr_start = 0.0
    zr_egg = None          # (aantal, tijd van de laatste druk)

    def zapruis_start(self):
        if self.settings["zapruis"] and not getattr(self, "booting", False):
            self.zr_start = time.time()
            self.zr_until = self.zr_start + SECONDS
            self.dirty = True

    def _zr_active(self, t):
        if not self.settings["zapruis"] or not self.zr_until:
            return False
        if t < self.zr_until:
            return True
        # sneeuw tot het beeld er is (zoals een oude tv die nog zoekt), maar nooit langer dan MAX_WAIT
        return not getattr(self, "video_h", 0) and t < self.zr_start + MAX_WAIT

    def zapruis_frame(self, t):
        """Welk sneeuwbeeld nu, of None als het niet sneeuwt."""
        if not self._zr_active(t):
            return None
        return int(t * FPS) % FRAMES

    def zapruis_tick(self, t):
        if self._zr_active(t) or (self.zr_until and t < self.zr_until + 0.1):
            self.dirty = True              # elke tik een nieuw beeld, en na afloop één keer zonder
        elif self.zr_until:
            self.zr_until = 0.0
            self.dirty = True

    def zapruis_egg(self):
        """Zeven keer OK op de versie: de zapruis aan of uit."""
        t = time.time()
        n, last = self.zr_egg or (0, 0)
        n = n + 1 if t - last < EGG_GAP else 1
        self.zr_egg = (n, t)
        left = EGG_PRESSES - n
        if 0 < left <= 3:
            self.flash(f"Nog {left} keer…" if left > 1 else "Nog 1 keer…", seconds=1.2)
        if n >= EGG_PRESSES:
            self.zr_egg = None
            on = not self.settings["zapruis"]
            self.settings.set("zapruis_found", True)
            self.change_setting("zapruis", on)
            if on:
                self.flash("Zapruis aan", "Bij het overschakelen sneeuwt het even, zoals vroeger · "
                                          "uitzetten bij Uiterlijk", color=self.painter_accent(), seconds=6)
                self.zr_start, self.zr_until = t, t + 1.6        # meteen even laten zien
            else:
                self.flash("Zapruis uit", seconds=3)
            self.dirty = True


class ZapruisScreens:
    def draw_zapruis(self, idx):
        cache = self.__dict__.setdefault("_zapruis", {})
        key = (self.W, self.H)
        frames = cache.get(key)
        if frames is None:
            frames = [noise_frame(self.W, self.H, i, grain=max(2, self.S(3))) for i in range(FRAMES)]
            cache.clear()
            cache[key] = frames
        self.img.alpha_composite(frames[idx % len(frames)])
