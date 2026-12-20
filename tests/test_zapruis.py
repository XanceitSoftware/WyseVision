"""Zapruis: verstopt, standaard uit; aan te zetten in het geheime menu (zeven keer OK op Versie)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient import zapruis  # noqa: E402
from tvclient.ui import Painter  # noqa: E402


def weergave_ids(app):
    return [it["id"] for it in dict(app.menu())["Weergave"]]


def run(shots=None):
    app = demo.fake_app()
    p = Painter(1280, 720, icons=demo.FakeIcons())
    app.painter = p
    app.tune("u3")
    # standaard uit en onzichtbaar
    assert not app.settings["zapruis"] and "zapruis" not in weergave_ids(app)
    app.tune("u5")
    assert "zapruis" not in app.screen_vm()

    # het geheime menu: zeven keer snel OK op Versie in Over deze Wyse, daar de zapruis aan
    assert app.settings_goto("Systeem", "info-Versie") and app.sv["sub"] == "about"
    for i in range(6):
        app.on_key("OK")
    assert app.sv["sub"] == "about" and "1 keer" in str(app.toast)
    app.on_key("OK")
    assert app.sv["sub"] == "secret" and not app.settings["zapruis"]
    rows = app.screen_vm()["settings"]["rows"]
    assert rows[0]["label"] == "Zapruis" and rows[0]["toggle"] is False and rows[0]["sel"]
    app.on_key("OK")
    assert app.settings["zapruis"]
    assert "zapruis" not in weergave_ids(app), "het staat alleen in het geheime menu"
    # te langzaam drukken telt opnieuw
    app.on_key("BACK")
    app.zr_egg = (5, time.time() - 5)
    app.settings_goto("Systeem", "info-Versie")
    app.on_key("OK")
    assert app.zr_egg[0] == 1 and app.sv["sub"] == "about"
    app.close_overlay()

    # zappen: sneeuw tot het beeld er is, minstens SECONDS en hooguit MAX_WAIT
    app.tune("u3")
    vm = app.screen_vm()
    assert vm.get("zapruis") is not None and vm.get("infobar"), "sneeuw, met de infobalk erboven"
    if shots:
        demo.shot(app, p, "zapruis.png", shots)
    app.video_h = 1080
    app.zr_until = time.time() - 0.01
    assert app.screen_vm().get("zapruis") is None, "beeld is er: klaar"
    app.tune("u5")
    app.video_h = 0
    app.zr_until = time.time() - 0.01
    assert app.screen_vm().get("zapruis") is not None, "nog geen beeld: het sneeuwt door"
    app.zr_start = time.time() - zapruis.MAX_WAIT - 0.1
    assert app.screen_vm().get("zapruis") is None, "maar nooit langer dan MAX_WAIT"
    # de tik houdt het scherm in beweging, en ruimt daarna op
    app.tune("u3")
    app.dirty = False
    app.zapruis_tick(time.time())
    assert app.dirty
    app.zr_until = app.zr_start = time.time() - 10
    app.video_h = 1080
    app.zapruis_tick(time.time())
    assert app.zr_until == 0.0
    # niet bij een menu, niet bij radio, niet bij een automatische herverbinding
    app.tune("u3")
    app.open_home()
    assert app.screen_vm().get("zapruis") is None
    app.close_overlay()
    app.zr_until = 0
    app.tune("u3", show_info=False)
    assert app.zr_until == 0
    radio = next(c.uuid for c in app.channels if c.radio)
    app.tune(radio)
    assert app.screen_vm().get("zapruis") is None

    # weer uit in het geheime menu
    app.switch_svc("tv")
    app.settings_goto("Paaseitjes", "zapruis")
    assert app.sv["sub"] == "secret"
    app.on_key("OK")
    assert not app.settings["zapruis"]
    app.on_key("OK")
    assert app.settings["zapruis"]

    # tekenen: snel, en elk beeld anders
    frames = [zapruis.noise_frame(320, 180, i) for i in range(3)]
    assert len({f.tobytes() for f in frames}) == 3
    app.close_overlay()
    app.tune("u5")
    p.render(app.screen_vm())
    t0 = time.time()
    for _ in range(10):
        p.render(app.screen_vm())
    assert (time.time() - t0) / 10 < 0.25, "sneeuw mag het tekenen niet traag maken"
    print("zapruis ok")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
