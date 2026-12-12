"""Thema's: kleuren van alle schermen. Elk thema heeft ook een eigen accentkleur."""

THEMES = {
    "nacht": {
        "name": "Nacht", "desc": "Donker, rustig, blauwzwart",
        "bg": (8, 11, 16), "panel_alpha": 235, "text": (238, 242, 246), "text2": (167, 180, 196),
        "text3": (135, 150, 168), "line": (38, 48, 64), "row_sel": (28, 42, 54), "cell": (26, 34, 48),
        "chip": (20, 26, 35), "border": (58, 71, 90), "cell_text": (213, 221, 230), "on_accent": (8, 11, 16),
        "accent": "#4fd1c5",
    },
    "grafiet": {
        "name": "Grafiet", "desc": "Neutraal grijs met oranje",
        "bg": (15, 15, 17), "panel_alpha": 238, "text": (242, 242, 242), "text2": (178, 178, 184),
        "text3": (145, 145, 152), "line": (50, 50, 55), "row_sel": (42, 42, 48), "cell": (34, 34, 38),
        "chip": (25, 25, 28), "border": (74, 74, 80), "cell_text": (222, 222, 226), "on_accent": (15, 15, 17),
        "accent": "#f5a524",
    },
    "oceaan": {
        "name": "Oceaan", "desc": "Diep marineblauw",
        "bg": (6, 16, 32), "panel_alpha": 238, "text": (236, 244, 252), "text2": (165, 186, 214),
        "text3": (130, 154, 186), "line": (30, 50, 82), "row_sel": (24, 48, 86), "cell": (19, 37, 66),
        "chip": (12, 27, 50), "border": (52, 78, 118), "cell_text": (212, 226, 244), "on_accent": (6, 16, 32),
        "accent": "#7aa7ff",
    },
    "wadden": {
        "name": "Wadden", "desc": "Zeegroen met zandkleur",
        "bg": (12, 22, 24), "panel_alpha": 238, "text": (242, 240, 232), "text2": (186, 194, 188),
        "text3": (150, 162, 158), "line": (38, 54, 56), "row_sel": (32, 52, 54), "cell": (25, 41, 43),
        "chip": (18, 31, 33), "border": (64, 86, 88), "cell_text": (222, 228, 224), "on_accent": (12, 22, 24),
        "accent": "#e8c37a",
    },
    "retro": {
        "name": "Retro", "desc": "Zoals teletekst vroeger: blauw met geel",
        "bg": (4, 6, 42), "panel_alpha": 240, "text": (255, 255, 255), "text2": (130, 228, 240),
        "text3": (160, 170, 220), "line": (42, 52, 116), "row_sel": (22, 32, 104), "cell": (17, 24, 84),
        "chip": (11, 15, 62), "border": (84, 94, 176), "cell_text": (255, 255, 255), "on_accent": (4, 6, 42),
        "accent": "#ffe14d",
    },
    "bos": {
        "name": "Bos", "desc": "Diep dennengroen met mosgroen",
        "bg": (10, 20, 14), "panel_alpha": 238, "text": (236, 242, 232), "text2": (172, 192, 170),
        "text3": (138, 160, 138), "line": (36, 56, 42), "row_sel": (30, 54, 38), "cell": (23, 41, 29),
        "chip": (16, 30, 21), "border": (60, 88, 66), "cell_text": (214, 228, 210), "on_accent": (10, 20, 14),
        "accent": "#9bd36a",
    },
    "aubergine": {
        "name": "Aubergine", "desc": "Donkerpaars met roze",
        "bg": (20, 10, 26), "panel_alpha": 238, "text": (246, 238, 246), "text2": (196, 174, 204),
        "text3": (164, 142, 176), "line": (58, 36, 70), "row_sel": (56, 30, 70), "cell": (42, 24, 54),
        "chip": (31, 17, 40), "border": (92, 62, 108), "cell_text": (232, 218, 236), "on_accent": (20, 10, 26),
        "accent": "#ff7ab6",
    },
    "koffie": {
        "name": "Koffie", "desc": "Warm donkerbruin met karamel",
        "bg": (22, 15, 11), "panel_alpha": 238, "text": (244, 236, 226), "text2": (200, 182, 162),
        "text3": (168, 148, 128), "line": (60, 44, 34), "row_sel": (58, 40, 28), "cell": (44, 31, 23),
        "chip": (33, 23, 17), "border": (96, 74, 58), "cell_text": (232, 220, 206), "on_accent": (22, 15, 11),
        "accent": "#e0a35e",
    },
    "fryslan": {
        "name": "Fryslân", "desc": "Blauw en wit van de Friese vlag, met pompeblêdrood",
        "bg": (8, 22, 54), "panel_alpha": 240, "text": (255, 255, 255), "text2": (196, 212, 238),
        "text3": (156, 176, 212), "line": (36, 60, 108), "row_sel": (26, 56, 112), "cell": (20, 44, 92),
        "chip": (14, 33, 74), "border": (70, 100, 156), "cell_text": (240, 246, 255), "on_accent": (255, 255, 255),
        "accent": "#e3263b",
    },
    "mint": {
        "name": "Mint", "desc": "Licht en fris, mintgroen met zeeblauw",
        "bg": (234, 245, 240), "panel_alpha": 244, "text": (16, 36, 34), "text2": (58, 92, 86),
        "text3": (88, 118, 112), "line": (198, 222, 214), "row_sel": (206, 234, 224), "cell": (220, 238, 231),
        "chip": (226, 241, 235), "border": (168, 204, 194), "cell_text": (28, 56, 52), "on_accent": (255, 255, 255),
        "accent": "#0f8a7e",
    },
    "roze": {
        "name": "Roze", "desc": "Licht, zacht roze met framboos",
        "bg": (250, 238, 240), "panel_alpha": 244, "text": (44, 20, 30), "text2": (104, 66, 80),
        "text3": (136, 100, 112), "line": (234, 208, 216), "row_sel": (244, 218, 226), "cell": (244, 226, 231),
        "chip": (246, 232, 236), "border": (214, 172, 186), "cell_text": (66, 34, 46), "on_accent": (255, 255, 255),
        "accent": "#c2185b",
    },
    "licht": {
        "name": "Licht", "desc": "Lichte panelen; witte zenderlogo's zijn minder goed te zien",
        "bg": (244, 245, 247), "panel_alpha": 242, "text": (20, 24, 30), "text2": (66, 76, 90),
        "text3": (92, 102, 116), "line": (208, 213, 220), "row_sel": (222, 229, 238), "cell": (230, 234, 240),
        "chip": (235, 238, 242), "border": (186, 194, 205), "cell_text": (36, 44, 54), "on_accent": (255, 255, 255),
        "accent": "#16788a",
    },
    "zand": {
        "name": "Zand", "desc": "Warm en licht, crème met terracotta",
        "bg": (245, 236, 224), "panel_alpha": 244, "text": (38, 28, 20), "text2": (96, 78, 62),
        "text3": (128, 110, 94), "line": (224, 210, 194), "row_sel": (236, 220, 202), "cell": (238, 226, 212),
        "chip": (240, 230, 218), "border": (206, 186, 164), "cell_text": (56, 42, 30), "on_accent": (255, 255, 255),
        "accent": "#c2662d",
    },
    "contrast": {
        "name": "Hoog contrast", "desc": "Zwart, wit en geel; extra goed leesbaar",
        "bg": (0, 0, 0), "panel_alpha": 250, "text": (255, 255, 255), "text2": (238, 238, 238),
        "text3": (215, 215, 215), "line": (96, 96, 96), "row_sel": (52, 52, 52), "cell": (32, 32, 32),
        "chip": (20, 20, 20), "border": (210, 210, 210), "cell_text": (255, 255, 255), "on_accent": (0, 0, 0),
        "accent": "#ffd400",
    },
}

