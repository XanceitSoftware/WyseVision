"""Hardcover-omslag voor Drukwerknodig (A4 staand).

Bestand: (472 + rug) x 343 mm, geen afloop en geen snijtekens. Rondom 19 mm omvouw,
voor- en achterplat elk 217 x 305 mm. De achtergrond en het beeld worden op 300 dpi
gerasterd (gloed, schaduwen, schuine schermen); alle tekst staat er als vector bovenop.
"""
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from tvclient import brand  # noqa: E402

DPI = 300
PX = DPI / 25.4                      # pixels per mm
WRAP, PANEL_W, PANEL_H = 19, 217, 305
HINGE = 9                            # kneep: strook naast de rug waar niets belangrijks mag staan
EDGE = 9                             # afstand tot de buitenrand van het plat

BG0 = (8, 11, 16)
BG1 = (12, 22, 32)
TEAL = (79, 209, 197)
TEAL_D = (26, 165, 151)
WHITE = colors.white
SOFT = colors.HexColor("#a7b4c4")
TEAL_C = colors.HexColor("#4fd1c5")
DIM = colors.HexColor("#6f7d8f")


def P(v):
    return int(round(v * PX))


# ---------------------------------------------------------------- raster-hulp
def radial(size, center, radius, color, alpha):
    """Zachte cirkelvormige gloed als RGBA-laag."""
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((xx - center[0]) ** 2 + (yy - center[1]) ** 2) / radius
    a = np.clip(1 - d, 0, 1) ** 2.2 * alpha
    layer = np.zeros((h, w, 4), np.uint8)
    layer[..., :3] = color
    layer[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(layer, "RGBA")


def rounded(img, radius):
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, img.size[0] - 1, img.size[1] - 1], radius=radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(m)
    return out


def coeffs(src, dst):
    """Coëfficiënten voor Image.transform(PERSPECTIVE): dst-punt -> src-punt."""
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); B.append(v)
    return np.linalg.solve(np.array(A, float), np.array(B, float)).tolist()


def warp(img, quad, canvas_size):
    """Plak img vervormd in de vierhoek quad (lb, rb, ro, lo volgorde: lb, rb, ro, lo = tl, tr, br, bl)."""
    w, h = img.size
    c = coeffs([(0, 0), (w, 0), (w, h), (0, h)], quad)
    return img.convert("RGBA").transform(canvas_size, Image.PERSPECTIVE, c, Image.BICUBIC)


def shadow(base, mask_layer, offset, blur, opacity, color=(0, 0, 0)):
    a = mask_layer.getchannel("A").point(lambda v: int(v * opacity))
    sh = Image.new("RGBA", base.size, color + (0,))
    sh.putalpha(a)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    moved = Image.new("RGBA", base.size, (0, 0, 0, 0))
    moved.paste(sh, offset)
    base.alpha_composite(moved)


def tv(img_path, w_mm):
    """Schermafdruk in een dun tv-kader, als RGBA in pixels."""
    shot = Image.open(img_path).convert("RGB")
    w = P(w_mm)
    h = int(w * shot.size[1] / shot.size[0])
    b = P(2.2)
    frame = Image.new("RGBA", (w + 2 * b, h + 2 * b), (0, 0, 0, 0))
    d = ImageDraw.Draw(frame)
    d.rounded_rectangle([0, 0, frame.size[0] - 1, frame.size[1] - 1], radius=P(2.4), fill=(14, 18, 24, 255),
                        outline=(60, 72, 86, 255), width=max(2, P(0.25)))
    frame.paste(shot.resize((w, h), Image.LANCZOS), (b, b))
    # glanslijn langs de bovenrand
    d.line([(P(3), P(0.35)), (frame.size[0] - P(3), P(0.35))], fill=(120, 140, 160, 255), width=max(1, P(0.15)))
    return frame


