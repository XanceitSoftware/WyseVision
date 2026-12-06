"""Het Wysevision-logo: een scherm met een golvende W, plus het woordmerk.

Alles wordt hier getekend, zodat logo en kleuren altijd bij het thema passen.
"""
import subprocess

from PIL import Image, ImageDraw, ImageFont

_FONTS = {}


def _font(size):
    if size not in _FONTS:
        path = ""
        try:
            path = subprocess.run(["fc-match", "-f", "%{file}", "Inter:style=Bold"],
                                  capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception:
            pass
        try:
            _FONTS[size] = ImageFont.truetype(path, size)
        except OSError:
            _FONTS[size] = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    return _FONTS[size]


def _spline(pts, n=80):
    """Catmull-Rom door de punten: een vloeiende lijn."""
    out = []
    P = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t
                                    + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(pts[-1])
    return out


def mark(size, accent):
    """Beeldmerk: scherm in de accentkleur met een uitgespaarde golf-W en een voetje."""
    S = max(16, int(size))
    acc = tuple(accent[:3]) + (255,)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, S - 1, int(S * 0.78)], radius=int(S * 0.2), fill=acc)
    d.rounded_rectangle([int(S * 0.32), int(S * 0.86), int(S * 0.68), int(S * 0.94)],
                        radius=max(1, int(S * 0.04)), fill=acc)
    # de W als doorzichtige uitsparing, zodat het merk op elke achtergrond werkt
    hole = Image.new("L", (S, S), 0)
    hd = ImageDraw.Draw(hole)
    k = S / 300
    r = 17 * k
    pts = [(62 * k, 92 * k), (104 * k, 178 * k), (150 * k, 112 * k), (196 * k, 178 * k), (238 * k, 92 * k)]
    for x, y in _spline(pts):
        hd.ellipse([x - r, y - r, x + r, y + r], fill=255)
    img.paste((0, 0, 0, 0), (0, 0), hole)
    return img


def wordmark(height, accent, text_color, name="Wysevision"):
    """Woordmerk: "Wyse" in tekstkleur, "vision" in de accentkleur."""
    f = _font(int(height))
    a, b = (name[:4], name[4:]) if name.lower().startswith("wyse") and len(name) > 4 else (name, "")
    wa, wb = f.getlength(a), f.getlength(b)
    W, H = int(wa + wb + 4), int(height * 1.35)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((0, H / 2), a, font=f, fill=tuple(text_color[:3]) + (255,), anchor="lm")
    if b:
        d.text((wa, H / 2), b, font=f, fill=tuple(accent[:3]) + (255,), anchor="lm")
    bbox = img.getchannel("A").getbbox()
    return img.crop(bbox) if bbox else img


def lockup(accent, text_color, name="Wysevision", width=1200):
    """Merk boven woordmerk, voor het opstartscherm."""
    m = mark(width * 0.3, accent)
    w = wordmark(width * 0.13, accent, text_color, name)
    gap = int(width * 0.06)
    W = max(m.width, w.width)
    img = Image.new("RGBA", (W, m.height + gap + w.height), (0, 0, 0, 0))
    img.alpha_composite(m, ((W - m.width) // 2, 0))
    img.alpha_composite(w, ((W - w.width) // 2, m.height + gap))
    bbox = img.getchannel("A").getbbox()
    return img.crop(bbox)