DEFAULT = "nacht"


def get(name):
    return THEMES.get(name) or CUSTOM.get(name) or THEMES[DEFAULT]


def hex_of(rgb):
    return "#%02x%02x%02x" % tuple(rgb[:3])


# == Eigen thema's ===========================================================
# Een eigen thema bewaar je als een paar keuzes (kleur, helderheid, accent ...).
# Alle andere kleuren worden daaruit berekend, zodat het altijd leesbaar blijft.
import colorsys  # noqa: E402

HUES = [("grijs", "Neutraal grijs", None), ("blauw", "Blauw", 215), ("nachtblauw", "Nachtblauw", 228),
        ("petrol", "Petrol", 188), ("groen", "Groen", 145), ("olijf", "Olijf", 72), ("bruin", "Bruin", 26),
        ("wijnrood", "Wijnrood", 350), ("paars", "Paars", 275), ("roze", "Roze", 325), ("zand", "Zand", 38)]
LEVELS = [("zwart", "Bijna zwart", 0.04, 0.45), ("donker", "Donker", 0.085, 0.62),
          ("gedempt", "Gedempt", 0.15, 0.42), ("licht", "Licht", 0.95, 0.45)]
PANELS = [("doorzichtig", "Doorzichtig", 205), ("half", "Half", 236), ("dicht", "Dicht", 252)]
CONTRASTS = [("zacht", "Zacht", 0.60, 0.48), ("normaal", "Normaal", 0.72, 0.60), ("sterk", "Sterk", 0.88, 0.78)]
MAX_CUSTOM = 6

