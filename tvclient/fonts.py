"""Lettertypes voor de menu's.

Ingebouwd: vrije lettertypes uit Debian-pakketten (geen bestanden in de repository).
Eigen lettertypes: zet .ttf/.otf-bestanden in /var/lib/tvclient/fonts; elke familie die daar
staat verschijnt in Instellingen → Weergave → Lettertype. Ontbreekt een dik gewicht
(bijv. alleen Regular), dan wordt de letter iets aangedikt.
"""
import glob
import os
import subprocess
import time

from PIL import ImageFont

USER_DIR = os.environ.get("TVCLIENT_FONTS", "/var/lib/tvclient/fonts")

# sleutel, naam in het menu, fontconfig-familie, korte uitleg
BUILTIN = [
    ("inter", "Inter", "Inter", "Strak en neutraal (standaard)"),
    ("opensans", "Open Sans", "Open Sans", "Vriendelijk en rond, rustig voor lange teksten"),
    ("plex", "IBM Plex Sans", "IBM Plex Sans", "Technisch, met karakter"),
    ("atkinson", "Atkinson Hyperlegible", "Atkinson Hyperlegible", "Extra goed leesbaar van afstand"),
    ("montserrat", "Montserrat", "Montserrat", "Breed en modern, opvallend"),
    ("roboto", "Roboto", "Roboto", "Bekend van Android en Google TV"),
]
WEIGHTS = (400, 500, 600, 700)
# fontconfig-gewichten: regular 80, medium 100, semibold 180, bold 200
FC = {400: 80, 500: 100, 600: 180, 700: 200}
STYLE_WEIGHT = [("black", 900), ("heavy", 900), ("extrabold", 800), ("ultrabold", 800), ("semibold", 600),
                ("demibold", 600), ("demi", 600), ("bold", 700), ("medium", 500), ("book", 400),
                ("regular", 400), ("normal", 400), ("roman", 400), ("extralight", 200), ("ultralight", 200),
                ("light", 300), ("thin", 100)]


def _style_weight(style):
    s = (style or "").lower().replace(" ", "").replace("-", "")
    for word, w in STYLE_WEIGHT:
        if word in s:
            return w
    return 400


_FC = {}
_USER = [0.0, None]


def _fc_faces(family):
    """[(gewicht 100..900, pad)] van een geïnstalleerde familie, zonder cursief (onthouden)."""
    if family not in _FC:
        _FC[family] = _fc_faces_uncached(family)
    return _FC[family]


def _fc_faces_uncached(family):
    try:
        out = subprocess.run(["fc-list", f"{family}", "file", "style", "weight", "family"],
                             capture_output=True, text=True, timeout=4).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    faces = []
    for line in out.splitlines():
        parts = line.split(":")
        if len(parts) < 2:
            continue
        path = parts[0].strip()
        meta = ":".join(parts[1:])
        fams = meta.split("family=")[-1].split(":")[0].split(",") if "family=" in meta else []
        if fams and family.lower() not in (f.strip().lower() for f in fams):
            continue
        style = meta.split("style=")[-1].split(":")[0] if "style=" in meta else ""
        if any(w in style.lower() for w in ("italic", "oblique", "condensed", "narrow", "expanded")):
            continue
        if not path.lower().endswith((".ttf", ".otf")):
            continue                     # variabele/bitmap-formaten overslaan
        st = style.split(",")[0].lower()
        faces.append((_style_weight(st), path, st))
    static = [f for f in faces if "[" not in os.path.basename(f[1])]
    if static:
        faces = static
    # per gewicht één bestand; "Regular" gaat voor varianten als "Text" of "Book"
    best = {}
    for w, path, st in faces:
        rank = 0 if st in ("regular", "medium", "semibold", "bold") else 1
        if w not in best or rank < best[w][0]:
            best[w] = (rank, path)
    return [(w, p) for w, (_, p) in best.items()]


def user_families():
    """Eigen lettertypes: {familienaam: [(gewicht, pad)]} (30 s onthouden: het menu vraagt vaak)"""
    if _USER[1] is not None and time.time() - _USER[0] < 30:
        return _USER[1]
    _USER[0], _USER[1] = time.time(), _scan_user()
    return _USER[1]


def _scan_user():
    fams = {}
    for path in sorted(glob.glob(os.path.join(USER_DIR, "*.[ot]tf")) + glob.glob(os.path.join(USER_DIR, "*.[OT]TF"))):
        try:
            name, style = ImageFont.truetype(path, 12).getname()
        except Exception:
            continue
        if any(w in (style or "").lower() for w in ("italic", "oblique")):
            continue
        fams.setdefault(name, []).append((_style_weight(style), path))
    return fams


def choices():
    """(sleutel, naam) voor het instellingenmenu: ingebouwd (als geïnstalleerd) en eigen."""
    out = []
    for key, label, fam, _ in BUILTIN:
        if key == "inter" or _fc_faces(fam):
            out.append((key, label))
    for name in user_families():
        out.append(("user:" + name, name + " (eigen)"))
    return out


def describe(key):
    for k, _, _, desc in BUILTIN:
        if k == key:
            return desc
    if key.startswith("user:"):
        return "Uit " + USER_DIR
    return ""


def resolve(key):
    """{gewicht: (pad, aandikken)} voor de vier gewichten van het menu, of None (standaard)."""
    if key.startswith("user:"):
        faces = user_families().get(key[5:], [])
    else:
        fam = next((f for k, _, f, _ in BUILTIN if k == key), None)
        faces = _fc_faces(fam) if fam else []
    if not faces:
        return None
    out = {}
    for w in WEIGHTS:
        # het dichtstbijzijnde gewicht, liever iets dunner dan dikker
        best = min(faces, key=lambda f: (abs(f[0] - w) + (5 if f[0] > w else 0)))
        short = w - best[0]
        embolden = 0.0
        if short >= 150:                 # bijv. alleen Regular voor (half)vet: iets aandikken
            embolden = 0.06 if w >= 700 else 0.045
        out[w] = (best[1], embolden)
    return out


def is_variable(path):
    return "[" in os.path.basename(path)
