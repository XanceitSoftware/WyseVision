"""Speciale tekens typen bij het instellen: het schermtoetsenbord heeft een tekenpagina, en Shift op een
echt toetsenbord werkt."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient.keyboards import SYMBOLS, layout  # noqa: E402


def setup_app():
    app = demo.fake_app()
    app.overlay = "setup"
    app.su = {"step": "lang", "sel": 0, "url": "http://192.168.1.10:9981", "user": "jan", "pass": "", "text": "",
              "shift": False, "kx": 0, "ky": 1, "msg": "", "busy": False, "first": True}
    app.setup_input("pass")
    return app


def press(app, ch):
    """Ga met de pijltjes naar de toets met dit teken en druk op OK."""
    rows = app.kbd_rows("setup", app.su.get("sym", False))
    for y, row in enumerate(rows):
        if ch in row:
            app.su["ky"], app.su["kx"] = y, row.index(ch)
            app.on_key("OK")
            return
    raise AssertionError(f"{ch!r} staat niet op het toetsenbord")


def run(shots=None):
    # alle gangbare tekens staan op de tekenpagina
    allchars = "".join(SYMBOLS)
    for ch in "!@#$%^&*()-_=+[]{};:'\",.<>/?\\|`~€":
        assert ch in allchars, ch
    assert "#+=" in layout("setup")[-1] and "ABC" in layout("setup", sym=True)[-1]
    assert "SPATIE" in layout("setup")[-1]

    app = setup_app()
    for ch in "p4":
        press(app, ch)
    press(app, "#+=")
    assert app.su["sym"] and app.su["ky"] == len(app.kbd_rows("setup", True)) - 1
    assert app.kbd_rows("setup", True)[app.su["ky"]][app.su["kx"]] == "ABC"     # cursor blijft op de wissel
    for ch in "!€":
        press(app, ch)
    press(app, "SPATIE")
    press(app, "ABC")
    assert not app.su["sym"]
    press(app, "⇧")
    press(app, "x")
    assert app.su["text"] == "p4!€ X"
    if shots:
        from tvclient.ui import Painter
        p = Painter(1280, 720, app.settings["accent"], demo.FakeIcons())
        app.painter = p
        press(app, "#+=")
        demo.shot(app, p, "speciale-tekens.png", shots)
        press(app, "ABC")
    # wachtwoord blijft precies zoals getypt, ook met een spatie aan het eind
    sent = []
    app.setup_try = lambda: sent.append(app.su["pass"])
    press(app, "SPATIE")
    press(app, "KLAAR")
    assert sent == ["p4!€ X "]

    # een nieuwe stap begint weer op de letters
    app.su["sym"] = True
    app.setup_input("user")
    assert app.su["sym"] is False

    # echt toetsenbord met Shift
    app = setup_app()

    def tap(n):
        app.handle("rawkey", (n, "USB Keyboard", False))
        app.handle("rawkey-up", n)
    tap("KEY_P")
    app.handle("rawkey", ("KEY_LEFTSHIFT", "USB Keyboard", False))
    for n in ("KEY_1", "KEY_A", "KEY_2", "KEY_SLASH"):
        tap(n)
    app.handle("rawkey-up", "KEY_LEFTSHIFT")
    for n in ("KEY_A", "KEY_EQUAL", "KEY_COMMA", "KEY_BACKSLASH"):
        tap(n)
    assert app.su["text"] == "p!A@?a=,\\", app.su["text"]
    print("speciale tekens ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