def phone(img_path, w_mm):
    shot = Image.open(img_path).convert("RGB")
    sw = P(w_mm)
    sh = int(sw * shot.size[1] / shot.size[0])
    b = P(1.8)
    body = Image.new("RGBA", (sw + 2 * b, sh + 2 * b), (0, 0, 0, 0))
    d = ImageDraw.Draw(body)
    d.rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=P(6), fill=(16, 19, 25, 255),
                        outline=(78, 92, 108, 255), width=max(2, P(0.35)))
    scr = rounded(shot.resize((sw, sh), Image.LANCZOS), P(4.4))
    body.alpha_composite(scr, (b, b))
    cx = body.size[0] // 2
    d = ImageDraw.Draw(body)
    d.rounded_rectangle([cx - P(5), b + P(1.4), cx + P(5), b + P(3.2)], radius=P(1), fill=(6, 8, 10, 255))
    return body


# ---------------------------------------------------------------- achtergrond + beeld
def raster(spine):
    cw, ch = 2 * PANEL_W + spine + 2 * WRAP, PANEL_H + 2 * WRAP
    W, H = P(cw), P(ch)
    back_x, spine_x = WRAP, WRAP + PANEL_W
    front_x = spine_x + spine

    # basis: verticaal verloop
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    base = np.zeros((H, W, 3), np.float32)
    for i in range(3):
        base[..., i] = BG0[i] + (BG1[i] - BG0[i]) * (1 - t) * 0.6
    img = Image.fromarray(base.astype(np.uint8), "RGB").convert("RGBA")

    # gloed: rechtsboven op de voorkant, achter het beeld, en links onder op de achterkant
    img.alpha_composite(radial(img.size, (P(front_x + 180), P(WRAP + 40)), P(190), TEAL_D, 0.38))
    img.alpha_composite(radial(img.size, (P(front_x + 110), P(WRAP + 210)), P(140), TEAL, 0.22))
    img.alpha_composite(radial(img.size, (P(back_x + 20), P(WRAP + 290)), P(170), TEAL_D, 0.22))

    # signaalgolven vanuit de hoek rechtsboven (omroep-motief), heel subtiel
    waves = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(waves)
    cx, cy = P(front_x + PANEL_W + 10), P(WRAP - 10)
    for k in range(1, 15):
        r = P(26 * k)
        a = int(34 * (1 - k / 15))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=TEAL + (a,), width=max(2, P(0.35)))
    img.alpha_composite(waves)

    # puntjesraster dat naar het midden toe vervaagt
    dots = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(dots)
    step, r = 7, P(0.32)
    for gx in np.arange(3, cw, step):
        for gy in np.arange(3, ch, step):
            f = abs((gx - cw / 2) / (cw / 2))
            a = int(26 * f ** 2)
            if a > 2:
                x, y = P(gx), P(gy)
                d.ellipse([x - r, y - r, x + r, y + r], fill=(160, 190, 210, a))
    img.alpha_composite(dots)

    # rug: iets donkerder vlak met een turkoois accent boven en onder
    sp = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(sp)
    d.rectangle([P(spine_x), 0, P(front_x), H], fill=(5, 7, 10, 150))
    img.alpha_composite(sp)

    # ---------------- voorkant: collage
    fx, fy = front_x, WRAP
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))

    # tweede scherm, achter en links, gedimd
    g = tv(os.path.join(HERE, "img/04-tvgids.jpg"), 118)
    gw, gh = g.size
    x0, y0 = P(fx + 14), P(fy + 134)
    quad = [(x0, y0 + P(10)), (x0 + gw * 0.86, y0), (x0 + gw * 0.86, y0 + gh * 0.93), (x0, y0 + gh * 0.88 + P(4))]
    gl = warp(g, quad, img.size)
    arr = np.array(gl).astype(np.float32)
    arr[..., :3] *= 0.55
    gl = Image.fromarray(arr.astype(np.uint8), "RGBA")
    shadow(lay, gl, (P(2), P(5)), P(5), 0.7)
    lay.alpha_composite(gl)

    # hoofdscherm: het startmenu, schuin in beeld
    m = tv(os.path.join(HERE, "img/18-menu.jpg"), 150)
    mw, mh = m.size
    x0, y0 = P(fx + 46), P(fy + 158)
    quad = [(x0, y0), (x0 + mw * 0.9, y0 + P(9)), (x0 + mw * 0.9, y0 + mh * 0.9 - P(3)), (x0, y0 + mh)]
    ml = warp(m, quad, img.size)
    glow = Image.new("RGBA", img.size, TEAL + (0,))
    glow.putalpha(ml.getchannel("A").point(lambda v: int(v * 0.55)))
    glow = glow.filter(ImageFilter.GaussianBlur(P(9)))
    lay.alpha_composite(glow)
    shadow(lay, ml, (P(3), P(7)), P(6), 0.85)
    lay.alpha_composite(ml)

    # weerspiegeling onder het hoofdscherm
    refl = ml.transpose(Image.FLIP_TOP_BOTTOM)
    bottom = y0 + mh
    top_of_flip = H - bottom
    shifted = Image.new("RGBA", img.size, (0, 0, 0, 0))
    shifted.paste(refl, (0, bottom - top_of_flip + P(1.5)))
    fade = np.zeros((H, W), np.float32)
    span = P(22)
    rows = np.arange(H)
    ramp = np.clip(1 - (rows - bottom) / span, 0, 1) * (rows >= bottom) * 0.16
    fade[:] = ramp[:, None]
    a = np.array(shifted.getchannel("A")).astype(np.float32) * fade
    shifted.putalpha(Image.fromarray(a.astype(np.uint8)))
    lay.alpha_composite(shifted)

    # telefoon, rechtsvoor, licht gekanteld
    ph = phone(os.path.join(HERE, "img/10m-telefoon-gids.jpg"), 40)
    ph = ph.rotate(-7, resample=Image.BICUBIC, expand=True)
    pl = Image.new("RGBA", img.size, (0, 0, 0, 0))
    pl.paste(ph, (P(fx + PANEL_W - EDGE - 4) - ph.size[0], P(fy + 180)), ph)
    shadow(lay, pl, (P(3), P(6)), P(5), 0.9)
    lay.alpha_composite(pl)

    # alles van de voorkant binnen het voorplat + omvouw houden (niet over de rug)
    clip = Image.new("L", img.size, 0)
    ImageDraw.Draw(clip).rectangle([P(front_x), 0, W, H], fill=255)
    la = np.minimum(np.array(lay.getchannel("A")), np.array(clip))
    lay.putalpha(Image.fromarray(la))
    img.alpha_composite(lay)

    # ---------------- achterkant: strook met drie schermen
    bx, by = back_x + EDGE + 6, WRAP + 190
    shots = ["16-opnames.jpg", "22-teletekst.jpg", "95-spotify.jpg"]
    gap = 5
    sw = (PANEL_W - 2 * EDGE - 12 - HINGE - 2 * gap) / 3
    bl = Image.new("RGBA", img.size, (0, 0, 0, 0))
    for i, name in enumerate(shots):
        s = tv(os.path.join(HERE, "img", name), sw - 4.4)
        tmp = Image.new("RGBA", img.size, (0, 0, 0, 0))
        tmp.paste(s, (P(bx + i * (sw + gap)), P(by)), s)
        shadow(bl, tmp, (P(1), P(3)), P(3), 0.8)
        bl.alpha_composite(tmp)
    img.alpha_composite(bl)

    # korrel tegen banding in de print
    rnd = np.random.default_rng(7).normal(0, 2.2, (H, W, 1)).astype(np.float32)
    arr = np.array(img.convert("RGB")).astype(np.float32) + rnd
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB"), sw


