"""Maakt het opstartlogo (logo.png) en het puntje (dot.png) voor Plymouth.

    python3 make_bootlogo.py <map> [naam] [accentkleur] [tekstkleur]

Zet je eigen logo als /etc/tvclient/bootlogo.png (doorzichtige achtergrond,
ongeveer 1200 x 600) om dit te vervangen.
"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from tvclient.brand import lockup  # noqa: E402


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def make(out_dir, name="Wysevision", accent="#4fd1c5", text="#eef2f6"):
    os.makedirs(out_dir, exist_ok=True)
    acc, txt = hexrgb(accent), hexrgb(text)
    lockup(acc, txt, name).save(os.path.join(out_dir, "logo.png"))
    dot = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(dot).ellipse([0, 0, 63, 63], fill=acc + (255,))
    dot.save(os.path.join(out_dir, "dot.png"))


if __name__ == "__main__":
    make(sys.argv[1], *(sys.argv[2:5]))
