"""Animaties: infobalk schuift in, snelmenu van rechts, en alles valt netjes op zijn plek."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import demo  # noqa: E402
from tvclient.anim import ANIM_OID  # noqa: E402
from tvclient.ui import Painter  # noqa: E402


def run():
    app = demo.fake_app()
    app.screen = (1280, 720)
    app.painter = Painter(1280, 720, icons=demo.FakeIcons())
    app.settings.data["animations"] = "subtiel"
    app.draw()                                     # beginbeeld
    app.player.log.clear()
    app.show("infobar", 5)
    app.draw()
    assert app.anim and app.anim["name"] == "infobar" and app.anim["kind"] == "in", app.anim
    t0 = app.anim["t0"]
    for i in range(1, 12):
        app.anim_tick(t0 + i * 0.03)
    heights = [a[4] for n, a in app.player.log if n == "overlay_part"]
    assert heights == sorted(heights), heights     # komt steeds verder in beeld
    assert app.anim is None, "animatie moet klaar zijn"
    assert ("overlay_off", (ANIM_OID,)) in app.player.log
    # snelmenu van rechts, en een toets halverwege breekt af
    app.player.log.clear()
    app.open_quickmenu()
    app.draw()
    if app.anim:
        assert app.anim["name"] == "quick", app.anim["name"]
        xs = []
        app.anim_tick(app.anim["t0"] + 0.03)
        app.anim_tick(app.anim["t0"] + 0.08)
        xs = [a[1] for n, a in app.player.log if n == "overlay_part"]
        assert xs[-1] < xs[0], xs                   # schuift naar links in beeld
        app.until["volume"] = time.time() + 3
        app.draw()                                  # scherm verandert: afbreken
        assert app.anim is None or app.anim["name"] == "volume"
    # uit: geen animatie
    app.anim_cancel()
    app.settings.data["animations"] = "uit"
    app.until.pop("infobar", None)
    app.close_overlay()
    app.draw()
    app.show("infobar", 5)
    app.draw()
    assert app.anim is None
    # vol: stand-by vervaagt en het beeld stopt pas daarna
    app.settings.data["animations"] = "vol"
    app.player.log.clear()
    app.enter_standby()
    assert ("command", ("stop",)) not in app.player.log
    app.draw()
    assert app.anim and app.anim["name"] == "standby" and app.anim["fade"]
    t = app.anim["t0"]
    for i in range(1, 40):
        app.anim_tick(t + i * 0.03)
    assert ("command", ("stop",)) in app.player.log
    assert app.anim is None
    # na stand-by: beeld komt van zwart en gaat nooit zwart blijven
    app.player.log.clear()
    app.leave_standby()
    assert ("set", ("brightness", -100)) in app.player.log
    app.bright_go()
    b0 = app.bright["t0"]
    app.anim_tick(b0 + 2)
    assert ("set", ("brightness", 0)) in app.player.log and app.bright is None
    print("animaties ok")


if __name__ == "__main__":
    run()