CUSTOM = {}          # id -> afgeleid thema (zelfde vorm als THEMES)


def _opt(table, key):
    for row in table:
        if row[0] == key:
            return row
    return table[1] if len(table) > 1 else table[0]


def _hls(h, light, sat):
    r, g, b = colorsys.hls_to_rgb(((h or 0) % 360) / 360, light, sat if h is not None else 0)
    return (round(r * 255), round(g * 255), round(b * 255))


def _mix(a, b, f):
    return tuple(round(a[i] + (b[i] - a[i]) * f) for i in range(3))


def _rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def luminance(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def new_spec(name="Mijn thema", accent="#4fd1c5"):
    return {"name": name, "hue": "blauw", "level": "donker", "accent": accent, "panel": "half",
            "contrast": "normaal"}


def describe(spec):
    hue, level = _opt(HUES, spec.get("hue"))[1], _opt(LEVELS, spec.get("level"))[1]
    return "Eigen thema: %s, %s" % (level.lower(), hue.lower())


def derive(spec):
    """Maakt van een paar keuzes een volledig thema."""
    _, _, h = _opt(HUES, spec.get("hue"))
    _, _, light, sat = _opt(LEVELS, spec.get("level"))
    alpha = _opt(PANELS, spec.get("panel"))[2]
    _, _, f2, f3 = _opt(CONTRASTS, spec.get("contrast"))
    accent = spec.get("accent") or "#4fd1c5"
    acc = _rgb(accent)
    bg = _hls(h, light, sat)
    is_light = light > 0.5
    text = _hls(h, 0.10, sat * 0.6) if is_light else _hls(h, 0.95, sat * 0.35)
    if is_light:                    # in een licht thema werkt alles iets sterker
        f2, f3 = min(0.92, f2 + 0.08), min(0.85, f3 + 0.1)
    on_accent = (255, 255, 255) if luminance(acc) < 0.42 else (bg if not is_light else (16, 18, 22))
    # vlakken en lijnen kleuren mee met de gekozen kleur, tekst blijft (bijna) neutraal
    tint = _hls(h, 0.30, min(1.0, sat * 0.8)) if is_light else _hls(h, 0.78, min(1.0, sat * 1.1))
    return {
        "name": (spec.get("name") or "Mijn thema").strip()[:24], "desc": describe(spec), "custom": True,
        "bg": bg, "panel_alpha": alpha, "text": text,
        "text2": _mix(bg, text, f2), "text3": _mix(bg, text, f3),
        "line": _mix(bg, tint, 0.16), "row_sel": _mix(_mix(bg, tint, 0.15), acc, 0.10),
        "cell": _mix(bg, tint, 0.11), "chip": _mix(bg, tint, 0.065), "border": _mix(bg, tint, 0.32),
        "cell_text": _mix(bg, text, 0.9), "on_accent": on_accent, "accent": accent,
    }


def set_custom(specs):
    """Eigen thema's uit de instellingen laden ({'eigen1': spec, ...})."""
    CUSTOM.clear()
    for key in sorted(specs or {}, key=lambda k: int(k[5:]) if k[5:].isdigit() else 0):
        try:
            CUSTOM[key] = derive(specs[key])
        except Exception:
            pass


def is_custom(name):
    return str(name).startswith("eigen")


def all_names():
    return list(THEMES) + list(CUSTOM)


def free_id(specs):
    n = 1
    while f"eigen{n}" in (specs or {}):
        n += 1
    return f"eigen{n}"