# ---------------------------------------------------------------- vector-tekst
def draw(c, spine, version, pages, parts, url, qr_url):
    cw, ch = 2 * PANEL_W + spine + 2 * WRAP, PANEL_H + 2 * WRAP
    bg, shot_w = raster(spine)
    tmp = os.path.join(HERE, ".omslag-raster.jpg")
    bg.save(tmp, quality=93, dpi=(DPI, DPI), subsampling=0)
    c.drawImage(tmp, 0, 0, cw * mm, ch * mm)
    os.remove(tmp)

    back_x, spine_x = WRAP, WRAP + PANEL_W
    front_x = spine_x + spine

    def Y(top_mm):                      # van "mm vanaf de bovenkant van het plat" naar ReportLab
        return (WRAP + PANEL_H - top_mm) * mm

    mark_img = ImageReader(brand.mark(1200, TEAL))

    # ---------------- voorkant
    x = (front_x + HINGE + 10) * mm
    c.setFillColor(TEAL_C)
    c.setFont("Inter-Bold", 9.5)
    _spaced(c, x, Y(30), "HET COMPLETE HANDBOEK")
    size = 70
    c.setFont("Inter-ExtraBold", size)
    c.setFillColor(WHITE)
    c.drawString(x - 1.2 * mm, Y(62), "Wyse")
    c.setFillColor(TEAL_C)
    c.drawString(x - 1.2 * mm + stringWidth("Wyse", "Inter-ExtraBold", size), Y(62), "vision")
    c.setFillColor(WHITE)
    c.setFont("Inter-SemiBold", 19)
    c.drawString(x, Y(82), "Tv kijken zoals jij het wilt.")
    c.setFillColor(SOFT)
    c.setFont("Inter", 11.5)
    for i, line in enumerate(["Van installeren tot dagelijks gebruik: zappen, opnemen,",
                              "de tv-gids, apps, je telefoon als afstandsbediening en meer."]):
        c.drawString(x, Y(92 + i * 5.6), line)
    # voet van de voorkant
    c.drawImage(mark_img, x, Y(293), 9 * mm, 9 * mm, mask="auto")
    c.setFillColor(WHITE)
    c.setFont("Inter-Bold", 10)
    c.drawString(x + 12 * mm, Y(288.2), "Dell Wyse 3040  ·  tvheadend")
    c.setFillColor(SOFT)
    c.setFont("Inter", 8.5)
    c.drawString(x + 12 * mm, Y(292.2), f"Versie {version}")

    # ---------------- rug
    c.saveState()
    c.translate((spine_x + spine / 2) * mm, (WRAP + PANEL_H / 2) * mm)
    c.rotate(-90)
    fs = max(7, min(16, spine * 0.95))
    title_w = stringWidth("Wysevision", "Inter-ExtraBold", fs)
    sub = "het complete handboek"
    sub_fs = fs * 0.62
    sub_w = stringWidth(sub, "Inter-Medium", sub_fs)
    gap = 4 * mm
    total = title_w + gap + sub_w
    sx = -total / 2 + 6 * mm
    c.setFont("Inter-ExtraBold", fs)
    c.setFillColor(WHITE)
    c.drawString(sx, -fs * 0.36, "Wyse")
    c.setFillColor(TEAL_C)
    c.drawString(sx + stringWidth("Wyse", "Inter-ExtraBold", fs), -fs * 0.36, "vision")
    c.setFillColor(SOFT)
    c.setFont("Inter-Medium", sub_fs)
    c.drawString(sx + title_w + gap, -sub_fs * 0.36, sub)
    vs = f"v{version}"
    c.setFont("Inter-Bold", sub_fs)
    c.setFillColor(TEAL_C)
    c.drawRightString(PANEL_H / 2 * mm - 14 * mm, -sub_fs * 0.36, vs)
    c.restoreState()
    ms = min(spine * 0.62, 10)
    c.drawImage(mark_img, (spine_x + spine / 2 - ms / 2) * mm, Y(14 + ms), ms * mm, ms * mm, mask="auto")

    # ---------------- achterkant
    bx = (back_x + EDGE + 6) * mm
    tw = (PANEL_W - 2 * EDGE - 12 - HINGE) * mm
    c.setFillColor(TEAL_C)
    c.setFont("Inter-Bold", 9.5)
    _spaced(c, bx, Y(30), f"WYSEVISION {version}")
    c.setFillColor(WHITE)
    c.setFont("Inter-ExtraBold", 25)
    c.drawString(bx, Y(43), "Je eigen tv-ontvanger,")
    c.drawString(bx, Y(53), "van begin tot eind uitgelegd.")
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph
    blurb = ("Wysevision maakt van een kleine Dell Wyse 3040 een complete tv-ontvanger voor je tvheadend-server. "
             "Geen Kodi, geen gedoe: de Wyse start meteen op in tv. Dit handboek legt alles uit, met tientallen "
             "schermafdrukken, stap-voor-stap-instructies en een hoofdstuk vol oplossingen als er iets niet werkt.")
    p = Paragraph(blurb, ParagraphStyle("b", fontName="Inter", fontSize=11, leading=16.5, textColor=SOFT))
    _, h = p.wrap(tw, 60 * mm)
    p.drawOn(c, bx, Y(62) - h)

    feats = [("Zappen en minigids", "snel kiezen zonder het beeld te verlaten"),
             ("Pauzeren en opnemen", "terugspoelen, uitgesteld kijken, opnames"),
             ("Tv-gids", "met herinneringen en zoeken"),
             ("Reclame overslaan", "één druk op de knop in opnames"),
             ("Telefoon als afstandsbediening", "scan de QR-code, klaar"),
             ("Kijken in een andere kamer", "verder waar je was, op elke Wyse"),
             ("Radio, YouTube, Twitch, Spotify", "en teletekst, alles in één menu"),
             ("Back-up op een USB-stick", "instellingen veilig en zo teruggezet")]
    col_w = (tw - 8 * mm) / 2
    top = 104
    for i, (a, b) in enumerate(feats):
        cx = bx + (i % 2) * (col_w + 8 * mm)
        cy = Y(top + (i // 2) * 15)
        c.setFillColor(TEAL_C)
        c.circle(cx + 1.6 * mm, cy + 1.2 * mm, 1.6 * mm, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#080b10"))
        c.setFont("Inter-ExtraBold", 7)
        c.drawCentredString(cx + 1.6 * mm, cy + 0.45 * mm, str(i + 1))
        c.setFillColor(WHITE)
        c.setFont("Inter-Bold", 10.5)
        c.drawString(cx + 5.5 * mm, cy, a)
        c.setFillColor(SOFT)
        c.setFont("Inter", 9)
        c.drawString(cx + 5.5 * mm, cy - 4.6 * mm, b)

    c.setFillColor(DIM)
    c.setFont("Inter-Medium", 8.5)
    caps = ["Opnames", "Teletekst", "Spotify"]
    for i, cap in enumerate(caps):
        c.drawString(bx + i * (shot_w + 5) * mm, Y(190 + (shot_w - 4.4) * 9 / 16 + 4.4 + 5), cap)

    # voet: QR + gegevens
    qr = _qr(qr_url)
    q = 24
    qy = 293
    c.setFillColor(WHITE)
    c.roundRect(bx, Y(qy), q * mm, q * mm, 2 * mm, stroke=0, fill=1)
    c.drawImage(ImageReader(qr), bx + 1.6 * mm, Y(qy) + 1.6 * mm, (q - 3.2) * mm, (q - 3.2) * mm)
    tx = bx + (q + 6) * mm
    c.setFillColor(WHITE)
    c.setFont("Inter-Bold", 10.5)
    c.drawString(tx, Y(qy - q + 5), "Broncode, updates en nieuws")
    c.setFillColor(TEAL_C)
    c.setFont("Inter-Medium", 9.5)
    c.drawString(tx, Y(qy - q + 10.5), url)
    c.setFillColor(SOFT)
    c.setFont("Inter", 9)
    c.drawString(tx, Y(qy - q + 17), f"{pages} pagina's  ·  {parts} delen  ·  versie {version}")
    c.drawImage(mark_img, bx + tw - 12 * mm, Y(qy), 12 * mm, 12 * mm, mask="auto")


def _spaced(c, x, y, s, space=2.2):
    c.saveState()
    t = c.beginText(x, y)
    t.setFont("Inter-Bold", 9.5)
    t.setCharSpace(space)
    t.textOut(s)
    t.setCharSpace(0)
    c.drawText(t)
    c.restoreState()


def _qr(url):
    import qrcode
    q = qrcode.QRCode(border=0, box_size=20, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(url)
    q.make(fit=True)
    return q.make_image(fill_color=(8, 11, 16), back_color="white").convert("RGB")
