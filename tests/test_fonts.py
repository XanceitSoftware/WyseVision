"""Lettertype kiezen: ingebouwde families, eigen bestanden, aandikken en reservetekens."""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
d = tempfile.mkdtemp()
os.environ["TVCLIENT_FONTS"] = d
from tvclient import fonts  # noqa: E402
from tvclient.ui import Painter  # noqa: E402


def run():
    keys = [k for k, _ in fonts.choices()]
    assert keys[0] == "inter"
    # eigen lettertype met alleen Regular: dikke gewichten worden aangedikt
    src = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    shutil.copy(src, os.path.join(d, "Eigen.ttf"))
    fonts._USER[1] = None
    fams = fonts.user_families()
    name = next(iter(fams))
    assert ("user:" + name) in [k for k, _ in fonts.choices()]
    res = fonts.resolve("user:" + name)
    assert res[400][1] == 0 and res[700][1] > 0
    p = Painter(1280, 720)
    assert p.set_font("user:" + name) == "user:" + name
    from PIL import Image, ImageDraw
    p.img = Image.new("RGBA", (1280, 720))
    p.d = ImageDraw.Draw(p.img, "RGBA")
    p.text(10, 10, "Opname ▲ ▼ ✓", 20, 700)
    assert p.img.getbbox()
    # onbekend lettertype: terug naar Inter
    assert p.set_font("bestaat-niet") == "inter"
    # wisselen leegt de tekstcache
    p.text(10, 10, "x", 20)
    p.set_font("inter")
    assert not p.__dict__.get("_maskcache")
    print("lettertypes ok")


if __name__ == "__main__":
    run()
