"""Nette console: getypte tekens niet tonen, en het opstartlogo tijdens een herstart."""
import os
import pty
import subprocess
import sys
import tempfile
import termios

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PIL import Image  # noqa: E402

from tvclient import splash  # noqa: E402


def fake_fb(w=320, h=180, bpp=32, stride=None):
    d = tempfile.mkdtemp()
    sysd = os.path.join(d, "sys")
    os.makedirs(sysd)
    stride = stride or w * bpp // 8
    for name, val in (("virtual_size", f"{w},{h}"), ("bits_per_pixel", str(bpp)), ("stride", str(stride))):
        with open(os.path.join(sysd, name), "w") as f:
            f.write(val + "\n")
    fb = os.path.join(d, "fb0")
    with open(fb, "wb") as f:
        f.write(b"\xff" * stride * h)
    return d, sysd, fb, stride


def fake_theme(d):
    t = os.path.join(d, "theme")
    os.makedirs(t)
    Image.new("RGBA", (400, 100), (255, 0, 0, 255)).save(os.path.join(t, "logo.png"))
    Image.new("RGBA", (20, 20), (255, 255, 255, 255)).save(os.path.join(t, "dot.png"))
    with open(os.path.join(t, "tvclient.script"), "w") as f:
        f.write("Window.SetBackgroundTopColor(0.100,0.200,0.300);\n")
    return t


def setup(**kw):
    d, sysd, fb, stride = fake_fb(**kw)
    splash.FB, splash.FB_SYS, splash.THEME = fb, sysd, fake_theme(d)
    splash.CACHE = os.path.join(d, "state", "splash")
    return d, fb, stride


def test_beeld_zoals_het_opstartscherm():
    setup()
    img = splash.render(320, 180)
    assert img.getpixel((5, 5)) == (26, 51, 76)                 # achtergrond uit het plymouth-thema
    assert img.getpixel((160, 82)) == (255, 0, 0)                 # logo in het midden, iets omhoog
    assert img.getpixel((160, 142)) != (26, 51, 76)               # middelste puntje


def test_naar_de_framebuffer_met_stride():
    d, fb, stride = setup(w=320, h=180, stride=1344)               # regel langer dan 320*4
    splash.show()
    data = open(fb, "rb").read()
    assert len(data) == 1344 * 180
    b, g, r, _ = data[0:4]
    assert (r, g, b) == (26, 51, 76)
    assert data[1280:1344] == b"\0" * 64                          # opvulling aan het eind van de regel
    # tweede keer uit de opslag, zelfde bytes
    assert len(os.listdir(os.path.join(d, "state"))) == 1
    splash.show()
    assert open(fb, "rb").read() == data


def test_16_bits():
    _, fb, _ = setup(w=64, h=36, bpp=16)
    splash.show()
    px = int.from_bytes(open(fb, "rb").read()[0:2], "little")
    assert (px >> 11, (px >> 5) & 63, px & 31) == (26 >> 3, 51 >> 2, 76 >> 3)


def test_nooit_de_start_tegenhouden():
    setup()
    splash.FB_SYS = "/bestaat/niet"
    assert splash.main(["x", "restart"]) == 0
    assert splash.main(["x", "onzin"]) == 0
    assert splash.main(["x"]) == 0


def run_on_pty(cmd):
    master, slave = pty.openpty()
    os.write(master, b"\x1b[A\x1b[A\r")                           # toetsen van de afstandsbediening
    env = dict(os.environ, PYTHONPATH=ROOT, WYSEVISION_FB="/bestaat/niet")
    p = subprocess.run([sys.executable, "-m", "tvclient.splash", cmd], stdin=slave, stdout=slave,
                       stderr=subprocess.PIPE, env=env, timeout=20)
    attrs = termios.tcgetattr(slave)
    os.close(slave)
    out = b""
    try:
        while True:
            chunk = os.read(master, 4096)
            if not chunk:
                break
            out += chunk
            if len(chunk) < 4096:
                break
    except OSError:
        pass
    os.close(master)
    return p.returncode, attrs, out


def test_console_stil_en_weer_terug():
    code, attrs, out = run_on_pty("quiet")
    assert code == 0 and not attrs[3] & termios.ECHO
    assert b"\x1b[2J" in out
    code, attrs, _ = run_on_pty("restart")                        # geen echte console: geen grafische stand
    assert code == 0 and not attrs[3] & termios.ECHO
    code, attrs, out = run_on_pty("console")
    assert code == 0 and attrs[3] & termios.ECHO and b"\x1b[?25h" in out


def test_startscript():
    s = open(os.path.join(ROOT, "run.sh")).read()
    assert s.index("splash quiet") < s.index("python3 -m tvclient >>")
    assert s.index("splash restart") > s.index('[ "$code" -eq 0 ] && break')
    assert "splash console" in s and "|| true" in s
    subprocess.run(["bash", "-n", os.path.join(ROOT, "run.sh")], check=True)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
