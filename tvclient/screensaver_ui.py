"""Tekenen van de schermbeveiliging. Wordt aan Painter toegevoegd (zie onderaan ui.py)."""
from PIL import Image, ImageDraw

from . import ui as U

NIGHT_BG = (6, 9, 13, 255)
CARD = (16, 22, 28, 238)


class ScreensaverScreens:
    def _ss_picture(self, img, size):
        """Hoes als plaatje van size×size (geschaald), of None. Logo's tekent _ss_art zelf."""
        if not img:
            return None
        kind, key = img
        px = self.S(size)
        if kind == "radio":
            covers = getattr(self, "covers", None)
            return covers.get(key, px) if covers and key else None
        if kind == "sp":
            src = (getattr(self, "sp_covers", None) or {}).get(key)
        elif kind == "cd":
            src = getattr(self, "cd_cover", None)
        else:
            return None
        if src is None:
            return None
        cache = self.__dict__.setdefault("_ss_fit", {})
        ck = (kind, key, id(src), px)
        if ck not in cache:
            if len(cache) > 8:
                cache.clear()
            cache[ck] = src.convert("RGBA").resize((px, px), Image.LANCZOS)
        return cache[ck]

    def _ss_art(self, img, x, y, size, r):
        """Hoes, of anders het logo op een vlak, of anders een muzieknoot."""
        pic = self._ss_picture(img, size)
        if pic is not None:
            mask = Image.new("L", pic.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, pic.width - 1, pic.height - 1], radius=self.S(r), fill=255)
            self.img.paste(pic, (self.S(x), self.S(y)), mask)
            return pic
        self.rect(x, y, size, size, U.CHIP, r=r)
        if img and img[0] == "logo" and self.logo(img[1], x + size * 0.15, y + size * 0.15, size * 0.7, size * 0.7):
            return None
        S, cx, cy, k = self.S, x + size / 2, y + size / 2, size / 100
        col = U.TEXT3
        self.d.ellipse([S(cx - 22 * k), S(cy + 8 * k), S(cx - 2 * k), S(cy + 24 * k)], fill=col)
        self.rect(cx - 6 * k, cy - 26 * k, 4 * k, 44 * k, col)
        self.d.polygon([(S(cx - 2 * k), S(cy - 26 * k)), (S(cx + 22 * k), S(cy - 16 * k)),
                        (S(cx + 22 * k), S(cy - 6 * k)), (S(cx - 2 * k), S(cy - 16 * k))], fill=col)
        return None

    def _ss_color(self, img, pic):
        key = ("ss", img)
        cache = self.__dict__.setdefault("_radiocol", {})
        if key not in cache:
            from .radio import ambient_color
            cache[key] = (ambient_color(pic) if pic is not None else None) or tuple(self.accent[:3])
        return cache[key]

    def draw_screensaver(self, v):
        style = v["style"]
        x, y = v["pos"]
        if style == "hoes":
            self.rect(0, 0, 1280, 720, U.BGA)
            pic = self._ss_picture(v["img"], 320)
            self._ambient_bg(self._ss_color(v["img"], pic))
            sh = self.__dict__.setdefault("_ss_shadow", {})
            if self.S(1) not in sh:
                from PIL import ImageFilter
                s = Image.new("RGBA", (self.S(380), self.S(380)), (0, 0, 0, 0))
                ImageDraw.Draw(s).rounded_rectangle([self.S(30), self.S(40), self.S(350), self.S(360)],
                                                    radius=self.S(24), fill=(0, 0, 0, 120))
                sh.clear()
                sh[self.S(1)] = s.filter(ImageFilter.GaussianBlur(self.S(16)))
            self.img.alpha_composite(sh[self.S(1)], (max(0, self.S(x - 30)), max(0, self.S(y - 30))))
            self._ss_art(v["img"], x, y, 320, 22)
            tx, maxw = x + 356, 1280 - 64 - (x + 356)
            if v["title"]:
                n = self.wrap(tx, y + 150, v["title"], 34, maxw, 2, 700, U.TEXT, lh=1.15)
            else:
                n = 0
            ty = y + 150 + max(1, n) * 40 + 6
            if v["artist"]:
                self.text(tx, ty, v["artist"], 22, 500, U.TEXT2, maxw=maxw)
                ty += 36
            self.text(tx, ty, v["label"], 15, 400, U.TEXT3, maxw=maxw)
            self.text(tx, ty + 30, v["clock"], 20, 600, U.TEXT3)
        elif style == "klok":
            self.rect(0, 0, 1280, 720, NIGHT_BG)
            self.text(640 + x, 290 + y, v["clock"], 200, 400, (170, 186, 196, 255), anchor="mm")
            self.text(640 + x, 420 + y, v["date"], 26, 400, (96, 112, 124, 255), anchor="mm")
            if v["title"]:
                line = v["artist"] + (" · " if v["artist"] and v["label"] else "") + v["label"]
                w = min(560, max(self.width(v["title"], 20, 600), self.width(line, 16)) + 72)
                bx = 640 + x - w / 2
                self._ss_art(v["img"], bx, 500 + y, 56, 10)
                self.text(bx + 72, 506 + y, v["title"], 20, 600, (150, 166, 176, 255), maxw=w - 72)
                self.text(bx + 72, 536 + y, line, 16, 400, (96, 112, 124, 255), maxw=w - 72)
        else:
            self.rect(0, 0, 1280, 720, (0, 0, 0, 255))
            self.text(x, y, v["clock"], 40, 400, (72, 80, 88, 255))
            line = " · ".join(s for s in (v["title"], v["artist"]) if s)
            if line:
                self.text(x, y + 56, line, 14, 400, (52, 58, 64, 255), maxw=1220 - x)
        song = v.get("song")
        if song:
            self.rect(340, 190, 600, 220, CARD, r=28)
            self._ss_art(song["img"], 370, 220, 160, 16)
            self.text(560, 236, "NU TE HOREN", 13, 700, self.accent)
            n = self.wrap(560, 262, song["title"], 30, 350, 2, 700, (238, 242, 246, 255), lh=1.15)
            if song["artist"]:
                self.text(560, 262 + n * 35 + 10, song["artist"], 20, 500, (167, 180, 196, 255), maxw=350)
