"""Nette console rond Wysevision: geen getypte tekens, en het logo tijdens een herstart.

De afstandsbediening is een toetsenbord. Wysevision leest de toetsen via evdev, maar de tekstconsole
(tty1) krijgt ze ook en zette ze als ^[[A en dergelijke op het scherm. Dat zag je bij een herstart.

    python3 -m tvclient.splash quiet     vóór elke start: niets meer tonen wat er getypt wordt,
                                         opgespaarde toetsen weggooien
    python3 -m tvclient.splash restart   na een herstart of update: het opstartlogo in beeld, en de
                                         console in grafische stand zodat er geen tekst overheen komt
    python3 -m tvclient.splash console   bij Ctrl+Q: alles terug naar een gewone console

Alles is "best effort": lukt iets niet (geen framebuffer, geen tty), dan gebeurt er gewoon niets en
start Wysevision zoals altijd. Dit programma stopt altijd met code 0.
"""
import fcntl
import hashlib
import os
import re
import sys
import termios

KDSETMODE, KD_TEXT, KD_GRAPHICS = 0x4B3A, 0x00, 0x01
THEME = "/usr/share/plymouth/themes/tvclient"
FB = os.environ.get("WYSEVISION_FB", "/dev/fb0")
FB_SYS = os.environ.get("WYSEVISION_FB_SYS", "/sys/class/graphics/fb0")
CACHE = os.path.expanduser("~/.local/state/tvclient/splash")


def _tty():
    try:
        return sys.stdin.fileno() if os.isatty(sys.stdin.fileno()) else None
    except (OSError, ValueError):
        return None


def set_echo(fd, on):
    attrs = termios.tcgetattr(fd)
    if on:
        attrs[3] |= termios.ECHO
    else:
        attrs[3] &= ~termios.ECHO
    termios.tcsetattr(fd, termios.TCSANOW, attrs)


def set_mode(fd, graphics):
    fcntl.ioctl(fd, KDSETMODE, KD_GRAPHICS if graphics else KD_TEXT)


def quiet():
    fd = _tty()
    if fd is None:
        return
    set_echo(fd, False)
    termios.tcflush(fd, termios.TCIFLUSH)             # toetsen van tijdens de pauze niet doorgeven
    os.write(1, b"\033[2J\033[H")                      # wat er toch al stond weghalen


def console():
    fd = _tty()
    if fd is None:
        return
    try:
        set_mode(fd, False)
    except OSError:
        pass
    set_echo(fd, True)
    termios.tcflush(fd, termios.TCIFLUSH)
    os.write(1, b"\033[2J\033[H\033[?25h")


# ---------------------------------------------------------------- het beeld
def fb_info():
    def read(name):
        with open(os.path.join(FB_SYS, name)) as f:
            return f.read().strip()
    w, h = (int(v) for v in read("virtual_size").split(","))
    bpp = int(read("bits_per_pixel"))
    try:
        stride = int(read("stride"))
    except (OSError, ValueError):
        stride = w * bpp // 8
    return w, h, bpp, stride


def theme():
    """Achtergrondkleur en logo zoals het opstartscherm (plymouth), anders de standaard."""
    bg = (14, 17, 22)
    logo = os.path.join(THEME, "logo.png")
    dot = os.path.join(THEME, "dot.png")
    try:
        with open(os.path.join(THEME, "tvclient.script")) as f:
            m = re.search(r"SetBackgroundTopColor\(([\d.]+),\s*([\d.]+),\s*([\d.]+)\)", f.read())
        if m:
            bg = tuple(int(round(float(v) * 255)) for v in m.groups())
    except OSError:
        pass
    return bg, (logo if os.path.exists(logo) else None), (dot if os.path.exists(dot) else None)


def render(w, h):
    """Zelfde opbouw als boot/tvclient.script: logo op 33% breedte, iets boven het midden, drie puntjes."""
    from PIL import Image
    bg, logo_path, dot_path = theme()
    img = Image.new("RGB", (w, h), bg)
    if logo_path:
        logo = Image.open(logo_path).convert("RGBA")
    else:
        from . import brand
        logo = brand.mark(512, (79, 209, 197))
    lw = int(w * 0.33)
    lh = int(logo.height * lw / logo.width)
    logo = logo.resize((lw, lh), Image.LANCZOS)
    img.paste(logo, (w // 2 - lw // 2, int(h / 2 - lh / 2 - h * 0.04)), logo)
    ds = max(4, int(h * 0.012))
    if dot_path:
        dot = Image.open(dot_path).convert("RGBA").resize((ds, ds), Image.LANCZOS)
    else:
        from PIL import ImageDraw
        dot = Image.new("RGBA", (ds, ds), (0, 0, 0, 0))
        ImageDraw.Draw(dot).ellipse([0, 0, ds - 1, ds - 1], fill=(255, 255, 255, 255))
    for i, op in enumerate((0.35, 1.0, 0.35)):
        d = dot.copy()
        d.putalpha(d.getchannel("A").point(lambda a, op=op: int(a * op)))
        img.paste(d, (int(w / 2 + (i - 1) * ds * 3 - ds / 2), int(h * 0.78)), d)
    return img


def frame_bytes(w, h, bpp, stride):
    """Het beeld als ruwe framebuffer-bytes; bewaard, want op de Wyse kost tekenen een halve seconde."""
    bg, logo_path, dot_path = theme()
    stamp = repr((w, h, bpp, stride, bg, [os.path.getmtime(p) if p else 0 for p in (logo_path, dot_path)]))
    key = hashlib.sha1(stamp.encode()).hexdigest()[:12]
    path = f"{CACHE}-{key}.raw"
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        pass
    img = render(w, h)
    if bpp == 32:
        row = img.tobytes("raw", "BGRX")
        line = w * 4
    elif bpp == 16:
        r, g, b = (img.getchannel(c).point(lambda v, s=s: v >> s) for c, s in (("R", 3), ("G", 2), ("B", 3)))
        import struct
        px = [((rr << 11) | (gg << 5) | bb) for rr, gg, bb in zip(r.getdata(), g.getdata(), b.getdata())]
        row = struct.pack("<%dH" % len(px), *px)
        line = w * 2
    else:
        raise ValueError(f"{bpp} bits per pixel")
    if stride != line:
        pad = b"\0" * (stride - line)
        row = b"".join(row[y * line:(y + 1) * line] + pad for y in range(h))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        for old in os.listdir(os.path.dirname(path)):          # oude versies opruimen
            if old.startswith("splash-") and old.endswith(".raw"):
                os.remove(os.path.join(os.path.dirname(path), old))
        with open(path + ".tmp", "wb") as f:
            f.write(row)
        os.replace(path + ".tmp", path)
    except OSError:
        pass
    return row


def show():
    w, h, bpp, stride = fb_info()
    data = frame_bytes(w, h, bpp, stride)
    with open(FB, "r+b", buffering=0) as f:
        f.write(data)


def restart():
    quiet()
    fd = _tty()
    if fd is not None:
        try:
            set_mode(fd, True)                     # console tekent niets meer over het logo heen
        except OSError:
            pass
    show()


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    try:
        {"quiet": quiet, "restart": restart, "console": console}[cmd]()
    except KeyError:
        print(__doc__)
    except Exception as e:                         # nooit de start van Wysevision tegenhouden
        print(f"splash {cmd}: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
