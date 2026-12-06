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
    return THEMES.get(name) or THEMES[DEFAULT]


def hex_of(rgb):
    return "#%02x%02x%02x" % tuple(rgb[:3])
