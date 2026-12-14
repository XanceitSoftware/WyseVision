"""Schermtoetsenborden: QWERTY, QWERTZ (Duits) of ABC, met navigatie die de vorm volgt.

Elke indeling is een lijst rijen; de laatste rij bevat de brede functietoetsen.
Lettertoetsen hebben allemaal dezelfde breedte (1 eenheid, het raster is 10 breed)
en kortere rijen staan in het midden, zoals op een echt toetsenbord.
"""

COLS = 10

# per scherm: (extra tekens achter de letters, functietoetsen)
SCREENS = {
    "search": ("-'", [" ", "⌫", "WIS", "▸"]),
    "youtube": ("-'.", ["SPATIE", "←", "WIS", "ZOEK"]),
    "setup": (".-_:", ["⇧", "#+=", "@", "SPATIE", "←", "WIS", "KLAAR"]),
    "wifi": (".-_@", ["⇧", "#+=", "SPATIE", "←", "WIS", "VERBIND"]),
}

SYMBOLS = ["1234567890", "!@#$%&*()?", "-_=+/\\:;'\"", ",.<>[]{}~^", "|`€£§°äöüß"]


def layout(screen, style="qwerty", sym=False):
    extra, specials = SCREENS[screen]
    lower = screen in ("setup", "wifi")
    if sym:
        return [list(r) for r in SYMBOLS] + [["ABC" if k == "#+=" else k for k in specials]]
    if style == "qwertz":           # Duits: Ö Ä Ü ß op de plaats van de leestekens
        rows = ["1234567890", "QWERTZUIOP", "ASDFGHJKLÖ", "YXCVBNMÄÜß"]
    elif style == "abc":
        rows = ["1234567890", "ABCDEFGHIJ", "KLMNOPQRST", "UVWXYZ" + extra]
    else:
        rows = ["1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM" + extra[:3]]
        if len(extra) > 3:
            rows[2] += extra[3:]
    rows = [[c.lower() if lower else c for c in r] for r in rows]
    return rows + [list(specials)]


def spans(rows):
    """Begin en eind (in eenheden) van elke toets, per rij."""
    out = []
    last = len(rows) - 1
    for i, row in enumerate(rows):
        if i == last:
            w = COLS / len(row)
            out.append([(j * w, (j + 1) * w) for j in range(len(row))])
        else:
            off = (COLS - len(row)) / 2
            out.append([(off + j, off + j + 1) for j in range(len(row))])
    return out


def move(rows, kx, ky, key):
    """Pijltje verwerken; omhoog/omlaag kiest de toets die er recht boven/onder ligt."""
    kx = min(kx, len(rows[ky]) - 1)
    if key == "LEFT":
        return (kx - 1) % len(rows[ky]), ky
    if key == "RIGHT":
        return (kx + 1) % len(rows[ky]), ky
    if key in ("UP", "DOWN"):
        sp = spans(rows)
        a, b = sp[ky][kx]
        mid = (a + b) / 2
        ny = (ky + (1 if key == "DOWN" else -1)) % len(rows)
        nx = min(range(len(rows[ny])), key=lambda j: abs((sp[ny][j][0] + sp[ny][j][1]) / 2 - mid))
        return nx, ny
    return kx, ky


def at(rows, kx, ky):
    row = rows[ky % len(rows)]
    return row[min(kx, len(row) - 1)]
